"""Run the dev suite without production credentials or external requests."""
import os
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def main():
    for name in list(os.environ):
        if name.startswith(("AWS_", "BOT_", "OPENAI_", "TELEGRAM_", "SUPABASE_", "DEV_")):
            del os.environ[name]
    os.environ.update(BOT_TESTING="1", TELEGRAM_TOKEN="123456:TEST_TOKEN_ONLY",
                      OPENAI_API_KEY="not-a-key", AWS_EC2_METADATA_DISABLED="true")
    sys.path.insert(0, str(ROOT))
    attempts = []

    def no_network(event, args):
        # asyncio on Windows connects two local sockets to wake its event loop.
        if sys.platform == "win32" and event == "socket.connect" and args[1][0] in ("127.0.0.1", "::1"):
            return
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            attempts.append(event)
            raise RuntimeError("External communication disabled during dev tests")

    sys.addaudithook(no_network)
    with tempfile.TemporaryDirectory(prefix="falhane-tests-") as temp:
        previous = Path.cwd()
        try:
            os.chdir(temp)
            suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
            result = unittest.TextTestRunner(verbosity=2).run(suite)
        finally:
            os.chdir(previous)
    if attempts:
        raise SystemExit(f"Blocked network operations: {len(attempts)}")
    if not result.testsRun or not result.wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
