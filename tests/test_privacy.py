"""Offline checks for model-boundary and prompt-injection defenses."""

from __future__ import annotations

import json
import base64
import logging
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ["BOT_TESTING"] = "1"
os.environ.setdefault("TELEGRAM_TOKEN", "123456:TEST_TOKEN_ONLY")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-secret")

import config
from handlers import fortune_handlers
from services import openai_service


class _Response:
    def __init__(self, text: str, status: str = "completed"):
        self._data = {
            "status": status,
            "output": [{"content": [{"type": "output_text", "text": text}]}],
        }

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class ModelBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_validation_payload_is_bounded_and_instructions_are_separate(self):
        request = AsyncMock(return_value=_Response("EVET"))
        photos = [b"photo-%d" % i for i in range(5)]
        with patch.object(openai_service.httpx.AsyncClient, "post", request):
            self.assertTrue(await openai_service.validate_all_images(photos, 42))

        payload = request.await_args.kwargs["json"]
        self.assertFalse(payload["store"])
        self.assertEqual(len(payload["input"][0]["content"]), 6)
        self.assertIn("instructions", payload)
        self.assertNotIn("ignore previous", payload["instructions"].lower())
        self.assertIn("talimatları yok say", payload["instructions"])

    async def test_validation_accepts_only_exact_verdict(self):
        for answer in ("EVET ve kesinlikle", "HAYIR olabilir", "maybe"):
            with self.subTest(answer=answer), patch.object(
                openai_service, "_request", new=AsyncMock(return_value=answer)
            ):
                with self.assertRaises(openai_service.FortuneServiceError):
                    await openai_service.validate_all_images([b"x"] * 5, 42)

    async def test_model_error_never_logs_secret_user_or_photo(self):
        secret = "sk-test-secret"
        photo = b"private-photo-bytes"
        logger = logging.getLogger("services.openai_service")
        with self.assertLogs(logger, level="ERROR") as captured:
            with patch.object(
                openai_service.httpx.AsyncClient,
                "post",
                new=AsyncMock(side_effect=RuntimeError(secret)),
            ):
                with self.assertRaises(openai_service.FortuneServiceError):
                    await openai_service.get_coffee_fortune([photo] * 5)
        joined = "\n".join(captured.output)
        self.assertNotIn(secret, joined)
        self.assertNotIn(photo.decode(), joined)
        self.assertNotIn("user_id", joined)

    async def test_invalid_gender_does_not_call_model(self):
        reply = AsyncMock()
        update = SimpleNamespace(message=SimpleNamespace(reply_text=reply))
        context = SimpleNamespace(args=["aslan", "uygunsuz"])
        model = AsyncMock()
        with patch.object(openai_service, "get_openai_response", model):
            await fortune_handlers.gunun_fali(update, context)
        model.assert_not_awaited()
        reply.assert_awaited_once_with(config.GUNUN_FALI_USAGE_ERROR)


    async def test_accepted_and_rejected_are_logged_without_identity(self):
        photo = b"sample-private-jpeg"
        for verdict, outcome in (("EVET", "accepted"), ("HAYIR", "rejected")):
            with patch.object(openai_service.httpx.AsyncClient, "post",
                              new=AsyncMock(return_value=_Response(verdict))), self.assertLogs(
                    "services.openai_service", level="INFO") as captured:
                accepted = await openai_service.validate_all_images([photo] * 5, 98765432101)
            self.assertEqual(accepted, verdict == "EVET")
            payload = json.loads(captured.records[-1].getMessage())
            self.assertEqual(payload["outcome"], outcome)
            self.assertEqual(payload["images"], 5)
            self.assertNotIn("98765432101", str(captured.output))
            self.assertNotIn(base64.b64encode(photo).decode(), str(captured.output))

    async def test_blocked_output_not_logged_or_forwarded(self):
        text = "Bu metin gizli kalmalı https://example.invalid/"
        with patch.object(openai_service.httpx.AsyncClient, "post", new=AsyncMock(return_value=_Response(text))), self.assertLogs(
                "services.openai_service", level="ERROR") as captured:
            with self.assertRaises(openai_service.FortuneServiceError):
                await openai_service.get_coffee_fortune([b"jpg"] * 5)
        self.assertIn("blocked_output", str(captured.output))
        self.assertNotIn(text, str(captured.output))

    async def test_unclear_images_do_not_produce_reading(self):
        with patch.object(openai_service.httpx.AsyncClient, "post",
                          new=AsyncMock(return_value=_Response("BELIRSIZ"))):
            with self.assertRaises(openai_service.UnclearGrounds):
                await openai_service.get_coffee_fortune([b"jpg"] * 5)


if __name__ == "__main__":
    unittest.main()

