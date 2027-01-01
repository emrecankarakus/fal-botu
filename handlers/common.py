async def send_long(message, text):
    # Stay below Telegram's message limit, including surrogate pairs.
    for i in range(0, len(text), 2000):
        await message.reply_text(text[i:i + 2000], disable_web_page_preview=True)
