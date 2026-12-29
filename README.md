# DeckMate

**Get help with your Steam Deck without leaving your game.** Open DeckMate from the **…** menu to ask why a game won’t launch, check what’s using your storage, or see which version of Proton you have. DeckMate can check your device and asks before sharing game files or changing settings.

[Download DeckMate.zip](https://github.com/TimHyatt707/DeckMate/releases/latest/download/DeckMate.zip) · [Release notes](https://github.com/TimHyatt707/DeckMate/releases/latest)

## Preview

![DeckMate chat and update settings](https://raw.githubusercontent.com/TimHyatt707/DeckMate/main/docs/images/deckmate-preview.png)

*Desktop preview of DeckMate with example chat and update data.*

## Install on Steam Deck

1. In Gaming Mode, press **…**, open **Decky → Settings**, and turn on **Developer Mode**.
2. In the **Developer** section, choose **Install Plugin from URL** and enter `https://github.com/TimHyatt707/DeckMate/releases/latest/download/DeckMate.zip`. If you downloaded the ZIP to your Deck instead, choose **Install Plugin from ZIP File** and select it without unzipping.
3. Open **DeckMate → Settings → Install Codex**. The first setup downloads about 127 MB. Allow 500 MB free for the download and unpacked runtime.
4. Enable **Device code login** under **ChatGPT → Settings → Security**. In DeckMate, select **Sign in** and enter the displayed code at the displayed OpenAI address using a phone or computer.
5. Return to the chat and ask a question. Try **“Check my battery, memory and disk space.”**

DeckMate targets LCD and OLED Steam Decks with Decky Loader 4.x. Decky runs the plugin as the Gaming Mode user. Codex and DeckMate data live in Decky's writable per-plugin runtime directory. Installation of Codex requires no Node.js, system package installation, or changes to SteamOS. [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader/releases/latest) · [Codex device-code sign-in](https://developers.openai.com/codex/auth) · [Codex plan eligibility and limits](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)

## Update DeckMate

- **From v0.1.0**, install once more from the same URL above, over the existing plugin. This installs the update checker.
- **From v0.2.0 onward**, DeckMate checks GitHub when you open it, at most once a day. When it finds an update, select the update notice and choose **Copy link & open Decky**. Paste the copied URL into **Install Plugin from URL**, then confirm the install.
- Check anytime under **DeckMate → Settings → Check for updates**. Use **Check on open** there to change automatic checks. If clipboard access is unavailable, **Show link** gives you the URL and a copy control.

Decky replaces the plugin in place. Chats, provider settings, sign-in, and configuration backups live in a separate data directory. Decky’s usual **Plugins** update list tracks the selected Decky store, while DeckMate’s update check follows its GitHub releases.

### Using DeckMate

- Select **Message** to use Steam's keyboard, then **Send**. DeckMate also offers **X** to focus the composer when Steam forwards that input, and **Y** to control optional dictation. Steam's **STEAM + X** shortcut remains available. Use the Deck's normal D-pad, stick, **A**, and **B** navigation.
- **Expand** opens a full-width Steam route. **Conversations** opens conversation selection, creation and clearing. **Scroll up**, **Scroll down** and **Latest** provide controller access to long replies.
- **Stop** interrupts the active turn. **Retry** retries the last stopped or failed answer. Closing the Quick Access Menu keeps the turn running. Pending approvals expire after two minutes.
- **Approve once** authorizes the displayed action. **Deny** returns the decision to the model. **Cancel turn** stops it. The action history is available in Settings.
- The status line displays the current Steam app on the Deck. Turn on **Share current game with provider** to include backend-detected game names and App IDs in prompts. In Ask mode the model can request this through a tool and you decide each time.

### Other providers

- **Gemini** accepts a key from Google AI Studio and a model ID. The default is `gemini-3.5-flash-lite`. Availability, quota, and data handling depend on your Google project and tier. [Gemini model pricing](https://ai.google.dev/gemini-api/docs/pricing)
- **OpenAI-compatible** accepts a Chat Completions base URL, model ID, and optional key. For Ollama on the Deck, use `http://127.0.0.1:11434/v1`. For LM Studio, use its configured `/v1` address. Remote endpoints use HTTPS. The endpoint and model must support streaming tool calls for Deck diagnostics. [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility)

### Optional offline dictation

Use a trusted Linux x86_64 build of `whisper-cli` from whisper.cpp and verify its origin and checksum. Place it in the plugin's `voice` directory with executable permissions. Place the verified `ggml-tiny.en-q5_1.bin` model in the same directory. DeckMate shows its data directory in Settings. The default voice directory is typically `/home/deck/homebrew/data/DeckMate/voice`. If your build uses shared libraries, use a build with the needed libraries available on your Deck. [whisper.cpp source and build instructions](https://github.com/ggml-org/whisper.cpp) · [Quantized English model and published SHA-256](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-tiny.en-q5_1.bin)

Select **Dictate** to record the default PipeWire input. Select **Finish dictation** to transcribe, or wait for the 35-second recording limit. Edit the draft before sending. Voice data stays local. For Bluetooth, select the headset's microphone as the default input in SteamOS. [PipeWire recording manual](https://docs.pipewire.org/page_man_pw-cat_1.html)

## Development

Use Node.js 22 or later and Python 3.11 or later. The packaged Python plugin uses the aiohttp copy already provided by Decky Loader.

```sh
npm ci
python3 -m pip install -r requirements-dev.txt
npm run typecheck
npm run build
python3 -m unittest discover -s tests -v
npm run package
```

`npm run package` creates `release/DeckMate.zip` and its SHA-256 file. On Windows use `npm.cmd` where PowerShell execution policy requires it. Set `DECKMATE_PYTHON` to a Python executable if needed. Linux is required to exercise DeckMate's real filesystem safety checks and runtime. For a signed-out smoke test, run `python3 scripts/smoke_codex.py` on Linux x86_64. Add `--device-code` to request and cancel a real sign-in code, or `--mock-model` to verify streaming and tool results through App Server against a local test endpoint.

For a release, update the version in `package.json` and `package-lock.json`, then push a matching annotated tag such as `v0.2.1`. Its annotation becomes the release notes. GitHub Actions type-checks, builds, tests, and packages the installer before publishing the ZIP and checksum. The latest-download link follows the newest published version.

## Recovery and known limitations

- **Codex setup fails.** In Settings, retry **Install Codex** and read the message for the failed step. For a certificate error, check the Deck’s date and time and complete any Wi-Fi sign-in page. For a storage error, free space on the internal drive. If Codex is installed and device sign-in fails, enable device codes in your ChatGPT Security settings and request a new code.
- **A response stops after sleep or Wi-Fi loss.** Reopen DeckMate and use **Retry**. The plugin reconnects on demand. Local history persists. When the subprocess has gone idle or the Deck restarts, Codex receives a bounded transcript instead of its prior in-memory thread.
- **Game detection misses a title.** The panel uses Steam's exposed running app information and a backend process scan. Detection and Proton prefix discovery vary for shortcuts, custom launchers, and relocated paths.
- **A game config needs restoring.** Close the game. Find the backup filename in **Settings → Action history**, then find the file under `backups/` in the data directory. Copy that backup over the original path from Desktop Mode. Mods with required dependencies should be installed through Prism's Modrinth browser.
- Decky exposes navigation for an existing Quick Access panel, and the official plugin API has no supported configurable global input registration for opening a specific plugin. DeckMate uses the default **…** entry. Its shortcuts operate only within the DeckMate view.
- LCD/OLED layout, physical controls, Steam's keyboard handoff, microphone capture on SteamOS, and an end-to-end subscription-backed reply require a physical Steam Deck acceptance run. The local tests and Linux App Server smoke test have separate coverage.

[Architecture](docs/architecture.md) · [Security and permissions](docs/security.md) · [Steam Deck test checklist](docs/steam-deck-testing.md)

DeckMate uses the BSD 3-Clause license from the official template. Codex is downloaded separately from its Apache-2.0 upstream release. Optional whisper.cpp is MIT-licensed. [Decky template](https://github.com/SteamDeckHomebrew/decky-plugin-template) · [Codex source and license](https://github.com/openai/codex) · [whisper.cpp license](https://github.com/ggml-org/whisper.cpp/blob/master/LICENSE)
