import { toaster } from "@decky/api";
import { Navigation, TextField, ToggleField } from "@decky/ui";
import { useState } from "react";
import { Dispatch, Snapshot } from "./api";
import { Control } from "./Controls";

function openDeckyInstaller() {
  Navigation.Navigate("/decky/settings/developer");
  Navigation.CloseSideMenus();
}

export function UpdatesPanel({ state, dispatch }: { state: Snapshot; dispatch: Dispatch }) {
  const update = state.updates;
  const [manualLink, setManualLink] = useState(false);
  const busy = state.active || state.codex.setting_up || state.voice.state !== "idle";
  const copyAndOpen = async () => {
    if (!update.url) return;
    try {
      await navigator.clipboard.writeText(update.url);
    } catch {
      setManualLink(true);
      return;
    }
    openDeckyInstaller();
    toaster.toast({ title: "DeckMate update link copied", body: "Paste it into Install Plugin from URL." });
  };

  return (
    <section className="dm-card" aria-label="DeckMate updates">
      <strong>DeckMate {update.installed ? `v${update.installed}` : "updates"}</strong>
      {update.available && <p>Version {update.available} is available. Confirm the install in Decky.</p>}
      {update.url && (
        <>
          <div className="dm-row">
            <Control primary disabled={busy} onClick={() => void copyAndOpen()}>Copy link &amp; open Decky</Control>
            <Control onClick={() => setManualLink(!manualLink)}>{manualLink ? "Hide link" : "Show link"}</Control>
          </div>
          {manualLink && (
            <>
              <TextField label="Install from URL" value={update.url} bShowCopyAction onChange={() => undefined} />
              <p className="dm-caption">Paste the link into Decky’s Developer page and choose Install Plugin from URL.</p>
              <div className="dm-row"><Control disabled={busy} onClick={openDeckyInstaller}>Open Decky Developer settings</Control></div>
            </>
          )}
        </>
      )}
      {update.error && <p className="dm-caption" role="status">{update.error}</p>}
      {!update.checking && !update.error && !update.available && update.checked_at && (
        <p className="dm-caption" role="status">You’re up to date.</p>
      )}
      <div className="dm-row">
        <Control disabled={update.checking} onClick={() => void dispatch("check_update")}>
          {update.checking ? "Checking GitHub…" : "Check for updates"}
        </Control>
      </div>
      <ToggleField label="Check on open" checked={state.settings.auto_check_updates} disabled={state.active}
        onChange={(auto_check_updates) => void dispatch("settings", { auto_check_updates })} />
    </section>
  );
}
