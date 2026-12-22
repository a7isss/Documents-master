// الكاتب — main logic: sessions, onboarding, pipeline dispatch.
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { load, save, addSession, hasKey, Settings, DEFAULTS, activeProvider, providerReady, skillOverrides } from "./settings";
import { renderProviderSetup, ensureVerified } from "./provider-setup";
import { renderSettings } from "./settings-ui";
import { initApps } from "./apps";
import { renderSkillsPage } from "./skills-ui";
import { renderSamplePane } from "./samples-pane";
import { portableBanner } from "./portable";

const $ = (id: string) => document.getElementById(id) as HTMLInputElement | HTMLButtonElement | HTMLSelectElement;
const esc = (v: unknown) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
let SETTINGS: Settings = structuredClone(DEFAULTS);
const KIND_AR: Record<string, string> = { edit: "تحرير", create: "إنشاء", bootstrap: "تجهيز النمط", stamp: "ختم" };
const kindLabel = (k: string) => KIND_AR[k] ?? k;

const transcriptEl = () => $("transcript") as unknown as HTMLElement;

const clearEmpty = () => {
  const empty = transcriptEl().querySelector(".empty-chat");
  if (empty) empty.remove();
};

const addLine = (msg: string, cls = "line") => {
  clearEmpty();
  const el = document.createElement("div");
  el.className = cls;
  el.textContent = msg;
  el.setAttribute("dir", "auto");
  transcriptEl().appendChild(el);
  transcriptEl().scrollTop = transcriptEl().scrollHeight;
  return el;
};

const out = (msg: string, cls = "line") => { addLine(msg, cls); };

let statusEl: HTMLDivElement | null = null;
const setStatus = (msg: string) => {
  clearEmpty();
  if (!statusEl || !statusEl.isConnected) {
    transcriptEl().querySelectorAll(".status-live").forEach(n => n.remove());
    statusEl = document.createElement("div");
    statusEl.className = "status-live";
    statusEl.setAttribute("dir", "auto");
    transcriptEl().appendChild(statusEl);
  }
  statusEl.textContent = msg;
  transcriptEl().scrollTop = transcriptEl().scrollHeight;
};
const clearStatus = () => {
  if (statusEl?.isConnected) statusEl.remove();
  transcriptEl().querySelectorAll(".status-live").forEach(n => n.remove());
  statusEl = null;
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
      out(s.ok ? "اكتملت." : "لم تكتمل.");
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
  if (p) {
    $(`${which}-folder`).value = p;
    const st = await load(); st.folders[which] = p; await save(st);
    if (which === "output") {
      const hint = document.getElementById("output-hint"); if (hint) hint.textContent = "الحفظ: " + p;
    }
  }
}

