import { localAction, localRequest, setAction, showLocal } from "./local";
// الكاتب — main logic: sessions, pipeline dispatch.
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { type Session, load, save, addSession, Settings, DEFAULTS, activeProvider, providerReady, skillOverrides } from "./settings";
import { ensureVerified } from "./provider-setup";
import { renderSettings } from "./settings-ui";
import { initApps } from "./apps";
import { renderSkillsPage } from "./skills-ui";
import { renderSamplePane } from "./samples-pane";
import { portableBanner } from "./portable";

const $ = (id: string) => document.getElementById(id) as HTMLInputElement | HTMLButtonElement | HTMLSelectElement;
const esc = (v: unknown) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
let SETTINGS: Settings = structuredClone(DEFAULTS);
const KIND_AR: Record<string, string> = { local: "محلي", edit: "تحرير", answer: "سؤال", draft: "مسودة", bootstrap: "تجهيز النمط", stamp: "ختم" };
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
    updateRecent();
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
      if (busy) return;
      reset();
      session = structuredClone(s);
      $("task").value = KIND_AR[s.kind] ? s.kind : "edit";
      $("input-folder").value = s.input ?? "";
      profile = s.profile ?? "";
      updateTaskFields();
      if (s.turns?.length) {
        for (const t of s.turns) {
          out(t.prompt, "user-msg");
          out(t.reply, "bot-msg");
          actions(t.files, t.folder);
        }
        return;
      }
      out(`— ${s.date} —`);
      out(s.task);
      out(s.ok ? "اكتملت." : "لم تكتمل.");
      out("📁 " + s.folder, "path-line");
      s.files.forEach(f => out("   • " + f));
    });
    box.appendChild(el);
  }
  updateRecent();
}

let busy = false;
let session: Session | undefined;
let profile = "";
const welcome = transcriptEl().innerHTML;

function reset() {
  if (busy) return;
  session = undefined;
  profile = "";
  transcriptEl().innerHTML = welcome;
  for (const id of ["input-folder","task-text","stamp-text"]) $(id).value = "";
  $("task").value = "local";
  setAction("command");
  updateRecent();
  statusEl = null;
  switchTab("work");
  updateTaskFields();
}

function selectInput(input: string) {
  if (input !== $("input-folder").value && session) {
    session = undefined;
    transcriptEl().innerHTML = welcome;
  }
  $("input-folder").value = input;
  updateRecent();
  updateTaskFields();
}

function updateRecent() {
  const button = document.getElementById("recent-task");
  if (button) button.hidden = !document.querySelector("#sessions button.session-item");
}

function actions(files: string[], folder: string, samples = false) {
  if (!folder) return;
  const row = addLine("", "composer-row");
  function button(title: string, fn: () => void) {
    const b = document.createElement("button");
    b.textContent = title;
    b.onclick = fn;
    row.append(b);
    return b;
  }
  const open = (path: string) => invoke("open_result", {path}).catch(e => out(String(e),"line err"));
  for (const file of files.filter(f => /\.(docx|xlsx|pptx|pdf)$/i.test(f))) {
    button("فتح النسخة · " + baseName(file), () => open(file));
    if ($("task").value === "local") {
      const word = /\.docx$/i.test(file);
      const use = button(samples ? (word ? "تجربة استبدال نص Word" : "تجربة تعديل خلية Excel")
        : "استخدام الملف · " + baseName(file), () => {
        if (busy) return;
        $("input-folder").value = file;
        $("task").value = "local";
        $("task-text").value = "";
        if (samples) setAction(word ? "replace" : "number", word ? "جدة" : "B2", word ? "الرياض" : "165000");
        else setAction(word ? "replace" : "number");
        updateTaskFields();
      });
      use.dataset.useFile = file;
      continue;
    }
    button("متابعة التعديل · " + baseName(file), () => {
      if (busy) return;
      $("task").value = /\.pdf$/i.test(file) ? "answer" : "edit";
      $("input-folder").value = file;
      updateTaskFields();
      $("task-text").focus();
    });
  }
  button("فتح المجلد", () => open(folder));
}

