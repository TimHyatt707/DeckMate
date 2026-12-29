import asyncio
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

import aiohttp

from .network import tls_context
from .state import UserError

MODEL_NAME = "ggml-tiny.en-q5_1.bin"
MODEL_URL = f"https://huggingface.co/ggerganov/whisper.cpp/resolve/fb5ed9369c26eaf08392504d8446da431e0fffb9/{MODEL_NAME}"
MODEL_SIZE = 32166155
MODEL_SHA256 = "c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b"
BUNDLED_WHISPER = Path(__file__).resolve().parents[2] / "bin" / "whisper-cli"


async def download_model(target, progress):
    timeout = aiohttp.ClientTimeout(total=240, sock_connect=20, sock_read=30)
    digest = hashlib.sha256()
    size, last = 0, -1
    try:
        async with aiohttp.ClientSession(timeout=timeout, auto_decompress=False) as client:
            async with client.get(MODEL_URL, ssl=tls_context(), headers={"Accept-Encoding": "identity"}) as response:
                response.raise_for_status()
                with target.open("xb") as file:
                    async for chunk in response.content.iter_chunked(256 * 1024):
                        size += len(chunk)
                        if size > MODEL_SIZE:
                            raise UserError("The Whisper model download exceeded its expected size.")
                        digest.update(chunk)
                        file.write(chunk)
                        percent = min(99, size * 100 // MODEL_SIZE)
                        if percent // 5 != last:
                            last = percent // 5
                            progress(percent)
    except aiohttp.ClientResponseError as error:
        raise UserError(f"The Whisper model server rejected the download (HTTP {error.status}).") from error
    except (aiohttp.ClientError, asyncio.TimeoutError) as error:
        raise UserError("Could not download the Whisper model. Check Wi-Fi and retry voice setup.") from error

    if size != MODEL_SIZE or digest.hexdigest() != MODEL_SHA256:
        raise UserError("The Whisper model did not pass verification. Retry voice setup.")


async def install_voice(directory, bundled_binary, progress):
    if shutil.disk_usage(directory).free < MODEL_SIZE + bundled_binary.stat().st_size:
        raise UserError("Free about 40 MB on internal storage, then retry voice setup.")
    with tempfile.TemporaryDirectory(dir=directory) as stage:
        model = Path(stage) / MODEL_NAME
        await download_model(model, progress)
        binary = Path(stage) / "whisper-cli"
        shutil.copyfile(bundled_binary, binary)
        binary.chmod(0o700)
        os.replace(model, directory / MODEL_NAME)
        os.replace(binary, directory / "whisper-cli")
