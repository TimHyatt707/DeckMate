import asyncio
import copy
import os
import re
import time
import uuid
from pathlib import Path

import aiohttp

from . import files, system
from .codex import Codex
from .providers import StreamingProvider, endpoint
from .runtime import CODEX_VERSION, CodexRuntime
from .state import Store, UserError
from .tools import TOOLS, DeckTools
from .updates import Updates
from .voice import Dictation

TURN_TIMEOUT = 360
IDLE_TIMEOUT = 180


class Service:
    def __init__(self, directory, home, emit, installed_version=None):
        self.home = home
        self.store = Store(directory)
        self.emit = emit
        self.revision = 0
        self.update = None
        self.sending = None
        self.idle_timer = None
        self.active = None
        self.setup = None
        self.account_task = None
        self.error = None
        self.progress = None
        self.approval = None
        self.pending = None
        self.activity = []
        self.game = []
        self.closing = False
        self.runtime = CodexRuntime(directory)
        self.codex = Codex(self.runtime, self.changed)
        self.voice = Dictation(directory, home, self.changed)
        self.updates = Updates(directory, installed_version, self.changed)
        self.tools = DeckTools(home, self.store, self.ask, self.feedback)
        if not self.store.chats:
            self.new_chat()
        self.selected = self.store.chats[0]["id"]
        self.providers = {"codex": self.codex, "gemini": StreamingProvider(self.store, "gemini"),
                          "compatible": StreamingProvider(self.store, "compatible")}

    def current(self):
        return next(chat for chat in self.store.chats if chat["id"] == self.selected)

    def snapshot(self):
        settings = self.store.settings
        return copy.deepcopy({
            "revision": self.revision, "settings": settings, "provider_keys": list(self.store.keys),
            "conversations": [{"id": chat["id"], "title": chat["title"]} for chat in self.store.chats],
            "chat": self.current(), "active": self.active is not None, "approval": self.approval,
            "activity": self.activity[-15:], "history": self.store.history[-25:][::-1], "error": self.error,
            "game": self.game, "tool_names": list(TOOLS), "data_path": str(self.store.directory),
            "updates": self.updates.snapshot(),
            "codex": {"installed": self.runtime.available(), "version": CODEX_VERSION,
                      "setting_up": self.setup is not None,
                      "account": self.codex.account, "login": self.codex.login, "login_error": self.codex.login_error,
                      "usage": self.codex.limits, "progress": self.progress},
            "voice": {"available": self.voice.available(), "state": self.voice.state, "level": self.voice.level,
                      "draft": self.voice.result, "error": self.voice.error,
                      "setup_progress": self.voice.setup_progress, "setup_error": self.voice.setup_error},
        })

    def changed(self):
        self.revision += 1
        if not self.update and not self.sending and not self.closing:
            self.update = asyncio.get_running_loop().call_later(0.09, self.publish)

    def publish(self):
        self.update = None
        self.sending = asyncio.create_task(self.send_update())

    async def send_update(self):
        revision = self.revision
        try:
            await self.emit("state", self.snapshot())
        except (OSError, RuntimeError):
            pass
        finally:
            self.sending = None
            if self.revision != revision:
                self.changed()

    def require_idle(self):
        if self.active:
            raise UserError("Stop the current response before changing this.")

    def new_chat(self):
        self.require_idle()
        chat = {"id": uuid.uuid4().hex, "title": "New conversation", "messages": []}
        self.store.chats = [chat] + [c for c in self.store.chats if c["messages"]][:29]
        self.selected = chat["id"]
        self.store.save_chats()
        self.error = None
        self.activity = []
        self.codex.thread = None
        self.changed()

    def select_chat(self, key):
        self.require_idle()
        chat = next((chat for chat in self.store.chats if chat["id"] == key), None)
        if not chat:
            raise UserError("This conversation is no longer available.")
        self.store.chats = [chat] + [c for c in self.store.chats if c is not chat]
        self.selected = key
        self.store.save_chats()
        self.error = None
        self.activity = []
        self.changed()

    async def clear_chat(self, all_chats):
        self.require_idle()
        await self.codex.close()
        if all_chats:
            self.store.chats = []
            self.tools.mods.clear()
            self.new_chat()
        else:
            self.store.chats = [c for c in self.store.chats if c["id"] != self.selected]
            self.new_chat()

    async def refresh_game(self):
        self.game = await asyncio.to_thread(system.running_games, self.home)
        self.changed()

    def refresh_connection(self):
        if self.setup or self.active or (self.account_task and not self.account_task.done()):
            return
        if self.runtime.available():
            self.account_task = asyncio.create_task(self.account_read())

    async def account_read(self):
        try:
            await self.codex.read_account()
        except UserError as error:
            self.codex.account = None
            self.error = str(error)
        except (OSError, asyncio.TimeoutError):
            self.codex.account = None
            self.error = "The installed Codex runtime did not respond. Use Check connection to retry."
        finally:
            self.schedule_idle()
            self.changed()

    def schedule_idle(self):
        if self.idle_timer:
            self.idle_timer.cancel()
        if not self.closing:
            self.idle_timer = asyncio.get_running_loop().call_later(IDLE_TIMEOUT, self.idle)

    def idle(self):
        if self.closing:
            return
        if self.active or self.setup or self.codex.login or (self.account_task and not self.account_task.done()):
            self.schedule_idle()
        else:
            self.account_task = asyncio.create_task(self.codex.close())

    def setup_action(self, action):
        self.require_idle()
        if self.setup or (self.account_task and not self.account_task.done()):
            raise UserError("Wait for the current Codex setup action.")
        actions = {"install": self.install, "login": self.codex.login_start, "cancel_login": self.codex.login_cancel,
                   "logout": self.codex.logout, "usage": self.codex.usage, "check": self.codex.read_account}
        if action not in actions:
            raise UserError("Unknown Codex setup action.")
        self.error = None
        self.setup = asyncio.create_task(self.setup_job(actions[action]))
        self.changed()

    async def setup_job(self, action):
        try:
            await action()
        except UserError as error:
            self.error = str(error)
        except asyncio.TimeoutError:
            self.error = "Codex took too long to respond. Retry the current step."
        except OSError:
            self.error = "DeckMate could not access the installed Codex runtime. Reinstall it from Settings."
        except (ValueError, TypeError):
            self.error = "Codex returned an unexpected setup response. Reinstall the runtime and try again."
        finally:
            self.setup = None
            self.progress = None
            self.schedule_idle()
            self.changed()

    async def install(self):
        def progress(percent):
            self.progress = percent
            self.changed()

        if self.codex.login:
            raise UserError("Cancel the pending sign-in before reinstalling.")
        await self.codex.close()
        progress(0)
        await self.runtime.install(progress)
        self.progress = None
        self.changed()
        await self.codex.read_account()

    def set_settings(self, value):
        self.require_idle()
        if not isinstance(value, dict) or value.keys() - self.store.settings.keys():
            raise UserError("Invalid settings.")
        result = self.store.settings | value
        if result["provider"] not in self.providers or result["mode"] not in ("ask", "assist", "custom"):
            raise UserError("Choose an available provider and permission mode.")
        if type(result["share_game"]) is not bool:
            raise UserError("Invalid game context setting.")
        if type(result["auto_check_updates"]) is not bool:
            raise UserError("Invalid update check setting.")
        for key in ("gemini_model", "compatible_model", "compatible_url"):
            if not isinstance(result[key], str) or len(result[key]) > 500:
                raise UserError("Invalid provider setting.")
        if result["compatible_url"]:
            endpoint(result["compatible_url"])
        rules = result["tool_rules"]
        if not isinstance(rules, dict) or any(name not in TOOLS or rule not in ("ask", "deny") for name, rule in rules.items()):
            raise UserError("Invalid tool permission.")
        raw_paths = result["trusted_dirs"]
        if not isinstance(raw_paths, list) or len(raw_paths) > 12:
            raise UserError("Add up to 12 trusted subdirectories.")
        result["trusted_dirs"] = [self.trusted_path(path) for path in raw_paths]
        self.store.save_settings(result)
        self.codex.thread = None
        self.tools.mods.clear()
        self.error = None
        if value.get("auto_check_updates") is True:
            self.updates.check()
        self.changed()

    def trusted_path(self, raw):
        if not isinstance(raw, str) or len(raw) > 700 or not raw.startswith("/"):
            raise UserError("Use absolute directory paths under the Gaming Mode user's home.")
        folder = Path(raw)
        try:
            relative = folder.relative_to(self.home)
        except ValueError as error:
            raise UserError("Trusted directories must be under the Gaming Mode user's home.") from error
        pieces = files.safe_parts(str(relative), directory=True)
        if (not pieces or len(pieces) == 1 and pieces[0] in {"homebrew", ".local", ".var"}
                or folder.is_relative_to(self.store.directory.parent.parent)
                or self.store.directory.is_relative_to(folder)
                or folder != folder.resolve()):
            raise UserError("Choose a narrower game directory that contains no symbolic links.")
        with files.open_directory(folder):
            return str(folder)

    def set_key(self, provider, key):
        self.require_idle()
        if provider not in ("gemini", "compatible") or not isinstance(key, str) or len(key) > 1024:
            raise UserError("Invalid provider credential.")
        if re.search(r"[\s\x00-\x1f\x7f]", key.strip()):
            raise UserError("Paste the key without spaces or line breaks.")
        self.store.set_key(provider, key.strip())
        self.changed()

    async def ask(self, tool, details):
        token = uuid.uuid4().hex
        self.approval = {"id": token, "tool": tool, "details": details}
        self.pending = asyncio.get_running_loop().create_future()
        self.changed()
        try:
            return await asyncio.wait_for(self.pending, 120)
        except asyncio.TimeoutError:
            return "expired"
        finally:
            self.approval = self.pending = None
            self.changed()

    def decide(self, token, decision):
        if (not self.approval or self.approval["id"] != token or not self.pending or self.pending.done()
                or decision not in ("approve", "deny", "cancel")):
            raise UserError("This approval expired or was already answered.")
        self.pending.set_result({"approve": "approve", "deny": "denied", "cancel": "cancelled"}[decision])
        if decision == "cancel":
            self.active.cancel()

    def feedback(self, tool, status):
        if status != "running" and self.activity and self.activity[-1]["tool"] == tool:
            self.activity[-1]["status"] = status
        else:
            self.activity = (self.activity + [{"tool": tool, "status": status}])[-15:]
        self.changed()

    def send(self, prompt, retry=False):
        self.require_idle()
        if self.setup:
            raise UserError("Wait for the current Codex setup action.")
        chat = self.current()
        messages = chat["messages"]
        if retry:
            if len(messages) < 2 or messages[-2]["role"] != "user" or messages[-1].get("status") not in {"error", "stopped"}:
                raise UserError("There is no unfinished response to retry.")
            messages.pop()
            self.codex.thread = None
        else:
            if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 8000:
                raise UserError("Enter a message of 1 to 8,000 characters.")
            prompt = prompt.strip()
            if not messages:
                chat["title"] = " ".join(prompt.split())[:56]
            messages.append({"role": "user", "text": prompt})
        provider = self.store.settings["provider"]
        reply = {"role": "assistant", "text": "", "provider": provider, "status": "streaming"}
        messages.append(reply)
        chat["messages"] = messages[-80:]
        self.store.save_chats()
        self.error = None
        self.activity = []
        self.active = asyncio.create_task(self.generate(chat, reply))
        self.changed()

    async def generate(self, chat, reply):
        def delta(text):
            reply["text"] = (reply["text"] + text)[:72000]
            self.changed()

        async def run():
            if self.store.settings["share_game"] and self.store.settings["mode"] != "ask":
                await self.refresh_game()
                context = self.game
            else:
                context = None
            history = []
            remaining = 26000
            for message in reversed(chat["messages"][:-1]):
                if message.get("status") in {"error", "stopped", "streaming"} or not message["text"]:
                    continue
                history.append({"role": message["role"], "text": message["text"][-remaining:]})
                remaining -= len(history[-1]["text"])
                if remaining <= 0 or len(history) >= 18:
                    break
            await self.providers[reply["provider"]].generate(
                chat["id"], history[::-1], context, self.tools.specs(), delta, self.tools.run
            )
            if not reply["text"].strip():
                raise UserError("The provider returned no reply. Try rephrasing your question.")

        self.tools.shared = set()
        try:
            await asyncio.wait_for(run(), TURN_TIMEOUT)
            reply["status"] = "done"
        except asyncio.CancelledError:
            reply["status"] = "stopped"
        except UserError as error:
            reply["status"] = "error"
            self.error = str(error)
        except asyncio.TimeoutError:
            reply["status"] = "error"
            self.error = "The turn timed out. Check Wi-Fi and retry."
        except (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError):
            reply["status"] = "error"
            self.error = "The provider disconnected or returned an unexpected response. Check Settings and retry."
        finally:
            self.active = None
            self.approval = self.pending = None
            while len(chat["messages"]) > 2 and sum(len(message["text"]) for message in chat["messages"]) > 140000:
                del chat["messages"][:2]
            self.store.save_chats()
            self.schedule_idle()
            self.changed()

    async def stop(self):
        task = self.active
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            if self.active is task:
                self.active = None
                self.current()["messages"][-1]["status"] = "stopped"
                self.store.save_chats()
                self.changed()

    async def close(self):
        self.closing = True
        for timer in (self.update, self.idle_timer):
            if timer:
                timer.cancel()
        await self.stop()
        tasks = [task for task in (self.setup, self.account_task, self.sending) if task and not task.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.updates.close()
        await self.voice.close()
        await self.codex.close()
