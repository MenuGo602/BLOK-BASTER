"""Qora Blok: Telegram bot + reyting serveri (bitta jarayonda).

Bot:
    Guruhda kimdir o'ynab Top 10 ga kirsa, bot bitta "jonli reyting" xabarini o'zi
    yuboradi va keyin yangilab turadi (har safar yangi xabar yozmaydi).
    /play  - o'yin tugmasi (guruhda havola, shaxsiy chatda Mini App)
    /top   - guruhda: reyting xabarini eng pastga qayta chiqaradi; shaxsiy chatda: umumiy Top 10
    /week  - haftalik umumiy Top 10
    /global- barcha vaqt umumiy Top 10
Server (o'yin shu manzilga ball yuboradi):
    POST /api/score   POST /api/top   GET /

Muhit o'zgaruvchilari:
    BOT_TOKEN      BotFather tokeni (majburiy)
    WEBAPP_URL     o'yin manzili (majburiy), masalan https://USER.github.io/REPO/
    DATABASE_URL   Postgres manzili (reyting uchun; Railway o'zi beradi)
    APP_SHORTNAME  /newapp dagi qisqa nom (standart: PLAY)
    PORT           Railway o'zi beradi
    ALLOWED_ORIGIN o'yin joylashgan sayt (standart: WEBAPP_URL dan olinadi)
"""
import asyncio
import hashlib
import hmac
import html
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlparse

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("qorablok")

BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBAPP_URL = os.environ["WEBAPP_URL"]
APP_SHORTNAME = os.environ.get("APP_SHORTNAME", "PLAY")
DATABASE_URL = os.environ.get("DATABASE_URL")
_u = urlparse(WEBAPP_URL)
ALLOWED_ORIGINS = {o.strip() for o in os.environ.get("ALLOWED_ORIGIN", f"{_u.scheme}://{_u.netloc}").split(",") if o.strip()}

GROUPS = ("group", "supergroup")
TZ = timezone(timedelta(hours=5))          # O'zbekiston vaqti: hafta shu bo'yicha almashadi
MAX_SCORE = 500_000
MAX_PER_MOVE = 600                          # bitta yurishda mumkin bo'lgan eng katta ball (zaxira bilan)

bot = Bot(BOT_TOKEN)
dp = Dispatcher()
store = None
BOT_USERNAME = ""


# ======================================================================== baza
SCHEMA = """
CREATE TABLE IF NOT EXISTS bests (
    scope   text        NOT NULL,
    key     text        NOT NULL,
    user_id bigint      NOT NULL,
    name    text        NOT NULL,
    score   integer     NOT NULL,
    updated timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (scope, key, user_id)
);
CREATE INDEX IF NOT EXISTS bests_rank ON bests (scope, key, score DESC);
CREATE TABLE IF NOT EXISTS boards (
    chat_key   text   PRIMARY KEY,
    message_id bigint NOT NULL
);
"""


