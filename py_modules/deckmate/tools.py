import asyncio
import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path

from . import files, modrinth, system
from .state import UserError


@dataclass
class Tool:
    description: str
    parameters: dict
    risk: str


def define(description, risk, **parameters):
    return Tool(description, {
        "type": "object", "properties": {
            name: {"type": "string", "description": desc} for name, desc in parameters.items()
        }, "required": list(parameters), "additionalProperties": False,
    }, risk)


TOOLS = {
    "device_status": define("Sample CPU, GPU, memory, battery, temperature, disk, microSD, SteamOS and Decky status.", "diagnostic"),
    "running_games": define("Find currently running Steam application IDs. On-device process detection.", "diagnostic"),
    "steam_library": define("List installed Steam games, installation and Proton prefix locations, and installed Proton versions. Filter by name or App ID; empty lists games.", "diagnostic", query="Game name or App ID"),
    "flatpak_apps": define("List installed Flatpak applications.", "diagnostic"),
    "decky_plugins": define("List installed Decky plugin directories.", "diagnostic"),
    "find_processes": define("List matching process names and PIDs belonging to the Gaming Mode user.", "diagnostic", query="Part of a process name"),
    "file_locations": define("List available file root IDs. Search by game name, App ID, or Prism instance name; empty lists locations.", "diagnostic", query="Filter for locations"),
    "prism_instances": define("Inspect Prism instance Minecraft versions, mod loaders, JAR filenames and root IDs.", "diagnostic"),
    "list_files": define("List child folders and candidate text/config/log filenames in a DeckMate file location.", "private", root="ID from file_locations", path="Relative directory, or ."),
    "read_game_file": define("Request permission to share an existing game's bounded text config or crash log with the provider.", "private", root="ID from file_locations", path="Relative file"),
    "find_large_files": define("Sample large files by name and size inside a file location.", "private", root="ID from file_locations"),
    "edit_game_config": define("Propose an exact existing-text replacement in a game configuration. DeckMate shows the diff, backs up, and verifies.", "change", root="ID from file_locations", path="Relative config file", before="Unique exact text", after="Replacement text"),
    "modrinth_versions": define("Look up compatible versions of one Modrinth project for a Prism Minecraft instance.", "network", root="Prism root ID", project="Known Modrinth project slug or ID"),
    "modrinth_install": define("Propose installing one exact previously looked-up compatible JAR from Modrinth into a Prism instance.", "change", root="Prism root ID", project="Previously looked-up project", version="One returned version ID"),
}


@dataclass
class Location:
    path: Path
    name: str
    versions: dict | None = None


