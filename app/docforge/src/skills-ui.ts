// الكاتب — Skills management UI: enable/disable, add custom, import SKILL.md, search & install from skills.sh
import { invoke } from "@tauri-apps/api/core";
import { openUrl } from "@tauri-apps/plugin-opener";
import { load, save } from "./settings";

const esc = (v: unknown) =>
  String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

type SkillItem = {
  name: string;
  title: string;
  when: string;
  roles: string[];
  formats: string[];
  triggers?: string[];
  tools?: string[];
  builtin: boolean;
  default_enabled?: boolean;
  source?: { repo?: string; registry?: string; url?: string; type?: string; file?: string };
};

type OnlineSkill = {
  id: string;
  source: string;
  skillId: string;
  name: string;
  slug: string;
  installs: number;
  installed: boolean;
  url: string;
};

const ROLE_AR: Record<string, string> = { planner: "المخطط", writer: "الكاتب", reviewer: "المراجع" };

const QUICK_QUERIES = [
  { label: "عربي (arabic)", q: "arabic" },
  { label: "طبي / سريري", q: "clinical" },
  { label: "PDF", q: "pdf" },
  { label: "Excel", q: "excel" },
  { label: "Word / Docx", q: "docx" },
  { label: "قانوني / عقود", q: "legal" },
  { label: "كتابة وتحرير", q: "writing" },
];

