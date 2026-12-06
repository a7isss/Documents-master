// الكاتب — work page logic: settings-driven provider, real stamp confirm gate.
import { invoke } from "@tauri-apps/api/core";
import { load } from "./settings";
import { renderSettings } from "./settings-ui";

const $ = (id: string) => document.getElementById(id) as HTMLInputElement | HTMLButtonElement | HTMLSelectElement;
const out = (msg: string, isPath = false) => {
  const el = document.createElement("div");
  el.className = isPath ? "path-line" : "line";
  el.textContent = msg;
  el.setAttribute("dir", "auto");
  $("output").appendChild(el);
};

async function pickFolder(which: "input" | "output") {
  const title = which === "input" ? "اختر مجلد الملفات" : "اختر مجلد الحفظ";
  const p = await invoke<string | null>("pick_folder", { title });
  if (p) $(`${which}-folder`).value = p;
}

async function activeProvider() {
  const s = await load();
  const p = s.providers.find(x => x.active) ?? s.providers[0];
  return { base: p?.baseUrl ?? "", model: p?.model ?? "", key: p?.apiKey ?? $("api-key").value.trim() };
}

async function runJob() {
  const input = $("input-folder").value;
  const output = $("output-folder").value;
  const task = $("task").value;
  const prov = await activeProvider();

  if (task === "stamp") {
    const text = ($("stamp-text") as HTMLInputElement).value.trim();
    if (!text) { out("اكتب نص الختم أولًا."); return; }
    // REAL confirmation gate — nothing runs unless the user confirms.
    const ok = await invoke<boolean>("confirm_stamp", {
      summary: `سيتم ختم الملفات في «${input}» بالنص: «${text}» وحفظها في «${output}». هل تريد المتابعة؟`,
    });
    if (!ok) { out("أُلغي الختم بناءً على اختيارك."); return; }
  } else if (task !== "bootstrap" && (!prov.base || !prov.model || !prov.key)) {
    out("لم يكتمل إعداد المزود — افتح «الإعدادات» وأدخل عنوان الخدمة والموديل والمفتاح.");
    return;
  }

  if (!input || !output) { out("الرجاء اختيار مجلد الملفات ومجلد الحفظ."); return; }
  $("run").disabled = true;
  out("جارٍ العمل…");
  try {
    const res = await invoke<any>("run_job", {
      inputFolder: input, outputFolder: output, task,
      taskText: task === "stamp" ? ($("stamp-text") as HTMLInputElement).value.trim()
        : ($("task-text") as HTMLInputElement).value.trim() || task,
      baseUrl: prov.base, model: prov.model, apiKey: prov.key,
    });
    out((res.ok === false ? "⚠️ " : "✅ ") + res.message);
    out("📁 " + res.folder, true);
    res.files?.forEach((f: string) => out("   • " + f));
    if (res.raw?.review) out("ملاحظات المراجع: " + res.raw.review);
  } catch (e) {
    out("❌ " + String(e));
  } finally {
    $("run").disabled = false;
  }
}

function updateTaskFields() {
  const t = ($("task") as HTMLSelectElement).value;
  ($("task-text") as HTMLElement).parentElement!.style.display = (t === "create" || t === "edit") ? "" : "none";
  ($("stamp-text") as HTMLElement).parentElement!.style.display = t === "stamp" ? "" : "none";
}

$("pick-input").addEventListener("click", () => pickFolder("input"));
$("pick-output").addEventListener("click", () => pickFolder("output"));
$("run").addEventListener("click", runJob);
$("task").addEventListener("change", updateTaskFields);
updateTaskFields();

// tabs
document.getElementById("tab-work")!.addEventListener("click", () => switchTab("work"));
document.getElementById("tab-settings")!.addEventListener("click", () => switchTab("settings"));
function switchTab(t: "work" | "settings") {
  const work = document.getElementById("page-work")!;
  const set = document.getElementById("page-settings")!;
  const on = t === "work";
  work.hidden = !on; set.hidden = on;
  document.getElementById("tab-work")!.classList.toggle("active", on);
  document.getElementById("tab-settings")!.classList.toggle("active", !on);
  if (!on) renderSettings(set);
}
