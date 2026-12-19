# Builds the social-media image set for الكاتب.
#
#   work\venv\Scripts\python.exe marketing\build.py
#
# 1. screens/  — the REAL app UI (app/docforge/index.html markup + src/styles.css), filled
#                with demo data in exactly the shapes main.ts / settings-ui.ts render.
# 2. letter    — a real PDF stamped by forge.stamp (the shipped stamping code).
# 3. posts     — 1080x1080 (and one 1080x1920 story) compositions, rendered with headless Edge.
import os, re, sys, shutil, tempfile, subprocess, html

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SRC = os.path.join(HERE, "src")
OUT = os.path.join(HERE, "out")
SCREENS = os.path.join(OUT, "screens")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
sys.path.insert(0, os.path.join(REPO, "core"))

def url(p: str) -> str:
    return "file:///" + os.path.abspath(p).replace("\\", "/")

def render(html_file: str, png: str, w: int, h: int, scale: int = 1) -> None:
    import time
    if os.path.exists(png):
        os.remove(png)
    os.makedirs(os.path.join(HERE, ".edge"), exist_ok=True)
    for attempt in range(5):  # headless Edge occasionally exits before writing when runs overlap
        # Edge refuses profiles under the system temp folder on some machines — keep it local
        prof = tempfile.mkdtemp(prefix="p-", dir=os.path.join(HERE, ".edge"))
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
                        f"--user-data-dir={prof}", f"--window-size={w},{h}",
                        f"--force-device-scale-factor={scale}", "--virtual-time-budget=3000",
                        f"--screenshot={png}", url(html_file)], timeout=120, capture_output=True)
        if os.path.exists(png):
            break
        time.sleep(2 + attempt * 2)
    assert os.path.exists(png), png
    print("  ✓", os.path.relpath(png, REPO))

