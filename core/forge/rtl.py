# forge.rtl — Arabic/RTL audit and repair for docx/pptx, wrapping the vendored
# arabic-rtl-fixer scripts (MIT, ibadwi/arabic-rtl-fixer-ai-skill) with الكاتب's safety rules:
#   * audit is read-only
#   * repair writes a temp copy, passes our QA gate (all parts kept, no undeclared prefixes,
#     strict audit clean of errors), and only then replaces the workspace file
#   * namespace prefixes are preserved: ElementTree renames unregistered prefixes (ns0…) and
#     drops unused declarations, which leaves mc:Ignorable="w14 wp14" pointing at undeclared
#     prefixes — Word reports that as unreadable content. We register every original prefix
#     before repair and restore any root declaration the serializer dropped.
import os, re, sys, zipfile, importlib.util
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills", "arabic-rtl-fixer", "scripts")
_MODS: dict = {}


def _mod(kind: str):
    if kind not in _MODS:
        spec = importlib.util.spec_from_file_location(f"forge_vendor_arabic_{kind}",
                                                      os.path.join(_SCRIPTS, f"arabic_{kind}.py"))
        m = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = m  # dataclasses resolve their module through sys.modules
        spec.loader.exec_module(m)
        _MODS[kind] = m
    return _MODS[kind]


def _kind(path: str) -> str | None:
    ext = path.rsplit(".", 1)[-1].lower()
    return ext if ext in ("docx", "pptx") else None


def _issues(result, limit: int = 25) -> list[dict]:
    return [{"severity": i.severity, "code": i.code, "where": i.part + (f" ¶{i.paragraph}" if getattr(i, "paragraph", None) else ""),
             "message": i.message} for i in result.issues[:limit]]


def audit(path: str, *, limit=25) -> dict:
    """Read-only structural audit of Arabic/RTL properties."""
    kind = _kind(path)
    if not kind:
        return {"ok": False, "tool": "rtl_audit", "error": "فحص RTL متاح لملفات docx وpptx فقط"}
    if not os.path.isfile(path):
        return {"ok": False, "tool": "rtl_audit", "error": f"الملف غير موجود: {path}"}
    m = _mod(kind)
    try:
        r = m.audit_docx(Path(path)) if kind == "docx" else m.audit_pptx(Path(path))
    except Exception as e:
        return {"ok": False, "tool": "rtl_audit", "error": f"تعذّر فحص الملف: {e}"}
    c = r.counts()
    return {"ok": True, "tool": "rtl_audit", "file": path, "passed": c["error"] == 0,
            "counts": c, "issues": _issues(r, limit),
            "hint": "شغّل rtl_repair لإصلاح الأخطاء" if c["error"] else "لا أخطاء RTL بنيوية"}


_XMLNS = re.compile(rb'xmlns:([A-Za-z_][\w.-]*)="([^"]*)"')


def _register_prefixes(path: str) -> None:
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if not n.endswith(".xml") and not n.endswith(".rels"):
                continue
            for prefix, uri in _XMLNS.findall(z.read(n)[:20000]):
                p = prefix.decode()
                if p.startswith("ns") and p[2:].isdigit() or p == "xml":
                    continue
                try:
                    ET.register_namespace(p, uri.decode())
                except ValueError:
                    pass


def _root_tag_span(xml: bytes) -> tuple[int, int] | None:
    i = 0
    while True:
        i = xml.find(b"<", i)
        if i == -1:
            return None
        if xml[i + 1:i + 2] not in (b"?", b"!"):
            return i, xml.find(b">", i)
        i += 1


def _restore_declarations(orig: bytes, new: bytes) -> bytes:
    """Put back root xmlns declarations the serializer dropped (needed by mc:Ignorable etc.)."""
    so, sn = _root_tag_span(orig), _root_tag_span(new)
    if not so or not sn:
        return new
    have = dict(_XMLNS.findall(new[sn[0]:sn[1]]))
    missing = [(p, u) for p, u in _XMLNS.findall(orig[so[0]:so[1]]) if p not in have]
    if not missing:
        return new
    end = sn[1] - 1 if new[sn[1] - 1:sn[1]] == b"/" else sn[1]
    extra = b"".join(b' xmlns:' + p + b'="' + u + b'"' for p, u in missing)
    return new[:end] + extra + new[end:]


def _undeclared_ignorable(xml: bytes) -> list[str]:
    span = _root_tag_span(xml)
    if not span:
        return []
    root = xml[span[0]:span[1]]
    declared = {p.decode() for p, _ in _XMLNS.findall(root)}
    out = []
    for m in re.finditer(rb'Ignorable="([^"]*)"', root):
        out += [p for p in m.group(1).decode().split() if p not in declared]
    return out


