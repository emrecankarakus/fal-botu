from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler

import config
from handlers.common import send_long
from services import tarot_service, openai_service

logger = config.get_logger(__name__)

SELECT_SPREAD, SELECT_ROLES, SELECT_NUMBERS = range(3)

ROLE_OPTIONS = [
    "Geçmiş",
    "Şimdi",
    "Gelecek",
    "Aşk",
    "İş",
    "Para",
    "Karar",
    "Engeller",
    "Ruh hali",
]


async def tarot_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ /tarot başlangıç ekranı """
    try:
        context.user_data.pop("tarot_roles", None)
        context.user_data.pop("tarot_spread", None)

        keyboard = [
            [InlineKeyboardButton("🔮 Tek Kart", callback_data="tarot_single")],
            [InlineKeyboardButton("🧿 Üç Kart", callback_data="tarot_three")],
        ]

        sent = await update.message.reply_text(
            "✨ *Tarot açılımına hoş geldin!*\n\n"
            "Hangi açılımı istiyorsun?\n\n"
            "İçinden gelen ilk seçim genelde en doğru olandır 🔮",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )
        context.user_data["menu"] = sent.message_id
        return SELECT_SPREAD

    except Exception as e:
        logger.error("Tarot başlatılamadı (%s)", type(e).__name__)
        await update.message.reply_text("Bir şeyler ters gitti. Lütfen /tarot ile tekrar dene.")
        return ConversationHandler.END


async def select_spread(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ Tek kart / üç kart seçimi """
    query = update.callback_query
    await query.answer()

    choice = query.data
    context.user_data["tarot_spread"] = choice

    if choice == "tarot_single":
        await query.message.reply_text(
            "🔢 1 ile 22 arasında *tek bir sayı* seç.\n\n"
            "Örnek: `7`",
            parse_mode="Markdown",
        )
        return SELECT_NUMBERS

    context.user_data["tarot_roles"] = []

    keyboard = [[InlineKeyboardButton(role, callback_data=f"role::{role}")] for role in ROLE_OPTIONS]

    sent = await query.message.reply_text(
        "🧠 *3 kart seçeceksin.*\n\n"
        "Ama önce her kartın neyi temsil edeceğine karar ver.\n"
        "Aşağıdan *3 farklı konu* seç:\n\n"
        "Örnek: Aşk, Karar, Gelecek",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )
    context.user_data["menu"] = sent.message_id
    return SELECT_ROLES


