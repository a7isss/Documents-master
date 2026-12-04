# forge.stamp — signing & stamping module (PDF).
# RULE: the GUI/skill must always prompt the user for confirmation BEFORE calling these.
import os, fitz  # pymupdf


def stamp_pdf(path: str, text: str | None = None, image: str | None = None,
              position: str = "bottom-left", opacity: float = 0.8,
              pages: list[int] | None = None, out: str | None = None,
              font_size: float = 12, color=(0.55, 0.1, 0.1)) -> dict:
    """Stamp text and/or an image onto a PDF. positions: bottom-left|bottom-right|
    top-left|top-right|center. Always writes to a NEW file (never in place)."""
    path = os.path.abspath(path)
    if not os.path.exists(path):
        return {"ok": False, "error": f"file not found: {path}"}
    if not text and not image:
        return {"ok": False, "error": "nothing to stamp: provide text or image"}
    out = os.path.abspath(out) if out else path.rsplit(".", 1)[0] + "_stamped.pdf"
    try:
        doc = fitz.open(path)
        targets = pages if pages else list(range(len(doc)))
        pos_map = {
            "bottom-left": (30, doc[0].rect.height - 50),
            "bottom-right": (doc[0].rect.width - 220, doc[0].rect.height - 50),
            "top-left": (30, 30),
            "top-right": (doc[0].rect.width - 220, 30),
            "center": (doc[0].rect.width / 2 - 80, doc[0].rect.height / 2),
        }
        if position not in pos_map:
            return {"ok": False, "error": f"position must be one of {list(pos_map)}"}
        x, y = pos_map[position]
        for i in targets:
            page = doc[i]
            if text:
                # amiri-ready: pymupdf ships CJK/base14; Arabic needs a TTF we can inject.
                try:
                    page.insert_text((x, y), text, fontsize=font_size, color=color,
                                     opacity=opacity, fontname="amiri",
                                     fontfile=os.environ.get("FORGE_ARABIC_FONT"))
                except Exception:
                    page.insert_text((x, y), text, fontsize=font_size, color=color, opacity=opacity)
            if image:
                rect = fitz.Rect(x, y, x + 140, y + 60)
                page.insert_image(rect, filename=os.path.abspath(image), overlay=True)
        doc.save(out, garbage=3, deflate=True)
        doc.close()
        return {"ok": True, "output": out, "pages": len(targets)}
    except Exception as e:
        return {"ok": False, "error": str(e)}
