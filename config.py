from dotenv import dotenv_values
import logging
import os

for name in ("httpx", "httpcore", "telegram", "botocore", "urllib3"):
    logging.getLogger(name).setLevel(logging.WARNING)

if os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("BOT_TESTING"):
    TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
else:
    # Never pick up the live .env file or inherited production API keys locally.
    local = dotenv_values(".env.dev", interpolate=False)
    TELEGRAM_TOKEN = local.get("DEV_TELEGRAM_TOKEN")
    OPENAI_API_KEY = os.getenv("DEV_OPENAI_API_KEY") or local.get("DEV_OPENAI_API_KEY")

SESSION_SECONDS = 600
SERVICE_ERROR = "Yorum servisi şu an yanıt vermiyor. Lütfen biraz sonra tekrar dene."

OPENAI_TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-4.1-mini")
OPENAI_VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4.1-mini")
OPENAI_VALIDATION_MODEL = os.getenv("OPENAI_VALIDATION_MODEL", "gpt-4.1-mini")


def get_logger(name):
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=logging.INFO,
    )
    return logging.getLogger(name)


START_MESSAGE = (
    "Merhaba {user_mention}! ✨\n\n"
    "Ben senin fal botunum.\n"
    "Komutları görmek için /help yazabilirsin."
)

HELP_MESSAGE = """🔮 Kullanabileceğin komutlar:

/gununfali <burç> <cinsiyet>
Örnek: /gununfali yengeç kadın
Günlük kişisel burç yorumunu alırsın.

/kahvefali
Fincanının 5 farklı açıdan fotoğrafını göndererek sana özel kahve falı yorumu alabilirsin ☕\nGeçerli fotoğraflar ve yorumun özel olarak saklanır.

/tarot
Etkileşimli tarot açılımı yaparsın 🃏

/iptal
Devam eden işlemi iptal eder.
"""

GUNUN_FALI_USAGE_ERROR = (
    "Lütfen komutu doğru formatta kullan:\n"
    "/gununfali <burç> <cinsiyet>\n\n"
    "Örnek: /gununfali aslan erkek\nSeçenekler: kadın, erkek, diğer, belirtmiyorum"
)

COFFEE_FORTUNE_START = (
    "Fincanın içi ve telve izleri net görünsün. Beş farklı açı gönder. (0/5)\nFotoğraflar yorum için OpenAI’ye gönderilir. Geçerli fotoğraflar ve falın özel olarak saklanır. İptal için /iptal."
)
COFFEE_FORTUNE_PROGRESS = "{count}/5 fotoğraf tamamlandı. Lütfen sıradaki fotoğrafı gönder."
COFFEE_FORTUNE_CANCEL = "Kahve falı isteğin iptal edildi."
COFFEE_FORTUNE_INVALID_STATE = "Lütfen sadece fotoğraf göndererek devam et veya işlemi /iptal komutuyla sonlandır."
COFFEE_FORTUNE_TIMEOUT = "Uzun süre fotoğraf göndermediğin için kahve falı isteğin zaman aşımına uğradı ve iptal edildi."

COFFEE_FORTUNE_COMPLETE = "✅ 5/5 fotoğraf tamamlandı! Fincanını yorumluyorum, bu işlem kısa sürebilir."
COFFEE_VALIDATION_MESSAGE = "✔️ Fotoğraf alındı."
COFFEE_INVALID_PHOTO_ERROR = "❌ Fotoğraf uygun görünmüyor."
