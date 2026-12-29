import asyncio
import os
import struct
import tempfile
import wave
from pathlib import Path

from .runtime import child_environment, stop_process
from .state import UserError, private_dir
from .voice_assets import BUNDLED_WHISPER, MODEL_NAME, install_voice


class Dictation:
    def __init__(self, directory, home, changed):
        self.directory = private_dir(directory / "voice")
        self.home = home
        self.changed = changed
        self.process = None
        self.task = None
        self.state = "idle"
        self.level = 0
        self.result = None
        self.error = None
        self.setup_task = None
        self.setup_progress = None
        self.setup_error = None

    @property
    def binary(self):
        return self.directory / "whisper-cli"

    @property
    def model(self):
        return self.directory / MODEL_NAME

    def available(self):
        return all(p.is_file() for p in (Path("/usr/bin/pw-record"), self.binary, self.model)) and os.access(self.binary, os.X_OK)

    def setup(self):
        if self.setup_task or self.state != "idle":
            raise UserError("Wait for the current voice action to finish.")
        if not BUNDLED_WHISPER.is_file():
            raise UserError("Install the current DeckMate ZIP to get the bundled Whisper program.")
        if not Path("/usr/bin/pw-record").is_file():
            raise UserError("SteamOS's PipeWire microphone recorder is unavailable.")
        self.setup_error = None
        self.setup_progress = 0
        self.setup_task = asyncio.create_task(self.prepare())
        self.changed()

    async def prepare(self):
        def progress(percent):
            self.setup_progress = percent
            self.changed()

        try:
            await install_voice(self.directory, BUNDLED_WHISPER, progress)
        except UserError as error:
            self.setup_error = str(error)
        except OSError:
            self.setup_error = "DeckMate could not save the voice files. Check internal storage and retry."
        finally:
            self.setup_progress = None
            self.setup_task = None
            self.changed()

    async def close(self):
        if self.setup_task:
            self.setup_task.cancel()
            await asyncio.gather(self.setup_task, return_exceptions=True)
        await self.cancel()

    async def start(self):
        if self.setup_task:
            raise UserError("Wait for voice setup to finish.")
        if not self.available():
            raise UserError("Open DeckMate Settings and select Set up voice dictation.")
        if self.task and not self.task.done():
            raise UserError("Dictation is already active.")
        self.result = self.error = None
        self.state = "recording"
        self.task = asyncio.create_task(self.capture())
        self.changed()

    async def stop(self):
        if self.state == "recording":
            self.state = "transcribing"
            self.changed()
            await stop_process(self.process)

    async def cancel(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self.state = "idle"
        self.result = self.error = None
        self.changed()

    async def capture(self):
        env = child_environment(self.home)
        env["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
        recording = bytearray()
        try:
            self.process = await asyncio.create_subprocess_exec(
                "/usr/bin/pw-record", "--help", stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT, env=env,
            )
            help_text, _ = await asyncio.wait_for(self.process.communicate(), 3)
            raw_option = ["--raw"] if b"--raw" in help_text else []
            if self.state != "recording":
                return
            self.process = await asyncio.create_subprocess_exec(
                "/usr/bin/pw-record", "--rate", "16000", "--channels", "1", "--format", "s16",
                *raw_option, "-",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=env,
            )
            if self.state != "recording":
                await stop_process(self.process)
            while len(recording) < 35 * 32000:
                try:
                    sample = await asyncio.wait_for(self.process.stdout.readexactly(3200), 4)
                except asyncio.IncompleteReadError as error:
                    recording.extend(error.partial)
                    break
                recording.extend(sample)
                self.level = min(100, max(abs(value) for (value,) in struct.iter_unpack("<h", sample)) * 100 // 32768)
                if self.state == "recording":
                    self.changed()
            await stop_process(self.process)
            self.process = None
            if len(recording) < 3200:
                raise UserError("No microphone audio was received. Check Steam's input device and try again.")
            self.state, self.level = "transcribing", 0
            self.changed()
            self.result = await self.transcribe(recording, env)
        except (OSError, asyncio.TimeoutError, UserError) as error:
            self.error = str(error) if isinstance(error, UserError) else "Offline transcription failed or timed out."
        finally:
            await stop_process(self.process)
            self.process = None
            self.state, self.level = "idle", 0
            self.changed()

    async def transcribe(self, recording, env):
        with tempfile.TemporaryDirectory(dir=self.directory) as folder:
            wav = str(Path(folder) / "input.wav")
            output = str(Path(folder) / "draft")
            with wave.open(wav, "wb") as file:
                file.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                file.writeframes(recording[:len(recording) // 2 * 2])
            self.process = await asyncio.create_subprocess_exec(
                str(self.binary), "-m", str(self.model), "-f", wav, "-l", "en", "-t", "2",
                "-ng", "-otxt", "-of", output,
                cwd=folder, env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                if await asyncio.wait_for(self.process.wait(), 90):
                    raise UserError("whisper.cpp could not transcribe the recording.")
                text = Path(output + ".txt").read_text(encoding="utf-8").strip()[:8000]
                if not text:
                    raise UserError("No speech was recognized. Try speaking closer to the microphone.")
                return {"id": Path(folder).name, "text": text}
            finally:
                await stop_process(self.process)
