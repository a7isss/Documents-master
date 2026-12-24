// الكاتب — sample pane: renders harvested style + forms after bootstrap/capture.
import { invoke } from "@tauri-apps/api/core";

const esc = (v: unknown) =>
  String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

type FormSchema = {
  doc_type?: string; sections?: string[]; tone?: string;
  fields?: { key: string; label: string; type: string; required: boolean }[];
  phrases?: string[]; _source?: string; _via_llm?: boolean;
};
type Samples = {
  fonts?: string[]; colors?: string[]; headings?: string[];
  header_footer?: string[]; doc_count?: number;
};

export async function renderSamplePane(container: HTMLElement, profile: any) {
  container.innerHTML = "";
  if (!profile) return;

  const samples: Samples = profile.forms?.samples ?? {};
  const forms: FormSchema[] = profile.forms?.forms ?? [];

  const pane = document.createElement("section");
  pane.className = "card sample-pane";
  pane.innerHTML = `<h2>ما استُخلص من ملفاتك (نماذج)</h2>`;

  // fonts with live sample rendered in the harvested font family
  if (samples.fonts?.length) {
    const row = document.createElement("div");
    row.innerHTML = `<label>الخطوط المكتشفة (${samples.fonts.length})</label>`;
    const list = document.createElement("div");
    list.className = "font-samples";
    samples.fonts.slice(0, 6).forEach(f => {
      const el = document.createElement("div");
      el.className = "font-sample";
      el.style.fontFamily = `"${esc(f)}", Tahoma`;
      el.textContent = `${f} — نموذج عربي 123`;
      list.appendChild(el);
    });
    row.appendChild(list);
    pane.appendChild(row);
  }

  // theme colors
  if (samples.colors?.length) {
    const row = document.createElement("div");
    row.innerHTML = `<label>ألوان الهوية</label>`;
    const chips = document.createElement("div");
    chips.className = "chips";
    samples.colors.forEach(c => {
      const d = document.createElement("span");
      d.className = "chip"; d.style.background = "#" + esc(c); d.title = "#" + esc(c);
      chips.appendChild(d);
    });
    row.appendChild(chips);
    pane.appendChild(row);
  }

  // header/footer text
  if (samples.header_footer?.length) {
    const row = document.createElement("div");
    row.innerHTML = `<label>نصوص الترويسة/التذييل</label>` +
      samples.header_footer.slice(0, 3).map(t => `<div class="hf-item">${esc(t)}</div>`).join("");
    pane.appendChild(row);
  }

  // detected document types + their form fields
  if (forms.length) {
    const row = document.createElement("div");
    row.innerHTML = `<label>النماذج والحقول المكتشفة</label>`;
    forms.slice(0, 6).forEach(f => {
      const block = document.createElement("details");
      block.className = "form-block";
      const via = f._via_llm ? "🧠" : "📊";
      block.innerHTML = `<summary>${via} ${esc(f.doc_type ?? "?")} ${f.tone ? `— <i>${esc(f.tone)}</i>` : ""}</summary>`;
      if (f.sections?.length)
        block.innerHTML += `<div class="mini">الأقسام: ${esc(f.sections.join(" · "))}</div>`;
      if (f.fields?.length) {
        const ul = document.createElement("div");
        f.fields.forEach(fd => {
          const li = document.createElement("div");
          li.className = "field-row";
          li.innerHTML = `<code>${esc(fd.key)}</code> ${esc(fd.label)} <span class="tag">${esc(fd.type)}</span>${fd.required ? '<span class="tag req">مطلوب</span>' : ""}`;
          ul.appendChild(li);
        });
        block.appendChild(ul);
      }
      if (f.phrases?.length)
        block.innerHTML += `<div class="mini">عبارات: ${esc(f.phrases.slice(0, 3).join(" · "))}</div>`;
      row.appendChild(block);
    });
    pane.appendChild(row);
  }

  if (!forms.length && profile.profile?.ready) {
    const info = document.createElement("p");
    info.textContent = `اكتمل تجهيز النمط. المصطلحات المستخلصة ${profile.profile.glossary_terms ?? 0}، والقوالب ${profile.profile.templates?.length ?? 0}. لاستخدامه اختر مجلد forge-profile من خيارات نمط المؤسسة.`;
    pane.appendChild(info);
  }
  const src = document.createElement("div");
  src.className = "mini path-line";
  src.textContent = String(profile.profile?.corpus?.root ?? "");
  pane.appendChild(src);
  container.appendChild(pane);
}

export async function captureFromFolder(folder: string, output: string, baseUrl: string, model: string, apiKey: string) {
  return invoke<any>("capture_forms", { folder, output, baseUrl, model, apiKey });
}
