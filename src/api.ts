import { callable } from "@decky/api";

export type Provider = "codex" | "gemini" | "compatible";
export type Settings = {
  provider: Provider;
  mode: "ask" | "assist" | "custom";
  share_game: boolean;
  auto_check_updates: boolean;
  gemini_model: string;
  compatible_model: string;
  compatible_url: string;
  trusted_dirs: string[];
  tool_rules: Record<string, "ask" | "deny">;
};

export type Message = {
  role: "user" | "assistant";
  text: string;
  provider?: Provider;
  status?: "streaming" | "done" | "stopped" | "error";
};

export type Approval = { id: string; tool: string; details: string };
type Game = { name: string | null; app_id: string };
type Activity = { tool: string; status: string };

export type Snapshot = {
  revision: number;
  settings: Settings;
  provider_keys: Provider[];
  conversations: { id: string; title: string }[];
  chat: { id: string; title: string; messages: Message[] };
  active: boolean;
  approval: Approval | null;
  error: string | null;
  activity: Activity[];
  history: { time: number; tool: string; outcome: string; detail?: string | null }[];
  game: Game[];
  tool_names: string[];
  data_path: string;
  updates: {
    installed: string | null;
    available: string | null;
    url: string | null;
    checking: boolean;
    checked_at: number | null;
    error: string | null;
  };
  codex: {
    installed: boolean;
    setting_up: boolean;
    version: string;
    account: string | null;
    login: { id: string; url: string; code: string } | null;
    login_error: string | null;
    usage: { usedPercent?: number; windowDurationMins?: number; resetsAt?: number }[] | null;
    progress: number | null;
  };
  voice: {
    available: boolean;
    state: "idle" | "recording" | "transcribing";
    level: number;
    draft: { id: string; text: string } | null;
    error: string | null;
    setup_progress: number | null;
    setup_error: string | null;
  };
};

export type Dispatch = (action: string, args?: Record<string, unknown>) => Promise<boolean>;
export const getState = callable<[], Snapshot>("get_state");
export const command = callable<[string, Record<string, unknown>], { state?: Snapshot; error?: string }>("command");
export const providerLabels: Record<Provider, string> = {
  codex: "Codex",
  gemini: "Gemini",
  compatible: "OpenAI-compatible",
};

const toolLabels: Record<string, string> = {
  device_status: "Device status", running_games: "Running games", steam_library: "Steam library",
  flatpak_apps: "Flatpak applications", decky_plugins: "Decky plugins", find_processes: "Find processes",
  file_locations: "File locations", prism_instances: "Prism instances", list_files: "List files",
  read_game_file: "Share game file", find_large_files: "Find large files", edit_game_config: "Edit game configuration",
  modrinth_versions: "Look up Modrinth releases", modrinth_install: "Install Modrinth mod",
};
export const toolLabel = (name: string) => toolLabels[name] ?? name;
