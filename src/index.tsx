import { addEventListener, definePlugin, removeEventListener, routerHook, useQuickAccessVisible } from "@decky/api";
import { DropdownItem, Focusable, Navigation, Router, TextField, staticClasses } from "@decky/ui";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { command, Dispatch, getState, providerLabels, Snapshot, toolLabel } from "./api";
import { Control, confirm } from "./Controls";
import { MessageText } from "./Markdown";
import { SettingsPanel } from "./Settings";
import { styles } from "./styles";

const route = "/deckmate/chat";
let savedDraft = "";
let insertedDictation: string | undefined;

function Panel({ expanded = false }: { expanded?: boolean }) {
  const visible = useQuickAccessVisible() || expanded;
  const [state, setState] = useState<Snapshot>();
  const [error, setError] = useState<string>();
  const [page, setPage] = useState<"chat" | "settings" | "options">("chat");
  const [input, setInput] = useState(savedDraft);
  const [showActivity, setShowActivity] = useState(false);
  const [following, setFollowing] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const transcript = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);
  const recording = useRef(false);
  const approvalCard = useRef<HTMLDivElement>(null);
  const approvalPreview = useRef<HTMLPreElement>(null);

  const apply = useCallback((snapshot: Snapshot) => {
    setState((last) => !last || snapshot.revision >= last.revision ? snapshot : last);
  }, []);
  const dispatch: Dispatch = useCallback(async (action, args = {}) => {
    setError(undefined);
    try {
      const result = await command(action, args);
      if (result.error) setError(result.error);
      if (result.state) apply(result.state);
      return !result.error;
    } catch {
      setError("Decky could not reach DeckMate. Reopen the panel or reload the plugin.");
      return false;
    }
  }, [apply]);

  useEffect(() => {
    if (!visible) return;
    const listener = addEventListener<[Snapshot]>("state", apply);
    void getState().then(apply, () => setError("DeckMate could not start. Check the Decky plugin log."));
    void dispatch("open");
    return () => {
      removeEventListener("state", listener);
      if (recording.current) void command("voice_cancel", {}).catch(() => undefined);
      recording.current = false;
    };
  }, [apply, dispatch, visible]);

  useEffect(() => {
    recording.current = visible && state?.voice.state === "recording";
  }, [visible, state?.voice.state]);

  const updateDraft = (text: string) => {
    savedDraft = text;
    setInput(text);
  };
  const dictation = state?.voice.draft;
  useEffect(() => {
    if (dictation && insertedDictation !== dictation.id) {
      insertedDictation = dictation.id;
      updateDraft((savedDraft ? savedDraft + " " : "") + dictation.text);
    }
  }, [dictation]);

  const selected = state?.chat.id;
  const messages = state?.chat.messages;
  useLayoutEffect(() => {
    pinned.current = true;
    setFollowing(true);
  }, [selected, page]);
  useLayoutEffect(() => {
    if (transcript.current && pinned.current) transcript.current.scrollTop = transcript.current.scrollHeight;
  }, [messages, page]);
  const approvalId = state?.approval?.id;
  useEffect(() => {
    if (!approvalId || !visible || page !== "chat") return;
    approvalCard.current?.scrollIntoView({ block: "nearest" });
  }, [approvalId, page, visible]);

  if (!visible) return null;
  if (!state) {
    return <div className="deckmate"><style>{styles}</style>
      <p role="status">{error || "Connecting to DeckMate…"}</p>
      {error && <Control onClick={() => void dispatch("open")}>Reconnect</Control>}
    </div>;
  }
  const { settings, codex, voice, chat, active, approval } = state;
  const ready = settings.provider === "codex" ? Boolean(codex.account)
    : settings.provider === "gemini" ? state.provider_keys.includes("gemini")
      : Boolean(settings.compatible_model && settings.compatible_url);
  const provider = providerLabels[settings.provider];
  const currentApp = Router?.MainRunningApp;
  const game = currentApp?.display_name || state.game.map(({ name, app_id }) => name ?? `App ${app_id}`).join(", ");
  const appId = currentApp?.appid ?? (state.game.length === 1 ? state.game[0].app_id : undefined);
  const last = messages?.[messages.length - 1];
  const retry = last?.status === "error" || last?.status === "stopped";
  const canSend = !active && ready && !submitting && input.trim().length > 0 && input.length <= 8000;
  const scroll = (direction: -1 | 1) => {
    const box = transcript.current;
    if (!box) return;
    if (direction < 0) {
      pinned.current = false;
      box.scrollBy({ top: -box.clientHeight * 0.8, behavior: "smooth" });
      setFollowing(false);
    } else {
      pinned.current = true;
      box.scrollTop = box.scrollHeight;
      setFollowing(true);
    }
  };
  const send = async () => {
    if (!canSend) return;
    setSubmitting(true);
    try {
      if (await dispatch("send", { text: input })) updateDraft("");
    } finally {
      setSubmitting(false);
    }
  };
  const voiceToggle = () => {
    if (voice.available && voice.state !== "transcribing") {
      void dispatch(voice.state === "recording" ? "voice_stop" : "voice_start");
    }
  };
  const back = () => setPage("chat");
  const displayError = error || state.error || voice.error;

  return (
    <Focusable className={`deckmate${expanded ? " dm-expanded" : ""}`} flow-children="column"
      onCancel={page !== "chat" ? (event) => { event.stopPropagation(); back(); } : undefined}
      onSecondaryActionDescription={page === "chat" ? "Keyboard" : undefined}
      onSecondaryButton={page === "chat" ? (event) => {
        event.stopPropagation();
        composer.current?.querySelector("input")?.focus();
      } : undefined}
      onOptionsActionDescription={page === "chat" && voice.available ? "Dictation" : undefined}
      onOptionsButton={page === "chat" && voice.available ? (event) => { event.stopPropagation(); voiceToggle(); } : undefined}
      onMenuActionDescription={page === "chat" ? "Conversations" : undefined}
      onMenuButton={page === "chat" ? (event) => { event.stopPropagation(); setPage("options"); } : undefined}
    >
      <style>{styles}</style>
      <header className="dm-header">
        {expanded && <h1 className="dm-title">DeckMate</h1>}
        <div className="dm-status">
          <span className={`dm-light${ready ? " ready" : ""}`} />
          <span>{provider} · {ready ? (settings.provider === "codex" ? "Signed in" : "Configured") : "Setup needed"}</span>
        </div>
        <p className="dm-caption dm-game" title={game}>
          {game ? `${game}${appId ? ` · ${appId}` : ""}` : "No active Steam game detected"}
        </p>
      </header>
      {page === "chat" && state.updates.available && (
        <div className="dm-row">
          <Control onClick={() => setPage("settings")}>DeckMate v{state.updates.available} available</Control>
        </div>
      )}
      {displayError && <div className="dm-error" role="alert">{displayError}</div>}
      {page === "settings" ? <SettingsPanel state={state} dispatch={dispatch} onBack={back} /> : page === "options" ? (
        <>
          <div className="dm-row"><Control onClick={back}>Back to chat</Control></div>
          <DropdownItem label="Conversation" selectedOption={chat.id} disabled={active}
            rgOptions={state.conversations.map(({ id, title }) => ({ data: id, label: title }))}
            onChange={({ data }) => void dispatch("select", { id: data }).then((ok) => { if (ok) back(); })}
          />
          <div className="dm-row">
            <Control primary disabled={active} onClick={() => void dispatch("new").then((ok) => { if (ok) back(); })}>New conversation</Control>
            <Control warning disabled={active || !chat.messages.length} onClick={() => confirm(
              "Clear this conversation?", "The local transcript for this conversation will be removed.",
              () => void dispatch("clear").then((ok) => { if (ok) back(); }),
            )}>Clear conversation</Control>
          </div>
          {expanded && <Control onClick={() => Navigation.NavigateBack()}>Close expanded chat</Control>}
        </>
      ) : (
        <>
          <Focusable className="dm-row" flow-children="row">
            <Control onClick={() => setPage("options")}>Conversations</Control>
            {!expanded && <Control onClick={() => {
              Navigation.Navigate(route);
              Navigation.CloseSideMenus();
            }}>Expand</Control>}
            <Control onClick={() => setPage("settings")}>Settings</Control>
          </Focusable>
          <div className="dm-transcript" tabIndex={0} aria-label="Conversation history" ref={transcript} onScroll={() => {
            const box = transcript.current;
            if (!box) return;
            const near = box.scrollHeight - box.clientHeight - box.scrollTop < 34;
            pinned.current = near;
            setFollowing(near);
          }}>
            {chat.messages.length ? chat.messages.map((message, index) => (
              <article key={index} className={`dm-message dm-${message.role}`}>
                <div className="dm-role">{message.role === "user" ? "You" : providerLabels[message.provider ?? settings.provider]}</div>
                {message.role === "user" ? <p>{message.text}</p> : <MessageText text={message.text} />}
                {message.status === "streaming" && <p className="dm-muted">{message.text ? "Responding…" : "Thinking…"}</p>}
                {message.status === "stopped" && <p className="dm-muted">Stopped</p>}
                {message.status === "error" && <p className="dm-muted">Response interrupted</p>}
              </article>
            )) : <div className="dm-empty">
              <strong>How can I help?</strong>
              <span>{ready ? "Ask about a game, Proton, or your Deck." : "Connect a provider in Settings to start chatting."}</span>
            </div>}
          </div>
          {chat.messages.length > 0 && (
            <Focusable className="dm-row" flow-children="row">
              <Control onClick={() => scroll(-1)}>Scroll up</Control>
              <Control disabled={following} onClick={() => transcript.current?.scrollBy(0, (transcript.current?.clientHeight ?? 0) * 0.8)}>Scroll down</Control>
              <Control disabled={following} onClick={() => scroll(1)}>Latest</Control>
            </Focusable>
          )}
          {approval && (
            <div className="dm-approval" ref={approvalCard}>
              <strong>Approval required</strong>
              <div>{toolLabel(approval.tool)}</div>
              <pre tabIndex={0} ref={approvalPreview}>{approval.details}</pre>
              {approval.details.length > 550 && (
                <div className="dm-row">
                  <Control onClick={() => approvalPreview.current?.scrollBy(0, -105)}>Preview up</Control>
                  <Control onClick={() => approvalPreview.current?.scrollBy(0, 105)}>Preview down</Control>
                </div>
              )}
              <Focusable className="dm-row" flow-children="row">
                {(["approve", "deny", "cancel"] as const).map((decision) => (
                  <Control key={decision} primary={decision === "approve"} onClick={() => void dispatch("decide", { id: approval.id, decision })}>
                    {{ approve: "Approve once", deny: "Deny", cancel: "Cancel turn" }[decision]}
                  </Control>
                ))}
              </Focusable>
            </div>
          )}
          {state.activity.length > 0 && (
            <>
              <div className="dm-row"><Control onClick={() => setShowActivity(!showActivity)}>
                {showActivity ? "Hide tool activity" : `Tool activity · ${state.activity.length}`}
              </Control></div>
              {showActivity && <ul className="dm-activity">{state.activity.map((item, index) => (
                <li key={index}><span>{toolLabel(item.tool)}</span><span>{item.status}</span></li>
              ))}</ul>}
            </>
          )}
          <div ref={composer}>
            <TextField label="Message" value={input} onChange={(event) => updateDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.nativeEvent.isComposing && canSend) {
                  event.preventDefault();
                  void send();
                }
              }} />
          </div>
          {voice.state !== "idle" && <p className="dm-voice" role="status">
            {voice.state === "recording" ? <>Recording <progress value={voice.level} max={100} /></> : "Transcribing offline…"}
          </p>}
          <Focusable className="dm-row" flow-children="row">
            {active ? <Control warning onClick={() => void dispatch("stop")}>Stop</Control>
              : ready ? <Control primary disabled={!canSend} onClick={() => void send()}>Send</Control>
                : <Control primary onClick={() => setPage("settings")}>Set up {provider}</Control>}
            {retry && !active && <Control disabled={!ready} onClick={() => void dispatch("retry")}>Retry</Control>}
            {voice.available && <Control disabled={voice.state === "transcribing"} onClick={voiceToggle}>
              {voice.state === "recording" ? "Finish dictation" : "Dictate"}
            </Control>}
          </Focusable>
        </>
      )}
    </Focusable>
  );
}

function Expanded() {
  return <div style={{ overflow: "auto", height: "100%" }}><Panel expanded /></div>;
}

export default definePlugin(() => {
  routerHook.addRoute(route, Expanded);
  return {
    name: "DeckMate",
    titleView: <div className={staticClasses.Title}>DeckMate</div>,
    content: <Panel />,
    icon: <span aria-hidden="true" style={{ fontSize: "21px" }}>✦</span>,
    onDismount() { routerHook.removeRoute(route); },
  };
});
