"""Qora Blok uchun Telegram bot.

- Shaxsiy chatda: /start yoki /play -> o'yinni ochuvchi tugma (Mini App)
- Guruhda: /play -> o'yinga havolali tugma (guruhda web_app tugmasi ishlamaydi)

Muhit o'zgaruvchilari:
    BOT_TOKEN      BotFather bergan token (majburiy)
    WEBAPP_URL     o'yin manzili, masalan https://USER.github.io/REPO/ (majburiy)
    APP_SHORTNAME  /newapp dagi qisqa nom (ixtiyoriy, standart: PLAY)
"""
import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBAPP_URL = os.environ["WEBAPP_URL"]
APP_SHORTNAME = os.environ.get("APP_SHORTNAME", "PLAY")

dp = Dispatcher()

TEXT = "⬛ <b>Qora Blok</b>\n\nBloklarni joylashtir, qatorlarni tozala va rekord o'rnat!"


@dp.message(CommandStart())
@dp.message(Command("play"))
async def play(message: Message):
    if message.chat.type == "private":
        button = InlineKeyboardButton(text="🎮 O'ynash", web_app=WebAppInfo(url=WEBAPP_URL))
    else:
        me = await message.bot.get_me()
        link = f"https://t.me/{me.username}/{APP_SHORTNAME}"
        button = InlineKeyboardButton(text="🎮 O'ynash", url=link)
    await message.answer(
        TEXT,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]),
        parse_mode="HTML",
    )


async def main():
    bot = Bot(BOT_TOKEN)
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text="O'ynash", web_app=WebAppInfo(url=WEBAPP_URL))
    )
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
