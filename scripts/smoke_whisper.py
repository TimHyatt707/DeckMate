"""Exercise the same Voice setup and transcription paths with Whisper's JFK sample."""

import asyncio
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "py_modules"))

from deckmate.runtime import child_environment
from deckmate.voice import Dictation
from deckmate.voice_assets import install_voice


async def main():
    build = ROOT / "build/whisper"
    with tempfile.TemporaryDirectory() as workspace:
        home = Path(workspace)
        voice = Dictation(home, home, lambda: None)
        await install_voice(voice.directory, build / "whisper-cli", lambda _: None)
        with wave.open(str(build / "speech-sample.wav"), "rb") as sample:
            assert (sample.getnchannels(), sample.getsampwidth(), sample.getframerate()) == (1, 2, 16000)
            result = await voice.transcribe(sample.readframes(sample.getnframes()), child_environment(home))
        if "ask not" not in result["text"].lower():
            raise ValueError(f"Whisper did not recognize the sample: {result['text']}")
        print("Whisper setup downloaded and verified the model, and transcribed the sample locally.")


if __name__ == "__main__":
    asyncio.run(main())
