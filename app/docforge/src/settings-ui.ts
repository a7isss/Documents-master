import { invoke } from "@tauri-apps/api/core";

const esc = (v: string) =>
  v.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// الكاتب — settings tab UI (Arabic RTL)
import { load, save, Settings, hasKey } from "./settings";

export async function renderSettings(container: HTMLElement) {
  const s = await load();
  if (hasKey(s) && !s.onboarded) { s.onboarded = true; await save(s); }
  container.innerHTML = "";

  const sec = (title: string) => {
    const el = document.createElement("section");
    el.className = "card";
    el.innerHTML = `<h2>${title}</h2>`;
    container.appendChild(el);
    return el;
  };

  // --- Providers ---
  const pCard = sec("مزودو الذكاء الاصطناعي");
  s.providers.forEach((p, i) => {
    const row = document.createElement("div");
    row.className = "provider-row";
    row.innerHTML = `
      <label class="inline"><input type="radio" name="active-provider" ${p.active ? "checked" : ""}/> مفعّل</label>
      <input class="p-name" value="${esc(p.name)}" placeholder="الاسم"/>
      <input class="p-url" dir="ltr" value="${esc(p.baseUrl)}" placeholder="https://api.groq.com/openai/v1"/>
      <input class="p-key" dir="ltr" type="password" value="${esc(p.apiKey)}" placeholder="مفتاح API (يُحفظ على جهازك فقط)"/>
      <input class="p-model" dir="ltr" value="${esc(p.model)}" placeholder="اسم الموديل"/>
      <button class="p-del">حذف</button>`;
    row.querySelector(".p-del")!.addEventListener("click", () => { s.providers.splice(i, 1); save(s).then(() => renderSettings(container)); });
    row.querySelectorAll("input").forEach(inp => inp.addEventListener("change", () => {
      p.name = (row.querySelector(".p-name") as HTMLInputElement).value;
      p.baseUrl = (row.querySelector(".p-url") as HTMLInputElement).value;
      p.apiKey = (row.querySelector(".p-key") as HTMLInputElement).value;
      p.model = (row.querySelector(".p-model") as HTMLInputElement).value;
      p.active = (row.querySelector<HTMLInputElement>("input[type=radio]")!)!.checked;
      if (p.active) s.providers.forEach((q, j) => { if (j !== i) q.active = false; });
      save(s);
    }));
    pCard.appendChild(row);
  });
  const addBtn = document.createElement("button");
  addBtn.textContent = "+ إضافة مزود (أي خدمة متوافقة مع OpenAI)";
  addBtn.addEventListener("click", () => {
    s.providers.push({ name: "مزود جديد", baseUrl: "", apiKey: "", model: "", active: false });
    save(s).then(() => renderSettings(container));
  });
  pCard.appendChild(addBtn);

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
