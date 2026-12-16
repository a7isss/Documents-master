// الكاتب — settings persistence (providers, folders, sessions, onboarding flag).
import { invoke } from "@tauri-apps/api/core";

export type Session = {
  id: string;
  date: string;
  task: string;       // what the user asked
  kind: string;       // bootstrap/create/edit/stamp
  folder: string;
  files: string[];
  ok: boolean;
};

export type Settings = {
  onboarded: boolean;
  providers: { name: string; baseUrl: string; apiKey: string; model: string; active: boolean }[];
  folders: { input: string; output: string; templates: string };
  defaults: { language: "ar" | "en"; outputFormat: "docx" | "pdf" | "xlsx" | "pptx"; autoValidate: boolean };
  sessions: Session[];
};

export const DEFAULTS: Settings = {
  onboarded: false,
  providers: [
    { name: "Groq", baseUrl: "https://api.groq.com/openai/v1", apiKey: "", model: "llama-3.3-70b-versatile", active: true },
  ],
  folders: { input: "", output: "", templates: "" },
  defaults: { language: "ar", outputFormat: "docx", autoValidate: true },
  sessions: [],
};

const KEY = "alkatib.settings.v1";

export async function load(): Promise<Settings> {
  try {
    const raw = await invoke<string | null>("load_settings", { key: KEY });
    if (!raw) return structuredClone(DEFAULTS);
    return { ...structuredClone(DEFAULTS), ...JSON.parse(raw) };
  } catch {
    return structuredClone(DEFAULTS);
  }
}

export async function save(s: Settings): Promise<void> {
  await invoke("save_settings", { key: KEY, value: JSON.stringify(s) });
}

export async function addSession(s: Session): Promise<Settings> {
  const st = await load();
  st.sessions.unshift(s);
  st.sessions = st.sessions.slice(0, 100);
  await save(st);
  return st;
}

export function hasKey(s: Settings): boolean {
  return s.providers.some(p => p.active ? !!p.apiKey.trim() : false) || s.providers.some(p => !!p.apiKey.trim());
}