class DeckTools:
    def __init__(self, home, store, ask, feedback):
        self.home = home
        self.store = store
        self.ask = ask
        self.feedback = feedback
        self.mods = {}
        self.shared = set()

    def specs(self):
        return [{"name": name, "description": tool.description, "inputSchema": tool.parameters, "deferLoading": False}
                for name, tool in TOOLS.items() if self.permission(name) != "deny"]

    def permission(self, name):
        risk = TOOLS[name].risk
        settings = self.store.settings
        mode = settings["mode"]
        if mode == "ask":
            return "deny" if risk in {"change", "network"} else "ask"
        rule = settings["tool_rules"].get(name) if mode == "custom" else None
        if rule == "deny":
            return "deny"
        return "ask" if risk != "diagnostic" or rule == "ask" else "allow"

    def locations(self):
        locations = {}
        for game in system.installed_games(self.home):
            locations[f"steam-{game['app_id']}"] = Location(Path(game["install"]), game["name"])
            if game["prefix"]:
                locations[f"proton-{game['app_id']}"] = Location(Path(game["prefix"]), game["name"] + " Proton prefix")
        logs = system.steam_directory(self.home) / "logs"
        if logs.is_dir():
            locations["steam-logs"] = Location(logs, "Steam logs")
        for instance, minecraft, versions in system.prism_instances(self.home):
            identifier = hashlib.sha256(os.fsencode(instance)).hexdigest()[:12]
            locations[f"prism-{identifier}"] = Location(minecraft, instance.name, versions)
        if self.store.settings["mode"] == "custom":
            for path in self.store.settings["trusted_dirs"]:
                directory = Path(path)
                identifier = hashlib.sha256(os.fsencode(directory)).hexdigest()[:12]
                locations[f"custom-{identifier}"] = Location(directory, directory.name)
        return locations

    async def run(self, name, arguments):
        if not isinstance(name, str) or name not in TOOLS:
            return {"error": "Unknown DeckMate tool."}
        argspec = TOOLS[name].parameters["properties"]
        if (not isinstance(arguments, dict) or arguments.keys() != argspec.keys()
                or any(not isinstance(v, str) or len(v) > 4000 for v in arguments.values())):
            return {"error": "Invalid arguments for this tool."}
        outcome = "failed"
        detail = None
        self.feedback(name, "running")
        try:
            policy = self.permission(name)
            if policy == "deny":
                outcome = "denied"
                return {"error": "This tool is disabled by DeckMate permissions."}
            prepared = await self.prepare(name, arguments)
            details, execute = prepared
            if policy == "ask":
                decision = await self.ask(name, details)
                if decision != "approve":
                    outcome = decision
                    return {"error": "The user did not approve this action."}
            result = await execute()
            if name == "edit_game_config":
                detail = "Backup: " + result["backup"]
            elif name == "modrinth_install":
                detail = "Verified: " + result["installed"]
            outcome = "completed"
            return {"result": result}
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        except UserError as error:
            outcome = "failed"
            return {"error": str(error)}
        except (OSError, ValueError, asyncio.TimeoutError, modrinth.aiohttp.ClientError):
            outcome = "failed"
            return {"error": "The diagnostic or file operation could not be completed. Check availability and retry."}
        finally:
            self.store.audit({"time": int(time.time()), "tool": name, "outcome": outcome, "detail": detail})
            self.feedback(name, outcome)

    async def prepare(self, name, args):
        def local(function, *arguments):
            return lambda: asyncio.to_thread(function, *arguments)

        if name == "device_status":
            return "Share device status and storage information.", lambda: system.device(self.home)
        if name == "running_games":
            return "Share active Steam application IDs and names.", local(system.running_games, self.home)
        if name == "steam_library":
            return "Share matching installed games and Proton locations.", local(self.steam_library, args["query"])
        if name == "flatpak_apps":
            return "Share installed Flatpak application IDs.", lambda: system.flatpaks(self.home)
        if name == "decky_plugins":
            return "Share installed Decky plugin names.", local(self.decky_plugins)
        if name == "find_processes":
            return f"Share matching process names and IDs for {args['query'][:60]!r}.", local(system.relevant_processes, args["query"])
        if name == "file_locations":
            return "Share names and paths of eligible file locations.", local(self.location_list, args["query"])
        if name == "prism_instances":
            return "Share Prism instance versions and mod filenames.", local(self.prism_list)
        location = (await asyncio.to_thread(self.locations)).get(args["root"])
        if not location:
            raise UserError("Unknown file location. Use DeckMate's file-location tools first.")
        path = args.get("path", ".")
        files.safe_parts(path, directory=name != "read_game_file" and name != "edit_game_config")
        display = str(location.path / path)
        if name == "list_files":
            return f"Share directory entries from {display}", local(files.list_files, location.path, path)
        if name == "read_game_file":
            async def share():
                result = await asyncio.to_thread(files.read_text, location.path, path)
                self.shared.add((location.path, path))
                return result

            return f"Share text from {display} with the selected provider.", share
        if name == "find_large_files":
            return f"Share large filenames and sizes under {display}", local(files.large_files, location.path)
        if name == "edit_game_config":
            if (location.path, path) not in self.shared:
                raise UserError("Read the current configuration with user approval in this turn before proposing an edit.")
            before, after, diff = await asyncio.to_thread(files.config_plan, location.path, path, args["before"], args["after"])

            async def commit():
                # Keep cancellation from reporting completion while a filesystem transaction is running.
                worker = asyncio.create_task(asyncio.to_thread(
                    files.commit_config, location.path, path, before, after, self.store.directory / "backups"
                ))
                try:
                    return await asyncio.shield(worker)
                except asyncio.CancelledError:
                    return await worker

            return f"Back up and edit {display}\n\n{diff}", commit
        if location.versions is None:
            raise UserError("This action requires a Prism instance.")
        game, loader = modrinth.compatibility(location.versions)
        key = (args["root"], args["project"], game, loader)
        if name == "modrinth_versions":
            async def search():
                rows = await modrinth.versions(args["project"], game, loader)
                if len(self.mods) >= 20:
                    self.mods.clear()
                self.mods[key] = rows[:20]
                return [{"id": v["id"], "name": v["name"], "version": v["version_number"],
                         "type": v["version_type"], "dependencies": len(v.get("dependencies", []))}
                        for v in rows[:12]]
            return f"Look up {args['project'][:80]} on Modrinth for Minecraft {game} / {loader}.", search
        plan = modrinth.install_plan(self.mods.get(key, []), args["version"])
        name, url, digest, size = plan

        async def download():
            refreshed = (await asyncio.to_thread(self.locations)).get(args["root"])
            if not refreshed or refreshed.path != location.path or refreshed.versions != location.versions:
                raise UserError("The Prism instance changed after approval. Look up a compatible version again.")
            return await modrinth.install(location.path, plan)

        return (f"Download and install {name} ({size:,} bytes) into {location.path / 'mods'}.\n\n{url}\n"
                f"SHA-512 {digest}\n\nMinecraft will load this third-party code the next time it starts."), download

    def location_list(self, query):
        query = query.strip().casefold()
        return [{"id": key, "name": value.name, "path": str(value.path)}
                for key, value in self.locations().items()
                if query in key.casefold() or query in value.name.casefold()][:70]

    def steam_library(self, query):
        query = query.strip().casefold()
        return {"games": [g for g in system.installed_games(self.home)
                          if query in g["name"].casefold() or query == g["app_id"]][:100],
                "proton": system.proton_versions(self.home)}

    def prism_list(self):
        result = []
        for key, location in self.locations().items():
            if location.versions is None:
                continue
            mods = []
            try:
                with files.open_directory(location.path, ["mods"]) as directory:
                    with os.scandir(directory) as entries:
                        mods = sorted(p.name for p in entries if p.name.endswith((".jar", ".jar.disabled"))
                                      and p.is_file(follow_symlinks=False))[:100]
            except UserError:
                pass
            result.append({"root": key, "name": location.name, "components": location.versions, "mods": mods})
        return result[:30]

    def decky_plugins(self):
        decky = Path(os.environ.get("DECKY_HOME", self.home / "homebrew"))
        path = decky / "plugins"
        return sorted(entry.name for entry in path.iterdir() if (entry / "plugin.json").is_file())[:100] if path.is_dir() else []