def write(name: str, content: str) -> str:
    p = os.path.join(SRC, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(content)
    return p

# ---------------------------------------------------------------- 1. app screens

APP = os.path.join(REPO, "app", "docforge")
FILE = "تقرير_المبيعات_الربع_الثالث.docx"
IN_DIR, OUT_DIR = r"D:\مؤسسة الأفق\تقارير", r"D:\مؤسسة الأفق\مخرجات"

def app_shell(body_patch) -> str:
    raw = open(os.path.join(APP, "index.html"), encoding="utf-8").read()
    body = raw[raw.index("<body>") + 6: raw.index("<script")]
    body = body.replace('src="src/assets/logo.png"', f'src="{url(os.path.join(APP, "src", "assets", "logo.png"))}"')
    body = body_patch(body)
    return f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<link rel="stylesheet" href="{url(os.path.join(APP, 'src', 'styles.css'))}"></head><body>{body}</body></html>"""

SESSIONS = [
    ("✅", "عدّل نسبة النمو لفرع جدة في جدول المبيعات", "١٩‏/١٢‏/٢٠٢٦، ١٠:٤٢ ص", "edit"),
    ("✅", "ختم: معتمد — الإدارة المالية", "١٨‏/١٢‏/٢٠٢٦، ٣:١٥ م", "stamp"),
    ("✅", "تجهيز النمط", "١٧‏/١٢‏/٢٠٢٦، ٩:٠٢ ص", "bootstrap"),
    ("✅", "وحّد صيغة التاريخ في محاضر الاجتماعات", "١٦‏/١٢‏/٢٠٢٦، ١:٣٠ م", "edit"),
]

def sessions_html() -> str:
    return "".join(f'<button class="session-item"><span class="t">{b} {html.escape(t)}</span>'
                   f'<span class="d">{d} · {KIND_AR[k]}</span></button>' for b, t, d, k in SESSIONS)
KIND_AR = {"edit": "تحرير", "create": "إنشاء", "bootstrap": "تجهيز النمط", "stamp": "ختم"}

def line(text, cls="line"):
    return f'<div class="{cls}" dir="auto">{html.escape(text)}</div>'

TRANSCRIPT = "".join([
    line("جارٍ العمل…"),
    line("📂 نُسخت 8 ملفات إلى مجلد الحفظ — لن تُعدَّل ملفاتك الأصلية.", "step"),
    line("🧠 المخطط بدأ العمل…", "step"),
    line(f"   المخطط يفحص بنية {FILE}", "step"),
    line(f"   المخطط يقرأ {FILE}", "step"),
    line("🛠️ الكاتب بدأ العمل…", "step"),
    line(f"   الكاتب يفحص بنية {FILE}", "step"),
    line(f"   الكاتب يعدّل {FILE}", "step"),
    line(f"   الكاتب يتحقق من {FILE}", "step"),
    line("🔍 المراجع بدأ العمل…", "step"),
    line(f"   المراجع يتحقق من {FILE}", "step"),
    line("   المراجع يُصدر حكمه", "step"),
    line("✅ المراجع اعتمد النتيجة.", "step"),
    line("✅ أنجز فريق الكاتبين المهمة. مخرجاتك في المجلد التالي:"),
    line("📁 " + OUT_DIR, "path-line"),
    line("   • " + OUT_DIR + "\\" + FILE),
    line("ملاحظات المراجع: التعديل سليم — جزء واحد تغيّر، والتنسيق واتجاه النص محفوظان."),
])

def work_screen(transcript: str, task_text: str, task_value="edit") -> str:
    def patch(b):
        b = b.replace('<div id="sessions"></div>', f'<div id="sessions">{sessions_html()}</div>')
        b = b.replace('placeholder="اوصف المطلوب', 'placeholder="x').replace(
            '></textarea>', f'>{html.escape(task_text)}</textarea>', 1)
        b = b.replace('<input id="input-folder" readonly', f'<input id="input-folder" readonly value="{IN_DIR}"')
        b = b.replace('<input id="output-folder" readonly', f'<input id="output-folder" readonly value="{OUT_DIR}"')
        b = b.replace(f'<option value="{task_value}"', f'<option selected value="{task_value}"')
        b = b.replace('<section id="transcript" aria-live="polite"></section>',
                      f'<section id="transcript" aria-live="polite">{transcript}</section>')
        return b
    return app_shell(patch)

def settings_screen() -> str:
    card = lambda title, inner: f'<section class="card"><h2>{title}</h2>{inner}</section>'
    prov = ('<div class="prov"><label>١. اختر المزود</label><select><option>Groq</option></select>'
            '<p class="prov-blurb"><span class="badge free">مجاني للبدء</span> مجاني للبدء وسريع جدًا، دون بطاقة ائتمان — الخيار الموصى به.</p>'
            '<label>٢. الصق مفتاح API <button type="button" class="help-btn">؟</button></label>'
            '<div class="key-row"><input type="password" dir="ltr" value="gsk_demo_key_hidden_000000"/>'
            '<button type="button" class="eye">👁</button><button type="button" class="get-key">احصل على مفتاحك ↗</button></div>'
            '<p class="hint">يُحفظ المفتاح على جهازك فقط، ولا يُرسل إلا إلى المزود الذي اخترته.</p>'
            '<button type="button" class="primary check">٣. تحقق وابدأ</button>'
            '<div class="prov-status ok">✓ متصل وجاهز — الموديل: <b dir="ltr">openai/gpt-oss-120b</b></div>'
            '<details class="prov-adv"><summary>متقدم: اختيار الموديل يدويًا</summary></details></div>')
    folder = lambda label, v: (f'<div class="row"><label class="full">{label}</label>'
                               f'<input readonly dir="ltr" value="{v}"/><button>اختيار…</button></div>')
    folders = folder("مجلد ملفاتي (المدخلات)", IN_DIR) + folder("مجلد الحفظ (المخرجات)", OUT_DIR) + \
        folder("مجلد القوالب", r"D:\مؤسسة الأفق\قوالب")
    defaults = ('<label>لغة المستندات الافتراضية</label><select><option>العربية</option></select>'
                '<label>صيغة الإخراج الافتراضية</label><select><option>Word (docx)</option></select>'
                '<label class="inline"><input type="checkbox" checked/> تحقّق تلقائي من الملفات بعد كل تعديل (موصى به)</label>')
    inner = card("مزود الذكاء الاصطناعي", prov) + card("المجلدات", folders) + card("الإعدادات الافتراضية", defaults)
    def patch(b):
        b = b.replace('<div id="sessions"></div>', f'<div id="sessions">{sessions_html()}</div>')
        b = b.replace('<main id="page-work">', '<main id="page-work" hidden>')
        return b.replace('<main id="page-settings" hidden></main>', f'<main id="page-settings">{inner}</main>')
    return app_shell(patch)

def style_pane() -> str:
    fonts = ["Sakkal Majalla", "Simplified Arabic", "Traditional Arabic", "Calibri"]
    colors = ["0B4D3C", "0F766E", "B45309", "1C1917", "E7E5E4"]
    f_html = "".join(f'<div class="font-sample" style="font-family:\'{f}\', Tahoma">{f} — نموذج عربي 123</div>' for f in fonts)
    c_html = "".join(f'<span class="chip" style="background:#{c}"></span>' for c in colors)
    fields = [("contract_no", "رقم العقد", "text", True), ("party_a", "الطرف الأول", "text", True),
              ("start_date", "تاريخ البدء", "date", True), ("amount", "قيمة العقد", "money", False)]
    f_rows = "".join(f'<div class="field-row"><code>{k}</code>{l}<span class="tag{" req" if r else ""}">'
                     f'{"إلزامي" if r else t}</span></div>' for k, l, t, r in fields)
    return (
        line("✅ الإعداد اكتمل — جاهز للاستخدام") + line("📁 " + OUT_DIR + "\\forge-profile", "path-line") +
        '<section class="card sample-pane"><h2>ما استُخلص من ملفاتك (نماذج)</h2>'
        f'<div><label>الخطوط المكتشفة (4)</label><div class="font-samples">{f_html}</div></div>'
        f'<div><label>ألوان الهوية</label><div class="chips">{c_html}</div></div>'
        '<div><label>نصوص الترويسة/التذييل</label><div class="hf-item">مؤسسة الأفق للخدمات — الإدارة المالية</div>'
        '<div class="hf-item">سري — للاستخدام الداخلي فقط</div></div>'
        '<div><label>النماذج والحقول المكتشفة</label>'
        '<details class="form-block" open><summary>🧠 عقد — <i>رسمي قانوني</i></summary>'
        '<div class="mini">الأقسام: التمهيد · البنود · الالتزامات · التوقيعات</div>'
        f'{f_rows}</details>'
        '<details class="form-block"><summary>🧠 محضر اجتماع — <i>إداري موجز</i></summary></details>'
        '<details class="form-block"><summary>📊 تقرير مبيعات — <i>تحليلي</i></summary></details>'
        '</div></section>')

def onboard_screen() -> str:
    def patch(b):
        b = b.replace('<div id="sessions"></div>', '<div id="sessions"><div class="session-item"><span class="d">لا جلسات بعد — ابدأ أول مهمة</span></div></div>')
        return b.replace('<div id="onboard" hidden>', '<div id="onboard">')
    return app_shell(patch)

# ---------------------------------------------------------------- 2. real stamped letter

def stamped_letter(png: str) -> None:
    import fitz
    from forge.stamp import stamp_pdf
    fonts = os.path.join(REPO, "core", "forge", "_vendor", "fonts")
    tmp = tempfile.mkdtemp()
    src, out = os.path.join(tmp, "letter.pdf"), os.path.join(tmp, "letter_stamped.pdf")
    doc = fitz.open(); page = doc.new_page(width=595, height=600)  # half-height sheet keeps the stamp in frame
    css = ("@font-face{font-family:amiri;src:url(Amiri-Regular.ttf)} @font-face{font-family:amiri;font-weight:bold;src:url(Amiri-Bold.ttf)}"
           "*{font-family:amiri;direction:rtl;text-align:right;color:#1c1917} h1{font-size:22px;color:#0b4d3c;margin:0}"
           ".sub{font-size:11px;color:#78716c} p{font-size:13.5px;line-height:1.9;margin:0 0 10px} .meta{font-size:12px}"
           ".sign{margin-top:16px;font-size:13px} .meta{margin-top:6px}")
    body = ("<h1>مؤسسة الأفق للخدمات</h1><div class='sub'>الإدارة المالية — إدارة الموازنة والتخطيط</div><br/>"
            "<div class='meta'>الرقم: م م/٤٢٧/٢٠٢٦ &nbsp;&nbsp;&nbsp; التاريخ: ١٤ جمادى الآخرة ١٤٤٨هـ الموافق ٢٤ نوفمبر ٢٠٢٦م</div><br/>"
            "<p><b>الموضوع: اعتماد موازنة الربع الأول ٢٠٢٧</b></p>"
            "<p>سعادة مدير عام المؤسسة المحترم،</p><p>السلام عليكم ورحمة الله وبركاته، وبعد:</p>"
            "<p>نرفق لسعادتكم مشروع موازنة الربع الأول من عام ٢٠٢٧ بعد مراجعته مع الإدارات المعنية، "
            "وقد رُوعي فيه خفض المصروفات التشغيلية بنسبة ٦٪ مع الحفاظ على مخصصات التدريب والتطوير، "
            "وتوجيه الوفر نحو مشاريع التحول الرقمي المعتمدة في الخطة السنوية.</p>"
            "<p>نأمل التكرم بالاطلاع والتوجيه باعتماد الموازنة ليتسنى البدء في تنفيذها مطلع شهر يناير.</p>"
            "<p>وتفضلوا بقبول فائق الاحترام والتقدير،،،</p>"
            "<div class='sign'><b>المدير المالي</b><br/>أ. سلمان عبدالرحمن</div>")
    page.insert_htmlbox(fitz.Rect(60, 50, 535, 520), body, css=css, archive=fitz.Archive(fonts))
    page.draw_line((60, 104), (535, 104), color=(0.06, 0.46, 0.43), width=1.2)
    doc.save(src); doc.close()
    r = stamp_pdf(src, text="معتمد — الإدارة المالية", position="bottom-left", out=out, font_size=18)
    assert r["ok"] and r["arabic_ok"], r
    pg = fitz.open(out)[0]
    pg.get_pixmap(dpi=170).save(png)
    print("  ✓", os.path.relpath(png, REPO), "(stamped by forge.stamp)")

# ---------------------------------------------------------------- 3. posts

TEAL, DEEP, PAPER, INK, MUTED = "#0f766e", "#0b4d3c", "#f6f3ec", "#1c1917", "#6b625a"
LOGO = url(os.path.join(REPO, "brand", "logo.svg"))
FONTS = url(os.path.join(REPO, "core", "forge", "_vendor", "fonts"))
SHOT = lambda n: url(os.path.join(SCREENS, n))

GRAIN = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'>"
         "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' stitchTiles='stitch'/>"
         "<feColorMatrix values='0 0 0 0 0.35  0 0 0 0 0.3  0 0 0 0 0.22  0 0 0 .07 0'/></filter>"
         "<rect width='100%' height='100%' filter='url(%23n)'/></svg>")

BASE_CSS = f"""
@font-face {{ font-family: Amiri; src: url('{FONTS}/Amiri-Regular.ttf'); }}
@font-face {{ font-family: Amiri; font-weight: 700; src: url('{FONTS}/Amiri-Bold.ttf'); }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; }}
html {{ width: var(--w); height: var(--h); overflow: hidden; }}
body {{ width: var(--w); height: var(--h); overflow: hidden; position: relative;
  font-family: "Segoe UI", Tahoma, sans-serif; color: {INK}; direction: rtl;
  background: {PAPER} url("{GRAIN}"); }}
