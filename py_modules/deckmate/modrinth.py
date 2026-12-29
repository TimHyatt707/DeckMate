import hashlib
import json
import os
import re
from urllib.parse import urlsplit

import aiohttp

from .files import atomic_at, open_directory
from .state import UserError
from .system import is_leaf

ORIGIN = "https://api.modrinth.com/v2"
HEADERS = {"User-Agent": "DeckMate/0.1 (Steam Deck plugin)"}
LOADERS = {"net.fabricmc.fabric-loader": "fabric", "org.quiltmc.quilt-loader": "quilt",
           "net.minecraftforge": "forge", "net.neoforged": "neoforge"}
MAX_JAR = 32 * 1024 * 1024


def compatibility(versions):
    selected = [name for uid, name in LOADERS.items() if versions.get(uid)]
    game = versions.get("net.minecraft")
    if len(selected) != 1 or not game:
        raise UserError("The Prism instance must have a Minecraft version and one supported mod loader.")
    return game, selected[0]


async def versions(project, game, loader):
    if not isinstance(project, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", project):
        raise UserError("Enter a Modrinth project slug or ID.")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25), headers=HEADERS) as http:
        async with http.get(f"{ORIGIN}/project/{project}/version", allow_redirects=False,
                            params={"loaders": json.dumps([loader]), "game_versions": json.dumps([game]),
                                    "include_changelog": "false"}) as response:
            if response.status != 200:
                raise UserError("Modrinth did not return compatible versions for that project.")
            payload = await read_limited(response, 2 * 1024 * 1024)
    rows = json.loads(payload)
    return [r for r in rows if loader in r.get("loaders", []) and game in r.get("game_versions", [])]


async def read_limited(response, limit):
    chunks = bytearray()
    async for chunk in response.content.iter_chunked(128 * 1024):
        chunks.extend(chunk)
        if len(chunks) > limit:
            raise UserError("Modrinth returned more data than DeckMate permits.")
    return bytes(chunks)


def install_plan(rows, version_id):
    version = next((row for row in rows if row.get("id") == version_id), None)
    if not version:
        raise UserError("That version is not compatible with the selected instance.")
    if any(dep.get("dependency_type") == "required" for dep in version.get("dependencies", [])):
        raise UserError("That mod declares required dependencies. Install it through Prism's Modrinth browser to resolve them.")
    file = next((f for f in version.get("files", []) if f.get("primary")), None)
    if not file:
        raise UserError("The Modrinth release has no primary file.")
    name, url = file.get("filename", ""), file.get("url", "")
    parsed = urlsplit(url)
    digest = file.get("hashes", {}).get("sha512", "")
    size = file.get("size")
    if (not is_leaf(name) or not re.fullmatch(r"[\w. +()-]{1,150}\.jar", name)
            or parsed.scheme != "https" or parsed.netloc != "cdn.modrinth.com"
            or not re.fullmatch(r"[a-f0-9]{128}", digest)
            or not isinstance(size, int) or not 0 < size <= MAX_JAR):
        raise UserError("Modrinth did not publish an eligible checksummed JAR.")
    return name, url, digest, size


async def install(root, plan):
    name, url, digest, size = plan
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=80, sock_read=20), headers=HEADERS) as http:
        async with http.get(url, allow_redirects=False) as response:
            if response.status != 200:
                raise UserError("The Modrinth CDN did not return the approved JAR.")
            data = await read_limited(response, size)
    if len(data) != size or hashlib.sha512(data).hexdigest() != digest or not data.startswith(b"PK\x03\x04"):
        raise UserError("The Modrinth JAR failed verification.")
    with open_directory(root) as instance:
        try:
            os.mkdir("mods", mode=0o755, dir_fd=instance)
        except FileExistsError:
            pass
    with open_directory(root, ["mods"]) as directory:
        try:
            atomic_at(directory, name, data, 0o644, lambda: None, create_only=True)
        except FileExistsError as error:
            raise UserError("A file with that name already exists in the instance.") from error
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory), "rb") as file:
            verified = hashlib.sha512(file.read(size + 1)).hexdigest() == digest
    if not verified:
        raise UserError("The installed mod could not be verified.")
    return {"installed": name, "verified": True, "sha512": digest, "restart_required": True}