class Store:
    def __init__(self, url):
        self.url = url
        self.pool = None

    async def start(self):
        import asyncpg
        self.pool = await asyncpg.create_pool(self.url, min_size=1, max_size=5)
        await self.pool.execute(SCHEMA)

    async def submit(self, scope, key, uid, name, score):
        await self.pool.execute(
            """INSERT INTO bests (scope, key, user_id, name, score) VALUES ($1,$2,$3,$4,$5)
               ON CONFLICT (scope, key, user_id) DO UPDATE SET
                 name = EXCLUDED.name,
                 updated = CASE WHEN EXCLUDED.score > bests.score THEN now() ELSE bests.updated END,
                 score = GREATEST(bests.score, EXCLUDED.score)""",
            scope, key, uid, name, score)

    async def top(self, scope, key, limit=10):
        rows = await self.pool.fetch(
            "SELECT user_id, name, score FROM bests WHERE scope=$1 AND key=$2 "
            "ORDER BY score DESC, updated ASC LIMIT $3", scope, key, limit)
        return [dict(r) for r in rows]

    async def rank(self, scope, key, uid):
        row = await self.pool.fetchrow(
            "SELECT score FROM bests WHERE scope=$1 AND key=$2 AND user_id=$3", scope, key, uid)
        if not row:
            return None
        better = await self.pool.fetchval(
            "SELECT count(*) FROM bests WHERE scope=$1 AND key=$2 AND score > $3", scope, key, row["score"])
        return {"rank": int(better) + 1, "score": row["score"]}


    async def get_board(self, chat_key):
        return await self.pool.fetchval("SELECT message_id FROM boards WHERE chat_key=$1", chat_key)

    async def set_board(self, chat_key, message_id):
        await self.pool.execute(
            "INSERT INTO boards (chat_key, message_id) VALUES ($1,$2) "
            "ON CONFLICT (chat_key) DO UPDATE SET message_id = EXCLUDED.message_id", chat_key, message_id)


def week_key():
    y, w, _ = datetime.now(TZ).isocalendar()
    return f"{y}-W{w:02d}"


