import config


async def start(update, context):
    name = update.effective_user.first_name
    await update.message.reply_text(config.START_MESSAGE.format(user_mention=name))


async def help_command(update, context):
    await update.message.reply_text(config.HELP_MESSAGE)


async def error_handler(update, context):
    config.get_logger(__name__).error("Telegram işlemi başarısız (%s)", type(context.error).__name__)
