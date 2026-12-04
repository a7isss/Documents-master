// DocForge GUI — Arabic RTL-first interface.
import { invoke } from "@tauri-apps/api/core";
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
  const p = await invoke<string | null>("pick_folder", { title: which === "input" ? "اختر مجلد الملفات" : "اختر مجلد الحفظ" });
  if (p) $(`${which}-folder`).value = p;
}

async function runJob() {
  const input = $("input-folder").value;
  const output = $("output-folder").value;
  const task = $("task").value;
  const key = $("api-key").value.trim();
  if (!input || !output) { out("الرجاء اختيار مجلد الملفات ومجلد الحفظ."); return; }
  $("run").disabled = true;
  out("جارٍ العمل…");
  try {
    const res = await invoke<any>("run_job", { inputFolder: input, outputFolder: output, task, apiKey: key });
    if (res.folder) {
      out("✅ " + res.message, false);
      out("📁 " + res.folder, true);
      res.files?.forEach((f: string) => out("   • " + f));
    } else {
      out("❌ " + (res.error ?? "خطأ غير معروف"));
    }
  } catch (e) {
    out("❌ " + String(e));
  } finally {
    $("run").disabled = false;
  }
}

$("pick-input").addEventListener("click", () => pickFolder("input"));
$("pick-output").addEventListener("click", () => pickFolder("output"));
$("run").addEventListener("click", runJob);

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
