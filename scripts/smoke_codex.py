"""Exercise the pinned Codex executable with a fresh, uncredentialed runtime."""
import argparse
import asyncio
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))

from deckmate.codex import Codex
from deckmate.runtime import CODEX_SHA256, CodexRuntime
from deckmate.state import Store
from deckmate.tools import DeckTools


def resources(pid):
    status = Path(f"/proc/{pid}/status").read_text()
    resident = next(line for line in status.splitlines() if line.startswith("VmRSS:"))
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return resident.split(":", 1)[1].strip(), int(fields[11]) + int(fields[12])


async def check_stream(runtime, deck):
    requests = []

    async def respond(request):
        body = await request.json()
        requests.append(body)
        index = len(requests)
        chunks = [{"type": "response.created", "response": {"id": f"response-{index}"}}]
        if index == 1:
            item = {"type": "function_call", "id": "tool-1", "call_id": "inspect", "name": "device_status",
                    "arguments": "{}", "status": "completed"}
        else:
            item = {"type": "message", "id": "message-1", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": "Checked the Deck.", "annotations": []}]}
            chunks.extend([
                {"type": "response.output_item.added", "output_index": 0, "item": item | {"content": [], "status": "in_progress"}},
                {"type": "response.output_text.delta", "item_id": "message-1", "output_index": 0,
                 "content_index": 0, "delta": "Checked the Deck."},
            ])
        chunks.extend([
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": {"id": f"response-{index}", "status": "completed",
             "output": [item], "usage": {"input_tokens": 50, "output_tokens": 10, "total_tokens": 60}}},
        ])
        return web.Response(text="".join(f"data: {json.dumps(event)}\n\n" for event in chunks),
                            content_type="text/event-stream")

    app = web.Application()
    app.router.add_post("/v1/responses", respond)
    runner = web.AppRunner(app)
    await runner.setup()
    codex = Codex(runtime, lambda: None)
    config = runtime.home / "config.toml"
    try:
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = runner.addresses[0][1]
        config.write_text(f'''
model = "gpt-5.4"
model_provider = "deckmate_test"
[model_providers.deckmate_test]
name = "DeckMate local test"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
supports_websockets = false
''', encoding="utf-8")
        await codex.connect()
        # This test uses a local synthetic inference endpoint and no provider credentials.
        codex.read_account = AsyncMock(return_value="test")
        chunks = []
        invoke = AsyncMock(return_value={"result": {"battery_percent": 74}})
        await asyncio.wait_for(codex.generate("test", [{"role": "user", "text": "Check the Deck."}],
                                             None, deck.specs(), chunks.append, invoke), 35)
        invoke.assert_awaited_once_with("device_status", {})
        assert "".join(chunks) == "Checked the Deck.", chunks
        assert {tool["name"] for tool in requests[0]["tools"]} == {tool["name"] for tool in deck.specs()}
        assert "battery_percent" in json.dumps(requests[1]["input"])
        print("Official App Server streamed text and completed an isolated dynamic tool round with synthetic inference.")
    finally:
        await codex.close()
        await runner.cleanup()
        config.unlink(missing_ok=True)


async def run(options):
    with tempfile.TemporaryDirectory(prefix="deckmate-smoke-") as directory:
        store = Store(Path(directory))
        runtime = CodexRuntime(store.directory)
        if options.archive:
            archive = options.archive.resolve()
            with archive.open("rb") as file:
                assert hashlib.file_digest(file, "sha256").hexdigest() == CODEX_SHA256
            # Extract in the private directory, on the same filesystem as the target binary.
            with tempfile.TemporaryDirectory(dir=runtime.directory) as stage:
                local = Path(stage) / "codex.tgz"
                local.symlink_to(archive)
                await asyncio.to_thread(runtime._extract, local)
        else:
            await runtime.install(lambda _: None)
        codex = Codex(runtime, lambda: None)
        deck = DeckTools(runtime.cwd, store, None, None)
        try:
            assert await codex.read_account() is None
            print("Official runtime initialized on stdio. Fresh account state is signed out.", flush=True)
            thread = await codex.new_thread(deck.specs())
            print(f"Official runtime accepted isolated read-only thread and {len(deck.specs())} DeckMate tools.", flush=True)
            assert thread.id
            if options.device_code:
                await codex.login_start()
                assert codex.login and codex.login["url"].startswith("https://auth.openai.com/")
                await codex.login_cancel()
                print("Official device-code request and cancellation succeeded.", flush=True)
            pid = codex.process.pid
            _, first = resources(pid)
            await asyncio.sleep(5)
            resident, last = resources(pid)
            print(f"Five seconds idle: {last - first} CPU ticks. Resident memory: {resident}.")
        finally:
            await codex.close()
        assert not Path(f"/proc/{pid}").exists()
        print("Managed subprocess exited.")
        if options.mock_model:
            await check_stream(runtime, deck)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, help="Use an existing copy of the pinned verified archive.")
    parser.add_argument("--device-code", action="store_true", help="Request and immediately cancel a real sign-in code.")
    parser.add_argument("--mock-model", action="store_true", help="Stream a synthetic model response through App Server.")
    asyncio.run(run(parser.parse_args()))