type Result = {
  ok: boolean; message: string; files: string[]; folder: string; profile?: unknown;
  raw?: {outcome?: string; review?: string; reply?: string;
         changes?: {file:string;location:string;before:string;after:string}[];
         metrics?: {seconds:number;calls:number;tokens:number;estimated:boolean;corrections:number}};
};

async function runJob(samples = false) {
  if (busy) return;
  busy = true;
  const controls = ["local-action","local-first","local-second","run","new-session","pick-input","pick-file","pick-output","remove-input",
    "task","task-text","stamp-text","clear-history","profile","remove-profile","tab-settings","tab-skills"];
  controls.forEach(id => $(id).disabled = true);
  let unlisten: (() => void) | undefined;
  try {
    const kind = samples ? "local" : $("task").value;
    const local = kind === "local";
    const request = local ? localRequest(samples) : null;
    const offline = local || ["stamp","bootstrap"].includes(kind);
    let input = samples || kind === "draft" ? "" : $("input-folder").value;
    const prompt = request ? request.prompt : kind === "stamp" ? $("stamp-text").value.trim() :
      kind === "bootstrap" ? kindLabel(kind) : $("task-text").value.trim();
    if (!prompt) return out("اكتب طلبك أولاً.");
    if (!samples && kind !== "draft" && !input) {
      input = (await invoke<string|null>(offline && !local ? "pick_folder" : "pick_document", {title:"اختر مجلد الملفات"})) ?? "";
      if (!input) return;
      selectInput(input);
      return out(local ? "راجع الملف ثم اضغط تنفيذ محلي." : "راجع المصدر المحدد ثم اضغط إرسال.");
    }
    if (kind === "edit" && /\.pdf$/i.test(input)) return out("اختر سؤالًا عن المستند أو ختم ملفات PDF. تعديل نص PDF غير متاح.");
    SETTINGS = await load();
    if (!offline && !activeProvider(SETTINGS).verified) {
      setStatus("نتحقق من المزود…");
      const v = await ensureVerified();
      if (!v.ok) return out(v.error || "تعذّر التحقق من المزود.");
      SETTINGS = await load();
    }
    const prov = activeProvider(SETTINGS);
    if (!offline && !providerReady(prov)) return out("اختر مزوّدًا في الإعدادات أولاً.");
    out(prompt, "user-msg");
    const log = document.createElement("details");
    log.className = "activity";
    log.innerHTML = "<summary>سجل التنفيذ</summary>";
    transcriptEl().append(log);
    setStatus("جارٍ العمل…");
    unlisten = await listen<ProgressEvent>("forge-progress", e => {
      const msg = describeProgress(e.payload);
      if (!msg) return;
      const line = document.createElement("div");
      line.textContent = msg;
      line.dir = "auto";
      log.append(line);
      if (e.payload.type === "plan") out(msg, "line");
      setStatus(msg);
    });
    const context = session?.turns?.slice(-3).map(t=>[t.prompt,t.reply].join("\n")).join("\n") ?? "";
    $("stop").hidden = false;
    const res = await invoke<Result>("run_job", {
      inputFolder: input, outputFolder: $("output-folder").value, task: kind, taskText: request?.payload ?? prompt,
      baseUrl: offline ? "" : prov.baseUrl, model: offline ? "" : prov.model, apiKey: offline ? "" : prov.apiKey.trim(),
      disabledSkills: offline ? [] : skillOverrides(SETTINGS), context: offline ? "" : context, profile: offline ? null : profile || null,
    });
    clearStatus();
    const raw = res.raw;
    const stats = raw?.metrics;
    if (local) log.querySelector("summary")!.textContent = "تنفيذ محلي · دون اتصال بمزوّد";
    else if (stats) log.querySelector("summary")!.textContent +=
      ` · ${stats.seconds} ث · ${stats.calls} طلبات · ${stats.tokens || "غير متاح"} رموز${stats.estimated ? " تقريبًا" : ""} · ${stats.corrections} تصحيحات`;
    const changes = raw?.changes?.map(c => [c.file,c.location,c.before + " → " + c.after].join(" · ")) ?? [];
    const message = [raw?.reply || res.message, !res.ok && raw?.review].filter(Boolean).join("\n");
    const reply = [message, ...changes].join("\n");
    out(message, res.ok ? "bot-msg" : "line warn");
    if (res.ok && raw?.changes?.length) {
      const receipt = addLine("", "receipt");
      receipt.dir = "rtl";
      for (const c of raw.changes) {
        const section = document.createElement("section");
        for (const [label,value] of [["الملف",c.file],["الموضع",c.location],["قبل",c.before],["بعد",c.after]]) {
          const row = document.createElement("div");
          const field = document.createElement("bdi");
          field.textContent = value;
          field.dir = label === "الموضع" ? "ltr" : "auto";
          row.append(label + " ", field);
          section.append(row);
        }
        receipt.append(section);
      }
      receipt.append("اجتازت النسخة فحص الفتح ومطابقة التعديلات المحفوظة.");
    }
    actions(res.files, res.folder, samples);
    if (res.profile) await renderSamplePane(addLine("","samples"), res.profile);
    if (res.ok) {
      $("task-text").value = "";
      $("stamp-text").value = "";
      if (samples) input = "";
      else if (raw?.outcome === "edited") input = res.files.length === 1 ? res.files[0] : res.folder;
      $("input-folder").value = input;
    }
    const turns = [...(session?.turns ?? []), {prompt,reply,files:res.files,folder:res.folder}].slice(-20);
    session = {id:session?.id ?? crypto.randomUUID(),date:new Date().toLocaleString("ar"),
               task:prompt,kind,folder:res.folder,files:res.files,ok:res.ok,input,turns,profile};
    SETTINGS = await addSession(session);
    await renderSessions();
  } catch(e) {
    out(String(e), "line err");
  } finally {
    clearStatus();
    unlisten?.();
    $("stop").hidden = true;
    busy = false;
    controls.forEach(id => $(id).disabled = false);
    updateTaskFields();
    transcriptEl().scrollTop = transcriptEl().scrollHeight;
  }
}

