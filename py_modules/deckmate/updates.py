"""Discover signed-out GitHub releases. Decky handles installation."""

import asyncio
import json
import re
import ssl
import time
from pathlib import Path

import aiohttp

from .network import tls_context
from .state import read_json, write_json

RELEASES = "https://github.com/TimHyatt707/DeckMate/releases"
LATEST_API = "https://api.github.com/repos/TimHyatt707/DeckMate/releases/latest"
ASSET = "DeckMate.zip"
CHECK_INTERVAL = 24 * 60 * 60
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")


def version_parts(version):
    match = VERSION.fullmatch(version) if isinstance(version, str) else None
    return tuple(map(int, match.groups())) if match else None


def release_version(release):
    if not isinstance(release, dict) or release.get("draft") is not False or release.get("prerelease") is not False:
        raise ValueError("Expected a stable GitHub release")
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v") or not version_parts(tag[1:]):
        raise ValueError("Unexpected DeckMate release tag")
    assets = release.get("assets", [])
    if not isinstance(assets, list) or not any(
        isinstance(asset, dict)
        and asset.get("name") == ASSET
        and asset.get("state") == "uploaded"
        and type(asset.get("size")) is int
        and asset["size"] > 0
        and asset.get("browser_download_url") == f"{RELEASES}/download/{tag}/{ASSET}"
        for asset in assets
    ):
        raise ValueError("DeckMate ZIP is missing from the GitHub release")
    return tag[1:]


async def fetch_latest_version():
    timeout = aiohttp.ClientTimeout(total=10)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "DeckMate-Update-Check"}
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as client:
        async with client.get(LATEST_API, ssl=tls_context(), allow_redirects=False) as response:
            response.raise_for_status()
            if response.status != 200:
                raise ValueError("GitHub did not return a release")
            payload = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                payload.extend(chunk)
                if len(payload) > 256 * 1024:
                    raise ValueError("GitHub response exceeded size limit")
            return release_version(json.loads(payload))


class Updates:
    def __init__(self, directory, installed, changed):
        self.path = directory / "update-check.json"
        metadata = read_json(Path(__file__).resolve().parents[2] / "package.json", {})
        self.installed = installed if version_parts(installed) else metadata.get("version")
        self.changed = changed
        self.task = None
        self.error = None
        self.last_attempt = None
        self.latest = None
        self.checked_at = None
        cache = read_json(self.path, {})
        if isinstance(cache, dict) and version_parts(cache.get("version")):
            checked_at = cache.get("checked_at")
            if type(checked_at) is int and 0 < checked_at <= time.time():
                self.checked_at = checked_at
                self.latest = cache["version"]

    def snapshot(self):
        installed = version_parts(self.installed)
        latest = version_parts(self.latest)
        available = self.latest if installed and latest and latest > installed else None
        return {
            "installed": self.installed, "available": available,
            "url": f"{RELEASES}/download/v{available}/{ASSET}" if available else None,
            "checking": self.task is not None, "checked_at": self.checked_at, "error": self.error,
        }

    def check(self, *, manual=False):
        if self.task:
            return
        age = time.time() - self.checked_at if self.checked_at else CHECK_INTERVAL
        recently_attempted = self.last_attempt is not None and time.monotonic() - self.last_attempt < CHECK_INTERVAL
        if not manual and (0 <= age < CHECK_INTERVAL or recently_attempted):
            return
        self.last_attempt = time.monotonic()
        self.error = None
        self.task = asyncio.create_task(self._check())
        self.changed()

    async def _check(self):
        try:
            latest = await fetch_latest_version()
            checked_at = int(time.time())
            write_json(self.path, {"version": latest, "checked_at": checked_at})
            self.latest, self.checked_at = latest, checked_at
        except (ssl.SSLError, aiohttp.ClientSSLError):
            self.error = "Could not verify GitHub's certificate. Check the Deck's date and time."
        except aiohttp.ClientResponseError as error:
            self.error = f"GitHub refused the update check (HTTP {error.status}). Try again later."
        except (aiohttp.ClientError, asyncio.TimeoutError):
            self.error = "The Deck could not reach GitHub to check for updates."
        except (ValueError, OSError):
            self.error = "Could not check GitHub for updates. Try again later."
        finally:
            self.task = None
            self.changed()

    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
