import { useState } from "react";
import { DropdownItem, TextField, ToggleField } from "@decky/ui";
import { Dispatch, providerLabels, Snapshot, toolLabel } from "./api";
import { Control, confirm } from "./Controls";
import { UpdatesPanel } from "./Updates";

export function SettingsPanel({ state, dispatch, onBack }: { state: Snapshot; dispatch: Dispatch; onBack: () => void }) {
  const settings = state.settings;
  const [gemini, setGemini] = useState(settings.gemini_model);
  const [model, setModel] = useState(settings.compatible_model);
  const [url, setUrl] = useState(settings.compatible_url);
  const [key, setKey] = useState("");
  const [directory, setDirectory] = useState("");
  const [tool, setTool] = useState(state.tool_names[0]);
  const [history, setHistory] = useState(false);
  const setup = (action: string) => void dispatch("codex", { action });
  const credentials = settings.provider === "gemini" ? "Google AI Studio API key" : "API key (optional)";
  const hasKey = state.provider_keys.includes(settings.provider);
  const lock = state.active;
  const codexBusy = lock || state.codex.setting_up;
  return (
    <>
      <div className="dm-row"><Control onClick={onBack}>Back to chat</Control></div>
      <UpdatesPanel state={state} dispatch={dispatch} />
      <section className="dm-card" aria-label="Voice dictation">
        <strong>Voice dictation</strong>
        {state.voice.available ? (
          <p className="dm-caption">Ready. Select Dictate in chat to speak a message.</p>
        ) : (
          <>
            <p className="dm-caption">Downloads a 32 MB English speech model. Voice stays on your Deck.</p>
            <div className="dm-row">
              <Control disabled={state.voice.setup_progress !== null} onClick={() => void dispatch("voice_setup")}>
                {state.voice.setup_progress === null ? "Set up voice dictation" : `Downloading Whisper · ${state.voice.setup_progress}%`}
              </Control>
            </div>
          </>
        )}
        {state.voice.setup_error && <p className="dm-error" role="alert">{state.voice.setup_error}</p>}
      </section>
      <DropdownItem
        label="Provider" selectedOption={settings.provider} disabled={lock}
        rgOptions={Object.entries(providerLabels).map(([data, label]) => ({ data, label }))}
        onChange={({ data }) => {
          setKey("");
          void dispatch("settings", { provider: data });
        }}
      />
      {settings.provider === "codex" ? (
        <div className="dm-card">
          <strong>ChatGPT account</strong>
          {state.codex.setting_up && state.codex.progress === null && <p className="dm-caption">Connecting to Codex…</p>}
          {state.codex.progress !== null ? (
            <p>{state.codex.progress === 100 ? "Verifying and unpacking Codex…" : `Downloading Codex ${state.codex.version} · ${state.codex.progress}%`}</p>
          ) : !state.codex.installed ? (
            <>
              <p>The Codex download is about 127 MB. Keep 500 MB free while it installs.</p>
              <div className="dm-row"><Control primary disabled={codexBusy} onClick={() => setup("install")}>Install Codex</Control></div>
            </>
          ) : state.codex.login ? (
            <>
              <p>On a phone or computer, visit the following address and enter this one-time code.</p>
              <p className="dm-url">{state.codex.login.url}</p>
              <div className="dm-code">{state.codex.login.code}</div>
              <div className="dm-row"><Control disabled={codexBusy} onClick={() => setup("cancel_login")}>Cancel sign-in</Control></div>
            </>
          ) : state.codex.account ? (
            <>
              <p>Connected · {state.codex.account}</p>
              <div className="dm-row">
                <Control disabled={codexBusy} onClick={() => setup("usage")}>Check usage</Control>
                <Control disabled={codexBusy} onClick={() => confirm("Sign out of Codex?", "DeckMate will remove its local Codex sign-in.", () => setup("logout"))}>Sign out</Control>
              </div>
              {state.codex.usage?.map((window, index) => (
                <p className="dm-caption" key={index}>
                  {window.windowDurationMins ? `${window.windowDurationMins / 60}h window · ` : ""}
                  {window.usedPercent ?? "—"}% used
                  {window.resetsAt ? ` · Resets ${new Date(window.resetsAt * 1000).toLocaleString()}` : ""}
                </p>
              ))}
            </>
          ) : (
            <>
              <p>Enable device code login in ChatGPT Security settings, then request a sign-in code.</p>
              <div className="dm-row">
                <Control primary disabled={codexBusy} onClick={() => setup("login")}>Sign in</Control>
                <Control disabled={codexBusy} onClick={() => setup("check")}>Check connection</Control>
              </div>
            </>
          )}
          {state.codex.login_error && <p className="dm-error">{state.codex.login_error}</p>}
          {state.codex.installed && state.codex.progress === null && !state.codex.login && (
            <div className="dm-row"><Control disabled={codexBusy} onClick={() => setup("install")}>Reinstall runtime</Control></div>
          )}
        </div>
      ) : (
        <div className="dm-card">
          {settings.provider === "gemini" ? (
            <TextField label="Gemini Flash model ID" value={gemini} onChange={(event) => setGemini(event.target.value)} />
          ) : (
            <>
              <TextField label="Base URL" value={url} onChange={(event) => setUrl(event.target.value)} />
              <TextField label="Model ID" value={model} onChange={(event) => setModel(event.target.value)} />
            </>
          )}
          <div className="dm-row">
            <Control disabled={lock} onClick={() => void dispatch("settings", settings.provider === "gemini"
              ? { gemini_model: gemini } : { compatible_model: model, compatible_url: url })}>Save model settings</Control>
          </div>
          <TextField label={credentials} bIsPassword value={key} onChange={(event) => setKey(event.target.value)} />
          <div className="dm-row">
            <Control disabled={lock || !key.trim()} onClick={async () => {
              if (await dispatch("key", { provider: settings.provider, key })) setKey("");
            }}>Save key</Control>
            {hasKey && <Control disabled={lock} onClick={() => void dispatch("key", { provider: settings.provider, key: "" })}>Remove key</Control>}
          </div>
          {hasKey && <p className="dm-caption">Credential saved on this Deck.</p>}
        </div>
      )}
      <DropdownItem
        label="Permissions" selectedOption={settings.mode} disabled={lock}
        rgOptions={[
          { data: "assist", label: "Assist" }, { data: "ask", label: "Ask" }, { data: "custom", label: "Custom" },
        ]}
        onChange={({ data }) => void dispatch("settings", { mode: data })}
      />
      <p className="dm-caption">
        {settings.mode === "ask" ? "Approve each read. Changes and Modrinth connections are disabled."
          : "File sharing and changes require approval. Basic diagnostics can run automatically."}
      </p>
      <ToggleField
        label="Share current game with provider" checked={settings.share_game}
        disabled={lock || settings.mode === "ask"} onChange={(share_game) => void dispatch("settings", { share_game })}
      />
      {settings.mode === "custom" && (
        <div className="dm-card">
          <strong>Trusted directories</strong>
          <p className="dm-caption">Add specific game configuration folders in your home directory. File sharing and edits still need approval.</p>
          <TextField label="Absolute folder path" value={directory} onChange={(event) => setDirectory(event.target.value)} />
          <div className="dm-row">
            <Control disabled={lock || !directory.trim()} onClick={async () => {
              if (await dispatch("settings", { trusted_dirs: [...new Set([...settings.trusted_dirs, directory.trim()])] })) {
                setDirectory("");
              }
            }}>Add folder</Control>
          </div>
          {settings.trusted_dirs.map((path) => (
            <div key={path}>
              <p className="dm-path dm-caption">{path}</p>
              <Control disabled={lock} onClick={() => void dispatch("settings", { trusted_dirs: settings.trusted_dirs.filter((item) => item !== path) })}>
                Remove folder
              </Control>
            </div>
          ))}
          <DropdownItem label="Tool" selectedOption={tool}
            rgOptions={state.tool_names.map((id) => ({ data: id, label: toolLabel(id) }))}
            onChange={({ data }) => setTool(data)}
          />
          <DropdownItem label="Tool permission" selectedOption={settings.tool_rules[tool] ?? "default"} disabled={lock}
            rgOptions={[{ data: "default", label: "Use default" }, { data: "ask", label: "Ask first" }, { data: "deny", label: "Block" }]}
            onChange={({ data }) => {
              const rules = { ...settings.tool_rules };
              if (data === "default") delete rules[tool];
              else rules[tool] = data;
              void dispatch("settings", { tool_rules: rules });
            }}
          />
        </div>
      )}
      <div className="dm-divider" />
      <p className="dm-caption dm-path">{state.data_path}</p>
      <div className="dm-row"><Control onClick={() => setHistory(!history)}>{history ? "Hide" : "Show"} action history</Control></div>
      {history && (
        <>
          {state.history.length ? <ul className="dm-activity">{state.history.map((item, index) => (
            <li key={index}>
              <span>{toolLabel(item.tool)}<br /><small>{new Date(item.time * 1000).toLocaleString()}</small>
                {item.detail && <small className="dm-path"><br />{item.detail}</small>}
              </span>
              <span>{item.outcome}</span>
            </li>
          ))}</ul> : <p className="dm-caption">No recorded actions.</p>}
          <div className="dm-row"><Control disabled={lock} onClick={() => confirm("Clear action history?", "This removes the local record of tool decisions and outcomes.", () => void dispatch("clear_activity"))}>Clear action history</Control></div>
        </>
      )}
      <div className="dm-row"><Control warning disabled={lock} onClick={() => confirm("Clear all conversations?", "This removes all conversation transcripts from this Deck.", () => void dispatch("clear", { all: true }))}>Clear all conversations</Control></div>
    </>
  );
}
