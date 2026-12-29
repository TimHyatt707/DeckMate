export const styles = `
.deckmate {
  --dm-text: #eaf0fa;
  --dm-muted: #a5b4c8;
  --dm-line: #ffffff1c;
  --dm-blue: #7bc8ff;
  --dm-green: #7ee0b2;
  color: var(--dm-text);
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 100%;
  min-width: 0;
  height: var(--dm-panel-height, 63vh);
  min-height: 0;
  overflow: hidden;
  padding: 0 8px 3px;
  font-size: 14px;
  line-height: 1.45;
  box-sizing: border-box;
}
.deckmate *, .deckmate *::before, .deckmate *::after { box-sizing: border-box; }
.deckmate.dm-expanded { width: min(100%, 870px); margin: 0 auto; padding: 14px 18px; }
.dm-title { font-size: 21px; font-weight: 700; margin: 4px 0 2px; }
.dm-caption, .dm-muted { color: var(--dm-muted); font-size: 12px; margin: 0; }
.dm-header { padding: 0 0 4px; flex: 0 0 auto; }
.dm-status { display: flex; align-items: center; gap: 7px; font-weight: 650; }
.dm-light { width: 7px; height: 7px; border-radius: 50%; background: #f7c27b; flex: none; }
.dm-light.ready { background: var(--dm-green); }
.dm-game { margin-top: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dm-row { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 5px; margin: 5px 0; min-width: 0; }
.dm-row > * { min-width: 0; max-width: 100%; }
.deckmate .dm-button {
  color: var(--dm-text); background: #ffffff13; border: 1px solid var(--dm-line);
  min-height: 32px; border-radius: 5px; padding: 4px 5px !important;
  font: inherit; font-size: 12px; line-height: 1.25; font-weight: 650; text-align: center; cursor: pointer;
  overflow-wrap: anywhere; white-space: normal;
}
.dm-button:hover { background: #ffffff23; }
.dm-button:focus, .dm-button.gpfocus, .dm-transcript:focus { outline: 2px solid #b0dcff; outline-offset: 1px; }
.dm-button:disabled { opacity: .45; cursor: default; }
.dm-button.dm-primary { background: #286fa2; border-color: #71b6e54f; }
.dm-button.dm-primary:hover { background: #327eaf; }
.dm-button.dm-warning { color: #ffddaa; }
.dm-chat, .dm-subpage { display: flex; flex-direction: column; flex: 1; min-height: 0; min-width: 0; }
.dm-subpage { display: block; overflow-y: auto; overscroll-behavior: contain; padding: 0 2px 6px; }
.dm-chat > .dm-row, .dm-composer, .dm-scroll { flex: 0 0 auto; }
.dm-composer { min-width: 0; padding-top: 4px; }
.dm-composer input { width: 100%; max-width: 100%; min-width: 0; }
.dm-scroll .dm-button { min-height: 28px; }
.dm-update-mark { color: var(--dm-blue); }
.dm-transcript {
  flex: 1; min-height: 0; min-width: 0; overflow: auto; overscroll-behavior: contain;
  scrollbar-width: thin; scrollbar-color: #829eba #00000017;
  border: 1px solid var(--dm-line); border-radius: 7px; background: #0d121bb3; padding: 7px;
}
.dm-empty { min-height: 100%; display: grid; align-content: center; gap: 5px; padding: 8px; color: var(--dm-muted); }
.dm-empty strong { color: var(--dm-text); font-size: 16px; }
.dm-message { margin-bottom: 12px; padding: 9px 10px; border-radius: 6px; overflow-wrap: anywhere; }
.dm-message:last-child { margin-bottom: 0; }
.dm-message.dm-user { background: #263e58; margin-left: 14px; }
.dm-message.dm-assistant { background: #192434; margin-right: 10px; }
.dm-role { color: #a8c9e7; font-size: 11px; font-weight: 750; margin-bottom: 4px; }
.dm-message p { margin: 0 0 7px; white-space: pre-wrap; }
.dm-message p:last-child { margin-bottom: 0; }
.dm-message h1, .dm-message h2, .dm-message h3 { font-size: 1.12em; margin: 7px 0 4px; }
.dm-message ol, .dm-message ul { padding-left: 19px; margin: 4px 0 8px; }
.dm-message table { display: block; max-width: 100%; overflow: auto; border-collapse: collapse; }
.dm-message td, .dm-message th { padding: 4px; border: 1px solid #c2d3eb40; }
.dm-link { color: var(--dm-blue); text-decoration: underline; }
.dm-message code { color: #d1e7ff; background: #111923; padding: 1px 3px; }
.dm-message pre, .dm-approval pre {
  white-space: pre-wrap; overflow-wrap: anywhere; margin: 8px 0; padding: 7px;
  border-radius: 4px; background: #0e1724; color: #dee9f7; font-size: 12px;
}
.dm-message pre code { padding: 0; background: transparent; }
.dm-message .hljs-string, .dm-message .hljs-addition { color: #a5dc92; }
.dm-message .hljs-keyword, .dm-message .hljs-selector-tag { color: #ddb1ff; }
.dm-message .hljs-number, .dm-message .hljs-literal { color: #f4c279; }
.dm-message .hljs-comment { color: #98a8bf; }
.dm-message .hljs-deletion { color: #ff9b9b; }
.dm-divider { border-top: 1px solid var(--dm-line); margin: 12px 0; }
.dm-approval, .dm-card, .dm-error { border: 1px solid var(--dm-line); border-radius: 6px; padding: 10px; margin: 8px 0; }
.dm-card { background: #182536; }
.dm-approval { background: #352d23; border-color: #f3c88866; }
.dm-error { color: #ffcfb3; background: #4d2d24; max-height: 88px; flex: 0 0 auto; overflow: auto; }
.dm-code { font-size: 21px; letter-spacing: .12em; font-weight: 800; user-select: text; }
.dm-url, .dm-path { overflow-wrap: anywhere; user-select: text; }
.dm-section-title { font-weight: 650; margin: 12px 0 5px; }
.dm-activity { list-style: none; margin: 5px 0; padding: 0; }
.dm-activity li { display: flex; justify-content: space-between; gap: 8px; padding: 5px 0; border-bottom: 1px solid var(--dm-line); }
.dm-activity li span:last-child { color: var(--dm-muted); }
.dm-voice { color: var(--dm-green); display: flex; align-items: center; gap: 8px; }
.dm-voice progress { width: 58%; accent-color: var(--dm-green); }
`;
