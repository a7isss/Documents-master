// الكاتب — main logic: sessions, onboarding, pipeline dispatch.
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { load, save, addSession, hasKey, Settings, DEFAULTS, activeProvider, providerReady } from "./settings";
import { renderProviderSetup, ensureVerified } from "./provider-setup";
import { renderSettings } from "./settings-ui";
import { renderSamplePane } from "./samples-pane";

const $ = (id: string) => document.getElementById(id) as HTMLInputElement | HTMLButtonElement | HTMLSelectElement;
const esc = (v: unknown) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
let SETTINGS: Settings = structuredClone(DEFAULTS);
const KIND_AR: Record<string, string> = { edit: "تحرير", create: "إنشاء", bootstrap: "تجهيز النمط", stamp: "ختم" };
const kindLabel = (k: string) => KIND_AR[k] ?? k;

const out = (msg: string, cls = "line") => {
  const el = document.createElement("div");
  el.className = cls;
  el.textContent = msg;
  el.setAttribute("dir", "auto");
  $("transcript").appendChild(el);
};

async function renderSessions() {
  const box = document.getElementById("sessions")!;
  box.innerHTML = "";
  if (!SETTINGS.sessions.length) {
    box.innerHTML = `<div class="session-item"><span class="d">لا جلسات بعد — ابدأ أول مهمة</span></div>`;
    return;
  }
  for (const s of SETTINGS.sessions) {
    const el = document.createElement("button");
    el.className = "session-item";
    const badge = s.ok ? "✅" : "⚠️";
    const title = s.task === s.kind ? kindLabel(s.kind) : s.task;  // bootstrap sessions have no task text
    el.innerHTML = `<span class="t">${badge} ${esc(title.slice(0, 40))}</span><span class="d">${esc(s.date)} · ${esc(kindLabel(s.kind))}</span>`;
    el.addEventListener("click", () => {
      out(`— ${s.date} —`);
      out(s.task);
      out(s.ok ? "أكتملت." : "لم تكتمل.");
      out("📁 " + s.folder, "path-line");
      s.files.forEach(f => out("   • " + f));
    });
    box.appendChild(el);
  }
}

async function firstRunCheck(): Promise<Settings> {
  SETTINGS = await load();
  ensureVerified();  // silent background re-check after upgrades
  if (!SETTINGS.onboarded && !hasKey(SETTINGS)) {
    $("onboard").hidden = false;
    await renderProviderSetup($("onboard-provider"), () => { $("onboard-key").hidden = false; });
  }
  return SETTINGS;
}

$("onboard-key").addEventListener("click", async () => {
  const st = await load();
  st.onboarded = true;
  await save(st);
  SETTINGS = st;
  $("onboard").hidden = true;
  $("onboard-provider").innerHTML = "";
});
$("onboard-skip").addEventListener("click", async () => {
  const st = await load();
  st.onboarded = true;
  await save(st);
  SETTINGS = st;
  $("onboard").hidden = true;
  $("onboard-provider").innerHTML = "";
});

async function pickFolder(which: "input" | "output") {
  const title = which === "input" ? "اختر مجلد الملفات" : "اختر مجلد الحفظ";
  const p = await invoke<string | null>("pick_folder", { title });
  if (p) { $(`${which}-folder`).value = p; const st = await load(); st.folders[which] = p; await save(st); }
}

async function runJob() {
  const input = ($("input-folder") as HTMLInputElement).value;
  const output = ($("output-folder") as HTMLInputElement).value;
  const task = ($("task") as HTMLSelectElement).value;
  const taskText = ($("task-text") as unknown as HTMLTextAreaElement).value.trim();
  const stampText = ($("stamp-text") as HTMLInputElement).value.trim();

  if (task !== "bootstrap" && !taskText && task !== "stamp") {
    out("اوصف المطلوب في خانة الوصف أولًا."); return;
  }
  if (task === "stamp") {
    if (!stampText) { out("اكتب نص الختم أولًا."); return; }
    // the confirmation dialog is enforced SERVER-SIDE in run_job — cannot be skipped
  }
  if (!input || !output) { out("الرجاء اختيار مجلد الملفات ومجلد الحفظ."); return; }

  SETTINGS = await load();
  if (task !== "bootstrap" && !activeProvider(SETTINGS).verified && activeProvider(SETTINGS).apiKey.trim()) {
    out("نتحقق من المفتاح ونختار الموديل المناسب…", "step");
    const v = await ensureVerified();
    if (!v.ok) { out("تعذّر التحقق من المزود: " + (v.error ?? "") + " — افتح «الإعدادات» واضغط «تحقق وابدأ»."); return; }
    SETTINGS = await load();
  }
  const prov = activeProvider(SETTINGS);
  if (task !== "bootstrap" && !providerReady(prov)) {
    out("لم يُضبط مزود الذكاء الاصطناعي بعد — افتح «الإعدادات»، اختر المزود، والصق المفتاح."); return;
  }

  $("run").disabled = true;
  out("جارٍ العمل…");
  const step = (m: string) => out(m, "step");
  // live progress streamed from the core (role start, tool calls, verdicts)
  const unlisten = await listen<ProgressEvent>("forge-progress", e => {
    const line = describeProgress(e.payload);
    if (line) step(line);
  });
  try {
    const res = await invoke<any>("run_job", {
      inputFolder: input, outputFolder: output, task,
      taskText: task === "stamp" ? stampText : taskText,
      baseUrl: prov.baseUrl, model: prov.model, apiKey: prov.apiKey.trim(),
    });
    out((res.ok === false ? "⚠️ " : "✅ ") + res.message);
    out("📁 " + res.folder, "path-line");
    (res.files ?? []).forEach((f: string) => out("   • " + f));
    if (res.raw?.review) out("ملاحظات المراجع: " + res.raw.review);
    if (res.profile) await renderSamplePane(document.getElementById("transcript")!, res.profile);
    SETTINGS = await addSession({
      id: crypto.randomUUID(), date: new Date().toLocaleString("ar"),
      task: task === "stamp" ? `ختم: ${stampText}` : taskText || task,
      kind: task, folder: res.folder, files: res.files ?? [], ok: res.ok !== false,
    });
    await renderSessions();
  } catch (e) {
    out("❌ " + String(e));
  } finally {
    unlisten();
    $("run").disabled = false;
  }
}

