import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))

from deckmate.updates import ASSET, RELEASES, Updates, release_version


def release(version):
    return {
        "tag_name": "v" + version, "draft": False, "prerelease": False,
        "assets": [{
            "name": ASSET, "state": "uploaded", "size": 300000,
            "browser_download_url": f"{RELEASES}/download/v{version}/{ASSET}",
        }],
    }


class ReleaseTest(unittest.TestCase):
    def test_requires_stable_release_and_canonical_zip(self):
        self.assertEqual(release_version(release("0.10.0")), "0.10.0")
        for payload in [
            release("0.2.0") | {"draft": True},
            release("0.2.0") | {"prerelease": True},
            release("0.2.0-beta"),
            release("0.2.0") | {"assets": []},
            release("0.2.0") | {"assets": [release("0.1.0")["assets"][0]]},
            release("0.2.0") | {"assets": [release("0.2.0")["assets"][0] | {
                "browser_download_url": "https://example.invalid/DeckMate.zip"
            }]},
        ]:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                release_version(payload)


class UpdatesTest(unittest.IsolatedAsyncioTestCase):
    async def test_cache_manual_check_network_error_and_installed_upgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            older = Updates(path, "0.9.0", lambda: None)
            query = AsyncMock(return_value="0.10.0")
            with patch("deckmate.updates.fetch_latest_version", query):
                older.check()
                older.check()
                self.assertTrue(older.snapshot()["checking"])
                await older.task
                query.assert_awaited_once_with()
                self.assertEqual(older.snapshot()["url"], f"{RELEASES}/download/v0.10.0/{ASSET}")
                self.assertIsNotNone(older.snapshot()["checked_at"])

                upgraded = Updates(path, "0.10.0", lambda: None)
                self.assertIsNone(upgraded.snapshot()["available"])
                upgraded.check()
                self.assertIsNone(upgraded.task)

                query.side_effect = ValueError("Network unavailable")
                older.check(manual=True)
                await older.task
                self.assertEqual(query.await_count, 2)
                self.assertIn("Could not check", older.snapshot()["error"])
                self.assertEqual(older.snapshot()["available"], "0.10.0")

    async def test_unload_cancels_in_flight_check(self):
        with tempfile.TemporaryDirectory() as directory:
            updates = Updates(Path(directory), "0.1.0", lambda: None)
            started = asyncio.Event()

            async def unavailable():
                started.set()
                await asyncio.Event().wait()

            with patch("deckmate.updates.fetch_latest_version", unavailable):
                updates.check()
                await started.wait()
                task = updates.task
                await updates.close()
            self.assertTrue(task.cancelled())
            self.assertFalse(updates.snapshot()["checking"])
