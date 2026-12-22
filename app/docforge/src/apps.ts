import { listen } from "@tauri-apps/api/event";
import { invoke } from "@tauri-apps/api/core";

interface Installed {
  manifest: {id: string; name: string; version: string; permissions: string[]};
  enabled: boolean;
  previous: Installed | null;
}
const manage = (action: string, key = "") => invoke<Installed[]>("apps_manage", {action, key});

export async function initApps(openTab: () => void) {
  const tab = document.getElementById("tab-apps")!;
  const page = document.getElementById("page-apps")!;
  const status = document.createElement("p");
  const list = document.createElement("div");
  let pending = false;
  function control(title: string, action: string, key = "") {
    const button = document.createElement("button");
    button.textContent = title;
    button.onclick = () => void perform(action, key);
    return button;
  }
  const shortcut = control("محضر الاجتماع", "open", "org.alkatib.minutes");
  shortcut.className = "link-btn";
  shortcut.hidden = true;
  tab.before(shortcut);
  function render(items: Installed[]) {
    shortcut.hidden = !items.some(a => a.enabled && a.manifest.id === "org.alkatib.minutes");
    list.replaceChildren();
    for (const {manifest: m, enabled, previous} of items) {
      const row = document.createElement("article");
      row.className = "card";
      const name = document.createElement("h2");
      name.textContent = m.name;
      const meta = document.createElement("p");
      meta.dir = "ltr";
      meta.textContent = [m.id, m.version, ...m.permissions].join(" · ");
      row.append(name,meta);
      if (enabled) row.append(control("فتح", "open", m.id));
      row.append(control(enabled ? "تعطيل" : "تفعيل", enabled ? "disable" : "enable", m.id));
      if (previous) row.append(control("استعادة " + previous.manifest.version, "rollback", m.id));
      row.append(control("إزالة", "remove", m.id));
      list.append(row);
    }
  }
  async function perform(action: string, key = "") {
    if (pending) return;
    if (action === "remove" && !confirm("إزالة التطبيق من هذا الجهاز؟")) return;
    pending = true;
    status.textContent = "جارٍ التنفيذ…";
    try {
      const result = await manage(action, key);
      if (result) render(result);
      status.textContent = "";
    } catch(e) { openTab(); status.textContent = String(e) }
    finally { pending = false }
  }
  const title = document.createElement("h1");
  title.textContent = "التطبيقات";
  const intro = document.createElement("p");
  intro.textContent = "افتح تطبيقًا من القائمة أو ثبّت حزمة معتمدة بصيغة .dfapp من مصدر موثوق.";
  status.setAttribute("role","status");
  page.append(title, intro, control("تثبيت تطبيق أو تحديثه", "install"), status, list);
  try {
    render(await manage("list"));
    await initConsent();
    tab.hidden = false;
    tab.onclick = openTab;
  } catch(e) {
    tab.hidden = false;
    tab.onclick = openTab;
    status.textContent = "تعذّر تحميل التطبيقات. " + String(e);
  }
}

type Review = { id: number; name: string; destination: string; model: string; system: string; input: string };

async function initConsent() {
  let active: {id: number; dialog: HTMLDialogElement} | undefined;
  await listen<number>("apps-dismiss", ({payload}) => {
    if (active?.id === payload) active.dialog.close();
  });
  await listen<Review>("apps-review", ({payload: data}) => {
    active?.dialog.close();
    const dialog = document.createElement("dialog");
    dialog.className = "app-consent";
    const title = document.createElement("h2");
    title.textContent = "مراجعة البيانات قبل الإرسال";
    const target = document.createElement("p");
    target.dir = "ltr";
    target.textContent = [data.name, data.destination, data.model].join(" · ");
    const input = document.createElement("pre");
    input.dir = "auto";
    input.textContent = data.input;
    const instructions = document.createElement("details");
    const label = document.createElement("summary");
    label.textContent = "تعليمات التطبيق المرسلة مع النص";
    const system = document.createElement("pre");
    system.dir = "auto";
    system.textContent = data.system;
    instructions.append(label,system);
    const cancel = document.createElement("button");
    cancel.textContent = "إلغاء";
    cancel.onclick = () => dialog.close();
    const send = document.createElement("button");
    send.textContent = "إرسال مرة واحدة";
    send.onclick = () => dialog.close("yes");
    dialog.onclose = () => {
      dialog.remove();
      if (active?.id === data.id) active = undefined;
      void invoke("apps_reply", { id:data.id, approved:dialog.returnValue === "yes" });
    };
    dialog.append(title,target,input,instructions,cancel,send);
    active = {id:data.id,dialog};
    document.body.append(dialog);
    dialog.showModal();
  });
}