export async function renderSkillsPage(container: HTMLElement, onClose?: () => void) {
  const mkHeader = () => {
    const hdr = document.createElement("div");
    hdr.className = "page-header";
    hdr.innerHTML = `
      <div>
        <h1>🧩 المهارات</h1>
        <p class="muted small">تحكّم بالمهارات المفعّلة، ثبّت مهارات جديدة من skills.sh، أو أضف مهارات مؤسستك.</p>
      </div>
      <button type="button" class="close-page-btn" id="skills-close-btn" title="إغلاق (Esc)">✕ إغلاق</button>
    `;
    hdr.querySelector("#skills-close-btn")!.addEventListener("click", () => onClose?.());
    return hdr;
  };

  container.innerHTML = "";
  container.appendChild(mkHeader());
  const loadingEl = document.createElement("div");
  loadingEl.className = "skills-loading muted";
  loadingEl.textContent = "جارٍ تحميل المهارات…";
  container.appendChild(loadingEl);
  const settings = await load();
  const disabled = new Set(settings.skills?.disabled ?? []);
  const enabled = new Set(settings.skills?.enabled ?? []);
  const isSkillOn = (sk: SkillItem) => {
    if (enabled.has(sk.name)) return true;
    if (disabled.has(sk.name)) return false;
    return sk.default_enabled !== false;
  };

  let skills: SkillItem[] = [];
  let loadError = "";
  try {
    const res = await invoke<{ ok: boolean; skills?: SkillItem[]; error?: string }>("list_skills");
    if (res.ok && Array.isArray(res.skills)) skills = res.skills;
    else loadError = res.error ?? "تعذّر قراءة قائمة المهارات";
  } catch (e) {
    loadError = String(e);
  }

  container.innerHTML = "";
  container.appendChild(mkHeader());
  const noticeEl = document.createElement("div");
  noticeEl.className = "inline-notice";
  noticeEl.hidden = true;
  container.appendChild(noticeEl);
  const showNotice = (msg: string, isErr = false) => {
    noticeEl.hidden = false;
    noticeEl.className = `inline-notice ${isErr ? "err" : "ok"}`;
    noticeEl.textContent = msg;
  };

  // --- Card 1: Installed Skills (Enable / Disable) ---
  const installedCard = document.createElement("section");
  installedCard.className = "card";
  const enabledCount = skills.filter(isSkillOn).length;
  installedCard.innerHTML = `
    <div class="card-head">
      <div>
        <h2>المهارات المثبّتة (${enabledCount} مفعّلة من ${skills.length})</h2>
        <p class="muted small">المهارات المفعّلة تُطبَّق تلقائيًا على فريق الوكلاء (المخطط، الكاتب، المراجع) حسب نوع المهمة والملفات.</p>
      </div>
    </div>
    ${loadError ? `<div class="line err">${esc(loadError)}</div>` : ""}
    <div id="skills-installed-list" class="skills-list"></div>
  `;
  container.appendChild(installedCard);

  const listEl = installedCard.querySelector("#skills-installed-list")!;
  for (const sk of skills) {
    const isOn = isSkillOn(sk);
    const badge = sk.builtin
      ? (sk.default_enabled === false
          ? `<span class="skill-badge custom">اختيارية</span>`
          : `<span class="skill-badge builtin">أساسية</span>`)
      : sk.source?.registry === "skills.sh"
        ? `<span class="skill-badge remote">skills.sh</span>`
        : `<span class="skill-badge custom">مخصّصة</span>`;
    const rolesText = (sk.roles ?? []).map(r => ROLE_AR[r] ?? r).join(" · ");
    const fmtText = sk.formats?.length ? ` · الصيغ: ${sk.formats.join(", ")}` : "";

    const row = document.createElement("div");
    row.className = `skill-row ${isOn ? "" : "is-off"}`;
    row.innerHTML = `
      <label class="skill-toggle" title="${isOn ? "تعطيل المهارة" : "تفعيل المهارة"}">
        <input type="checkbox" ${isOn ? "checked" : ""} />
        <span class="toggle-track"></span>
      </label>
      <div class="skill-info">
        <div class="skill-title-row">
          <strong>${esc(sk.title)}</strong>
          ${badge}
          <code class="skill-slug" dir="ltr">${esc(sk.name)}</code>
        </div>
        <div class="skill-when">${esc(sk.when)}</div>
        <div class="skill-meta muted small">الوكلاء: ${esc(rolesText)}${esc(fmtText)}</div>
      </div>
      <div class="skill-actions">
        ${!sk.builtin ? `<button class="ghost-btn danger-btn" data-del="${esc(sk.name)}" title="حذف المهارة">حذف</button>` : ""}
      </div>
    `;

    const cb = row.querySelector<HTMLInputElement>("input[type=checkbox]")!;
    cb.addEventListener("change", async () => {
      const st = await load();
      const disSet = new Set(st.skills?.disabled ?? []);
      const enaSet = new Set(st.skills?.enabled ?? []);
      const defOn = sk.default_enabled !== false;
      if (cb.checked) {
        disSet.delete(sk.name);
        if (!defOn) enaSet.add(sk.name); else enaSet.delete(sk.name);
      } else {
        enaSet.delete(sk.name);
        if (defOn) disSet.add(sk.name); else disSet.delete(sk.name);
      }
      st.skills = { disabled: [...disSet], enabled: [...enaSet] };
      await save(st);
      row.classList.toggle("is-off", !cb.checked);
      const activeNow = skills.filter(x => {
        if (enaSet.has(x.name)) return true;
        if (disSet.has(x.name)) return false;
        return x.default_enabled !== false;
      }).length;
      const h2 = installedCard.querySelector("h2");
      if (h2) h2.textContent = `المهارات المثبّتة (${activeNow} مفعّلة من ${skills.length})`;
    });

    const delBtn = row.querySelector<HTMLButtonElement>("[data-del]");
    delBtn?.addEventListener("click", async () => {
      delBtn.disabled = true;
      delBtn.textContent = "جارٍ الحذف…";
      try {
        const res = await invoke<{ ok: boolean; error?: string }>("remove_custom_skill", { name: sk.name });
        if (res.ok) {
          const st = await load();
          st.skills = { disabled: (st.skills?.disabled ?? []).filter(x => x !== sk.name) };
          await save(st);
          await renderSkillsPage(container, onClose);
        } else {
          showNotice(res.error ?? "تعذّر حذف المهارة", true);
          delBtn.disabled = false;
          delBtn.textContent = "حذف";
        }
      } catch (e) {
        showNotice(String(e), true);
        delBtn.disabled = false;
        delBtn.textContent = "حذف";
      }
    });

    listEl.appendChild(row);
  }

  // --- Card 2: Search & Install from skills.sh ---
  const onlineCard = document.createElement("section");
  onlineCard.className = "card";
  onlineCard.innerHTML = `
    <div class="card-head">
      <div>
        <h2>البحث والتثبيت من <span dir="ltr">skills.sh</span></h2>
        <p class="muted small">ابحث في دليل المهارات المفتوح <span dir="ltr">skills.sh</span> وثبّت أي مهارة بنقرة واحدة لتعمل مع الوكلاء فورًا.</p>
      </div>
    </div>
    <div class="row">
      <input id="sk-search-q" placeholder="ابحث باسم المهارة أو المجال (مثال: arabic, pdf, clinical, excel, legal)…" />
      <button id="sk-search-btn" class="primary">بحث</button>
    </div>
    <div class="quick-chips" id="sk-chips"></div>
    <div id="sk-search-status" class="muted small"></div>
    <div id="sk-search-results" class="skills-list"></div>
  `;
  container.appendChild(onlineCard);

  const qInput = onlineCard.querySelector<HTMLInputElement>("#sk-search-q")!;
  const qBtn = onlineCard.querySelector<HTMLButtonElement>("#sk-search-btn")!;
  const qStatus = onlineCard.querySelector<HTMLElement>("#sk-search-status")!;
  const qResults = onlineCard.querySelector<HTMLElement>("#sk-search-results")!;
  const chipsEl = onlineCard.querySelector<HTMLElement>("#sk-chips")!;

  const runSearch = async (queryText?: string) => {
    const q = (queryText ?? qInput.value).trim();
    if (!q) { qStatus.textContent = "اكتب كلمة للبحث أولًا."; return; }
    qInput.value = q;
    qBtn.disabled = true;
    qStatus.textContent = "جارٍ البحث في skills.sh…";
    qResults.innerHTML = "";
    try {
      const res = await invoke<{ ok: boolean; results?: OnlineSkill[]; error?: string }>("search_online_skills", { query: q, limit: 15 });
      if (!res.ok) {
        qStatus.textContent = res.error ?? "تعذّر البحث.";
        return;
      }
      const rows = res.results ?? [];
      if (!rows.length) {
        qStatus.textContent = "لم يُعثر على مهارات مطابقة — جرّب كلمة إنجليزية أوسع.";
        return;
      }
      qStatus.textContent = `تم العثور على ${rows.length} مهارة من skills.sh:`;
      for (const item of rows) {
        const el = document.createElement("div");
        el.className = "skill-row online-row";
        el.innerHTML = `
          <div class="skill-info">
            <div class="skill-title-row">
              <strong dir="ltr">${esc(item.name)}</strong>
              <span class="skill-badge remote" dir="ltr">${esc(item.source)}</span>
              ${item.installs ? `<span class="muted small">⬇ ${item.installs.toLocaleString()}</span>` : ""}
            </div>
            <div class="skill-meta small">
              <a href="#" class="sk-ext-link" data-url="${esc(item.url)}" dir="ltr">${esc(item.url)}</a>
            </div>
          </div>
          <div class="skill-actions">
            <button class="${item.installed ? "" : "primary"}" data-install ${item.installed ? "disabled" : ""}>
              ${item.installed ? "✓ مثبّتة" : "تثبيت"}
            </button>
          </div>
        `;
        el.querySelector(".sk-ext-link")?.addEventListener("click", (ev) => {
          ev.preventDefault();
          openUrl(item.url).catch(() => {});
        });
        const instBtn = el.querySelector<HTMLButtonElement>("[data-install]")!;
        instBtn.addEventListener("click", async () => {
          instBtn.disabled = true;
          instBtn.textContent = "جارٍ التثبيت…";
          try {
            const ir = await invoke<{ ok: boolean; error?: string }>("install_online_skill", {
              source: item.source,
              skillId: item.skillId,
            });
            if (ir.ok) {
              instBtn.textContent = "✓ مثبّتة";
              instBtn.classList.remove("primary");
              await renderSkillsPage(container, onClose);
            } else {
              showNotice(ir.error ?? "تعذّر تثبيت المهارة", true);
              instBtn.disabled = false;
              instBtn.textContent = "تثبيت";
            }
          } catch (e) {
            showNotice(String(e), true);
            instBtn.disabled = false;
            instBtn.textContent = "تثبيت";
          }
        });
        qResults.appendChild(el);
      }
    } catch (e) {
      qStatus.textContent = "خطأ في الاتصال: " + String(e);
    } finally {
      qBtn.disabled = false;
    }
  };

  for (const ch of QUICK_QUERIES) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip-btn";
    b.textContent = ch.label;
    b.addEventListener("click", () => runSearch(ch.q));
    chipsEl.appendChild(b);
  }
  qBtn.addEventListener("click", () => runSearch());
  qInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); runSearch(); } });

  // --- Card 3: Add Custom Skill (Import SKILL.md or Manual Form) ---
  const addCard = document.createElement("section");
  addCard.className = "card";
  addCard.innerHTML = `
    <div class="card-head">
      <div>
        <h2>إضافة مهارة خاصة بك</h2>
        <p class="muted small">استورد ملف <code dir="ltr">SKILL.md</code> جاهزًا من جهازك، أو أنشئ مهارة جديدة بتعليمات مؤسستك.</p>
      </div>
    </div>
    <div class="row">
      <button id="sk-import-btn" class="primary">📄 استيراد ملف SKILL.md…</button>
      <span id="sk-import-msg" class="muted small"></span>
    </div>
    <details class="options" id="sk-manual-box">
      <summary>＋ إنشاء مهارة يدويًا</summary>
      <div class="options-body">
        <div class="row">
          <div class="field half">
            <label>المعرّف الإنجليزي (مثال: my-policy-review)</label>
            <input id="sk-new-name" dir="ltr" placeholder="my-policy-review" />
          </div>
          <div class="field half">
            <label>عنوان المهارة بالعربية</label>
            <input id="sk-new-title" placeholder="مراجعة سياسات العقود" />
          </div>
        </div>
        <div class="field">
          <label>متى تُستخدم هذه المهارة؟</label>
          <input id="sk-new-when" placeholder="عند مراجعة أو صياغة العقود والاتفاقيات الرسمية" />
        </div>
        <div class="field">
          <label>كلمات التفعيل التلقائي (مفصولة بفاصلة)</label>
          <input id="sk-new-triggers" placeholder="عقد، اتفاقية، بند، التزام، شرط" />
        </div>
        <div class="field">
          <label>تعليمات وقواعد المهارة (Markdown)</label>
          <textarea id="sk-new-body" rows="6" placeholder="اكتب القواعد والتعليمات التفصيلية التي يلتزم بها الوكلاء…"></textarea>
        </div>
        <div class="row">
          <button id="sk-create-btn" class="primary">حفظ المهارة</button>
          <span id="sk-create-msg" class="muted small"></span>
        </div>
      </div>
    </details>
  `;
  container.appendChild(addCard);

  const importBtn = addCard.querySelector<HTMLButtonElement>("#sk-import-btn")!;
  const importMsg = addCard.querySelector<HTMLElement>("#sk-import-msg")!;
  importBtn.addEventListener("click", async () => {
    importBtn.disabled = true;
    importMsg.textContent = "جارٍ الاستيراد…";
    try {
      const res = await invoke<{ ok: boolean; cancelled?: boolean; error?: string }>("import_skill_file");
      if (res.cancelled) {
        importMsg.textContent = "";
      } else if (res.ok) {
        await renderSkillsPage(container, onClose);
      } else {
        importMsg.textContent = res.error ?? "تعذّر استيراد الملف";
      }
    } catch (e) {
      importMsg.textContent = String(e);
    } finally {
      importBtn.disabled = false;
    }
  });

  const createBtn = addCard.querySelector<HTMLButtonElement>("#sk-create-btn")!;
  const createMsg = addCard.querySelector<HTMLElement>("#sk-create-msg")!;
  createBtn.addEventListener("click", async () => {
    const name = addCard.querySelector<HTMLInputElement>("#sk-new-name")!.value.trim();
    const title = addCard.querySelector<HTMLInputElement>("#sk-new-title")!.value.trim();
    const when = addCard.querySelector<HTMLInputElement>("#sk-new-when")!.value.trim();
    const triggersRaw = addCard.querySelector<HTMLInputElement>("#sk-new-triggers")!.value.trim();
    const body = addCard.querySelector<HTMLTextAreaElement>("#sk-new-body")!.value.trim();
    if (!name || !body) {
      createMsg.textContent = "المعرّف وتعليمات المهارة مطلوبان.";
      return;
    }
    const triggers = triggersRaw.split(/[,،]+/).map(x => x.trim()).filter(Boolean);
    createBtn.disabled = true;
    createMsg.textContent = "جارٍ الحفظ…";
    try {
      const res = await invoke<{ ok: boolean; error?: string }>("add_custom_skill", {
        spec: { name, title: title || name, when: when || title || name, body, triggers },
      });
      if (res.ok) {
        await renderSkillsPage(container, onClose);
      } else {
        createMsg.textContent = res.error ?? "تعذّر حفظ المهارة";
      }
    } catch (e) {
      createMsg.textContent = String(e);
    } finally {
      createBtn.disabled = false;
    }
  });
}
