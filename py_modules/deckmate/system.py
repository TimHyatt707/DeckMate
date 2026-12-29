import asyncio
import json
import os
import re
import shutil
from pathlib import Path

from .runtime import child_environment, stop_process
from .state import UserError

VDF_TOKEN = re.compile(r'//[^\n]*|"(?:\\.|[^"\\])*"|[{}]')
APP_ID = re.compile(r"[1-9][0-9]{0,19}\Z")
PRISM_COMPONENTS = {"net.minecraft", "net.fabricmc.fabric-loader", "org.quiltmc.quilt-loader",
                    "net.minecraftforge", "net.neoforged"}


def bounded_text(path, limit=512 * 1024):
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError("File exceeds diagnostic size limit")
    return data.decode("utf-8", errors="replace")


def vdf(path):
    stack = [{}]
    key = None
    for match in VDF_TOKEN.finditer(bounded_text(path, 2 * 1024 * 1024)):
        token = match.group()
        if token.startswith("//"):
            continue
        if token == "}":
            if len(stack) == 1 or key is not None:
                raise ValueError("Invalid VDF")
            stack.pop()
        elif token == "{":
            if key is None or len(stack) > 24:
                raise ValueError("Invalid VDF")
            child = {}
            stack[-1][key] = child
            stack.append(child)
            key = None
        else:
            value = token[1:-1].replace(r'\"', '"').replace(r'\\', '\\')
            if key is None:
                key = value.lower()
            else:
                stack[-1][key] = value
                key = None
    if len(stack) != 1 or key is not None:
        raise ValueError("Incomplete VDF")
    return stack[0]


def value(path, default=None):
    try:
        return bounded_text(path, 4096).strip()
    except (OSError, ValueError):
        return default


def steam_directory(home):
    for candidate in (home / ".local/share/Steam", home / ".steam/steam", home / ".steam/root"):
        if (candidate / "steamapps").is_dir():
            return candidate.resolve()
    return home / ".local/share/Steam"


def libraries(home):
    steam = steam_directory(home)
    roots = [steam]
    try:
        folder = vdf(steam / "steamapps/libraryfolders.vdf").get("libraryfolders", {})
        for entry in folder.values():
            path = entry.get("path") if isinstance(entry, dict) else entry
            if path and Path(path).is_absolute() and (Path(path) / "steamapps").is_dir():
                roots.append(Path(path).resolve())
    except (OSError, ValueError, AttributeError):
        pass
    return list(dict.fromkeys(roots))[:24]


def is_leaf(name):
    return bool(name and name not in (".", "..") and "/" not in name and "\\" not in name and "\0" not in name)


def installed_games(home):
    for library in libraries(home):
        for manifest in list((library / "steamapps").glob("appmanifest_*.acf"))[:2000]:
            try:
                game = vdf(manifest)["appstate"]
                appid, folder = game["appid"], game["installdir"]
                if not APP_ID.fullmatch(appid) or not is_leaf(folder):
                    continue
                directory = library / "steamapps/common" / folder
                prefix = library / "steamapps/compatdata" / appid / "pfx"
                if directory.is_dir():
                    yield {"app_id": appid, "name": game.get("name", folder), "install": str(directory),
                           "prefix": str(prefix) if prefix.is_dir() else None}
            except (OSError, ValueError, KeyError, TypeError):
                continue


def running_games(home, proc=Path("/proc")):
    if not proc.exists():
        return []
    running = set()
    for directory in proc.iterdir():
        if not directory.name.isdecimal():
            continue
        try:
            if directory.stat().st_uid != os.getuid():
                continue
            with (directory / "environ").open("rb") as file:
                env = file.read(128 * 1024).split(b"\0")
            for entry in env:
                key, _, val = entry.partition(b"=")
                if key in {b"SteamAppId", b"SteamGameId"} and val.isdigit():
                    appid = val.decode()
                    if APP_ID.fullmatch(appid):
                        running.add(appid)
                        break
        except (OSError, ValueError):
            continue
    installed = {game["app_id"]: game["name"] for game in installed_games(home)} if running else {}
    return [{"app_id": appid, "name": installed.get(appid)} for appid in sorted(running, key=int)][:12]


def proton_versions(home):
    found = []
    for root in [steam_directory(home) / "compatibilitytools.d"] + [
        library / "steamapps/common" for library in libraries(home)
    ]:
        if root.is_dir():
            for child in root.iterdir():
                if child.is_dir() and (child / "proton").is_file():
                    found.append({"name": child.name, "version": value(child / "version"), "path": str(child)})
    return found[:50]


