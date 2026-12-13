"""Qora Blok uchun oddiy Telegram bot.

/start bosilganda o'yinni ochadigan tugma yuboradi va
botning menyu tugmasini "O'ynash" qilib qo'yadi.

Ishga tushirish:
    pip install -r requirements.txt
    export BOT_TOKEN="123456:ABC..."          # BotFather bergan token
    export WEBAPP_URL="https://USER.github.io/qora-blok/"
    python bot.py
"""
import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBAPP_URL = os.environ["WEBAPP_URL"]

dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎮 O'ynash", web_app=WebAppInfo(url=WEBAPP_URL))]
        ]
    )
    await message.answer(
        "⬛ <b>Qora Blok</b>\n\nBloklarni joylashtir, qatorlarni tozala va rekord o'rnat!",
        reply_markup=kb,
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