type ProgressEvent = { message?: string; type: string; role?: string; name?: string; tool?: string; target?: string;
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
    case "plan": return e.message ?? null;
    case "checking": return "نتحقق من النسخة النهائية…";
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
  const t = $("task").value;
  const local = t === "local";
  const offline = local || t === "stamp" || t === "bootstrap";
  const draft = t === 'draft';
  showLocal(local);
  const welcome = document.querySelector<HTMLElement>(".empty-chat");
  if (welcome) {
    welcome.querySelector<HTMLElement>(".local-badge")!.hidden = !local;
    welcome.querySelector<HTMLElement>("small")!.hidden = !local;
    welcome.querySelector<HTMLElement>("#try-samples")!.hidden = !local;
    welcome.querySelector<HTMLElement>("#start-file")!.hidden = draft || (offline && !local);
    welcome.querySelector("h1")!.textContent = local ? "بأي ملف نبدأ؟" : kindLabel(t);
    welcome.querySelector("p")!.textContent = local
      ? "ابحث، أو غيّر نصًا أو رقمًا، أو افحص اتجاه العربية. يبقى الأصل كما هو."
      : draft ? "اكتب طلبك للحصول على مسودة داخل المحادثة." : "اختر المصدر وراجع تفاصيل المهمة قبل التنفيذ.";
  }
  $("run").textContent = local ? "تنفيذ محلي" : "إرسال";

  const input = $("input-folder").value;
  $("input-folder").hidden = !input || draft;
  $("remove-input").hidden = !input || draft;
  $("pick-file").hidden = (offline && !local) || draft;
  $("pick-input").hidden = draft || (local && ["replace","number"].includes(localAction()));
  $("stamp-text").hidden = t !== "stamp";
  $("task-text").hidden = local ? localAction() !== "command" : offline;
  ($("task-text") as unknown as HTMLTextAreaElement).placeholder =
      local ? "مثلاً، استبدل «جدة» ب«الرياض»" : t === "edit" ? "مثلاً، غيّر نسبة الإنجاز إلى 91% أو اكتب «نسّق الملف»" : draft ? "اكتب طلبك للحصول على نص هنا، دون إنشاء ملف" : "ماذا تريد أن تعرف عن الملف؟";
  $("profile-name").closest("details")!.hidden = offline;
  $("profile-name").textContent = profile;
  $("remove-profile").hidden = !profile;
  $("output-hint").textContent = $("output-folder").value;
  $("output-hint").hidden = $("pick-output").hidden = draft || t === "answer";
  const provider = activeProvider(SETTINGS);
  $("privacy").textContent = local ? "يبقى الملف والطلب على جهازك. تُحفظ التعديلات في نسخة جديدة." : offline ? "تتم المعالجة على جهازك." :
    `سيُرسل طلبك وسياق المهمة${draft ? "" : " ومقتطفات من الملفات المحددة"}${profile ? " وبيانات النمط" : ""} إلى ${provider.name}.`;
}

