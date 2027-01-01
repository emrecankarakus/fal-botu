import asyncio
import logging
import time
import hashlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram.ext import ConversationHandler
import config
from handlers.common import send_long
from services import openai_service

AWAITING_PHOTOS = 3
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
GENDERS = {"kadın": "kadın", "kadin": "kadın", "erkek": "erkek", "diğer": "diğer",
           "diger": "diğer", "belirtmiyorum": "belirtilmemiş"}


def log_coffee(stage, outcome, count, start):
    # Only application-owned labels and aggregate measurements.
    logger.info(json.dumps({"event": "coffee." + stage, "outcome": outcome,
                           "images": count, "duration_ms": round((time.monotonic() - start) * 1000)},
                          separators=(",", ":")))


SIGNS = "koç boğa ikizler yengeç aslan başak terazi akrep yay oğlak kova balık".split()


async def start_coffee_fortune(update, context):
    context.user_data["coffee_photos"] = []
    await update.message.reply_text(config.COFFEE_FORTUNE_START)
    return AWAITING_PHOTOS


async def handle_photo(update, context):
    started = time.monotonic()
    photos = context.user_data["coffee_photos"]
    if not update.message.photo:
        await update.message.reply_text(config.COFFEE_FORTUNE_INVALID_STATE)
        return AWAITING_PHOTOS
    choices = [p for p in update.message.photo if (p.file_size or 0) <= 3_000_000]
    if not choices:
        await update.message.reply_text("Fotoğraf çok büyük. Daha küçük bir fotoğraf gönder.")
        return AWAITING_PHOTOS
    photo = choices[-1]
    if any(item["unique"] == photo.file_unique_id for item in photos):
        log_coffee("collection", "duplicate", len(photos), started)
        await update.message.reply_text("Bu fotoğrafı zaten aldım. Farklı bir açıdan gönder.")
        return AWAITING_PHOTOS
    photos.append({"file": photo.file_id, "unique": photo.file_unique_id})
    log_coffee("collection", "received", len(photos), started)
    if len(photos) < 5:
        await update.message.reply_text(config.COFFEE_FORTUNE_PROGRESS.format(count=len(photos)))
        return AWAITING_PHOTOS

    async def download(item):
        f = await context.bot.get_file(item["file"])
        if (f.file_size or 0) > 3_000_000:
            raise ValueError("Fotoğraf boyutu")
        data = bytes(await f.download_as_bytearray())
        if not data or len(data) > 3_000_000:
            raise ValueError("Fotoğraf boyutu")
        return data

    user_id = update.effective_user.id
    await update.message.reply_text("✔️ 5 fotoğraf alındı. Fincanları kontrol ediyorum...")
    try:
        images = await asyncio.gather(*(download(item) for item in photos))
    except Exception:
        log_coffee("download", "error", len(photos), started)
        raise
    if len({hashlib.sha256(data).digest() for data in images}) != 5:
        log_coffee("collection", "same_content", len(images), started)
        await update.message.reply_text("Aynı görüntü birden fazla kez geldi. /kahvefali ile beş farklı açı gönder.")
        return ConversationHandler.END
    if not await openai_service.validate_all_images(images, user_id):
        await update.message.reply_text("Fincan veya tabak her fotoğrafta net görünmeli. Telvenin göründüğü bir açı da ekleyip /kahvefali ile yeniden dene.")
        return ConversationHandler.END
    await update.message.reply_text(config.COFFEE_FORTUNE_COMPLETE)
    try:
        text = await openai_service.get_coffee_fortune(images)
    except openai_service.UnclearGrounds:
        await update.message.reply_text("Telvedeki izleri seçemedim. /kahvefali ile daha aydınlık bir yerde yeniden dene.")
        return ConversationHandler.END
    saved = False
    try:
        await asyncio.to_thread(context.storage.archive, user_id, update.update_id, text, images)
        saved = True
    except Exception:
        log_coffee("archive", "error", len(images), started)
        await update.message.reply_text("Yorumun hazır ancak geçmişe kaydedilemedi.")
    await send_long(update.message, text)
    log_coffee("delivery", "saved_and_sent" if saved else "sent_without_archive", len(images), started)
    return ConversationHandler.END


async def gunun_fali(update, context):
    args = [s.replace("İ", "i").lower() for s in context.args]
    if len(args) != 2 or args[0] not in SIGNS or args[1] not in GENDERS:
        await update.message.reply_text(config.GUNUN_FALI_USAGE_ERROR)
        return
    date = datetime.now(ZoneInfo("Europe/Istanbul")).date()
    prompt = (f"Bugün {date}. Burcu {args[0]} olan bir kullanıcı için Türkçe, kısa ve eğlenceli "
              f"bir günlük fal yaz. Kullanıcının cinsiyet beyanı: {GENDERS[args[1]]}.")
    await update.message.reply_text("🔮 Yıldızlar diziliyor...")
    await send_long(update.message, await openai_service.get_openai_response(prompt))
