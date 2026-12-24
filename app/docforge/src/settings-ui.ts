import { invoke } from "@tauri-apps/api/core";

const esc = (v: string) =>
  v.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// الكاتب — settings tab UI (Arabic RTL)
import { load, save, hasKey } from "./settings";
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
      if (p) { const current = await load(); current.folders[k] = p; await save(current); row.querySelector("input")!.value = p; }
    });
    fCard.appendChild(row);
  };
  mkFolder("مجلد الحفظ (المخرجات)", "output");

  // --- Portable build only ---
  renderPortableCard(sec(""));

  const info = sec("الخصوصية وحدود الاستخدام");
  info.innerHTML += `<p>يحمي Windows الإعدادات وسجل المحادثات في حسابك. تبقى النسخ المحفوظة عند مسح السجل.</p>
    <p>تُفحص الملفات قبل الحفظ. تتوقف المهمة بعد خمس دقائق أو ٢٤ طلبًا. يتوقف إرسال طلبات جديدة عند بلوغ ٦٠ ألف رمز، وقد يكون العدد تقديريًا. راجع مزوّدك لمعرفة الرسوم الفعلية.</p>`;
}