def prism_instances(home):
    candidates = [home / ".local/share/PrismLauncher/instances",
                  home / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/instances"]
    for root in candidates:
        if not root.is_dir():
            continue
        for item in sorted(root.iterdir())[:100]:
            try:
                if item.is_symlink() or (item / "mmc-pack.json").is_symlink():
                    continue
                pack = json.loads(bounded_text(item / "mmc-pack.json"))
                versions = {c["uid"]: c.get("version") for c in pack["components"] if c.get("uid") in PRISM_COMPONENTS}
                minecraft = item / "minecraft"
                if not minecraft.is_dir():
                    minecraft = item / ".minecraft"
                if minecraft.is_dir():
                    yield item, minecraft, versions
            except (OSError, ValueError, TypeError, KeyError):
                continue


def mounts(home):
    targets = {home, *libraries(home)}
    base = Path("/run/media") / os.environ.get("DECKY_USER", "deck")
    if base.is_dir():
        targets.update(p for p in base.iterdir() if p.is_dir())
    devices = {}
    try:
        for line in bounded_text(Path("/proc/self/mountinfo"), 1024 * 1024).splitlines():
            fields = line.split()
            path = Path(fields[4].replace(r"\040", " "))
            source = fields[fields.index("-") + 2]
            if path == Path("/") or path == home or path in targets or path.is_relative_to(base):
                devices[path] = source
    except (OSError, ValueError, IndexError):
        pass
    result = []
    for target in sorted(targets):
        try:
            usage = shutil.disk_usage(target)
            mount = max((p for p in devices if target.is_relative_to(p)), key=lambda p: len(p.parts), default=None)
            source = devices.get(mount, "")
            result.append({"path": str(target), "free_bytes": usage.free, "total_bytes": usage.total,
                           "device": source, "microsd": source.startswith("/dev/mmcblk")})
        except OSError:
            continue
    return result


def cpu_times():
    try:
        return list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    except (OSError, ValueError, IndexError):
        return []


async def device(home):
    first = await asyncio.to_thread(cpu_times)
    await asyncio.sleep(0.2)
    second = await asyncio.to_thread(cpu_times)
    return await asyncio.to_thread(device_snapshot, home, first, second)


def device_snapshot(home, first, second):
    elapsed = sum(second) - sum(first)
    cpu = round(100 * (1 - (sum(second[3:5]) - sum(first[3:5])) / elapsed), 1) if first and second and elapsed > 0 else None
    memory = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            name, _, field = line.partition(":")
            if name in ("MemTotal", "MemAvailable", "SwapFree", "SwapTotal"):
                memory[name] = int(field.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    batteries = []
    for path in Path("/sys/class/power_supply").glob("*"):
        if value(path / "type") == "Battery":
            batteries.append({"percent": value(path / "capacity"), "status": value(path / "status")})
    temperatures = []
    for path in Path("/sys/class/hwmon").glob("hwmon*"):
        for temp in path.glob("temp*_input"):
            reading = value(temp, "")
            if reading.lstrip("-").isdigit():
                temperatures.append({"sensor": value(temp.with_name(temp.name.replace("_input", "_label"))) or value(path / "name"),
                                     "celsius": round(int(reading) / 1000, 1)})
    gpu = [value(p) for p in Path("/sys/class/drm").glob("card*/device/gpu_busy_percent")]
    os_release = {}
    try:
        for line in bounded_text(Path("/etc/os-release")).splitlines():
            key, _, val = line.partition("=")
            if key in {"PRETTY_NAME", "VERSION_ID", "BUILD_ID"}:
                os_release[key] = val.strip('"')
    except (OSError, ValueError):
        pass
    return {"os": os_release, "decky": os.environ.get("DECKY_VERSION"), "cpu_percent": cpu,
            "gpu_percent": [int(n) for n in gpu if n and n.isdigit()], "memory_bytes": memory,
            "batteries": batteries, "temperatures": temperatures[:30], "storage": mounts(home)}


async def flatpaks(home):
    if not Path("/usr/bin/flatpak").is_file():
        return []
    process = await asyncio.create_subprocess_exec(
        "/usr/bin/flatpak", "list", "--app", "--columns=application,branch,installation",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=child_environment(home),
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(), 8)
        if process.returncode:
            raise UserError("Flatpak did not return its installed applications.")
        return output.decode(errors="replace").splitlines()[:200]
    finally:
        await stop_process(process)


def relevant_processes(query):
    if not 2 <= len(query) <= 60:
        raise UserError("Provide part of the process name (2 to 60 characters).")
    matches = []
    for path in Path("/proc").glob("[0-9]*/comm"):
        try:
            if path.parent.stat().st_uid != os.getuid():
                continue
            name = value(path, "")
            if query.casefold() in name.casefold():
                matches.append({"pid": int(path.parent.name), "name": name})
        except OSError:
            continue
    return matches[:40]