$("pick-file").onclick = async () => {
  const file = await invoke<string|null>("pick_document");
  if (file) selectInput(file);
};
$("pick-input").onclick = async () => {
  const folder = await invoke<string|null>("pick_folder",{title:"اختر مجلد الملفات"});
  if (folder) selectInput(folder);
};
$("pick-output").onclick = async () => {
  const path = await invoke<string|null>("pick_folder",{title:"اختر مجلد الحفظ"});
  if (!path) return;
  SETTINGS = await load();
  SETTINGS.folders.output = path;
  await save(SETTINGS);
  $("output-folder").value = path;
  updateTaskFields();
};
$("profile").onclick = async () => {
  profile = await invoke<string|null>("pick_folder",{title:"اختر مجلد forge-profile"}) || profile;
  updateTaskFields();
};
$("remove-profile").onclick = () => { profile = ""; updateTaskFields(); };
$("remove-input").onclick = () => selectInput("");
$("stop").onclick = async () => {
  if (await invoke<boolean>("stop_job")) setStatus("جارٍ الإيقاف…");
};
$("clear-history").onclick = async () => {
  if (!window.confirm("مسح جميع المحادثات من هذا الجهاز؟ ستبقى الملفات المحفوظة.")) return;
  SETTINGS = await load();
  SETTINGS.sessions = [];
  await save(SETTINGS);
  reset();
  await renderSessions();
};
$("run").onclick = () => void runJob();
$("local-action").onchange = () => { setAction(localAction()); updateTaskFields(); };
transcriptEl().addEventListener("click", e => {
  if (busy) return;
  const id = (e.target as HTMLElement).id;
  if (id === "start-file") $("pick-file").click();
  if (id === "try-samples") { reset(); void runJob(true); }
  if (id === "recent-task") document.querySelector<HTMLButtonElement>("#sessions .session-item")?.click();
});
$("task").onchange = () => {
  const kind = $("task").value;
  if (session && session.kind !== kind && (kind === "local" || session.kind === "local")) {
    // Keep the chosen file, but never send local history to a provider.
    session = undefined;
    transcriptEl().innerHTML = welcome;
    updateRecent();
  }
  if (["stamp","bootstrap","draft"].includes(kind) || ["stamp","bootstrap","draft"].includes(session?.kind ?? "")) {
    session = undefined;
    $("input-folder").value = "";
    profile = "";
  }
  updateTaskFields();
};
$("task-text").onkeydown = e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    void runJob();
  }
};
$("new-session").onclick = reset;

// sidebar footer navigation
let currentTab: "work" | "skills" | "settings" | "apps" = "work";
function switchTab(t: "work" | "skills" | "settings" | "apps") {
  currentTab = t;
  if (t === "work") void load().then(s => {
    SETTINGS = s;
    $("output-folder").value = s.folders.output;
    updateTaskFields();
  });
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
  const st = SETTINGS = await load();
  if (!st.onboarded) { st.onboarded = true; await save(st); }
  if (st.folders.input) { st.folders.input = ""; await save(st); }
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
  updateTaskFields();
  portableBanner($("portable-banner"));
})().catch(e => out(String(e), "line err"));
