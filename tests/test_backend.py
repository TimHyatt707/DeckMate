import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))

from deckmate import files, system
from deckmate.codex import Codex
from deckmate.providers import StreamingProvider, endpoint
from deckmate.service import Service
from deckmate.state import Store, UserError


class FilesTest(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "directory-descriptor protection is implemented for Linux")
    def test_paths_redaction_backup_and_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "config.ini"
            config.write_text("scale=1\n")
            log = root / "crash.log"
            log.write_text("message=Game crashed\napi_key=not-for-context\n")
            self.assertNotIn("not-for-context", files.read_text(root, "crash.log")["text"])
            (root / "link.ini").symlink_to(config)
            (root / "linked-dir").symlink_to(root, target_is_directory=True)
            os.link(config, root / "hard.ini")
            for name in ("../config.ini", "link.ini", "linked-dir/config.ini", "hard.ini", "credentials.ini"):
                with self.subTest(name=name), self.assertRaises(UserError):
                    files.read_text(root, name)
            (root / "hard.ini").unlink()
            before, after, diff = files.config_plan(root, "config.ini", "scale=1", "scale=2")
            self.assertIn("+scale=2", diff)
            config.write_text("scale=3\n")
            with self.assertRaises(UserError):
                files.commit_config(root, "config.ini", before, after, root / "backups")
            config.write_bytes(before)
            result = files.commit_config(root, "config.ini", before, after, root / "backups")
            self.assertTrue(result["verified"])
            self.assertEqual(config.read_bytes(), after)
            self.assertEqual((root / "backups" / result["backup"]).read_bytes(), before)

    def test_vdf_and_library(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            steamapps = home / ".local/share/Steam/steamapps"
            (steamapps / "common/Test Game").mkdir(parents=True)
            (steamapps / "compatdata/123/pfx").mkdir(parents=True)
            (steamapps / "appmanifest_123.acf").write_text(
                '// sample\n"AppState" { "appid" "123" "name" "Test Game" "installdir" "Test Game" }'
            )
            result = list(system.installed_games(home))
            self.assertEqual(result[0]["app_id"], "123")
            self.assertIn("compatdata", result[0]["prefix"])


class SubprocessRuntime:
    def __init__(self, root, unsafe=False):
        self.cwd = root
        self.unsafe = unsafe

    async def start(self):
        return await asyncio.create_subprocess_exec(
            sys.executable, str(Path(__file__).with_name("fake_codex.py")), *(["--unsafe"] if self.unsafe else []),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        )


class CodexTest(unittest.IsolatedAsyncioTestCase):
    async def test_stream_protocol_approvals_and_login(self):
        codex = Codex(SubprocessRuntime(Path.cwd()), lambda: None)
        self.addAsyncCleanup(codex.close)
        await codex.login_start()
        self.assertEqual(codex.login["code"], "TEST-CODE")
        chunks = []
        invoke = AsyncMock(return_value={"result": {"checked": True}})
        await codex.generate("chat", [{"role": "user", "text": "Hi"}], None, [], chunks.append, invoke)
        self.assertEqual("".join(chunks), "Hello Deck")
        invoke.assert_awaited_once_with("device_status", {})

    async def test_fail_closed_when_isolation_is_unconfirmed(self):
        codex = Codex(SubprocessRuntime(Path.cwd(), unsafe=True), lambda: None)
        self.addAsyncCleanup(codex.close)
        with self.assertRaisesRegex(UserError, "confirm tool isolation"):
            await codex.generate("chat", [{"role": "user", "text": "Hi"}], None, [], lambda _: None, AsyncMock())


class ServiceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.home = root / "user"
        self.home.mkdir()
        self.service = Service(self.home / "homebrew/data/DeckMate", self.home, AsyncMock())
        self.addAsyncCleanup(self.service.close)

    async def test_permission_modes_and_decisions(self):
        service = self.service
        self.assertEqual(service.tools.permission("device_status"), "allow")
        self.assertEqual(service.tools.permission("read_game_file"), "ask")
        service.set_settings({"mode": "ask"})
        self.assertEqual(service.tools.permission("edit_game_config"), "deny")
        task = asyncio.create_task(service.tools.run("running_games", {}))
        while not service.approval:
            await asyncio.sleep(0)
        with self.assertRaisesRegex(UserError, "expired"):
            service.decide("stale", "approve")
        service.decide(service.approval["id"], "deny")
        self.assertIn("not approve", (await task)["error"])
        self.assertEqual(service.store.history[-1]["outcome"], "denied")
        service.set_settings({"mode": "custom", "tool_rules": {"device_status": "deny"}})
        self.assertEqual(service.tools.permission("device_status"), "deny")

    async def test_stream_stop_retry_persistence_and_clear(self):
        service = self.service
        began = asyncio.Event()

        async def wait(_chat, _history, _game, _tools, delta, _invoke):
            delta("partial")
            began.set()
            await asyncio.Event().wait()

        service.providers["codex"] = type("Provider", (), {"generate": staticmethod(wait)})()
        service.send("question")
        await began.wait()
        await service.stop()
        self.assertEqual(service.current()["messages"][-1]["status"], "stopped")
        self.assertEqual(Store(service.store.directory).chats[0]["messages"][-1]["text"], "partial")

        async def finish(_chat, history, _game, _tools, delta, _invoke):
            self.assertEqual(history, [{"role": "user", "text": "question"}])
            delta("done")

        service.providers["codex"] = type("Provider", (), {"generate": staticmethod(finish)})()
        service.send("", retry=True)
        await service.active
        self.assertEqual(service.current()["messages"][-1]["text"], "done")
        await service.clear_chat(True)
        self.assertFalse(service.current()["messages"])

    async def test_credentials_not_sent_to_panel(self):
        self.service.set_key("gemini", "private-value")
        self.assertNotIn("private-value", json.dumps(self.service.snapshot()))
        self.service.set_key("gemini", "")
        self.assertNotIn("gemini", Store(self.service.store.directory).keys)

    async def test_compatible_endpoint_policy(self):
        self.assertEqual(endpoint("http://127.0.0.1:11434/v1/"), "http://127.0.0.1:11434/v1/chat/completions")
        for url in ("https://user:secret@example.com/v1", "file:///etc/passwd", "http://192.168.1.2:1234/v1"):
            with self.assertRaises(UserError):
                endpoint(url)


class StreamTest(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_round_preserves_signature_and_executes_tool(self):
        outputs = []
        invoke = AsyncMock(return_value={"result": {"battery": 50}})
        call = {"functionCall": {"name": "device_status", "args": {}, "id": "call"}, "thoughtSignature": "signature"}
        rounds = iter([
            [{"candidates": [{"content": {"parts": [call]}, "finishReason": "STOP"}]}],
            [{"candidates": [{"content": {"parts": [{"text": "Half charged."}]}, "finishReason": "STOP"}]}],
        ])
        bodies = []

        async def stream(_http, _url, _headers, body):
            bodies.append(json.loads(json.dumps(body)))
            for chunk in next(rounds):
                yield chunk

        with patch("deckmate.providers.events", stream):
            await StreamingProvider.gemini(None, "gemini-3.5-flash-lite", "test", "system",
                                          [{"role": "user", "text": "Battery?"}], [], outputs.append, invoke)
        invoke.assert_awaited_once_with("device_status", {})
        self.assertEqual(bodies[1]["contents"][1]["parts"], [call])
        self.assertEqual(bodies[1]["contents"][2]["parts"][0]["functionResponse"]["id"], "call")
        self.assertEqual(outputs, ["Half charged."])

    async def test_compatible_stream_joins_fragmented_arguments(self):
        outputs = []
        invoke = AsyncMock(return_value={"result": []})
        rounds = iter([
            [
                {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "a", "function": {
                    "name": "find_processes", "arguments": '{"query"'}}]}}]},
                {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": ':"steam"}'}}]},
                              "finish_reason": "tool_calls"}]},
            ],
            [{"choices": [{"delta": {"content": "Checked."}, "finish_reason": "stop"}]}],
        ])

        async def stream(_http, _url, _headers, body):
            if len(body["messages"]) > 2:
                self.assertEqual(body["messages"][-1]["tool_call_id"], "a")
            for chunk in next(rounds):
                yield chunk

        with patch("deckmate.providers.events", stream):
            await StreamingProvider.compatible(None, "http://localhost/v1/chat/completions", "", "",
                                               "system", [{"role": "user", "text": "Steam?"}],
                                               [], outputs.append, invoke)
        invoke.assert_awaited_once_with("find_processes", {"query": "steam"})
        self.assertEqual(outputs, ["Checked."])
