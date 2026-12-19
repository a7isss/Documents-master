// الكاتب — provider setup widget (used by onboarding and Settings):
// pick provider → paste key (link + «؟» guide) → automatic check and model choice.
import { invoke } from "@tauri-apps/api/core";
import { openUrl } from "@tauri-apps/plugin-opener";
import { load, save, Settings, Provider } from "./settings";
import { PROVIDERS, TIER_LABEL, providerDef, ProviderDef, pickerLabel } from "./providers";

const esc = (v: string) =>
  v.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

type CheckResult = { ok: boolean; model?: string; models?: string[]; tools?: boolean; warning?: string; error?: string };

function entryFor(s: Settings, def: ProviderDef): Provider {
  let e = s.providers.find(p => p.id === def.id);
  if (!e) {
    e = { id: def.id, name: def.name, baseUrl: def.baseUrl, apiKey: "", model: "", active: false };
    s.providers.push(e);
  }
  return e;
}

function activate(s: Settings, e: Provider) {
  s.providers.forEach(p => { p.active = p === e; });
}

/** Re-check the active provider in the background when it has a key but was never verified
 *  (e.g. settings migrated from 0.1.x with a model the provider has since retired). */
export async function ensureVerified(): Promise<{ ok: boolean; error?: string }> {
  const s = await load();
  const e = s.providers.find(p => p.active);
  if (!e || e.verified) return { ok: true };
  const def = providerDef(e.id);
  if (def.needsKey && !e.apiKey.trim()) return { ok: true };
  try {
    const r = await invoke<CheckResult>("check_provider", {
      baseUrl: e.baseUrl || def.baseUrl, apiKey: e.apiKey.trim(), prefer: def.prefer, current: e.modelManual ? e.model : "",
    });
    if (r.ok && r.model) {
      e.model = r.model; e.models = (r.models ?? []).slice(0, 60); e.verified = true;
      await save(s);
      return { ok: true };
    }
    return { ok: false, error: r.error };
  } catch (err) {
    return { ok: false, error: String(err) };
  }
}

