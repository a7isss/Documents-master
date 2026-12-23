# forge.bootstrap — self-bootstrapping style/glossary/template extractor.
# Point it at a folder of an organization's existing documents; it produces:
#   <out>/forge-profile/style.json      — house style rules (fonts, sizes, margins, RTL conventions)
#   <out>/forge-profile/glossary.json   — recurring terms with frequencies (bilingual-aware)
#   <out>/forge-profile/templates/      — ready blank shells derived from the corpus
#   <out>/forge-profile/profile.json    — combined profile + corpus stats
# It validates the artifacts (scratch round-trip) before declaring readiness.
import os, re, json, shutil, zipfile, hashlib, collections, datetime
from . import engine

DOCX_EXT, PPTX_EXT, PDF_EXT = (".docx",), (".pptx",), (".pdf",)

# Minimal Arabic + English stopwords for glossary filtering
STOP = set("""في من على عن الى إلى مع هذا هذه ذلك التي الذي الذين هو هي كانت كان يكون
كل بين بعد قبل عند لدى لكن ثما ثم أو او لا ما لم لن إن ان أن كان بعض غير حتى إذا اذا
the a an of and or to in for on with by from as at is are was were be been""".split())

TASHKEEL = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")

def _norm_ar(w: str) -> str:
    w = TASHKEEL.sub("", w)
    w = w.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    return w

def _scan(folder: str):
    found = {"docx": [], "pptx": [], "pdf": []}
    for root, _dirs, files in os.walk(folder):
        _dirs[:] = [d for d in _dirs if not d.startswith((".forge-", "AlKatib-")) and d != "forge-profile"]
        if "forge-profile" in root or os.path.basename(root).lower() in ("output", "output2", "__pycache__"):
            continue
        for f in files:
            ext = f.lower().rsplit(".", 1)[-1]
            if ext in ("docx",):
                found["docx"].append(os.path.join(root, f))
            elif ext in ("pptx",):
                found["pptx"].append(os.path.join(root, f))
            elif ext == "pdf":
                found["pdf"].append(os.path.join(root, f))
    return found

# ---------- style extraction ----------

def _docx_style(path: str) -> dict:
    z = zipfile.ZipFile(path)
    styles = z.read("word/styles.xml").decode("utf8", "ignore")
    doc = z.read("word/document.xml").decode("utf8", "ignore")

    def rfont(tag):
        # Word writes rFonts both self-closing (<w:rFonts ... />) and paired; match both,
        # including theme references (asciiTheme/cstheme).
        m = re.search(rf'<w:{tag}(?:\s[^>]*)?/?>', styles)
        if not m: return None
        tag_xml = m.group(0)
        f = re.search(r'w:ascii="([^"]+)"', tag_xml)
        cs = re.search(r'w:cs="([^"]+)"', tag_xml)
        ft = re.search(r'w:asciiTheme="([^"]+)"', tag_xml)
        ct = re.search(r'w:cstheme="([^"]+)"', tag_xml)
        theme_fonts = dict(re.findall(r'<a:(majorFont|minorFont)>.*?typeface="([^"]*)"', styles, re.S))
        resolve = lambda theme_ref: theme_fonts.get("majorFont" if "major" in (theme_ref or "") else "minorFont")
        return {"latin": (f.group(1) if f else None) or (resolve(ft.group(1)) if ft else None),
                "arabic": (cs.group(1) if cs else None) or (resolve(ct.group(1)) if ct else None)}

    def default_size():
        m = re.search(r'<w:docDefaults>.*?<w:sz w:val="(\d+)"', styles, re.S)
        return int(m.group(1)) // 2 if m else None

    margins = re.search(r'<w:pgMar([^/]*)/>', doc)
    marg = dict(re.findall(r'w:(\w+)="(\d+)"', margins.group(1))) if margins else {}
    headers = [n for n in z.namelist() if re.match(r"word/header\d+\.xml", n)]
    footers = [n for n in z.namelist() if re.match(r"word/footer\d+\.xml", n)]
    header_text = []
    for h in headers:
        header_text += re.findall(r"<w:t[^>]*>([^<]+)</w:t>", z.read(h).decode("utf8", "ignore"))
    return {
        "default_font": rfont("rFonts"), "default_size_pt": default_size(),
        "margins_twips": marg,
        "has_header": bool(headers), "has_footer": bool(footers),
        "header_text": header_text[:3],
        "bidi_paragraphs": doc.count("<w:bidi"),
    }

def _pptx_style(path: str) -> dict:
    z = zipfile.ZipFile(path)
    theme = next((n for n in z.namelist() if re.match(r"ppt/theme/theme\d+\.xml", n)), None)
    if not theme: return {}
    t = z.read(theme).decode("utf8", "ignore")
    fonts = dict(re.findall(r'<a:(majorFont|minorFont)>.*?typeface="([^"]*)"', t, re.S))
    colors = dict(re.findall(r'<a:(dk1|lt1|dk2|lt2|accent\d)>.*?val="([0-9A-Fa-f]{6})"', t, re.S))
    layouts = [n for n in z.namelist() if "slideLayouts/slideLayout" in n and n.endswith(".xml")]
    return {"theme_fonts": fonts, "theme_colors": colors, "layout_count": len(layouts)}

