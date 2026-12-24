// الكاتب — settings persistence (providers, folders, sessions, onboarding flag).
import { invoke } from "@tauri-apps/api/core";
import { guessId, providerDef } from "./providers";

export type Session = {
  id: string;
  date: string;
  task: string;       // what the user asked
  kind: string;       // bootstrap/create/edit/stamp
  folder: string;
  files: string[];
  ok: boolean;
  input?: string;
  turns?: {prompt: string; reply: string; files: string[]; folder: string}[];
  profile?: string;
};

export type Provider = {
  id?: string;            // catalog id (providers.ts); missing in 0.1.x settings
  name: string; baseUrl: string; apiKey: string; model: string; active: boolean;
  models?: string[];      // models offered by the last successful check
  verified?: boolean;     // last check passed
  modelManual?: boolean;  // user picked the model under «متقدم»
};

export type Settings = {
  onboarded: boolean;
  portablePrompted?: boolean;  // portable build: shortcut offer answered
  providers: Provider[];
  folders: { input: string; output: string; templates: string };
  defaults: { language: "ar" | "en"; outputFormat: "docx" | "pdf" | "xlsx" | "pptx"; autoValidate: boolean };
  skills: { disabled: string[]; enabled?: string[] };
  sessions: Session[];
};

export const DEFAULTS: Settings = {
  onboarded: false,
  providers: [
    { id: "groq", name: "Groq", baseUrl: "https://api.groq.com/openai/v1", apiKey: "", model: "", active: true },
  ],
  folders: { input: "", output: "", templates: "" },
  defaults: { language: "ar", outputFormat: "docx", autoValidate: true },
  skills: { disabled: [], enabled: [] },
  sessions: [],
};

const KEY = "alkatib.settings.v1";

export async function load(): Promise<Settings> {
  try {
    const raw = await invoke<string | null>("load_settings", { key: KEY });
    if (!raw) return structuredClone(DEFAULTS);
    const s: Settings = { ...structuredClone(DEFAULTS), ...JSON.parse(raw) };
    // migrate 0.1.x providers (no catalog id): keep key and model, attach the matching catalog entry
    // (models from 0.1.x may be retired, e.g. Groq llama-3.3-70b — leave unverified so the app re-checks)
    s.providers.forEach(p => { if (!p.id) { p.id = guessId(p.baseUrl); p.verified = false; } });
    if (!s.providers.length) s.providers = structuredClone(DEFAULTS.providers);
    if (!s.providers.some(p => p.active)) s.providers[0].active = true;
    if (!s.skills || !Array.isArray(s.skills.disabled)) s.skills = { disabled: [], enabled: [] };
    if (!Array.isArray(s.skills.enabled)) s.skills.enabled = [];
    return s;
  } catch (e) {
    throw new Error("تعذّر فتح الإعدادات المحمية. استخدم حساب Windows الأصلي. " + String(e));
  }
}

export async function save(s: Settings): Promise<void> {
  await invoke("save_settings", { key: KEY, value: JSON.stringify(s) });
}

export async function addSession(s: Session): Promise<Settings> {
  const st = await load();
  st.sessions = st.sessions.filter(item => item.id !== s.id);
  st.sessions.unshift(s);
  st.sessions = st.sessions.slice(0, 100);
  await save(st);
  return st;
}

export function activeProvider(s: Settings): Provider {
  return s.providers.find(p => p.active) ?? s.providers[0];
}

/** The active provider can run jobs: key present (or not needed) and a model chosen. */
export function providerReady(p: Provider | undefined): boolean {
  if (!p || !p.baseUrl || !p.model) return false;
  return !providerDef(p.id).needsKey || !!p.apiKey.trim();
}

export function hasKey(s: Settings): boolean {
  return providerReady(activeProvider(s));
}

/** Encode user skill overrides for the Python core ('name' = force off, '+name' = force on). */
export function skillOverrides(s: Settings): string[] {
  const dis = s.skills?.disabled ?? [];
  const ena = (s.skills?.enabled ?? []).map(n => `+${n}`);
  return [...dis, ...ena];
}
