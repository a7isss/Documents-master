// الكاتب — portable mode: shortcut prompt (first launch) and settings card.
import { invoke } from "@tauri-apps/api/core";
import { load, save } from "./settings";

export type PortableStatus = {
  portable: boolean;
  folder?: string;
  desktop?: boolean;
  startMenu?: boolean;
  repaired?: boolean;
};

let cached: Promise<PortableStatus> | null = null;
export function portableStatus(refresh = false): Promise<PortableStatus> {
  if (!cached || refresh) {
    cached = invoke<PortableStatus>("portable_status").catch(() => ({ portable: false }));
  }
  return cached;
}

/** First launch of the portable build: offer shortcuts once, in a slim banner. */
export async function portableBanner(host: HTMLElement) {
  const st = await portableStatus();
  const s = await load();
  if (!st.portable || s.portablePrompted || st.desktop || st.startMenu) return;
  host.hidden = false;
  host.innerHTML = `
    <span>تستخدم النسخة المحمولة من الكاتب. هل نضيف اختصارًا على سطح المكتب وفي قائمة ابدأ لتصل إليه بسهولة؟</span>
    <span class="banner-actions">
      <button class="primary" id="pb-yes">أضف الاختصارات</button>
      <button id="pb-no">لا، شكرًا</button>
    </span>`;
  const done = async (msg?: string) => {
    s.portablePrompted = true;
    await save(s);
    if (msg) { host.innerHTML = `<span>${msg}</span>`; setTimeout(() => { host.hidden = true; }, 4000); }
    else host.hidden = true;
  };
  host.querySelector("#pb-yes")!.addEventListener("click", async () => {
    try {
      await invoke("create_shortcuts", { desktop: true, startMenu: true });
      portableStatus(true);
      await done("✓ أُضيفت الاختصارات. يمكنك إزالتها لاحقًا من الإعدادات.");
    } catch (e) {
      host.innerHTML = `<span>تعذّر إنشاء الاختصارات: ${String(e)}</span>`;
    }
  });
  host.querySelector("#pb-no")!.addEventListener("click", () => done());
}

/** Settings card, shown only in the portable build. */
export async function renderPortableCard(card: HTMLElement) {
  const st = await portableStatus(true);
  if (!st.portable) { card.remove(); return; }
  const has = st.desktop || st.startMenu;
  const where = [st.desktop && "سطح المكتب", st.startMenu && "قائمة ابدأ"].filter(Boolean).join(" و");
  card.innerHTML = `<h2>النسخة المحمولة</h2>
    <p class="muted">مكان البرنامج: <bdi dir="ltr">${(st.folder || "").replace(/</g, "&lt;")}</bdi></p>
    <p>${has ? `الاختصارات موجودة في ${where}.` : "لا توجد اختصارات حاليًا."}
       ${st.repaired ? "<br/>✓ حدّثنا الاختصارات لأن مجلد البرنامج نُقل." : ""}</p>
    <div class="row">
      <button class="primary" id="pc-add">${has ? "أعد إنشاء الاختصارات" : "أضف الاختصارات"}</button>
      ${has ? `<button id="pc-del">إزالة الاختصارات</button>` : ""}
    </div>
    <p class="muted">لإزالة البرنامج: أزِل الاختصارات أولًا ثم احذف مجلده. إذا نقلت المجلد فشغّل البرنامج من مكانه الجديد مرة وسنحدّث الاختصارات تلقائيًا.</p>`;
  const act = async (cmd: string, args?: Record<string, unknown>) => {
    try { await invoke(cmd, args); } catch (e) { alert(String(e)); }
    renderPortableCard(card);
  };
  card.querySelector("#pc-add")!.addEventListener("click", () => act("create_shortcuts", { desktop: true, startMenu: true }));
  card.querySelector("#pc-del")?.addEventListener("click", () => act("remove_shortcuts"));
}