body.dark {{ background: {DEEP} url("{GRAIN}"); color: #f4f1ea; }}
.pad {{ position: absolute; inset: 0; padding: 78px 84px; display: flex; flex-direction: column; }}
h1 {{ font-family: Amiri, serif; font-weight: 700; font-size: 84px; line-height: 1.25; margin: 0; color: {DEEP}; }}
.dark h1 {{ color: #fff; }}
h2 {{ font-family: Amiri, serif; font-weight: 700; font-size: 46px; margin: 0; color: {DEEP}; }}
.lead {{ font-size: 33px; line-height: 1.6; color: {MUTED}; margin: 18px 0 0; }}
.dark .lead {{ color: #cfe7e1; }}
.kicker {{ font-size: 24px; font-weight: 700; color: {TEAL}; letter-spacing: 0; margin-bottom: 30px; }}
.dark .kicker {{ color: #7dd3c0; }}
.brandbar {{ position: absolute; bottom: 54px; right: 84px; left: 84px; display: flex; align-items: center; gap: 14px;
  font-family: Amiri, serif; font-weight: 700; font-size: 36px; color: {DEEP}; }}
.dark .brandbar {{ color: #fff; }}
.brandbar img {{ width: 50px; height: 50px; }}
.brandbar .sp {{ flex: 1; }}
.brandbar small {{ font-family: "Segoe UI", Tahoma; font-weight: 400; font-size: 21px; color: {MUTED}; }}
.dark .brandbar small {{ color: #a7d8cd; }}
.window {{ background: #fff; border-radius: 16px; overflow: hidden; border: 1px solid #ded8cc;
  box-shadow: 0 30px 70px rgba(60,45,20,.18), 0 6px 16px rgba(60,45,20,.08); }}
.titlebar {{ height: 38px; background: #f5f5f4; border-bottom: 1px solid #e7e5e4; display: flex; align-items: center;
  padding: 0 14px; gap: 10px; font-size: 15px; color: {MUTED}; direction: ltr; }}
.titlebar .ctl {{ margin-left: auto; display: flex; gap: 18px; font-size: 14px; color: #a8a29e; }}
.titlebar img {{ width: 18px; height: 18px; }}
.window > img.shot {{ display: block; width: 100%; }}
.pill {{ align-self: flex-start; display: inline-flex; align-items: center; gap: 10px; background: #e6f2ef; color: {DEEP};
  border-radius: 999px; padding: 10px 22px; font-size: 25px; font-weight: 600; }}
"""

def page(name, w, h, body, extra_css="", dark=False):
    return write(name, f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
:root {{ --w: {w}px; --h: {h}px; }} {BASE_CSS} {extra_css}</style></head>
<body class="{'dark' if dark else ''}">{body}</body></html>""")

def brandbar(note="مصنع المستندات العربية"):
    return (f'<div class="brandbar"><img src="{LOGO}"/><span>الكاتب</span><span class="sp"></span>'
            f'<small>{note}</small></div>')

def window(shot, height=None, offset=0):
    crop_css = f"height:{height}px;" if height else ""
    return (f'<div class="window"><div class="titlebar"><img src="{LOGO}"/>الكاتب — مصنع المستندات'
            f'<span class="ctl">—&nbsp;&nbsp;☐&nbsp;&nbsp;✕</span></div>'
            f'<div style="overflow:hidden;{crop_css}"><img class="shot" src="{SHOT(shot)}" style="display:block;width:100%;margin-top:-{offset}px"/></div></div>')

POSTS = []

def post(slug, w=1080, h=1080, dark=False):
    def deco(fn):
        POSTS.append((slug, w, h, dark, fn)); return fn
    return deco

@post("01-logo", dark=True)
def _():
    return (f'<div class="pad" style="align-items:center;justify-content:center;text-align:center">'
            f'<div style="background:#fff;border-radius:44px;padding:36px;box-shadow:0 30px 80px rgba(0,0,0,.35)">'
            f'<img src="{LOGO}" style="width:300px;height:300px;display:block"/></div>'
            f'<h1 style="font-size:150px;margin-top:40px">الكاتب</h1>'
            f'<div class="lead" style="font-size:38px;margin-top:0">مصنع المستندات العربية</div></div>'), ""

@post("02-launch")
def _():
    return (f'<div class="pad"><div class="kicker">إصدار جديد · 0.1.1</div>'
            f'<h1>مستنداتك العربية<br/>تُحرَّر بالذكاء الاصطناعي</h1>'
            f'<div class="lead">Word و Excel و PowerPoint و PDF — بتنسيقها واتجاهها كما هما.</div>'
            f'<div style="margin-top:46px;margin-left:-180px">{window("work.png", 470)}</div></div>'
            + brandbar("متاح الآن لنظام Windows")), ""

@post("03-live-progress")
def _():
    return (f'<div class="pad"><div class="kicker">شاهد العمل وهو يحدث</div>'
            f'<h1 style="font-size:70px">اطلب بالعربية…<br/>وتابع كل خطوة مباشرة</h1>'
            f'<div style="margin-top:40px;margin-left:-180px">{window("work.png", 560, 330)}</div></div>'
            + brandbar()), ""

@post("04-three-agents")
def _():
    cards = [("🧠", "المخطط", "يقرأ طلبك ويفحص ملفاتك، ثم يضع خطة التنفيذ."),
             ("🛠️", "الكاتب", "ينفّذ تعديلات دقيقة بأسلوب مؤسستك ومصطلحاتها."),
             ("🔍", "المراجع", "يتحقق من سلامة كل ملف، فيعتمده أو يطلب تصحيحه.")]
    html_cards = "".join(
        f'<div class="ag"><div class="ic">{i}</div><div><h2>{n}</h2><div class="d">{d}</div></div></div>'
        for i, n, d in cards)
    css = (".ag{display:flex;gap:30px;align-items:center;background:#fff;border:1px solid #e4ddd0;border-radius:26px;"
           "padding:30px 36px;box-shadow:0 10px 30px rgba(60,45,20,.07)} .ag .ic{font-size:66px;width:110px;height:110px;"
           "border-radius:28px;background:#e6f2ef;display:flex;align-items:center;justify-content:center;flex:none}"
           ".ag .d{font-size:28px;color:#6b625a;line-height:1.5;margin-top:4px} .list{display:flex;flex-direction:column;gap:24px;margin-top:44px}"
           ".arrow{color:#0f766e;font-size:30px;text-align:center;margin:-12px 0}")
    return (f'<div class="pad"><div class="kicker">كيف يعمل الكاتب؟</div><h1 style="font-size:76px">فريق من ثلاثة وكلاء</h1>'
            f'<div class="list">{html_cards}</div></div>' + brandbar()), css

@post("05-originals-safe")
def _():
    folder = lambda title, sub, files, tint: (
        f'<div class="fd" style="--t:{tint}"><div class="tab"></div><div class="body"><div class="ft">{title}</div>'
        f'<div class="fs">{sub}</div>' + "".join(f'<div class="file">📄 {f}</div>' for f in files) + '</div></div>')
    files = ["تقرير_المبيعات.docx", "الموازنة.xlsx", "العرض_السنوي.pptx"]
    css = (".flow{display:flex;align-items:center;gap:26px;margin-top:60px} .fd{flex:1;position:relative}"
           ".fd .tab{width:150px;height:34px;background:var(--t);border-radius:14px 14px 0 0;margin-right:24px}"
           ".fd .body{background:var(--t);border-radius:0 22px 22px 22px;padding:28px 26px;min-height:360px}"
           ".ft{font-family:Amiri;font-weight:700;font-size:40px;color:#0b4d3c} .fs{font-size:22px;color:#4b5a55;margin-bottom:16px}"
           ".file{background:rgba(255,255,255,.8);border-radius:12px;padding:12px 16px;font-size:23px;margin-top:10px}"
           ".mid{font-size:64px;color:#0f766e;flex:none;text-align:center} .mid small{display:block;font-size:20px;color:#6b625a}")
    return (f'<div class="pad"><div class="kicker">أمان ملفاتك أولًا</div>'
            f'<h1 style="font-size:76px">ملفاتك الأصلية<br/>لا تُلمَس أبدًا</h1>'
            f'<div class="lead">يعمل الوكلاء على نسخ في مجلد الحفظ، ولا يصلون لأي ملف خارجه.</div>'
            f'<div class="flow">{folder("ملفاتك", "تبقى كما هي 🔒", files, "#efe7d6")}'
            f'<div class="mid">←<small>نسخ</small></div>'
            f'{folder("مجلد الحفظ", "هنا تتم التعديلات ✍️", files, "#d7ece7")}</div></div>' + brandbar()), css

@post("06-stamp")
def _():
    css = (".paper{position:absolute;left:66px;top:350px;width:580px;transform:rotate(-2.5deg);"
           "box-shadow:0 30px 60px rgba(60,45,20,.22),0 4px 10px rgba(60,45,20,.1);border-radius:4px;overflow:hidden;background:#fff}"
           ".paper img{display:block;width:100%} .txt{position:absolute;right:84px;top:370px;width:300px}"
           ".txt .lead{font-size:29px}")
    return (f'<div class="pad"><div class="kicker">الختم والتوقيع</div>'
            f'<h1 style="font-size:72px">ختم عربي سليم الحروف<br/>بعد تأكيدك فقط</h1></div>'
            f'<div class="paper"><img src="{SHOT("letter.png")}"/></div>'
            f'<div class="txt"><div class="lead">اختر المجلد واكتب نص الختم، فيُختم كل ملف PDF في نسخة جديدة — والأصل كما هو.</div>'
            f'<div class="pill" style="margin-top:28px">✓ يعمل بلا إنترنت</div></div>' + brandbar()), css

@post("07-surgical-edit")
def _():
    rows = [("الرياض", "٤٫٢ مليون", "+5%", None), ("جدة", "٣٫٦ مليون", "+8%", "+9.1%"), ("الدمام", "٢٫١ مليون", "+3%", None)]
    def table(after):
        tr = ""
        for city, sales, g, new in rows:
            if new and after:
                cell = f'<td class="hit"><span dir="ltr">{new}</span></td>'
            elif new:
                cell = f'<td class="old"><span dir="ltr">{g}</span></td>'
            else:
                cell = f'<td><span dir="ltr">{g}</span></td>'
            tr += f"<tr><td>{city}</td><td>{sales}</td>{cell}</tr>"
        return f'<table><tr><th>الفرع</th><th>المبيعات</th><th>النمو</th></tr>{tr}</table>'
    css = (".cmp{display:flex;gap:26px;margin-top:46px} .doc{flex:1;background:#fff;border:1px solid #e4ddd0;border-radius:18px;"
           "padding:26px;box-shadow:0 14px 34px rgba(60,45,20,.08)} .doc .l{font-size:22px;font-weight:700;color:#6b625a;margin-bottom:14px}"
           "table{width:100%;border-collapse:collapse;font-size:25px} th{background:#0f766e;color:#fff;padding:12px;font-weight:600}"
           "td{border-bottom:1px solid #eee;padding:13px 10px;text-align:center} .old{background:#fde8e8;color:#9b1c1c;text-decoration:line-through}"
           ".hit{background:#d7f3e9;color:#065f46;font-weight:700} .fact{margin-top:38px;font-size:29px;color:#4b5a55;line-height:1.6}"
           ".fact b{color:#0b4d3c}")
    return (f'<div class="pad"><div class="kicker">تعديل جراحي</div><h1 style="font-size:72px">تُعدَّل الخلية المطلوبة…<br/>ويبقى كل شيء آخر</h1>'
            f'<div class="cmp"><div class="doc"><div class="l">قبل</div>{table(False)}</div>'
            f'<div class="doc"><div class="l">بعد</div>{table(True)}</div></div>'
            f'<div class="fact">تغيّر جزء واحد فقط من أجزاء الملف — <b>والباقي مطابق بايتًا ببايت</b>، مع الحفاظ على اتجاه النص من اليمين لليسار.</div></div>'
            + brandbar()), css

@post("08-learns-your-style")
def _():
    return (f'<div class="pad"><div class="kicker">يتعلّم أسلوب مؤسستك</div>'
            f'<h1 style="font-size:70px">أعطه ملفاتك القديمة…<br/>ويستخلص نمطك</h1>'
            f'<div class="lead" style="font-size:29px">الخطوط والألوان والترويسات والنماذج وحقولها — ليكتب بأسلوبكم أنتم.</div>'
            f'<div style="margin-top:34px;margin-left:-190px">{window("style.png", 470, 300)}</div></div>'
            + brandbar()), ""

@post("09-three-steps")
def _():
    steps = [("١", "أدخل مفتاحك", "من الإعدادات — يُحفظ على جهازك."),
             ("٢", "اختر مجلدين", "مجلد ملفاتك، ومجلد الحفظ للنتائج."),
             ("٣", "اكتب طلبك بالعربية", "وتابع الوكلاء حتى تُسلَّم ملفاتك.")]
    s = "".join(f'<div class="st"><div class="n">{n}</div><div><h2>{t}</h2><div class="d">{d}</div></div></div>' for n, t, d in steps)
    css = (".steps{margin-top:56px;display:flex;flex-direction:column;gap:30px} .st{display:flex;gap:32px;align-items:center}"
           ".n{width:118px;height:118px;flex:none;border-radius:50%;background:#0f766e;color:#fff;font-family:Amiri;font-weight:700;"
           "font-size:66px;display:flex;align-items:center;justify-content:center;box-shadow:0 10px 24px rgba(15,118,110,.3)}"
           ".st h2{font-size:52px} .st .d{font-size:29px;color:#6b625a}")
    return (f'<div class="pad"><div class="kicker">ابدأ في دقيقتين</div><h1>ثلاث خطوات فقط</h1>'
            f'<div class="steps">{s}</div></div>' + brandbar()), css

@post("10-your-key")
def _():
    return (f'<div class="pad"><div class="kicker">خصوصيتك</div><h1 style="font-size:72px">مفتاحك على جهازك<br/>والمزوّد باختيارك</h1>'
            f'<div class="lead" style="font-size:29px">Groq وGemini وOpenAI وClaude وغيرها — اختر المزود، الصق المفتاح، والباقي علينا. ابدأ مجانًا.</div>'
            f'<div style="margin-top:36px;margin-left:-200px">{window("settings.png", 470)}</div></div>'
            + brandbar()), ""

@post("11-formats")
def _():
    fm = [("W", "Word", "#2b579a"), ("X", "Excel", "#217346"), ("P", "PowerPoint", "#b7472a"), ("PDF", "PDF", "#b30b00")]
    tiles = "".join(f'<div class="tile"><div class="b" style="background:{c}">{l}</div><div class="n">{n}</div></div>' for l, n, c in fm)
    css = (".tiles{display:grid;grid-template-columns:1fr 1fr;gap:28px;margin-top:56px} .tile{background:#fff;border:1px solid #e4ddd0;"
           "border-radius:26px;padding:30px;display:flex;align-items:center;gap:26px;box-shadow:0 10px 26px rgba(60,45,20,.06)}"
           ".b{width:96px;height:96px;border-radius:20px;color:#fff;font-weight:800;font-size:40px;display:flex;align-items:center;"
           "justify-content:center;direction:ltr} .n{font-size:38px;font-weight:600}"
           ".rtl{margin-top:44px;font-family:Amiri;font-size:44px;color:#0b4d3c;display:flex;align-items:center;gap:18px}")
    return (f'<div class="pad"><div class="kicker">من اليمين إلى اليسار… كما يجب</div><h1 style="font-size:76px">كل صيغ المكتب<br/>بالعربية الصحيحة</h1>'
            f'<div class="tiles">{tiles}</div>'
            f'<div class="rtl">⟵ الاتجاه والتنسيق والهوية محفوظة بعد كل تعديل</div></div>' + brandbar()), css

@post("12-story-download", h=1920, dark=True)
def _():
    css = ".pad{padding:120px 84px} .brandbar{bottom:90px}"
    return (f'<div class="pad"><div style="display:flex;align-items:center;gap:22px">'
            f'<div style="background:#fff;border-radius:26px;padding:14px"><img src="{LOGO}" style="width:110px;height:110px;display:block"/></div>'
            f'<span style="font-family:Amiri;font-weight:700;font-size:80px">الكاتب</span></div>'
            f'<h1 style="font-size:104px;margin-top:90px">مستنداتك العربية<br/>بمساعدة فريق<br/>من الوكلاء</h1>'
            f'<div class="lead" style="font-size:38px">تحرير · تجهيز النمط · ختم — بالعربية من البداية للنهاية.</div>'
            f'<div style="margin-top:70px;margin-left:-260px">{window("work.png", 560, 330)}</div>'
            f'<div style="margin-top:80px" class="pill">⬇ نزّله الآن — Windows 10 / 11</div></div>'
            + brandbar("الإصدار 0.1.1")), css

# ---------------------------------------------------------------- main

def main():
    os.makedirs(SRC, exist_ok=True); os.makedirs(SCREENS, exist_ok=True)
    print("screens:")
    render(write("screen_work.html", work_screen(TRANSCRIPT, "عدّل نسبة النمو لفرع جدة في جدول المبيعات إلى 9.1% وحدّث فقرة الملخص بما يتوافق")),
           os.path.join(SCREENS, "work.png"), 1280, 1100, 2)
    render(write("screen_settings.html", settings_screen()), os.path.join(SCREENS, "settings.png"), 1280, 820, 2)
    render(write("screen_style.html", work_screen(style_pane(), "", "bootstrap")), os.path.join(SCREENS, "style.png"), 1280, 1100, 2)
    render(write("screen_onboard.html", onboard_screen()), os.path.join(SCREENS, "onboarding.png"), 1280, 820, 2)
    stamped_letter(os.path.join(SCREENS, "letter.png"))
    print("posts:")
    for slug, w, h, dark, fn in POSTS:
        body, css = fn()
        render(page(f"post_{slug}.html", w, h, body, css, dark), os.path.join(OUT, f"{slug}.png"), w, h, 1)
    print("logo:")
    render(os.path.join(REPO, "brand", "logo.svg"), os.path.join(OUT, "logo-1024.png"), 1024, 1024, 1)
    render(os.path.join(REPO, "brand", "logo-lockup.svg"), os.path.join(OUT, "logo-lockup.png"), 1600, 660, 1)

if __name__ == "__main__":
    main()
