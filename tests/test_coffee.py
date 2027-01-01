import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
os.environ["BOT_TESTING"] = "1"
os.environ["TELEGRAM_TOKEN"] = "123456:TEST_TOKEN_ONLY"
os.environ["OPENAI_API_KEY"] = "not-a-key"
from services import openai_service as ai
from services.storage import LocalStore
import config
import main


class Coffee(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = LocalStore()
        self.store.archive = Mock()
        self.reply = AsyncMock()
        self.bot = Mock()
        self.bot.get_file = AsyncMock(side_effect=lambda fid: SimpleNamespace(
            file_size=10, download_as_bytearray=AsyncMock(return_value=b"jpg"+fid.encode())))
        self.uid = 0
        await self.send("/kahvefali")

    async def send(self, text=None, photo=None, uid=None):
        self.uid += 1
        photos = [] if photo is None else [SimpleNamespace(
            file_id=str(photo), file_size=10, file_unique_id=str(photo))]
        msg = SimpleNamespace(text=text, photo=photos, reply_text=self.reply, chat=SimpleNamespace(type="private"))
        update = SimpleNamespace(message=msg, update_id=uid or self.uid, callback_query=None,
            effective_user=SimpleNamespace(id=42, is_bot=False), effective_chat=SimpleNamespace(id=42),
            effective_message=msg)
        await main.process(update, self.bot, self.store)

    async def test_complete_once(self):
        with patch.object(ai, "validate_all_images", return_value=True), patch.object(
                ai, "get_coffee_fortune", return_value="fal"):
            for i in range(5):
                await self.send(photo=i)
            await self.send(photo=4, uid=6)
            self.store.archive.assert_called_once_with(42, 6, "fal", [b"jpg" + str(i).encode() for i in range(5)])
            self.assertEqual(self.reply.await_args.args[0], "fal")
            self.assertEqual(self.store.load("session#42#42")["session"], {})

    async def test_validation_outage(self):
        with patch.object(ai, "validate_all_images", side_effect=ai.FortuneServiceError):
            for i in range(5):
                await self.send(photo=i)
        self.store.archive.assert_not_called()
        self.assertEqual(self.reply.await_args.args[0], config.SERVICE_ERROR)

    async def test_vision_outage(self):
        with patch.object(ai, "validate_all_images", return_value=True), patch.object(
                ai, "get_coffee_fortune", side_effect=ai.FortuneServiceError):
            for i in range(5):
                await self.send(photo=i)
        self.store.archive.assert_not_called()
        self.assertEqual(self.reply.await_args.args[0], config.SERVICE_ERROR)

    async def test_expiry_and_duplicate(self):
        await self.send(photo=1)
        await self.send(photo=1)
        self.assertIn("zaten", self.reply.await_args.args[0])
        self.store.load("session#42#42")["until"] = 0
        await self.send(photo=2)
        self.assertEqual(self.reply.await_args.args[0], config.COFFEE_FORTUNE_TIMEOUT)
        self.assertFalse(self.store.load("session#42#42")["session"])
        self.bot.get_file.assert_not_called()

    async def test_model_errors(self):
        with patch.object(httpx.AsyncClient, "post", side_effect=httpx.ReadTimeout("test")):
            with self.assertRaises(ai.FortuneServiceError):
                await ai.get_openai_response("test")
        with patch.object(ai, "_request", return_value="HAYIR"):
            self.assertFalse(await ai.validate_all_images([b""] * 5, 1))
        with patch.object(ai, "_request", return_value=""):
            with self.assertRaises(ai.FortuneServiceError):
                await ai.validate_all_images([b""] * 5, 1)

    async def test_log_level_and_bad_command(self):
        import logging
        self.assertFalse(logging.getLogger("httpx").isEnabledFor(logging.INFO))
        await self.send("/gununfali deneme")
        self.assertEqual(self.reply.await_args.args[0], config.GUNUN_FALI_USAGE_ERROR)

    async def test_different_ids_identical_content(self):
        self.bot.get_file = AsyncMock(return_value=SimpleNamespace(
            file_size=3, download_as_bytearray=AsyncMock(return_value=b"jpg")))
        with patch.object(ai, "validate_all_images") as validate:
            for i in range(5):
                await self.send(photo=i)
        validate.assert_not_awaited()
        self.store.archive.assert_not_called()
        self.assertIn("Aynı görüntü", self.reply.await_args.args[0])
