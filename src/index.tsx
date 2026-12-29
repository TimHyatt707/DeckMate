import { addEventListener, definePlugin, removeEventListener, routerHook, useQuickAccessVisible } from "@decky/api";
import { DropdownItem, Focusable, Navigation, Router, TextField, staticClasses } from "@decky/ui";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { command, Dispatch, getState, providerLabels, Snapshot, toolLabel } from "./api";
import { Control, confirm } from "./Controls";
import { MessageText } from "./Markdown";
import { usePanelSpace } from "./panelSpace";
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
  const [scrollable, setScrollable] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const transcript = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);
  const recording = useRef(false);
  const loaded = Boolean(state);
  usePanelSpace(panel, visible && loaded, expanded);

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
  const approvalId = state?.approval?.id;
  const syncTranscript = useCallback(() => {
    const box = transcript.current;
    if (!box) return;
    if (pinned.current) box.scrollTop = box.scrollHeight;
    setScrollable(box.scrollHeight - box.clientHeight > 2);
    setFollowing(box.scrollHeight - box.clientHeight - box.scrollTop < 34);
  }, []);
  useLayoutEffect(() => {
    pinned.current = true;
    setFollowing(true);
  }, [selected, page]);
  useLayoutEffect(() => {
    pinned.current = !approvalId;
    if (approvalId && transcript.current) transcript.current.scrollTop = 0;
  }, [approvalId]);
  useLayoutEffect(() => {
    syncTranscript();
  }, [messages, approvalId, page, syncTranscript]);
  useLayoutEffect(() => {
    const box = transcript.current;
    if (!visible || !box) return;
    const observer = new ResizeObserver(syncTranscript);
    observer.observe(box);
    syncTranscript();
    return () => observer.disconnect();
  }, [visible, loaded, page, syncTranscript]);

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
    <Focusable ref={panel} className={`deckmate${expanded ? " dm-expanded" : ""}`} flow-children="column"
      onCancelButton={page !== "chat" ? (event) => { event.preventDefault(); event.stopPropagation(); back(); } : undefined}
      onSecondaryActionDescription={page === "chat" && !approval ? "Keyboard" : undefined}
      onSecondaryButton={page === "chat" && !approval ? (event) => {
        event.stopPropagation();
        composer.current?.querySelector("input")?.focus();
      } : undefined}
      onOptionsActionDescription={page === "chat" && !approval && voice.available ? "Dictation" : undefined}
      onOptionsButton={page === "chat" && !approval && voice.available ? (event) => { event.stopPropagation(); voiceToggle(); } : undefined}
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
        {game && <p className="dm-caption dm-game" title={game}>{game}{appId ? ` · ${appId}` : ""}</p>}
      </header>
      {displayError && <div className="dm-error" role="alert">{displayError}</div>}
      {page === "settings" ? (
        <Focusable className="dm-subpage" flow-children="column">
          <SettingsPanel state={state} dispatch={dispatch} onBack={back} />
        </Focusable>
      ) : page === "options" ? (
        <Focusable className="dm-subpage" flow-children="column">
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
        </Focusable>
      ) : (
        <Focusable className="dm-chat" flow-children="column">
          <Focusable className="dm-row" flow-children="row">
            <Control onClick={() => setPage("options")}>Chats</Control>
            {!expanded && <Control onClick={() => {
              Navigation.Navigate(route);
              Navigation.CloseSideMenus();
            }}>Expand</Control>}
            <Control onClick={() => setPage("settings")}>
              {state.updates.available ? <>Settings <span className="dm-update-mark" role="img" aria-label="Update available">●</span></> : "Settings"}
            </Control>
          </Focusable>
          <div className="dm-transcript" tabIndex={0} aria-label="Conversation history" ref={transcript} onScroll={() => {
            const box = transcript.current;
            if (!box) return;
            const near = box.scrollHeight - box.clientHeight - box.scrollTop < 34;
            pinned.current = near;
            setFollowing(near);
          }}>
            {approval ? <div className="dm-approval">
              <strong>Approval required · {toolLabel(approval.tool)}</strong>
              <pre>{approval.details}</pre>
            </div> : chat.messages.length ? chat.messages.map((message, index) => (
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
          {scrollable && (
            <Focusable className="dm-row dm-scroll" flow-children="row">
              <Control onClick={() => scroll(-1)}>Earlier</Control>
              <Control disabled={following} onClick={() => transcript.current?.scrollBy(0, (transcript.current?.clientHeight ?? 0) * 0.8)}>Later</Control>
              <Control disabled={following} onClick={() => scroll(1)}>Latest</Control>
            </Focusable>
          )}
          {approval && <Focusable className="dm-row" flow-children="row">
            {(["approve", "deny", "cancel"] as const).map((decision) => (
              <Control key={decision} primary={decision === "approve"} onClick={() => void dispatch("decide", { id: approval.id, decision })}>
                {{ approve: "Approve once", deny: "Deny", cancel: "Cancel turn" }[decision]}
              </Control>
            ))}
          </Focusable>}
          {!approval && <div className="dm-composer" ref={composer}>
            <TextField label="Message" value={input} onChange={(event) => updateDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.nativeEvent.isComposing && canSend) {
                  event.preventDefault();
                  void send();
                }
              }} />
            {voice.state !== "idle" && <p className="dm-voice" role="status">
              {voice.state === "recording" ? <>Recording <progress value={voice.level} max={100} /></> : "Transcribing offline…"}
            </p>}
            <Focusable className="dm-row" flow-children="row">
              {active ? <Control warning onClick={() => void dispatch("stop")}>Stop</Control>
                : ready ? <Control primary disabled={!canSend} onClick={() => void send()}>Send</Control>
                  : <Control primary onClick={() => setPage("settings")}>Set up {provider}</Control>}
              {retry && !active && <Control disabled={!ready} onClick={() => void dispatch("retry")}>Retry</Control>}
              {voice.available && <Control disabled={voice.state === "transcribing"} onClick={voiceToggle}>
                {voice.state === "recording" ? "Finish" : "Dictate"}
              </Control>}
            </Focusable>
          </div>}
        </Focusable>
      )}
    </Focusable>
  );
}

function Expanded() {
  return <Panel expanded />;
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
