import asyncio
import os
from pathlib import Path

import decky

from deckmate.service import Service
from deckmate.state import UserError


class Plugin:
    service = None

    async def _main(self):
        self._get_service()

    async def _unload(self):
        if self.service:
            await self.service.close()

    def _get_service(self):
        if os.name != "posix" or os.getuid() == 0:
            raise UserError("DeckMate requires Decky's unprivileged Linux plugin runtime.")
        if self.service is None:
            self.service = Service(
                Path(decky.DECKY_PLUGIN_RUNTIME_DIR), Path(decky.DECKY_USER_HOME), decky.emit,
                os.getenv("DECKY_PLUGIN_VERSION"),
            )
        return self.service

    async def get_state(self):
        return self._get_service().snapshot()

    async def command(self, action, args):
        try:
            service = self._get_service()
            if action == "open":
                if service.store.settings["auto_check_updates"]:
                    service.updates.check()
                if service.store.settings["provider"] == "codex":
                    service.refresh_connection()
                await service.refresh_game()
            elif action == "check_update":
                service.updates.check(manual=True)
            elif action == "new":
                service.new_chat()
            elif action == "select":
                service.select_chat(args["id"])
            elif action == "clear":
                await service.clear_chat(args.get("all") is True)
            elif action == "send":
                service.send(args["text"])
            elif action == "retry":
                service.send("", retry=True)
            elif action == "stop":
                await service.stop()
            elif action == "decide":
                service.decide(args["id"], args["decision"])
            elif action == "settings":
                service.set_settings(args)
            elif action == "key":
                service.set_key(args["provider"], args["key"])
            elif action == "codex":
                service.setup_action(args["action"])
            elif action == "voice_start":
                await service.voice.start()
            elif action == "voice_setup":
                service.voice.setup()
            elif action == "voice_stop":
                await service.voice.stop()
            elif action == "voice_cancel":
                await service.voice.cancel()
            elif action == "clear_activity":
                service.require_idle()
                service.store.clear_history()
                service.activity.clear()
                service.changed()
            else:
                raise UserError("Unknown DeckMate command.")
            return {"state": service.snapshot()}
        except UserError as error:
            return {"error": str(error)}
        except (OSError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
            decky.logger.warning("DeckMate command could not complete.")
            return {"error": "DeckMate could not complete the action. Verify storage and try again."}
