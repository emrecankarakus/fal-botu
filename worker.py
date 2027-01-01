"""Only SQS or an authorized Lambda invocation can call this worker."""
import asyncio
import json
import os
import logging

import boto3

_loop = asyncio.new_event_loop()
_bot = None
_storage = None


async def handle(event):
    global _bot, _storage
    if _bot is None:
        value = boto3.client("ssm").get_parameter(Name="/falhane/runtime", WithDecryption=True)
        settings = json.loads(value["Parameter"]["Value"])
        for key in ("TELEGRAM_TOKEN", "OPENAI_API_KEY", "OPENAI_TEXT_MODEL",
                    "OPENAI_VISION_MODEL", "OPENAI_VALIDATION_MODEL"):
            os.environ[key] = settings[key]
        from telegram import Bot
        from services.storage import CloudStore
        import config
        bot = Bot(config.TELEGRAM_TOKEN)
        await bot.initialize()
        _storage = CloudStore()
        _bot = bot
    from telegram import Update
    from main import process
    if event.get("check") == "health":
        info = await _bot.get_webhook_info()
        return {"username": _bot.username, "webhook": bool(info.url),
                "pending": info.pending_update_count, "telegram_error": bool(info.last_error_message)}
    for record in event["Records"]:
        update = Update.de_json(json.loads(record["body"]), _bot)
        await process(update, _bot, _storage)
    return {"processed": len(event["Records"])}


def handler(event, context):
    try:
        return _loop.run_until_complete(handle(event))
    except Exception as exc:
        # Do not include HTTP request URLs or credentials in Lambda error reports.
        logging.error("Worker failed (%s)", type(exc).__name__)
        raise RuntimeError(type(exc).__name__) from None