# ================================================================ xavfsizlik
def check_init_data(init_data, max_age=3 * 86400):
    """Telegram Mini App initData imzosini tekshiradi. To'g'ri bo'lsa {user, start_param}."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return None
    their = pairs.pop("hash", None)
    if not their:
        return None
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    mine = hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(mine, their):
        return None
    try:
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        user = json.loads(pairs["user"])
        int(user["id"])
    except (ValueError, KeyError, TypeError):
        return None
    return {"user": user, "start_param": pairs.get("start_param", "")}


def _sig(chat_abs):
    return hmac.new(BOT_TOKEN.encode(), f"g{chat_abs}".encode(), hashlib.sha256).hexdigest()[:10]


def start_param_for(chat_id):
    """Guruh raqamini imzolab havolaga qo'shamiz (soxtalashtirib bo'lmasin)."""
    a = abs(int(chat_id))
    return f"g{a}_{_sig(a)}"


def chat_from_param(param):
    m = re.fullmatch(r"g(\d{1,20})_([0-9a-f]{10})", param or "")
    if not m or not hmac.compare_digest(_sig(m.group(1)), m.group(2)):
        return None
    return m.group(1)


def display_name(user):
    name = (user.get("first_name") or "").strip()
    last = (user.get("last_name") or "").strip()
    full = (name + " " + last).strip() or user.get("username") or f"Foydalanuvchi {user['id']}"
    return full[:32]


# ==================================================================== API
@web.middleware
async def cors(request, handler):
    origin = request.headers.get("Origin", "")
    if request.method == "OPTIONS":
        resp = web.Response(status=204)
    else:
        try:
            resp = await handler(request)
        except web.HTTPException as e:
            resp = e
        except Exception:
            log.exception("API xatosi")
            resp = web.json_response({"error": "server"}, status=500)
    if origin in ALLOWED_ORIGINS:
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
        resp.headers["Vary"] = "Origin"
    return resp


async def read_json(request):
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def api_score(request):
    if not store:
        return web.json_response({"error": "no_db"}, status=503)
    data = await read_json(request)
    auth = check_init_data(str(data.get("initData", "")))
    if not auth:
        return web.json_response({"error": "auth"}, status=401)
    try:
        score, moves = int(data.get("score", 0)), int(data.get("moves", 0))
    except (TypeError, ValueError):
        return web.json_response({"error": "bad"}, status=400)
    if score < 1 or moves < 1 or score > MAX_SCORE or score > MAX_PER_MOVE * moves + 50:
        return web.json_response({"error": "bad_score"}, status=400)

    user = auth["user"]
    uid, name = int(user["id"]), display_name(user)
    chat = chat_from_param(auth["start_param"])
    scopes = [("all", ""), ("week", week_key())] + ([("chat", chat)] if chat else [])

    prev_top = await store.top("chat", chat, 1) if chat else []
    prev_me = await store.rank("chat", chat, uid) if chat else None
    for scope, key in scopes:
        await store.submit(scope, key, uid, name, score)
    ranks = {scope: await store.rank(scope, key, uid) for scope, key in scopes}

    if chat and prev_top and prev_top[0]["user_id"] != uid and score > prev_top[0]["score"] \
            and ranks["chat"] and ranks["chat"]["rank"] == 1:
        asyncio.create_task(announce(int(chat), name, score))
    if chat and ranks["chat"] and ranks["chat"]["rank"] <= 10 and (not prev_me or score > prev_me["score"]):
        schedule_board(chat)
    return web.json_response({"ok": True, "ranks": ranks})


async def api_top(request):
    if not store:
        return web.json_response({"error": "no_db"}, status=503)
    data = await read_json(request)
    auth = check_init_data(str(data.get("initData", "")))
    if not auth:
        return web.json_response({"error": "auth"}, status=401)
    uid = int(auth["user"]["id"])
    scope = data.get("scope")
    title = None
    if scope == "all":
        key = ""
    elif scope == "week":
        key = week_key()
    elif scope == "chat":
        key = chat_from_param(auth["start_param"])
        if not key:
            return web.json_response({"need_group": True, "top": [], "me": None})
        try:
            title = (await bot.get_chat(-int(key))).title
        except Exception:
            title = None
    else:
        return web.json_response({"error": "bad"}, status=400)
    rows = await store.top(scope, key, 10)
    me = await store.rank(scope, key, uid)
    return web.json_response({
        "title": title,
        "top": [{"rank": i + 1, "name": r["name"], "score": r["score"], "me": r["user_id"] == uid}
                for i, r in enumerate(rows)],
        "me": me,
    })


async def health(request):
    return web.json_response({"ok": True, "db": bool(store)})


# ==================================================================== bot
def fmt_top(title, rows):
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"🏆 <b>{html.escape(title)}</b>", ""]
    if not rows:
        lines.append("Hali hech kim o'ynamagan. Birinchi bo'ling! 🎮")
    for i, r in enumerate(rows):
        mark = medals[i] if i < 3 else f"{i + 1}."
        lines.append(f"{mark} {html.escape(r['name'])} — <b>{r['score']}</b>")
    return "\n".join(lines)


def play_markup(chat):
    """Guruhda web_app tugmasi ishlamaydi, shuning uchun imzolangan havola beramiz."""
    if chat.type in GROUPS:
        link = f"https://t.me/{BOT_USERNAME}/{APP_SHORTNAME}?startapp={start_param_for(chat.id)}"
        button = InlineKeyboardButton(text="🎮 O'ynash", url=link)
    else:
        button = InlineKeyboardButton(text="🎮 O'ynash", web_app=WebAppInfo(url=WEBAPP_URL))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


async def announce(chat_abs, name, score):
    try:
        chat_id = -int(chat_abs)
        link = f"https://t.me/{BOT_USERNAME}/{APP_SHORTNAME}?startapp={start_param_for(chat_id)}"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎮 Yengib ko'r!", url=link)]])
        await bot.send_message(
            chat_id,
            f"🔥 <b>{html.escape(name)}</b> {score} ball bilan guruh reytingida <b>1-o'ringa</b> chiqdi!",
            reply_markup=kb, parse_mode="HTML")
    except Exception:
        log.exception("E'lon yuborilmadi")


BOARD_DELAY = 5            # soniya: ketma-ket o'zgarishlar bitta yangilanishga birlashtiriladi
_pending = {}


def schedule_board(chat_key):
    if chat_key in _pending:
        return

    async def run():
        await asyncio.sleep(BOARD_DELAY)
        _pending.pop(chat_key, None)
        await update_board(chat_key)

    _pending[chat_key] = asyncio.create_task(run())


async def board_text(chat_key):
    try:
        title = (await bot.get_chat(-int(chat_key))).title or "Guruh"
    except Exception:
        title = "Guruh"
    rows = await store.top("chat", chat_key, 10)
    stamp = datetime.now(TZ).strftime("%H:%M")
    return fmt_top(f"{title}: Top 10", rows) + f"\n\n🕒 Yangilandi: {stamp}"


def board_markup(chat_key):
    link = f"https://t.me/{BOT_USERNAME}/{APP_SHORTNAME}?startapp={start_param_for(-int(chat_key))}"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎮 O'ynash", url=link)]])


async def post_board(chat_key):
    """Yangi jonli reyting xabarini yuboradi va uni eslab qoladi."""
    chat_id = -int(chat_key)
    msg = await bot.send_message(chat_id, await board_text(chat_key), reply_markup=board_markup(chat_key), parse_mode="HTML")
    await store.set_board(chat_key, msg.message_id)
    try:
        await bot.pin_chat_message(chat_id, msg.message_id, disable_notification=True)   # admin bo'lsa
    except Exception:
        pass


async def update_board(chat_key):
    try:
        mid = await store.get_board(chat_key)
        if not mid:
            return await post_board(chat_key)
        try:
            await bot.edit_message_text(await board_text(chat_key), chat_id=-int(chat_key), message_id=mid,
                                        reply_markup=board_markup(chat_key), parse_mode="HTML")
        except Exception as e:
            if "not modified" in str(e).lower():
                return
            log.info("Xabar yangilanmadi (%s), yangisi yuboriladi", e)
            await post_board(chat_key)
    except Exception:
        log.exception("Reytingni yangilab bo'lmadi")


@dp.message(CommandStart())
@dp.message(Command("play"))
async def cmd_play(message: Message):
    await message.answer(
        "⬛ <b>Qora Blok</b>\n\nBloklarni joylashtir, qatorlarni tozala va rekord o'rnat!\n"
        "Reyting: /top",
        reply_markup=play_markup(message.chat), parse_mode="HTML")


async def send_board(message: Message, scope, key, title):
    if not store:
        return await message.answer("Reyting hali sozlanmagan.")
    rows = await store.top(scope, key, 10)
    await message.answer(fmt_top(title, rows), reply_markup=play_markup(message.chat), parse_mode="HTML")


@dp.message(Command("top"))
async def cmd_top(message: Message):
    if message.chat.type in GROUPS:
        if not store:
            return await message.answer("Reyting hali sozlanmagan.")
        await post_board(str(abs(message.chat.id)))
    else:
        await send_board(message, "all", "", "Umumiy reyting: Top 10")


@dp.message(Command("week"))
async def cmd_week(message: Message):
    await send_board(message, "week", week_key(), "Haftalik reyting: Top 10")


@dp.message(Command("global"))
async def cmd_global(message: Message):
    await send_board(message, "all", "", "Umumiy reyting: Top 10")


# =================================================================== ishga tushirish
async def main():
    global store, BOT_USERNAME
    if DATABASE_URL:
        store = Store(DATABASE_URL)
        await store.start()
        log.info("Baza ulandi")
    else:
        log.warning("DATABASE_URL yo'q: reyting o'chiq")

    app = web.Application(middlewares=[cors])
    app.router.add_get("/", health)
    app.router.add_post("/api/score", api_score)
    app.router.add_post("/api/top", api_top)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", "8080"))).start()

    BOT_USERNAME = (await bot.get_me()).username
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text="O'ynash", web_app=WebAppInfo(url=WEBAPP_URL)))
    await bot.set_my_commands([
        BotCommand(command="play", description="O'yinni ochish"),
        BotCommand(command="top", description="Reyting: Top 10"),
        BotCommand(command="week", description="Haftalik reyting"),
        BotCommand(command="global", description="Umumiy reyting"),
    ])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
