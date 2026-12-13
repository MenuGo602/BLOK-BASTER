# ⬛ Qora Blok

Telegram Mini App uchun blok-jumboq o'yini (8×8 maydon). Bitta `index.html` fayl, hech qanday kutubxonasiz.

**Imkoniyatlari:** klassik va vazifalar rejimi, muz bloklar, bomba, qaytarish/almashtirish, ovoz va musiqa, kombo effektlari, natijani Telegramda ulashish.

## Tuzilma

```
index.html                    # o'yinning o'zi (Mini App)
bot/bot.py                    # /start va "O'ynash" tugmasi uchun bot
bot/requirements.txt
.github/workflows/pages.yml   # GitHub Pages ga avtomatik joylash
```

## 1. GitHub ga joylash

1. GitHub da yangi repo yarating (masalan `qora-blok`), **Public** qiling.
2. Shu papkadagi fayllarni repoga yuklang:
   ```bash
   git init
   git add .
   git commit -m "Qora Blok"
   git branch -M main
   git remote add origin https://github.com/USER/qora-blok.git
   git push -u origin main
   ```
3. Repo → **Settings → Pages → Build and deployment → Source: GitHub Actions** ni tanlang.
4. **Actions** bo'limida "Deploy to GitHub Pages" tugashini kuting (1–2 daqiqa).
5. O'yin manzili: `https://USER.github.io/qora-blok/` (HTTPS, Telegram uchun aynan shu kerak).

## 2. Telegram botni sozlash

1. [@BotFather](https://t.me/BotFather) → `/newbot` → nom va username bering, tokenni saqlang.
2. BotFather → `/newapp` → botni tanlang → nom, tavsif, rasm (640×360), so'ng **Web App URL** ga yuqoridagi manzilni kiriting va qisqa nom (short name) bering.
3. Bot havolasi shunday bo'ladi: `https://t.me/BOT_USERNAME/SHORT_NAME`.

## 3. Ulashish havolasini yangilash

`index.html` boshidagi qatorni o'zingiznikiga almashtiring:

```js
const SHARE_URL = 'https://t.me/YOUR_BOT_USERNAME/YOUR_APP_SHORTNAME';
```

Keyin `git commit` va `git push`: sayt o'zi yangilanadi.

## 4. Botni ishga tushirish (ixtiyoriy)

Bot `/start` bosilganda "O'ynash" tugmasini yuboradi va menyu tugmasini sozlaydi. O'yin botsiz ham `/newapp` havolasi orqali ishlaydi.

```bash
cd bot
pip install -r requirements.txt
export BOT_TOKEN="123456:ABC..."
export WEBAPP_URL="https://USER.github.io/qora-blok/"
python bot.py
```

Doimiy ishlashi uchun bepul hostinglardan (Railway, Render, Fly.io) yoki o'z serveringizdan foydalaning. Tokenni hech qachon GitHub ga yuklamang.

## Mahalliy sinash

```bash
python -m http.server 8000
```

Brauzerda `http://localhost:8000` ni oching (Telegram funksiyalari, masalan vibratsiya, faqat Telegram ichida ishlaydi).

## Keyingi qadamlar

Kunlik seriya, yutuqlar, rang mavzulari, global reyting (backend bilan), Telegram Stars.
