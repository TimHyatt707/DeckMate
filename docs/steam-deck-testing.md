# Steam Deck acceptance checklist

Run on a physical LCD and OLED Steam Deck where available. Record SteamOS version, Steam channel and Decky version for each device.

## Installation and actual account

- [ ] Install the ZIP through Decky Developer Mode. Verify DeckMate loads and the backend reports the Gaming Mode user.
- [ ] Install Codex from a fresh runtime directory. Verify first-run recovery after disabling Wi-Fi during the download.
- [ ] Enable device authentication and sign into ChatGPT from a phone. Confirm account, usage, and sign-out on the Deck.
- [ ] Send a real prompt from Gaming Mode and see text stream. Close and reopen the Quick Access panel while the reply is active.
- [ ] Check Fix/Retry after Wi-Fi loss, suspend with a turn in progress, and restart Decky with an active session.
- [ ] Install a newer ZIP over an older version through Decky’s Developer page. Confirm conversations, provider sign-in and backups are still present.
- [ ] With an older DeckMate that supports updates, check for a newer release. Use **Copy link & open Decky**, paste the URL, verify Decky prompts before installing, and confirm DeckMate reports the new version. Try **Show link** if clipboard copying is unavailable.
- [ ] Disable **Check on open** and verify manual checks still work. Check the status when GitHub is unreachable.

## Controller and layout

- [ ] Navigate all chat controls, the native keyboard, settings, the conversation selector, expanded view and approval cards using the controller. Check that the normal **…** button works in game and other Decky plugins still open.
- [ ] Confirm the transcript stays at the latest message by default. Scroll up during generation and confirm the viewport remains pinned to the older text until returning to the bottom.
- [ ] Stop a stream, retry it, start a second conversation, return to the first, then clear one conversation and verify the other persists.
- [ ] Verify long Markdown/code sections and approval diffs fit at 1280×800 with Steam's keyboard open and after returning from expanded mode. Confirm the Send control remains reachable as the transcript grows and Settings and Chats scroll independently.

## Real diagnostics and permissions

- [ ] In Assist, ask for battery, storage, CPU/GPU/temperature, Flatpak apps, Steam title and App ID. Compare to system and game UI. Repeat with microSD storage and on a non-Steam game.
- [ ] In Ask, confirm diagnostics wait for approval and modifications are unavailable. In Custom, block a specific tool and validate a trusted directory.
- [ ] Use a disposable game config. Approve the read, deny the first edit, approve a second edit, compare the on-disk bytes and backup, and restore. Test changing the config while an approval is open.
- [ ] Use an expendable Prism instance. Check installed loader, Minecraft version, and controller mod. Look up one compatible release from Modrinth, verify the approval and checksum, and check the mod after a game restart.

## Additional providers and voice

- [ ] Try Gemini with your own AI Studio key and an available Flash model. Exercise real streaming, one diagnostic call and an approval denial.
- [ ] Try an OpenAI-compatible model with streaming function support. Verify successful calls and friendly endpoint and model errors.
- [ ] Use **Set up voice dictation** from a fresh install, interrupt the model download once, and retry. Dictate using the built-in mic and a supported Bluetooth headset. Verify the level meter, editable draft, and that the microphone stops when leaving the view or at the recording limit.
- [ ] Measure Codex process RSS and idle CPU with a game running, compare with the plugin unloaded, and confirm the process exits after idle timeout. Verify no active capture subprocess when not dictating.
