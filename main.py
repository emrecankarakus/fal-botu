import asyncio
import time
from types import SimpleNamespace

from telegram import Update
from telegram.ext import Application, ConversationHandler, TypeHandler

import config
from handlers import fortune_handlers as coffee, general_handlers as general, tarot_handlers as tarot
from services import openai_service
from services.storage import LocalStore

logger = config.get_logger(__name__)
END = ConversationHandler.END


async def dispatch(update, ctx, step, expired):
    msg, query = update.message, update.callback_query
    if query:
        data = query.data or ""
        current = ctx.user_data.get("menu") == getattr(query.message, "message_id", None)
        if current and step == tarot.SELECT_SPREAD and data in {"tarot_single", "tarot_three"}:
            return await tarot.select_spread(update, ctx)
        if current and step == tarot.SELECT_ROLES and data in {"role::" + r for r in tarot.ROLE_OPTIONS}:
            return await tarot.select_roles(update, ctx)
        await query.answer("Bu menü artık geçerli değil. /tarot ile başlayabilirsin.")
        return step
    words = (msg.text or "").split()
    if words and words[0].startswith("/"):
        cmd, _, target = words[0].lower().partition("@")
        if target and target != ctx.bot.username.lower():
            return step
        ctx.args = words[1:]
        if cmd in ("/kahvefali", "/tarot"):
            ctx.user_data.clear()
            start = coffee.start_coffee_fortune if cmd == "/kahvefali" else tarot.tarot_start
            return await start(update, ctx)
        if cmd == "/iptal":
            if step == coffee.AWAITING_PHOTOS:
                await msg.reply_text(config.COFFEE_FORTUNE_CANCEL)
            elif step != END:
                return await tarot.cancel_tarot(update, ctx)
            else:
                await msg.reply_text("Devam eden bir işlemin yok.")
            return END
        if cmd == "/gununfali":
            await coffee.gunun_fali(update, ctx)
        elif cmd == "/start":
            await general.start(update, ctx)
            return END
        else:
            await general.help_command(update, ctx)
        return step
    if expired is not None and step == END:
        await msg.reply_text(config.COFFEE_FORTUNE_TIMEOUT if expired == coffee.AWAITING_PHOTOS
                             else "Tarot süresi doldu. /tarot ile yeniden başlayabilirsin.")
    elif step == coffee.AWAITING_PHOTOS:
        return await coffee.handle_photo(update, ctx)
    elif step == tarot.SELECT_NUMBERS and words:
        return await tarot.select_numbers(update, ctx)
    elif step != END:
        await msg.reply_text("Sayı gir." if step == tarot.SELECT_NUMBERS else "Lütfen tarot menüsünden seçim yap.")
    elif msg.chat.type == "private" and words:
        await general.help_command(update, ctx)
    return step


async def process(update, bot, storage):
    if not (update.message or update.callback_query) or not update.effective_user or not update.effective_chat:
        return
    user = update.effective_user
    if user.is_bot:
        return
    key = f"session#{update.effective_chat.id}#{user.id}"
    state = await asyncio.to_thread(storage.load, key)
    now = int(time.time())
    recent = state.get("recent", [])
    if update.update_id in recent:
        return
    step = state.get("step", END)
    expired = None
    if now >= state.get("until", 0) and step != END:
        expired, step = step, END
        state.pop("session", None)
    session = state.get("session", {})
    ctx = SimpleNamespace(user_data=session, bot=bot, storage=storage, args=[])
    attempts = [t for t in state.get("requests", []) if now - t < 60]
    text = (update.message.text or "").strip() if update.message else ""
    expensive = (text.lower().startswith("/gununfali") or
                 (step == tarot.SELECT_NUMBERS and text and not text.startswith("/")) or
                 (step == coffee.AWAITING_PHOTOS and update.message and update.message.photo
                  and len(session.get("coffee_photos", [])) == 4))
    if expensive and len(attempts) >= 6:
        await update.message.reply_text("Çok hızlı istek gönderdin. Bir dakika sonra tekrar dene.")
        return
    if expensive:
        attempts.append(now)
    try:
        step = await dispatch(update, ctx, step, expired)
    except openai_service.FortuneServiceError:
        step = END
        await update.effective_message.reply_text(config.SERVICE_ERROR)
    except Exception as exc:
        logger.error("İşlem tamamlanamadı (%s)", type(exc).__name__)
        step = END
        if update.message:
            await update.message.reply_text("İşlem tamamlanamadı. Lütfen yeniden başla.")
    await asyncio.to_thread(storage.save, key, {
        "requests": attempts, "recent": (recent + [update.update_id])[-40:], "step": step,
        "until": now + config.SESSION_SECONDS, "expires": now + 86400,
        "session": session if step != END else {}})


def build_application():
    app = Application.builder().token(config.TELEGRAM_TOKEN).build()
    store = LocalStore()

    async def route(update, context):
        await process(update, context.bot, store)

    app.add_handler(TypeHandler(Update, route))
    app.add_error_handler(general.error_handler)
    return app


def main():
    if not config.TELEGRAM_TOKEN or not config.OPENAI_API_KEY:
        raise SystemExit("Yerel bot için .env.dev gerekli. Testler için python tests/run_offline.py kullan.")
    app = build_application()
    async def check_hook(application):
        if application.bot.username.casefold() == "falhanebot":
            raise RuntimeError("Canlı bot dev ortamında kullanılamaz.")
        if (await application.bot.get_webhook_info()).url:
            raise RuntimeError("Canlı webhook kullanımda. Polling başlatılmadı.")
    app.post_init = check_hook
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()

