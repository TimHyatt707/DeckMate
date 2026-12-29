import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))

from deckmate import voice_assets
from deckmate.state import UserError


class VoiceAssetTest(unittest.IsolatedAsyncioTestCase):
    async def test_installs_model_and_executable_after_validated_download(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            bundled = directory / "bundled-whisper"
            bundled.write_bytes(b"bundled executable")

            async def download(path, _progress):
                path.write_bytes(b"verified model")

            with patch.object(voice_assets, "download_model", side_effect=download):
                await voice_assets.install_voice(directory, bundled, lambda _: None)
            self.assertEqual((directory / voice_assets.MODEL_NAME).read_bytes(), b"verified model")
            binary = directory / "whisper-cli"
            self.assertEqual(binary.read_bytes(), bundled.read_bytes())
            if os.name == "posix":
                self.assertTrue(os.access(binary, os.X_OK))

    async def test_failed_download_keeps_previous_files(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            binary = directory / "whisper-cli"
            model = directory / voice_assets.MODEL_NAME
            binary.write_bytes(b"old binary")
            model.write_bytes(b"old model")
            with patch.object(voice_assets, "download_model", new_callable=AsyncMock,
                              side_effect=UserError("Failed verification")):
                with self.assertRaisesRegex(UserError, "Failed verification"):
                    await voice_assets.install_voice(directory, binary, lambda _: None)
            self.assertEqual(binary.read_bytes(), b"old binary")
            self.assertEqual(model.read_bytes(), b"old model")
            self.assertEqual(set(directory.iterdir()), {binary, model})

    async def test_model_download_requires_exact_digest(self):
        class Response:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            def raise_for_status(self):
                pass

            @property
            def content(self):
                return self

            async def iter_chunked(self, _):
                yield b"unexpected model contents"

        class Client(Response):
            def get(self, *_args, **_kwargs):
                return Response()

        with tempfile.TemporaryDirectory() as temp, \
                patch.object(voice_assets.aiohttp, "ClientSession", return_value=Client()), \
                patch.object(voice_assets, "MODEL_SIZE", len(b"unexpected model contents")), \
                patch.object(voice_assets, "MODEL_SHA256", hashlib.sha256(b"expected model").hexdigest()):
            with self.assertRaisesRegex(UserError, "did not pass verification"):
                await voice_assets.download_model(Path(temp) / "model", lambda _: None)
