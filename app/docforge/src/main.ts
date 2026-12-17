// الكاتب — main logic: sessions, onboarding, pipeline dispatch.
import { invoke } from "@tauri-apps/api/core";
import { load, save, addSession, hasKey, Settings, DEFAULTS } from "./settings";
import { renderSettings } from "./settings-ui";
import { renderSamplePane } from "./samples-pane";

const $ = (id: string) => document.getElementById(id) as HTMLInputElement | HTMLButtonElement | HTMLSelectElement;
const esc = (v: unknown) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
let SETTINGS: Settings = structuredClone(DEFAULTS);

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
    el.innerHTML = `<span class="t">${badge} ${esc(s.task.slice(0, 40))}</span><span class="d">${esc(s.date)} · ${esc(s.kind)}</span>`;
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
  if (!SETTINGS.onboarded && !hasKey(SETTINGS)) {
    $("onboard").hidden = false;
  }
  return SETTINGS;
}

$("onboard-key").addEventListener("click", async () => {
  $("onboard").hidden = true;
  switchTab("settings");
});
$("onboard-skip").addEventListener("click", async () => {
  const st = await load();
  st.onboarded = true;
  await save(st);
  SETTINGS = st;
  $("onboard").hidden = true;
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
    const ok = await invoke<boolean>("confirm_stamp", {
      summary: `سيتم ختم الملفات في «${input}» بالنص: «${stampText}». هل تريد المتابعة؟`,
    });
    if (!ok) { out("أُلغي الختم بناءً على اختيارك."); return; }
  }
  if (!input || !output) { out("الرجاء اختيار مجلد الملفات ومجلد الحفظ."); return; }

  SETTINGS = await load();
  const prov = SETTINGS.providers.find(p => p.active) ?? SETTINGS.providers[0];
  if (task !== "bootstrap" && (!prov.baseUrl || !prov.model || !prov.apiKey.trim())) {
    out("لم يُضبط مفتاح API بعد — افتح «الإعدادات» وأدخله."); return;
  }

  $("run").disabled = true;
  out("جارٍ العمل…");
  const step = (m: string) => out(m, "step");
  try {
    step("🧠 المخطط يقرأ طلبك ويفحص الملفات…");
    const res = await invoke<any>("run_job", {
      inputFolder: input, outputFolder: output, task,
      taskText: task === "stamp" ? stampText : taskText,
      baseUrl: prov.baseUrl, model: prov.model, apiKey: prov.apiKey.trim(),
    });
    step(res.ok === false ? "⚠️ انتهت المعالجة مع تنبيهات." : "🛠️ الكاتب نفّذ التعديلات والمراجع اعتمدها.");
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
    $("run").disabled = false;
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
