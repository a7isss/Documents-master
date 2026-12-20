import { invoke } from "@tauri-apps/api/core";

const esc = (v: string) =>
  v.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// الكاتب — settings tab UI (Arabic RTL)
import { load, save, Settings, hasKey } from "./settings";
import { renderProviderSetup } from "./provider-setup";
import { renderPortableCard } from "./portable";

export async function renderSettings(container: HTMLElement, onClose?: () => void) {
  const s = await load();
  if (hasKey(s) && !s.onboarded) { s.onboarded = true; await save(s); }
  container.innerHTML = "";

  const hdr = document.createElement("div");
  hdr.className = "page-header";
  hdr.innerHTML = `
    <div>
      <h1>⚙️ الإعدادات</h1>
      <p class="muted small">إعداد مزوّد الذكاء الاصطناعي والمجلدات والخيارات الافتراضية.</p>
    </div>
    <button type="button" class="close-page-btn" id="settings-close-btn" title="إغلاق (Esc)">✕ إغلاق</button>
  `;
  hdr.querySelector("#settings-close-btn")!.addEventListener("click", () => onClose?.());
  container.appendChild(hdr);

  const sec = (title: string) => {
    const el = document.createElement("section");
    el.className = "card";
    el.innerHTML = `<h2>${title}</h2>`;
    container.appendChild(el);
    return el;
  };

  // --- Provider ---
  const pCard = sec("مزود الذكاء الاصطناعي");
  const host = document.createElement("div");
  pCard.appendChild(host);
  await renderProviderSetup(host);

  // --- Folders ---
  const fCard = sec("المجلدات");
  const mkFolder = (label: string, k: "input" | "output" | "templates") => {
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `<label class="full">${label}</label><input readonly dir="ltr" value="${esc(s.folders[k])}"/><button>اختيار…</button>`;
    row.querySelector("button")!.addEventListener("click", async () => {
      const p = await invoke<string | null>("pick_folder", { title: label });
      if (p) { s.folders[k] = p; (row.querySelector("input") as HTMLInputElement).value = p; save(s); }
    });
    fCard.appendChild(row);
  };
  mkFolder("مجلد ملفاتي (المدخلات)", "input");
  mkFolder("مجلد الحفظ (المخرجات)", "output");
  mkFolder("مجلد القوالب", "templates");

  // --- Portable build only ---
  renderPortableCard(sec(""));

  // --- Defaults ---
  const dCard = sec("الإعدادات الافتراضية");
  dCard.innerHTML += `
    <label>لغة المستندات الافتراضية</label>
    <select id="d-lang"><option value="ar" ${s.defaults.language === "ar" ? "selected" : ""}>العربية</option><option value="en" ${s.defaults.language === "en" ? "selected" : ""}>English</option></select>
    <label>صيغة الإخراج الافتراضية</label>
    <select id="d-fmt">
      <option value="docx" ${s.defaults.outputFormat === "docx" ? "selected" : ""}>Word (docx)</option>
      <option value="pdf" ${s.defaults.outputFormat === "pdf" ? "selected" : ""}>PDF</option>
      <option value="xlsx" ${s.defaults.outputFormat === "xlsx" ? "selected" : ""}>Excel (xlsx)</option>
      <option value="pptx" ${s.defaults.outputFormat === "pptx" ? "selected" : ""}>PowerPoint (pptx)</option>
    </select>
    <label class="inline"><input type="checkbox" id="d-val" ${s.defaults.autoValidate ? "checked" : ""}/> تحقّق تلقائي من الملفات بعد كل تعديل (موصى به)</label>`;
  dCard.querySelectorAll("select, input[type=checkbox]").forEach(el => el.addEventListener("change", () => {
    s.defaults.language = (dCard.querySelector<HTMLSelectElement>("#d-lang")!).value as "ar" | "en";
    s.defaults.outputFormat = (dCard.querySelector<HTMLSelectElement>("#d-fmt")!).value as Settings["defaults"]["outputFormat"];
    s.defaults.autoValidate = (dCard.querySelector<HTMLInputElement>("#d-val")!).checked;
    save(s);
  }));
}