async function runJob() {
  const input = ($("input-folder") as HTMLInputElement).value.trim();
  let output = ($("output-folder") as HTMLInputElement).value.trim();
  const task = ($("task") as HTMLSelectElement).value;
  const taskEl = $("task-text") as unknown as HTMLTextAreaElement;
  const taskText = taskEl.value.trim();
  const stampText = ($("stamp-text") as HTMLInputElement).value.trim();

  if (task === "stamp") {
    if (!stampText) { out("اكتب نص الختم أولاً."); return; }
    if (!input) { out("اختر مجلد ملفات PDF للختم."); return; }
    // the confirmation dialog is enforced SERVER-SIDE in run_job → cannot be skipped
  } else if (task === "bootstrap") {
    if (!input) { out("اختر مجلد الملفات لتعلّم الأسلوب منه."); return; }
  } else if (!taskText) {
    out("اكتب طلبك أولاً."); return;
  }

  if (!output) {
    output = await invoke<string>("default_output_folder");
    ($("output-folder") as HTMLInputElement).value = output;
    const st = await load(); st.folders.output = output; await save(st);
  }

  SETTINGS = await load();
  const needsAi = task !== "bootstrap" && task !== "stamp";
  if (needsAi && !activeProvider(SETTINGS).verified && activeProvider(SETTINGS).apiKey.trim()) {
    out("نتحقق من المفتاح ونختار الموديل المناسب…", "step");
    const v = await ensureVerified();
    if (!v.ok) { out("تعذّر التحقق من المزود: " + (v.error ?? "") + " — افتح «الإعدادات» واضغط «تحقق وابدأ»."); return; }
    SETTINGS = await load();
  }
  const prov = activeProvider(SETTINGS);
  if (needsAi && !providerReady(prov)) {
    out("لم يُضبط مزود الذكاء الاصطناعي بعد — افتح «الإعدادات»، اختر المزود، والصق المفتاح."); return;
  }

  $("run").disabled = true;
  if (task !== "bootstrap" && task !== "stamp") {
    taskEl.value = "";
  }
  out(taskText || (task === "bootstrap" ? "تعلّم أسلوب المؤسسة" : "مهمة جديدة"), "user-msg");
  setStatus("جارٍ العمل…");
  // live progress streamed from the core (role start, tool calls, verdicts)
  const unlisten = await listen<ProgressEvent>("forge-progress", e => {
    const line = describeProgress(e.payload);
    if (line) setStatus(line);
  });
  try {
    const res = await invoke<any>("run_job", {
      inputFolder: input, outputFolder: output, task,
      taskText: task === "stamp" ? stampText : taskText,
      baseUrl: prov.baseUrl, model: prov.model, apiKey: prov.apiKey.trim(),
      disabledSkills: skillOverrides(SETTINGS),
    });
    clearStatus();
    const isChat = Boolean(res.raw?.conversational);
    if (isChat) {
      addLine(res.raw?.reply || res.message, "bot-msg");
    } else {
      addLine((res.ok === false ? "⚠️ " : "✅ ") + res.message, res.ok === false ? "line warn" : "line ok");
      if (res.files?.length || task === "bootstrap" || task === "stamp") {
        addLine("📁 " + res.folder, "path-line");
        (res.files ?? []).forEach((f: string) => addLine("   • " + f, "line file"));
      }
      if (res.raw?.draft && !res.files?.length && res.ok !== false) {
        addLine(res.raw.draft, "bot-msg");
      }
      if (res.raw?.review && res.ok === false) addLine("ملاحظات المراجع: " + res.raw.review, "line mutedline");
    }
    if (res.profile) await renderSamplePane(transcriptEl(), res.profile);
    if (!isChat) {
      SETTINGS = await addSession({
        id: crypto.randomUUID(), date: new Date().toLocaleString("ar"),
        task: task === "stamp" ? `ختم: ${stampText}` : taskText || task,
        kind: task, folder: res.folder, files: res.files ?? [], ok: res.ok !== false,
      });
      await renderSessions();
    }
  } catch (e) {
    clearStatus();
    addLine("❌ " + String(e), "line err");
  } finally {
    clearStatus();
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
    case "workspace": return `📂 نُسخت ${e.copied ?? 0} ملفات إلى مجلد العمل…`;
    case "skills": return `${who}: فعّل مهارات ${ (e.skills ?? []).join("، ") }`;
    case "rate_wait": return `⏳ انتظار ${e.seconds ?? ""}ث بسبب حد الاستخدام…`;
    case "role_start": return `${ROLE_ICON[e.role ?? ""] ?? "•"} ${who} يعمل…`;
    case "tool": {
      const target = baseName(e.target);
      const verb = TOOL_VERB[e.tool ?? ""] ?? e.tool ?? "يعمل";
      return target ? `${who}: ${verb} ${target}` : `${who}: ${verb}…`;
    }
    case "tool_error": return `⚠️ ${who}: ${e.error ?? "خلل بسيط"}`;
    case "verdict": return e.approved === true ? "✅ المراجع اعتمد النتيجة."
      : e.approved === false ? `🔁 المراجع طلب تعديلات (جولة ${e.round})…` : "⏸ المراجع لم يصدر حكمًا واضحًا.";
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
document.getElementById("toggle-options")!.addEventListener("click", () => {
  const d = document.getElementById("options") as HTMLDetailsElement;
  d.open = !d.open;
});
($("task-text") as unknown as HTMLTextAreaElement).addEventListener("keydown", (e: KeyboardEvent) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!$("run").disabled) runJob();
  }
});
$("new-session").addEventListener("click", () => {
  $("transcript").innerHTML = `<div class="empty-chat"><h1>بمَ نخدمك اليوم؟</h1><p>اكتب طلبك بشكل طبيعي. إن احتجت ملفات موجودة أو مجلد حفظ محدد، افتح الخيارات.</p></div>`;
  $("task-text").value = "";
  statusEl = null;
});

// sidebar footer navigation
let currentTab: "work" | "skills" | "settings" | "apps" = "work";
function switchTab(t: "work" | "skills" | "settings" | "apps") {
  currentTab = t;
  document.getElementById("page-apps")!.hidden = t !== "apps";
  document.getElementById("tab-apps")!.classList.toggle("active", t === "apps");
  const work = document.getElementById("page-work")!;
  const skills = document.getElementById("page-skills")!;
  const set = document.getElementById("page-settings")!;
  work.hidden = t !== "work";
  skills.hidden = t !== "skills";
  set.hidden = t !== "settings";
  document.getElementById("tab-work")!.classList.toggle("active", t === "work");
  document.getElementById("tab-skills")!.classList.toggle("active", t === "skills");
  document.getElementById("tab-settings")!.classList.toggle("active", t === "settings");
  if (t === "skills") renderSkillsPage(skills, () => switchTab("work"));
  if (t === "settings") renderSettings(set, () => switchTab("work"));
}
void initApps(() => switchTab("apps"));
document.getElementById("tab-settings")!.addEventListener("click", () => switchTab("settings"));
document.getElementById("tab-skills")!.addEventListener("click", () => switchTab("skills"));
document.getElementById("tab-work")!.addEventListener("click", () => switchTab("work"));
document.getElementById("tab-work")!.classList.add("active");
document.addEventListener("keydown", (e: KeyboardEvent) => {
  if (e.key === "Escape" && currentTab !== "work") {
    switchTab("work");
  }
});

(async () => {
  const st = await firstRunCheck();
  if (st.folders.input) ($("input-folder") as HTMLInputElement).value = st.folders.input;
  if (st.folders.output) {
    ($("output-folder") as HTMLInputElement).value = st.folders.output;
  } else {
    try {
      const def = await invoke<string>("default_output_folder");
      ($("output-folder") as HTMLInputElement).value = def;
      st.folders.output = def; await save(st);
    } catch { /* keep empty; runJob will fill it */ }
  }
  const hint = document.getElementById("output-hint");
  if (hint) {
    const v = ($("output-folder") as HTMLInputElement).value;
    hint.textContent = v ? "الحفظ: " + v : "";
  }
  await renderSessions();
  portableBanner($("portable-banner"));
})();