async def select_roles(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ Üç kart için konu/rol seçimi """
    query = update.callback_query
    await query.answer()

    data = query.data
    if not data.startswith("role::"):
        await query.message.reply_text("Geçersiz seçim. Lütfen /tarot ile yeniden başla.")
        return ConversationHandler.END

    role = data.split("role::", 1)[1]
    selected_roles = context.user_data.get("tarot_roles", [])

    if role in selected_roles:
        await query.message.reply_text(
            f"'{role}' zaten seçildi 🙂\n"
            f"Şu anki seçimlerin: {', '.join(selected_roles)}"
        )
        return SELECT_ROLES

    selected_roles.append(role)
    context.user_data["tarot_roles"] = selected_roles

    if len(selected_roles) < 3:
        prompt = "Bir konu daha seç." if len(selected_roles) == 2 else "Lütfen devam et."
        choices = "\n- ".join(selected_roles)
        await query.message.reply_text(
            f"✅ Seçildi: {role}\n\nŞu anki seçimlerin:\n- {choices}\n\n{prompt}"
        )
        return SELECT_ROLES

    await query.message.reply_text(
        "✨ Konuların hazır:\n"
        f"- {selected_roles[0]}\n"
        f"- {selected_roles[1]}\n"
        f"- {selected_roles[2]}\n\n"
        "Şimdi her biri için bir sayı seç.\n"
        "1 ile 22 arasında *3 farklı sayı* gir.\n\n"
        "Örnek: `7, 14, 2`",
        parse_mode="Markdown",
    )
    return SELECT_NUMBERS


async def select_numbers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ Sayıları alır, karta çevirir, GPT yorumunu üretir """
    try:
        spread = context.user_data.get("tarot_spread")
        if not spread:
            await update.message.reply_text("Lütfen /tarot ile yeniden başla 🙏")
            return ConversationHandler.END

        raw_text = update.message.text.strip()

        if spread == "tarot_single":
            if "," in raw_text:
                await update.message.reply_text("Tek kart için sadece *1 sayı* gir.\nÖrnek: `9`", parse_mode="Markdown")
                return SELECT_NUMBERS

            if not raw_text.isdecimal():
                await update.message.reply_text("Lütfen 1 ile 22 arasında bir sayı gir.")
                return SELECT_NUMBERS

            number = int(raw_text)
            if number < 1 or number > 22:
                await update.message.reply_text("Sayı 1 ile 22 arasında olmalı.")
                return SELECT_NUMBERS

            card = tarot_service.map_numbers_to_cards([number])[0]

            prompt = (
                "Kullanıcı tek kart tarot açılımı yaptı.\n\n"
                f"Kart: {card}\n"
                "Bu kartı sadece anlamını anlatma, kullanıcının hayatına dokunacak şekilde yorumla.\n"
                "Kartın şu anki durumuyla bağlantısını kur.\n"
                "Mistik, akıcı ve etkileyici yaz.\n"
                "2 paragraf + kısa tavsiye.\n"
                "Maksimum 300 kelime."
            )

            await update.message.reply_text(
                f"🃏 Seçtiğin kart: *{card}*\n\n🔮 Yorum hazırlanıyor...",
                parse_mode="Markdown",
            )

            result = await openai_service.get_openai_response(prompt)
            await send_long(update.message, result)

            context.user_data.pop("tarot_roles", None)
            context.user_data.pop("tarot_spread", None)
            return ConversationHandler.END

        # üç kart
        parts = [p.strip() for p in raw_text.split(",")]
        if len(parts) != 3:
            await update.message.reply_text(
                "Lütfen *3 sayı* gir.\nÖrnek: `7, 14, 2`",
                parse_mode="Markdown",
            )
            return SELECT_NUMBERS

        numbers = []
        for part in parts:
            if not part.isdecimal():
                await update.message.reply_text("Sadece sayı gir lütfen.\nÖrnek: `7, 14, 2`", parse_mode="Markdown")
                return SELECT_NUMBERS

            num = int(part)
            if num < 1 or num > 22:
                await update.message.reply_text("Her sayı 1 ile 22 arasında olmalı.")
                return SELECT_NUMBERS
            numbers.append(num)

        if len(set(numbers)) != 3:
            await update.message.reply_text("Lütfen *3 farklı sayı* seç.", parse_mode="Markdown")
            return SELECT_NUMBERS

        roles = context.user_data.get("tarot_roles", [])
        if len(roles) != 3:
            await update.message.reply_text("Bir şeyler karıştı. Lütfen /tarot ile yeniden başla.")
            return ConversationHandler.END

        cards = tarot_service.map_numbers_to_cards(numbers)
        mapping = list(zip(roles, cards))

        prompt_lines = ["Kullanıcı 3 kartlık tarot açılımı yaptı.", "", "Açılım:"]
        for role, card in mapping:
            prompt_lines.append(f"- {role}: {card}")

        prompt_lines.extend([
            "",
            "Yorumlama kuralları:",
            "- Bu bir fal, teknik analiz değil. Mistik ve akıcı yaz.",
            "- Kartları TEK TEK açıklama, BİR HİKAYE olarak yorumla.",
            "- Kartların birbirini nasıl etkilediğini açıkla.",
            "- Kartlar arasında bağlantı, çatışma veya destek varsa belirt.",
            "- Kullanıcının içinde bulunduğu ruh halini sezgisel olarak yorumla.",
            "- Somut ve duygusal örnekler kullan.",
            "- Okuyan kişi 'bu bana özel' hissini yaşamalı.",
            "",
            "Yazım:",
            "- 2-3 paragraf olsun",
            "- Sonunda kısa ama güçlü bir tavsiye ver",
            "- Tekrara düşme",
            "- Maksimum 450 kelime",
        ])

        prompt = "\n".join(prompt_lines)

        selected_cards_text = "\n".join([f"• *{role}*: {card}" for role, card in mapping])

        await update.message.reply_text(
            "🃏 *Seçtiğin kartlar:*\n\n"
            f"{selected_cards_text}\n\n"
            "🔮 Yorum hazırlanıyor...",
            parse_mode="Markdown",
        )

        result = await openai_service.get_openai_response(prompt)
        await send_long(update.message, result)

        context.user_data.pop("tarot_roles", None)
        context.user_data.pop("tarot_spread", None)
        return ConversationHandler.END

    except openai_service.FortuneServiceError:
        raise
    except Exception as e:
        logger.error("Tarot tamamlanamadı (%s)", type(e).__name__)
        await update.message.reply_text("Bir hata oluştu. Lütfen /tarot ile tekrar dene.")
        return ConversationHandler.END


async def cancel_tarot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("tarot_roles", None)
    context.user_data.pop("tarot_spread", None)
    await update.message.reply_text("Tarot açılımı iptal edildi.")
    return ConversationHandler.END
