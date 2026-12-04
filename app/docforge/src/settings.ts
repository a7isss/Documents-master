// الكاتب — settings: providers, folders, defaults. Persisted locally via Tauri store.
import { invoke } from "@tauri-apps/api/core";

export type Settings = {
  providers: { name: string; baseUrl: string; apiKey: string; model: string; active: boolean }[];
  folders: { input: string; output: string; templates: string; watch: boolean };
  defaults: { language: "ar" | "en"; outputFormat: "docx" | "pdf" | "xlsx" | "pptx"; autoValidate: boolean; showPathsLtr: boolean };
};

const DEFAULTS: Settings = {
  providers: [
    { name: "Groq", baseUrl: "https://api.groq.com/openai/v1", apiKey: "", model: "llama-3.3-70b-versatile", active: true },
  ],
  folders: { input: "", output: "", templates: "", watch: false },
  defaults: { language: "ar", outputFormat: "docx", autoValidate: true, showPathsLtr: true },
};

const KEY = "alkatib.settings.v1";

export async function load(): Promise<Settings> {
  try {
    const raw = await invoke<string | null>("load_settings", { key: KEY });
    if (!raw) return DEFAULTS;
    return { ...DEFAULTS, ...JSON.parse(raw) };
  } catch {
    return DEFAULTS;
  }
}

export async function save(s: Settings): Promise<void> {
  await invoke("save_settings", { key: KEY, value: JSON.stringify(s) });
}
