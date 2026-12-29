import json
import os
import tempfile
from pathlib import Path


class UserError(Exception):
    """A message suitable for the Decky panel."""


DEFAULTS = {
    "provider": "codex",
    "mode": "assist",
    "share_game": False,
    "auto_check_updates": True,
    "gemini_model": "gemini-3.5-flash-lite",
    "compatible_model": "",
    "compatible_url": "",
    "trusted_dirs": [],
    "tool_rules": {},
}


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or (hasattr(os, "getuid") and path.stat().st_uid != os.getuid()):
        raise UserError("DeckMate's storage must be owned by the Gaming Mode user.")
    path.chmod(0o700)
    return path


def atomic_write(path, data):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False).encode())


def read_json(path, default):
    try:
        if path.is_symlink():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


class Store:
    def __init__(self, directory):
        self.directory = private_dir(directory)
        self.settings_path = directory / "settings.json"
        self.chat_path = directory / "chats.json"
        self.history_path = directory / "actions.json"
        self.keys_path = directory / "provider-keys.json"
        self.settings = DEFAULTS | read_json(self.settings_path, {})
        self.chats = read_json(self.chat_path, [])
        for chat in self.chats:
            for message in chat["messages"]:
                if message.get("status") == "streaming":
                    message["status"] = "stopped"
        self.history = read_json(self.history_path, [])[-150:]
        self.keys = read_json(self.keys_path, {})

    def save_chats(self):
        write_json(self.chat_path, self.chats[:30])

    def save_settings(self, settings):
        write_json(self.settings_path, settings)
        self.settings = settings

    def set_key(self, provider, key):
        keys = dict(self.keys)
        if key:
            keys[provider] = key
        else:
            keys.pop(provider, None)
        write_json(self.keys_path, keys)
        self.keys = keys

    def audit(self, entry):
        history = (self.history + [entry])[-150:]
        write_json(self.history_path, history)
        self.history = history

    def clear_history(self):
        write_json(self.history_path, [])
        self.history = []