def _word_percentage_direction(data: bytes) -> bytes:
    """A signed percent alone in a table cell needs a left-to-right numeric run."""
    from lxml import etree
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    root = etree.fromstring(data)
    changed = False
    for p in root.iterfind(f".//{w}tc/{w}p"):
        value = "".join(t.text or "" for t in p.iter(w+"t")).strip()
        if not re.fullmatch(r"[+−-]?\d+(?:[.,٫]\d+)?[%٪]", value):
            continue
        props = p.find(w+"pPr")
        if props is None or props.find(w+"bidi") is None:
            continue
        # Preserve the visual alignment of the RTL column when switching its
        # number to LTR. Word mirrors paragraph left/right in a bidi paragraph.
        bidi = props.find(w+"bidi")
        if bidi.get(w+"val", "1") not in ("0", "false", "off"):
            jc = props.find(w+"jc")
            if jc is None:
                jc = etree.Element(w+"jc")
                later = {"textDirection", "textAlignment", "textboxTightWrap", "outlineLvl",
                         "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"}
                pos = next((i for i, child in enumerate(props) if child.tag in {w+k for k in later}), len(props))
                props.insert(pos, jc)
                jc.set(w+"val", "right")
            else:
                align = jc.get(w+"val")
                if align in ("left", "right", "start", "end"):
                    jc.set(w+"val", "right" if align in ("left", "start") else "left")
        for flag in list(p.iter(w+"rtl")) + list(p.iter(w+"bidi")):
            if flag.get(w+"val") != "0":
                flag.set(w+"val", "0")
                changed = True
    return etree.tostring(root, encoding="utf-8", xml_declaration=True) if changed else data


def _fix_package(orig_path: str, tmp_path: str) -> list[str]:
    """Rewrite tmp so every changed XML part keeps the original root declarations."""
    problems = []
    with zipfile.ZipFile(orig_path) as zo, zipfile.ZipFile(tmp_path) as zt:
        items = [(i, zt.read(i.filename)) for i in zt.infolist()]
        orig = {n: zo.read(n) for n in zo.namelist()}
        comment = zt.comment
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zw:
        zw.comment = comment
        for info, data in items:
            o = orig.get(info.filename)
            if info.filename == "word/document.xml":
                data = _word_percentage_direction(data)
            if o is not None and data != o and info.filename.endswith(".xml"):
                data = _restore_declarations(o, data)
                bad = _undeclared_ignorable(data)
                if bad:
                    problems.append(f"{info.filename}: {bad}")
            zw.writestr(info, data)
    Path(tmp_path).write_bytes(buf.getvalue())
    return problems


def repair(path: str, language: str = "ar-SA", font: str | None = None) -> dict:
    """Normalize Arabic/RTL properties in place (temp copy + QA gate, then promote)."""
    from .engine import _qa_compare, _zip_hashes
    kind = _kind(path)
    if not kind:
        return {"ok": False, "tool": "rtl_repair", "error": "إصلاح RTL متاح لملفات docx وpptx فقط"}
    src = os.path.abspath(path)
    tmp = src + ".forge-rtl.tmp." + kind
    m = _mod(kind)
    try:
        if os.path.exists(tmp):
            os.remove(tmp)
        before = m.audit_docx(Path(src)) if kind == "docx" else m.audit_pptx(Path(src))
        _register_prefixes(src)
        if kind == "docx":
            stats = m.repair_docx(Path(src), Path(tmp), language, font, False)
        else:
            stats = m.repair_pptx(Path(src), Path(tmp), language, font, False, False, False)
        problems = _fix_package(src, tmp)
        after = m.audit_docx(Path(tmp)) if kind == "docx" else m.audit_pptx(Path(tmp))
        qa = _qa_compare(src, tmp)
        missing = qa["missing_parts"]
        if missing or problems or after.counts()["error"]:
            os.remove(tmp)
            return {"ok": False, "tool": "rtl_repair",
                    "error": "رُفض الإصلاح: فحص السلامة لم يجتَز — الملف لم يتغير",
                    "missing_parts": missing, "namespace_problems": problems,
                    "remaining_errors": _issues(after, 10)}
        if stats.get("xml_parts_changed", 0) == 0 and _zip_hashes(src) == _zip_hashes(tmp):
            os.remove(tmp)
            return {"ok": True, "tool": "rtl_repair", "changed": False, "file": src,
                    "message": "لا شيء يحتاج إصلاحًا", "counts": after.counts()}
        try:
            os.replace(tmp, src)
        except PermissionError:
            os.remove(tmp)
            return {"ok": False, "tool": "rtl_repair",
                    "error": "تعذّر الحفظ — أغلق الملف في Word/PowerPoint ثم أعد المحاولة"}
        return {"ok": True, "tool": "rtl_repair", "changed": True, "file": src, "output_path": src,
                "stats": stats, "before": before.counts(), "after": after.counts(),
                "remaining": _issues(after, 10)}
    except Exception as e:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass
        return {"ok": False, "tool": "rtl_repair", "error": f"فشل إصلاح RTL: {e}"}
