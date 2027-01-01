"""Offline regression tests for the Telegram conversation flows.

The tests deliberately exercise PTB's dispatcher instead of calling handlers
directly.  Telegram's HTTP API is replaced with a tiny in-memory transport, so
no bot token or network access is needed.
"""

from __future__ import annotations

import os
import urllib.parse
from contextlib import ExitStack
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx


# config.py reads the environment at import time.  These values are fake and
# are set before importing the application module.
os.environ["BOT_TESTING"] = "1"
os.environ.setdefault("TELEGRAM_TOKEN", "123456:TEST_TOKEN_ONLY")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")
os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "test-supabase-key")

from telegram import Update

import main
import logging
from services.storage import LocalStore
from services import openai_service


class _TelegramTransport:
    """Minimal Telegram API implementation for PTB's HTTPXRequest."""

    def __init__(self) -> None:
        self.messages: list[dict[str, object]] = []
        self.callbacks: list[str] = []
        self._message_id = 100

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        values = urllib.parse.parse_qs(request.content.decode("utf-8"))

        bot = {
            "id": 999999,
            "is_bot": True,
            "first_name": "TestBot",
            "username": "test_bot",
        }
        if method == "getMe":
            result: object = bot
        elif method == "sendMessage":
            self._message_id += 1
            text = values.get("text", [""])[0]
            self.messages.append(
                {
                    "chat_id": int(values["chat_id"][0]),
                    "text": text,
                    "message_id": self._message_id,
                }
            )
            result = {
                "message_id": self._message_id,
                "from": bot,
                "chat": {"id": int(values["chat_id"][0]), "type": "private"},
                "date": 1_700_000_000,
                "text": text,
            }
        elif method == "answerCallbackQuery":
            self.callbacks.append(values.get("callback_query_id", [""])[0])
            result = True
        else:
            raise AssertionError(f"Unexpected Telegram method: {method}")
        return httpx.Response(200, json={"ok": True, "result": result})


def _message_update(update_id: int, chat_id: int, text: str) -> dict:
    message: dict[str, object] = {
        "message_id": update_id,
        "date": 1_700_000_000,
        "from": {"id": 42, "is_bot": False, "first_name": "Test"},
        "chat": {"id": chat_id, "type": "private"},
        "text": text,
    }
    if text.startswith("/"):
        command = text.split()[0].split("@", 1)[0]
        message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(command)}]
    return {"update_id": update_id, "message": message}


def _callback_update(update_id: int, chat_id: int, data: str) -> dict:
    message = {
        "message_id": update_id,
        "date": 1_700_000_000,
        "from": {"id": 999999, "is_bot": True, "first_name": "TestBot"},
        "chat": {"id": chat_id, "type": "private"},
        "text": "buttons",
    }
    callback = {
        "id": f"callback-{update_id}",
        "from": {"id": 42, "is_bot": False, "first_name": "Test"},
        "chat_instance": "test-chat",
        "data": data,
        "message": message,
    }
    return {"update_id": update_id, "callback_query": callback}


class BotFlowTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        import asyncio
        asyncio.get_running_loop().slow_callback_duration = 3
        self.transport = _TelegramTransport()
        self.app = main.build_application()
        self._patches = ExitStack()
        self._patches.enter_context(
            patch.object(httpx.AsyncHTTPTransport, "handle_async_request", new=AsyncMock(side_effect=self.transport.__call__))
        )
        self._patches.enter_context(
            patch.object(openai_service, "get_openai_response", new=AsyncMock(return_value="test fal sonucu"))
        )
        await self.app.initialize()

    async def asyncTearDown(self) -> None:
        await self.app.shutdown()
        self._patches.close()

    async def send(self, update: dict) -> None:
        if "callback_query" in update:
            q = update["callback_query"]
            q["message"]["message_id"] = 102 if q["data"].startswith("role::") else self.transport._message_id
        await self.app.process_update(Update.de_json(update, self.app.bot))

    def texts(self, chat_id: int = 42) -> list[str]:
        return [m["text"] for m in self.transport.messages if m["chat_id"] == chat_id]

    async def test_unknown_command_returns_help(self) -> None:
        await self.send(_message_update(1, 42, "/komut_yok"))
        self.assertIn("Kullanabileceğin komutlar", self.texts()[-1])

    async def test_coffee_then_tarot_switches_conversation(self) -> None:
        await self.send(_message_update(2, 42, "/kahvefali"))
        await self.send(_message_update(3, 42, "/tarot"))
        await self.send(_callback_update(4, 42, "tarot_single"))
        await self.send(_message_update(5, 42, "7"))

        text = "\n".join(self.texts())
        self.assertIn("Tarot açılımına hoş geldin", text)
        self.assertIn("The Chariot", text)
        self.assertIn("test fal sonucu", text)

    async def test_same_user_in_different_chats_has_separate_conversation_state(self) -> None:
        await self.send(_message_update(10, 42, "/kahvefali"))
        await self.send(_message_update(11, -100, "/kahvefali"))
        await self.send(_message_update(12, 42, "/iptal"))
        await self.send(_message_update(13, -100, "not a photo"))

        self.assertIn("iptal edildi", self.texts(42)[-1])
        self.assertIn("sadece fotoğraf", self.texts(-100)[-1])

    async def test_cancel_clears_coffee_state(self) -> None:
        await self.send(_message_update(20, 42, "/kahvefali"))
        await self.send(_message_update(21, 42, "/iptal"))
        await self.send(_message_update(22, 42, "not a photo"))

        self.assertIn("Kullanabileceğin komutlar", self.texts()[-1])
        self.assertNotIn("sadece fotoğraf", self.texts()[-1])

    async def test_single_card_flow_calls_openai_and_finishes(self) -> None:
        with patch.object(openai_service, "get_openai_response", new=AsyncMock(return_value="single result")) as call:
            await self.send(_message_update(30, 42, "/tarot"))
            await self.send(_callback_update(31, 42, "tarot_single"))
            await self.send(_message_update(32, 42, "7"))

        self.assertTrue(call.await_count)
        self.assertIn("single result", self.texts()[-1])
        await self.send(_message_update(33, 42, "7"))
        self.assertNotIn("The Chariot", self.texts()[-1])

    async def test_three_cards_reject_duplicate_numbers_then_accept_valid_numbers(self) -> None:
        await self.send(_message_update(40, 42, "/tarot"))
        await self.send(_callback_update(41, 42, "tarot_three"))
        for index, role in enumerate(("Aşk", "Karar", "Gelecek"), 42):
            await self.send(_callback_update(index, 42, f"role::{role}"))

        await self.send(_message_update(45, 42, "7,7,1"))
        self.assertIn("3 farklı sayı", self.texts()[-1])
        await self.send(_message_update(46, 42, "7,14,2"))
        self.assertIn("test fal sonucu", self.texts()[-1])


if __name__ == "__main__":
    import unittest

    unittest.main()