export async function renderProviderSetup(host: HTMLElement, onReady?: () => void) {
  const s = await load();
  let e = s.providers.find(p => p.active) ?? entryFor(s, PROVIDERS[0]);
  let def = providerDef(e.id);
  activate(s, e);

  // flat list in recommended order: Groq (default), DeepSeek, Qwen, then the rest
  const groups = PROVIDERS.map(p => `<option value="${p.id}">${esc(pickerLabel(p))}</option>`).join("");

  host.innerHTML = `
    <div class="prov">
      <label for="prov-pick">١. اختر المزود</label>
      <select id="prov-pick">${groups}</select>
      <p class="prov-blurb"></p>
      <div class="prov-url-row" hidden>
        <label for="prov-url">عنوان الخدمة (Base URL)</label>
        <input id="prov-url" dir="ltr" placeholder="https://…/v1"/>
      </div>
      <div class="prov-key-block">
        <label for="prov-key">٢. الصق مفتاح API
          <button type="button" class="help-btn" title="كيف أحصل على المفتاح؟" aria-label="كيف أحصل على المفتاح؟">؟</button>
        </label>
        <div class="key-row">
          <input id="prov-key" type="password" dir="ltr" autocomplete="off" spellcheck="false"/>
          <button type="button" class="eye" title="إظهار/إخفاء المفتاح">👁</button>
          <button type="button" class="get-key"></button>
        </div>
        <p class="hint">يُحفظ المفتاح على جهازك فقط، ولا يُرسل إلا إلى المزود الذي اخترته.</p>
      </div>
      <div class="guide" hidden></div>
      <button type="button" class="primary check">٣. تحقق وابدأ</button>
      <div class="prov-status" aria-live="polite"></div>
      <details class="prov-adv">
        <summary>متقدم: اختيار الموديل يدويًا</summary>
        <label for="prov-model">الموديل (يُختار تلقائيًا بعد التحقق)</label>
        <select id="prov-model"></select>
      </details>
    </div>`;

  const $ = <T extends HTMLElement>(sel: string) => host.querySelector(sel) as T;
  const pick = $<HTMLSelectElement>("#prov-pick");
  const keyIn = $<HTMLInputElement>("#prov-key");
  const urlIn = $<HTMLInputElement>("#prov-url");
  const status = $<HTMLDivElement>(".prov-status");
  const modelSel = $<HTMLSelectElement>("#prov-model");
  const guide = $<HTMLDivElement>(".guide");
  const getKey = $<HTMLButtonElement>(".get-key");

  const setStatus = (cls: "ok" | "err" | "busy" | "", html: string) => {
    status.className = "prov-status " + cls;
    status.innerHTML = html;
  };

  const fillModels = () => {
    const list = e.models?.length ? e.models : (e.model ? [e.model] : []);
    modelSel.innerHTML = list.length
      ? list.map(m => `<option value="${esc(m)}" ${m === e.model ? "selected" : ""}>${esc(m)}</option>`).join("")
      : `<option value="">— تحقق من المفتاح أولًا —</option>`;
  };

  const paint = () => {
    pick.value = def.id;
    $<HTMLParagraphElement>(".prov-blurb").innerHTML =
      `<span class="badge ${def.tier}">${TIER_LABEL[def.tier]}</span> ${esc(def.blurb)}`;
    $<HTMLDivElement>(".prov-url-row").hidden = def.id !== "custom" && def.id !== "ollama";
    urlIn.value = e.baseUrl || def.baseUrl;
    $<HTMLDivElement>(".prov-key-block").hidden = !def.needsKey;
    keyIn.value = e.apiKey;
    keyIn.placeholder = def.keyPrefix ? `يبدأ بـ ${def.keyPrefix}…` : "المفتاح";
    getKey.hidden = !def.keyUrl;
    getKey.textContent = def.id === "ollama" ? "تنزيل Ollama ↗" : "احصل على مفتاحك ↗";
    guide.innerHTML = `<h3>كيف أبدأ مع ${esc(def.name)}؟</h3>
      <ol>${def.steps.map(x => `<li>${esc(x)}</li>`).join("")}</ol>
      ${def.notes.length ? `<ul class="notes">${def.notes.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${def.keyUrl ? `<p class="link-line"><button type="button" class="guide-open">${def.id === "ollama" ? "تنزيل Ollama ↗" : "افتح صفحة المفاتيح ↗"}</button>
        <span dir="ltr">${esc(def.keyUrl)}</span></p>` : ""}`;
    guide.querySelector(".guide-open")?.addEventListener("click", () => openUrl(def.keyUrl));
    // open the guide by default until this provider has been verified once
    guide.hidden = !!e.verified;
    if (def.id === "ollama") guide.hidden = false;
    fillModels();
    if (e.verified && e.model) setStatus("ok", `✓ متصل — الموديل: <b dir="ltr">${esc(e.model)}</b>`);
    else setStatus("", "");
  };

  const check = async () => {
    e.baseUrl = (def.id === "custom" || def.id === "ollama" ? urlIn.value.trim() : def.baseUrl);
    e.apiKey = keyIn.value.trim();
    if (def.needsKey && !e.apiKey) { setStatus("err", "الصق المفتاح أولًا — اضغط «؟» لمعرفة طريقة الحصول عليه."); return; }
    if (!e.baseUrl) { setStatus("err", "اكتب عنوان الخدمة أولًا."); return; }
    setStatus("busy", "⏳ نتحقق من المفتاح ونختار أفضل موديل…");
    const btn = $<HTMLButtonElement>(".check"); btn.disabled = true;
    try {
      const r = await invoke<CheckResult>("check_provider", {
        baseUrl: e.baseUrl, apiKey: e.apiKey, prefer: def.prefer, current: e.modelManual ? e.model : "",
      });
      if (r.ok && r.model) {
        e.model = r.model;
        e.models = (r.models ?? []).slice(0, 60);
        e.verified = true;
        activate(s, e);
        await save(s);
        fillModels();
        setStatus(r.tools ? "ok" : "err",
          `${r.tools ? "✓ متصل وجاهز" : "⚠ متصل"} — الموديل: <b dir="ltr">${esc(r.model)}</b>` +
          (r.warning ? `<br>${esc(r.warning)}` : ""));
        guide.hidden = true;
        onReady?.();
      } else {
        e.verified = false;
        await save(s);
        setStatus("err", "✗ " + esc(r.error ?? "تعذّر التحقق"));
      }
    } catch (err) {
      setStatus("err", "✗ " + esc(String(err)));
    } finally {
      btn.disabled = false;
    }
  };

  pick.addEventListener("change", async () => {
    def = providerDef(pick.value);
    e = entryFor(s, def);
    activate(s, e);
    await save(s);
    paint();
  });
  $<HTMLButtonElement>(".help-btn").addEventListener("click", () => { guide.hidden = !guide.hidden; });
  $<HTMLButtonElement>(".eye").addEventListener("click", () => { keyIn.type = keyIn.type === "password" ? "text" : "password"; });
  getKey.addEventListener("click", () => { if (def.keyUrl) openUrl(def.keyUrl); });
  $<HTMLButtonElement>(".check").addEventListener("click", check);
  // pasting a key checks it right away
  keyIn.addEventListener("paste", () => setTimeout(() => { if (keyIn.value.trim().length > 15) check(); }, 50));
  keyIn.addEventListener("change", async () => { e.apiKey = keyIn.value.trim(); e.verified = false; await save(s); });
  urlIn.addEventListener("change", async () => { e.baseUrl = urlIn.value.trim(); e.verified = false; await save(s); });
  modelSel.addEventListener("change", async () => {
    if (!modelSel.value) return;
    e.model = modelSel.value; e.modelManual = true;
    await save(s);
    setStatus("ok", `✓ سنستخدم الموديل <b dir="ltr">${esc(e.model)}</b> (اختيار يدوي)`);
  });

  paint();
}
