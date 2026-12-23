import os
import secrets
import sqlite3
import time
import urllib.parse
from dotenv import load_dotenv
import httpx
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "9150817319:AAFT7CKmVwqTET6YoSKcXf1qmCtRzqAI1cw")
VPLINK_API_KEY = os.getenv("VPLINK_API_KEY", "c3e74d975b988ac0070d27f27ecfeba050eefecb")
OWNER_ID = int(os.getenv("OWNER_ID", "7255198811"))
BOT_USERNAME = os.getenv("BOT_USERNAME", "Sk_filesbot")
LINK_EXPIRY_HOURS = 6

db = sqlite3.connect("files.db", check_same_thread=False)
db.execute("PRAGMA journal_mode=WAL;")
db.execute(
    "CREATE TABLE IF NOT EXISTS files ("
    "code TEXT PRIMARY KEY, file_id TEXT, kind TEXT, "
    "created REAL, is_used INTEGER DEFAULT 0)"
)
db.commit()


async def shorten(long_url: str) -> str:
    api = (
        "https://vplink.in/api?api="
        + urllib.parse.quote(VPLINK_API_KEY, safe="")
        + "&url="
        + urllib.parse.quote(long_url, safe="")
    )
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(api)
        r.raise_for_status()
        data = r.json()
    if data.get("status") == "success" and data.get("shortenedUrl"):
        return data["shortenedUrl"]
    raise RuntimeError(f"VPLink error: {data}")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return

    args = context.args
    if not args:
        await update.message.reply_text(
            "Access Denied: File lene ke liye aapko pehle shortener link pass karke aana hoga."
        )
        return

    code = args[0]
    row = db.execute(
        "SELECT file_id, kind, created, is_used FROM files WHERE code = ?", (code,)
    ).fetchone()

    if not row:
        await update.message.reply_text("Galat link ya link pehle hi cancel ho chuka hai.")
        return

    file_id, kind, created, is_used = row

    if is_used:
        await update.message.reply_text("Yeh link pehle hi use ho chuka hai. Dobara nahi chalega.")
        return

    if time.time() - created > (LINK_EXPIRY_HOURS * 3600):
        await update.message.reply_text("Link ki validity khatam ho gayi hai.")
        return

    if kind == "video":
        await update.message.reply_video(file_id)
    elif kind == "photo":
        await update.message.reply_photo(file_id)
    else:
        await update.message.reply_document(file_id)

    db.execute("UPDATE files SET is_used = 1 WHERE code = ?", (code,))
    db.commit()


async def owner_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.message
    if not user or not msg or user.id != OWNER_ID:
        return

    if msg.document:
        file_id, kind = msg.document.file_id, "document"
    elif msg.video:
        file_id, kind = msg.video.file_id, "video"
    elif msg.photo:
        file_id, kind = msg.photo[-1].file_id, "photo"
    else:
        return

    code = secrets.token_urlsafe(8)
    db.execute(
        "INSERT INTO files (code, file_id, kind, created, is_used) VALUES (?, ?, ?, ?, 0)",
        (code, file_id, kind, time.time()),
    )
    db.commit()

    start_link = f"https://t.me/{BOT_USERNAME}?start={code}"
    try:
        short = await shorten(start_link)
    except Exception as e:
        await msg.reply_text(f"Shortener banne mein error: {e}")
        return

    await msg.reply_text(f"Yeh raha aapka protected link:\n{short}")


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(
        MessageHandler(
            filters.Document.ALL | filters.VIDEO | filters.PHOTO, owner_upload
        )
    )
    app.run_polling()


if __name__ == "__main__":
    main()
