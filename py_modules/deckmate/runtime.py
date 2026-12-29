import asyncio
import errno
import hashlib
import os
import platform
import shutil
import socket
import ssl
import tarfile
import tempfile
from pathlib import Path

import aiohttp

from .network import tls_context
from .state import UserError, private_dir

CODEX_VERSION = "0.180.0"
CODEX_ASSET = "codex-x86_64-unknown-linux-musl"
CODEX_URL = f"https://github.com/openai/codex/releases/download/rust-v{CODEX_VERSION}/{CODEX_ASSET}.tar.gz"
CODEX_SHA256 = "5e71d014a798f154f0bf569f7b3b580b6506ddc3981fadbe8c7947c9bb8ea008"
CODEX_SIZE = 127284127
CODEX_BINARY_SIZE = 317412152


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
        try:
            self._require_space(CODEX_SIZE + CODEX_BINARY_SIZE)
            with tempfile.TemporaryDirectory(dir=self.directory) as stage:
                archive = Path(stage) / "codex.tar.gz"
                await self._download(archive, progress)
                progress(100)
                worker = asyncio.create_task(asyncio.to_thread(self._extract, archive))
                try:
                    await asyncio.shield(worker)
                except asyncio.CancelledError:
                    await asyncio.gather(worker, return_exceptions=True)
                    raise
        except (ssl.SSLError, aiohttp.ClientSSLError) as error:
            raise UserError(
                "Could not verify the secure connection to GitHub. Check the Deck's date and time "
                "and finish any Wi-Fi sign-in page, then retry."
            ) from error
        except aiohttp.ClientResponseError as error:
            raise UserError(f"GitHub refused the Codex download (HTTP {error.status}). Try again in a few minutes.") from error
        except asyncio.TimeoutError as error:
            raise UserError("The Codex download timed out. Try again on a stable connection.") from error
        except aiohttp.ClientPayloadError as error:
            raise UserError("The Codex download was interrupted before it finished. Try again.") from error
        except aiohttp.ClientConnectorError as error:
            if isinstance(error.os_error, socket.gaierror):
                raise UserError("The Deck could not find GitHub. Check your connection or Wi-Fi sign-in.") from error
            raise UserError("The Deck could not connect to GitHub to download Codex.") from error
        except aiohttp.ClientError as error:
            raise UserError("The connection to the Codex download was interrupted. Try again.") from error
        except (tarfile.TarError, EOFError) as error:
            raise UserError("DeckMate could not unpack the verified Codex archive.") from error
        except OSError as error:
            if error.errno in {errno.ENOSPC, errno.EDQUOT}:
                message = "The Deck ran out of space while installing Codex. Free some internal storage and retry."
            elif error.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
                message = "DeckMate cannot write to its data folder on the Deck. Check its storage permissions."
            else:
                message = f"The Deck could not save the Codex installation (storage error {error.errno or 'unknown'})."
            raise UserError(message) from error

    def _require_space(self, size):
        free = shutil.disk_usage(self.directory).free
        if free < size:
            required_mb = (size + 999_999) // 1_000_000
            free_mb = free // 1_000_000
            raise UserError(f"Codex needs {required_mb} MB free for this step. The Deck has {free_mb} MB available.")

    async def _download(self, archive, progress):
        digest = hashlib.sha256()
        timeout = aiohttp.ClientTimeout(total=480, sock_connect=20, sock_read=30)
        async with aiohttp.ClientSession(timeout=timeout, auto_decompress=False) as http:
            async with http.get(CODEX_URL, ssl=tls_context(), headers={"Accept-Encoding": "identity"}) as response:
                response.raise_for_status()
                size, last = 0, -1
                with archive.open("xb") as file:
                    async for chunk in response.content.iter_chunked(512 * 1024):
                        size += len(chunk)
                        if size > CODEX_SIZE:
                            raise UserError("The Codex download did not match the expected release size.")
                        digest.update(chunk)
                        file.write(chunk)
                        percent = size * 100 // CODEX_SIZE
                        if percent // 5 != last:
                            last = percent // 5
                            progress(min(percent, 99))
        if size != CODEX_SIZE or digest.hexdigest() != CODEX_SHA256:
            raise UserError("The Codex download failed its integrity check. Retry to fetch a fresh copy.")

    def _extract(self, archive):
        staged = archive.parent / "codex"
        with tarfile.open(archive, "r:gz") as file:
            member = file.next()
            if member is None or member.name != CODEX_ASSET or not member.isfile() or member.size != CODEX_BINARY_SIZE:
                raise UserError("Unexpected contents in the verified Codex release.")
            self._require_space(member.size)
            with file.extractfile(member) as source, staged.open("xb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
        staged.chmod(0o700)
        os.replace(staged, self.binary)

    async def start(self):
        if not self.available():
            raise UserError("Install Codex in Settings before connecting.")
        env = child_environment(self.cwd) | {"CODEX_HOME": str(self.home)}
        try:
            return await asyncio.create_subprocess_exec(
                str(self.binary), "--ask-for-approval", "never", "--sandbox", "read-only",
                "-c", 'cli_auth_credentials_store="file"',
                "app-server", "--listen", "stdio://",
                cwd=self.cwd, env=env, umask=0o077,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=8 * 1024 * 1024,
            )
        except PermissionError as error:
            raise UserError("SteamOS did not allow Codex to run from DeckMate's data folder.") from error
        except OSError as error:
            raise UserError(f"The installed Codex runtime could not start (system error {error.errno or 'unknown'}).") from error
