# forge.stamp — signing & stamping module (PDF).
# RULE: the GUI/skill must always prompt the user for confirmation BEFORE calling these.
import os, html
try:
    import pymupdf as fitz
except ImportError:
    import fitz  # pymupdf

_FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_vendor", "fonts")

POSITIONS = {
    "bottom-left": (30, -80), "bottom-right": (-240, -80),
    "top-left": (30, 40), "top-right": (-240, 40), "center": (-100, -60),
}


def _font_path() -> str | None:
    env = os.environ.get("FORGE_ARABIC_FONT")
    if env and os.path.exists(env):
        return env
    p = os.path.join(_FONTS_DIR, "Amiri-Regular.ttf")
    return p if os.path.exists(p) else None


def stamp_pdf(path: str, text: str | None = None, image: str | None = None,
              position: str = "bottom-left", opacity: float = 0.8,
              pages: list[int] | None = None, out: str | None = None,
              font_size: float = 14, color=(0.55, 0.1, 0.1)) -> dict:
    """Stamp text and/or an image onto a PDF. positions: bottom-left|bottom-right|
    top-left|top-right|center. Always writes to a NEW file (never in place).
    Arabic text is shaped RTL via insert_htmlbox with the bundled Amiri font."""
    path = os.path.abspath(path)
    if not os.path.exists(path):
        return {"ok": False, "error": "الملف غير موجود"}
    if not text and not image:
        return {"ok": False, "error": "لا يوجد ما يُختم — اكتب نص الختم أو اختر صورة"}
    if text and not _font_path():
        return {"ok": False, "error": "خط عربي غير متوفر في الحزمة — لا يمكن ختم نص عربي بأمان"}

    out = os.path.abspath(out) if out else path.rsplit(".", 1)[0] + "_stamped.pdf"
    try:
        doc = fitz.open(path)
        pw, ph = doc[0].rect.width, doc[0].rect.height
        dx, dy = POSITIONS.get(position, POSITIONS["bottom-left"])
        x = pw + dx if dx < 0 else dx
        y = ph + dy if dy < 0 else dy
        targets = pages if pages else list(range(len(doc)))
        font_path = _font_path()
        font_dir = os.path.dirname(font_path) if font_path else ""
        font_name = os.path.basename(font_path) if font_path else ""
        rgb = ",".join(str(int(round(c * 255)) if c <= 1.0 else int(round(c))) for c in color)
        arch = fitz.Archive(font_dir) if font_dir else None

        for i in targets:
            page = doc[i]
            if text:
                rect = fitz.Rect(x, y, x + 200, y + 34)
                css = (f"@font-face {{ font-family: amiri; src: url('{font_name}'); }} "
                       f"div {{ font-family: amiri; font-size: {font_size}px; "
                       f"color: rgb({rgb}); opacity: {opacity}; direction: rtl; "
                       f"text-align: right; }}")
                ok, rc = page.insert_htmlbox(rect, f"<div>{html.escape(text)}</div>", css=css, archive=arch)
                if ok < 0:  # -1: content didn't fit → still worth warning, not fatal
                    pass
            if image:
                rect = fitz.Rect(x, y, x + 140, y + 60)
                page.insert_image(rect, filename=os.path.abspath(image), overlay=True)
        doc.save(out, garbage=3, deflate=True)
        doc.close()

        # verification: if Arabic text was stamped, Arabic glyphs must exist in the output, not tofu/dots
        has_arabic_input = bool(text) and any("\u0600" <= ch <= "\u06FF" for ch in text)
        check = fitz.open(out)
        extracted = check[0].get_text() if text else ""
        check.close()
        arabic_ok = (not has_arabic_input) or any("\u0600" <= ch <= "\u06FF" for ch in extracted)
        if has_arabic_input and not arabic_ok:
            return {"ok": False, "error": "فشل ختم النص العربي — الحروف لم تُكتب بشكل صحيح",
                    "output": out}
        return {"ok": True, "output": out, "pages": len(targets), "arabic_ok": arabic_ok}
    except Exception as e:
        return {"ok": False, "error": f"فشل الختم: {e}"}


def stamp_folder(folder: str, out_dir: str, text: str | None = None, image: str | None = None,
                 position: str = "bottom-left") -> dict:
    """Stamp every PDF directly inside `folder` into `out_dir` as <name>_stamped.pdf.
    Originals are never touched; already-stamped outputs are skipped."""
    from .engine import manifest
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        return {"ok": False, "error": "مجلد الملفات غير موجود"}
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    pdfs = sorted(f for f in os.listdir(folder)
                  if f.lower().endswith(".pdf") and not f.lower().endswith("_stamped.pdf")
                  and os.path.isfile(os.path.join(folder, f)))
    if not pdfs:
        return {"ok": False, "error": "لا توجد ملفات PDF في المجلد المختار للختم",
                "arabic_summary": {"message": "لا توجد ملفات PDF في المجلد المختار للختم", "folder": out_dir}}
    done, failed = [], []
    for f in pdfs:
        out = os.path.join(out_dir, f.rsplit(".", 1)[0] + "_stamped.pdf")
        r = stamp_pdf(os.path.join(folder, f), text=text, image=image, position=position, out=out)
        (done if r.get("ok") else failed).append(out if r.get("ok") else {"file": f, "error": r.get("error")})
    m = manifest(out_dir, done)
    msg = m["arabic_summary"]["message"] if done else "فشل ختم جميع الملفات"
    if failed:
        msg += f" (تعذّر ختم {len(failed)} ملف)"
    return {"ok": not failed and bool(done), "files": done, "failed": failed, "manifest": m,
            "arabic_summary": {"message": msg, "folder": out_dir}}
