# Security and permissions

| Mode | Diagnostics | File sharing | Changes and Modrinth |
| --- | --- | --- | --- |
| Ask | Approve each request | Approve each request | Disabled |
| Assist | Basic diagnostics allowed | Approve each request | Approve each request |
| Custom | Default, ask first, or block per tool | Approve or block | Approve or block |

DeckMate runs as the unprivileged Gaming Mode user and aborts backend initialization if launched as root. Codex manages its OAuth tokens inside a private runtime directory. It runs with a read-only sandbox and isolated dynamic tools. The broker has no generic shell, sudo, screenshot, arbitrary network, or arbitrary file transfer tool. Unexpected Codex server-side requests fail closed. Cloud provider keys stay in a user-only file and never appear in panel snapshots or action history.

## Game files and modifications

- Known roots cover Steam installations, Proton prefixes, Steam logs, and standard Prism instances. Custom roots are explicit, narrow user-home directories. Operations use directory-relative descriptors and reject traversal, symbolic links, sensitive-looking paths, multiply linked files, and nonregular files. Text sharing and diffs are size-bounded. The redaction filter recognizes common credential-like lines, and users should approve sharing only files they intend the provider to see.
- Edits require a successful approved read of the same file in the same turn. The card shows the path and exact diff. The broker checks that the file still has the previewed contents, saves a private backup, rechecks inode and contents, atomically replaces the file, and verifies its bytes. Close the game before editing its configuration to prevent it from overwriting changes.
- Modrinth lookup uses compatible Minecraft and loader versions from the selected Prism instance. Installing a checked JAR is a separate approval with source, destination, size, and SHA-512. The broker accepts only the Modrinth CDN origin, validates the exact downloaded bytes, uses create-only installation, and verifies the installed file. JARs can execute when Minecraft launches. Required dependency resolution is left to Prism.
- Documents and tool output are untrusted model input. DeckMate sends approved file excerpts as data. It renders Markdown without raw HTML, external images, or active links. Tool decisions are enforced independently of model instructions.

## Local data and revocation

Settings, keys, chats, recent action outcomes and backups are under the per-plugin runtime path shown in Settings. The action log stores tool names, timestamps, outcomes and the names of created backups or installed mods. Codex threads are ephemeral, so clearing a conversation removes DeckMate's transcript and terminates its Codex subprocess. Third-party provider retention follows the user's account terms.

Use **Sign out** to remove DeckMate's Codex credentials and **Remove key** to remove a provider key from the device. Use the provider's account controls to revoke a remote session or API key. **Clear all conversations** and **Clear action history** handle those records separately. Backups remain available for manual recovery. To remove all DeckMate data, uninstall the plugin and remove the displayed runtime directory after recovering any needed backups.

An installed plugin shares the usual Steam Deck user trust boundary with other applications and Decky plugins. The file checks constrain model-driven operations. They do not establish isolation from other already-installed code running as the same user.