type ProgressEvent = { type: string; role?: string; name?: string; tool?: string; target?: string;
  error?: string; approved?: boolean | null; round?: number; copied?: number; kept?: number; finished?: boolean;
  skills?: string[]; seconds?: number };

const ROLE_ICON: Record<string, string> = { planner: "🧠", writer: "🛠️", reviewer: "🔍" };
const ROLE_NAME: Record<string, string> = { planner: "المخطط", writer: "الكاتب", reviewer: "المراجع" };
const TOOL_VERB: Record<string, string> = {
  read: "يقرأ", search: "يبحث في", outline: "يفحص بنية", patch: "يعدّل",
  validate: "يتحقق من", manifest: "يُعدّ بيان المخرجات", bootstrap: "يستخرج النمط من", verdict: "يُصدر حكمه",
  skill: "يقرأ مهارة", rtl_audit: "يفحص اتجاه النص في", rtl_repair: "يصلح اتجاه النص في", hijri: "يحوّل التاريخ",
};
const baseName = (p?: string) => (p ?? "").split(/[\\/]/).pop() ?? "";

function describeProgress(e: ProgressEvent): string | null {
  const who = ROLE_NAME[e.role ?? ""] ?? e.name ?? "";
  switch (e.type) {
    case "workspace": return `📂 نُسخت ${e.copied ?? 0} ملفات إلى مجلد الحفظ — لن تُعدَّل ملفاتك الأصلية.`;
    case "skills": return `   📚 ${who} فعّل المهارات: ${(e.skills ?? []).join("، ")}`;
    case "rate_wait": return `   ⏳ وصلنا حد الاستخدام المجاني بالدقيقة — ننتظر ${e.seconds ?? ""} ثانية ثم نكمل تلقائيًا…`;
    case "role_start": return `${ROLE_ICON[e.role ?? ""] ?? "•"} ${who} بدأ العمل…`;
    case "tool": return `   ${who} ${TOOL_VERB[e.tool ?? ""] ?? e.tool} ${baseName(e.target)}`.trimEnd();
    case "tool_error": return `   ⚠️ ${who}: ${e.error ?? "فشلت الأداة"}`;
    case "verdict": return e.approved === true ? "✅ المراجع اعتمد النتيجة."
      : e.approved === false ? `↩️ المراجع طلب تصحيحًا (الجولة ${e.round}).` : "❔ لم يُصدر المراجع حكمًا واضحًا.";
    default: return null;
  }
}

function updateTaskFields() {
  const t = ($("task") as HTMLSelectElement).value;
  ($("wrap-stamp-text") as HTMLElement).style.display = t === "stamp" ? "" : "none";
}

$("pick-input").addEventListener("click", () => pickFolder("input"));
$("pick-output").addEventListener("click", () => pickFolder("output"));
$("run").addEventListener("click", runJob);
$("task").addEventListener("change", updateTaskFields);
$("new-session").addEventListener("click", () => { $("transcript").innerHTML = ""; $("task-text").value = ""; });

// sidebar footer navigation
function switchTab(t: "work" | "settings") {
  const work = document.getElementById("page-work")!;
  const set = document.getElementById("page-settings")!;
  const on = t === "work";
  work.hidden = !on; set.hidden = on;
  if (!on) renderSettings(set);
}
document.getElementById("tab-settings")!.addEventListener("click", () => switchTab("settings"));
document.getElementById("tab-work")!.addEventListener("click", () => switchTab("work"));

(async () => {
  const st = await firstRunCheck();
  if (st.folders.input) ($("input-folder") as HTMLInputElement).value = st.folders.input;
  if (st.folders.output) ($("output-folder") as HTMLInputElement).value = st.folders.output;
  await renderSessions();
})();
