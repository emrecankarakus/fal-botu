"""Dev must not implicitly use the production Telegram bot."""
import os
import runpy
from pathlib import Path
from unittest import TestCase
from unittest.mock import AsyncMock, Mock, patch
import asyncio

import main


class IsolationTests(TestCase):
    def test_local_config_ignores_ambient_production_keys(self):
        with patch.dict(os.environ, {"TELEGRAM_TOKEN": "live", "OPENAI_API_KEY": "live"}, clear=True), \
                patch("dotenv.dotenv_values", return_value={}) as read:
            settings = runpy.run_path(str(Path(main.__file__).with_name("config.py")))
        read.assert_called_once_with(".env.dev", interpolate=False)
        self.assertIsNone(settings["TELEGRAM_TOKEN"])
        self.assertIsNone(settings["OPENAI_API_KEY"])

    def test_polling_refuses_live_bot_even_without_webhook(self):
        app = Mock()
        app.bot.username = "FalhaneBot"
        app.bot.get_webhook_info = AsyncMock()
        app.run_polling.side_effect = lambda **kwargs: asyncio.run(app.post_init(app))
        with patch.object(main, "build_application", return_value=app):
            with self.assertRaisesRegex(RuntimeError, "Canlı bot"):
                main.main()
        app.bot.get_webhook_info.assert_not_awaited()