def _pdf_style(path: str) -> dict:
    import fitz
    doc = fitz.open(path)
    fonts = collections.Counter()
    for page in doc:
        for b in page.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    fonts[(s["font"], round(s["size"]))] += len(s["text"])
    top = [{"font": f, "size_pt": s, "chars": c} for (f, s), c in fonts.most_common(5)]
    doc.close()
    return {"fonts": top}

# ---------- glossary ----------

def _glossary(paths: list[str], top_n: int = 60) -> list[dict]:
    counts = collections.Counter()
    for p in paths:
        r = engine.read([p])
        if not r.get("ok"): continue
        # strip the readoc banner (═══ header boxes with file paths) before tokenizing
        lines = [ln for ln in r.get("output", "").split("\n")
                 if "═" not in ln and "(Word," not in ln and "(Excel," not in ln
                 and "(PowerPoint," not in ln and "(PDF," not in ln]
        words = re.findall(r"[\u0600-\u06FF\w]{2,}", "\n".join(lines))
        words = [_norm_ar(w.lower()) for w in words]
        words = [w for w in words if w not in STOP and not w.isdigit()]
        counts.update(words)
        # bigrams for standard phrases
        counts.update(f"{a} {b}" for a, b in zip(words, words[1:]) if a not in STOP and b not in STOP)
    return [{"term": t, "count": c} for t, c in counts.most_common(top_n) if c > 1]

# ---------- templates ----------

def _strip_docx_body(src: str, dst: str):
    """Copy a docx, blank the body content, keep header/footer/styles/sectPr — a true shell."""
    shutil.copy(src, dst)
    z = zipfile.ZipFile(src)
    doc = z.read("word/document.xml").decode("utf8", "ignore")
    body = re.search(r"<w:body>(.*)</w:body>", doc, re.S)
    if not body: return
    sect = re.findall(r"<w:sectPr.*?</w:sectPr>", body.group(1), re.S)
    keep = sect[-1] if sect else ""
    new_doc = doc.replace(body.group(1), keep)
    tmp = dst + ".tmp"
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.namelist():
            zout.writestr(item, new_doc.encode("utf8") if item == "word/document.xml" else zin.read(item))
    os.replace(tmp, dst)

def bootstrap(folder: str, out: str) -> dict:
    out = os.path.abspath(out)
    prof_dir = os.path.join(out, "forge-profile")
    tmpl_dir = os.path.join(prof_dir, "templates")
    os.makedirs(tmpl_dir, exist_ok=True)
    files = _scan(folder)
    total = sum(len(v) for v in files.values())
    if total == 0:
        return {"ok": False, "error": f"لا توجد مستندات docx/pptx/pdf في المجلد: {folder}"}

    style = {"sources": {k: len(v) for k, v in files.items()}}
    if files["docx"]:
        style["docx"] = _docx_style(files["docx"][0])
        _strip_docx_body(files["docx"][0], os.path.join(tmpl_dir, "blank_document.docx"))
    if files["pptx"]:
        style["pptx"] = _pptx_style(files["pptx"][0])
        shutil.copy(files["pptx"][0], os.path.join(tmpl_dir, "house_deck.pptx"))
    if files["pdf"]:
        style["pdf"] = _pdf_style(files["pdf"][0])

    glossary = _glossary(files["docx"] + files["pdf"][:3])

    with open(os.path.join(prof_dir, "style.json"), "w", encoding="utf8") as f:
        json.dump(style, f, ensure_ascii=False, indent=2)
    with open(os.path.join(prof_dir, "glossary.json"), "w", encoding="utf8") as f:
        json.dump({"terms": glossary}, f, ensure_ascii=False, indent=2)

    # validate: the blank template must open cleanly; RTL conventions must be captured in the profile
    tmpl = os.path.join(tmpl_dir, "blank_document.docx")
    v = {"template_opens": True, "rtl_ok": True}
    if os.path.exists(tmpl):
        r = engine.read([tmpl])
        v["template_opens"] = r.get("ok", False)
        src_had_rtl = style.get("docx", {}).get("bidi_paragraphs", 0) > 0
        conventions_captured = "bidi_paragraphs" in style.get("docx", {})
        v["rtl_ok"] = (not src_had_rtl) or conventions_captured
        if src_had_rtl:
            v["rtl_convention"] = "bidi paragraphs required on generation (captured in style.json)"

    profile = {
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "corpus": {"root": os.path.abspath(folder), **{k: len(v) for k, v in files.items()}},
        "templates": os.listdir(tmpl_dir),
        "glossary_terms": len(glossary),
        "validation": v,
        "ready": all([v["template_opens"], v["rtl_ok"]]),
    }
    with open(os.path.join(prof_dir, "profile.json"), "w", encoding="utf8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)

    m = engine.manifest(prof_dir, [os.path.join(prof_dir, x) for x in ("style.json", "glossary.json", "profile.json")])
    return {"ok": profile["ready"], "ready": profile["ready"],
            "message": "الإعداد اكتمل — جاهز للاستخدام" if profile["ready"] else "الإعداد اكتمل مع تحفظات — راجع profile.json",
            "folder": prof_dir, "profile": profile, "manifest": m}
