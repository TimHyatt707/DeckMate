import asyncio
import hashlib
import os
import platform
import shutil
import tarfile
import tempfile
from pathlib import Path

import aiohttp

from .state import UserError, private_dir

CODEX_VERSION = "0.180.0"
CODEX_ASSET = "codex-x86_64-unknown-linux-musl"
CODEX_URL = f"https://github.com/openai/codex/releases/download/rust-v{CODEX_VERSION}/{CODEX_ASSET}.tar.gz"
CODEX_SHA256 = "5e71d014a798f154f0bf569f7b3b580b6506ddc3981fadbe8c7947c9bb8ea008"
CODEX_SIZE = 127284127


def child_environment(home):
    return {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
    }


async def stop_process(process):
    if process and process.returncode is None:
        try:
            process.terminate()
            await asyncio.wait_for(process.wait(), 3)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
        except ProcessLookupError:
            await process.wait()


class CodexRuntime:
    def __init__(self, directory):
        self.directory = private_dir(directory / "codex")
        self.home = private_dir(self.directory / "state")
        self.cwd = private_dir(self.directory / "workspace")
        self.binary = self.directory / f"codex-{CODEX_VERSION}"

    def available(self):
        return self.binary.is_file() and not self.binary.is_symlink() and os.access(self.binary, os.X_OK)

    async def install(self, progress):
        if platform.system() != "Linux" or platform.machine() != "x86_64":
            raise UserError("The included Codex installer supports x86_64 SteamOS.")
        digest = hashlib.sha256()
        with tempfile.TemporaryDirectory(dir=self.directory) as stage:
            archive = Path(stage) / "codex.tar.gz"
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=480, sock_read=30)) as http:
                async with http.get(CODEX_URL) as response:
                    response.raise_for_status()
                    size, last = 0, -1
                    with archive.open("wb") as file:
                        async for chunk in response.content.iter_chunked(512 * 1024):
                            size += len(chunk)
                            if size > CODEX_SIZE:
                                raise UserError("The Codex download did not match the pinned release size.")
                            digest.update(chunk)
                            file.write(chunk)
                            percent = size * 100 // CODEX_SIZE
                            if percent // 5 != last:
                                last = percent // 5
                                progress(percent)
            if size != CODEX_SIZE or digest.hexdigest() != CODEX_SHA256:
                raise UserError("The Codex download failed checksum verification.")
            progress(100)
            worker = asyncio.create_task(asyncio.to_thread(self._extract, archive))
            try:
                await asyncio.shield(worker)
            except asyncio.CancelledError:
                await worker
                raise

    def _extract(self, archive):
        staged = archive.parent / "codex"
        with tarfile.open(archive, "r:gz") as file:
            member = file.next()
            if member is None or member.name != CODEX_ASSET or not member.isfile():
                raise UserError("Unexpected contents in the verified Codex release.")
            with file.extractfile(member) as source, staged.open("xb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
        staged.chmod(0o700)
        os.replace(staged, self.binary)

    async def start(self):
        if not self.available():
            raise UserError("Install Codex in Settings before connecting.")
        env = child_environment(self.cwd) | {"CODEX_HOME": str(self.home)}
        return await asyncio.create_subprocess_exec(
            str(self.binary), "--ask-for-approval", "never", "--sandbox", "read-only",
            "-c", 'cli_auth_credentials_store="file"',
            "app-server", "--listen", "stdio://",
            cwd=self.cwd, env=env, umask=0o077,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=8 * 1024 * 1024,
        )
