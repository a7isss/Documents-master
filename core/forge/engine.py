# forge.engine — unified tool facade over vendored engines.
# Tools: read / search / outline / patch / validate / manifest
import os, json, zipfile, hashlib, datetime
from . import _io

def _norm(p: str) -> str:
    return os.path.abspath(p)

def _ensure(p: str, exts: tuple[str, ...] | None = None):
    p = _norm(p)
    if not os.path.exists(p):
        return {"ok": False, "error": f"الملف غير موجود: {p}"}
    if exts and p.rsplit(".", 1)[-1].lower() not in exts:
        return {"ok": False, "error": f"نوع ملف غير مدعوم لهذه الأداة (المطلوب: {", ".join(exts)})"}
    return None

# ---------- READ ----------

def read(paths: list[str]) -> dict:
    """Read docx/xlsx/pptx/pdf/md/txt as clean plain text (readoc)."""
    if not isinstance(paths, list):
        paths = [paths]
    for p in paths:
        bad = _ensure(p)
        if bad: return {**bad, "tool": "read"}
    code, out, err = _io.run_script("readoc", paths)
    return {"ok": code == 0, "tool": "read", "output": out, "stderr": err.strip() or None}

# ---------- SEARCH ----------

def search(path: str, query: str, context: bool = False) -> dict:
    """Grep inside one document, with structure-aware hit locations (readoc)."""
    bad = _ensure(path)
    if bad: return {**bad, "tool": "search"}
    args = ["search", path, query]
    if context: args.append("--context-paragraphs")
    code, out, err = _io.run_script("readoc", args)
    return {"ok": code == 0, "tool": "search", "output": out, "stderr": err.strip() or None}

def search_folder(folder: str, query: str) -> dict:
    """grep across a folder of mixed documents (readir)."""
    folder = _norm(folder)
    if not os.path.isdir(folder):
        return {"ok": False, "tool": "search_folder", "error": f"folder not found: {folder}"}
    code, out, err = _io.run_script("readir", ["search", folder, query])
    return {"ok": code == 0, "tool": "search_folder", "output": out, "stderr": err.strip() or None}

# ---------- OUTLINE ----------

def outline(path: str) -> dict:
    """Addressable outline + edit addresses (edit2docs analyze_doc). Deterministic, no key."""
    bad = _ensure(path, ("docx", "xlsx", "pptx"))
    if bad: return {**bad, "tool": "outline"}
    from edit2docs import run_tool
    try:
        r = run_tool("analyze_doc", {"doc": _norm(path)})
        return {"ok": True, "tool": "outline", "outline": r}
    except Exception as e:
        return {"ok": False, "tool": "outline", "error": str(e)}

# ---------- PATCH (surgical edits) ----------

def patch_text(path: str, spec: list[dict] | dict, out: str | None = None) -> dict:
    """One or many exact-match edits on docx/xlsx via readoc editdoc (JSON spec on stdin).
    Atomic when a list is passed."""
    bad = _ensure(path, ("docx", "xlsx", "xlsm"))
    if bad: return {**bad, "tool": "patch"}
    args = [path]
    if out: args.append(out)
    spec_json = json.dumps(spec, ensure_ascii=False)
    code, stdout, err = _io.run_script("editdoc", args, stdin=spec_json)
    ok = code == 0
    result = {"ok": ok, "tool": "patch", "output": stdout, "stderr": err.strip() or None}
    if not ok:
        detail = (err.strip() or stdout.strip())[:200]
        if "old_string not found" in (stdout + err) or "not found" in detail:
            result["error"] = "لم يُعثر على النص المطلوب تعديله — تحقق من النص القديم"
        elif "not unique" in (stdout + err).lower():
            result["error"] = "النص مكرر في المستند — حدّد النص بشكل أطول أو استخدم replace_all"
        else:
            result["error"] = f"فشل التعديل: {detail}"
    return result

def _qa_compare(original: str, candidate: str) -> dict:
    """Internal QA: candidate must preserve all package parts and RTL markers."""
    qa = {}
    h0, h1 = _zip_hashes(original), _zip_hashes(candidate)
    qa["missing_parts"] = sorted(n for n in h0 if n not in h1)
    r0, r1 = _docx_rtl_counts(original), _docx_rtl_counts(candidate)
    qa["rtl_ok"] = (not r0) or r0 == r1
    qa["ok"] = not qa["missing_parts"] and qa["rtl_ok"]
    return qa

def patch_oxml(path: str, edits: list[dict], out: str | None = None) -> dict:
    """Address-based deterministic edits (edit2docs set_doc_text) for docx/xlsx/pptx.
    Default (out=None): IN-PLACE edit with a QA gate — the edit is written to a temp
    copy, QA-checked against the original (all parts preserved, RTL markers intact),
    and only promoted if QA passes. The original is never destroyed by a failed edit."""
    bad = _ensure(path, ("docx", "xlsx", "pptx"))
    if bad: return {**bad, "tool": "patch"}
    orig = _norm(path)
    in_place = out is None
    tmp = orig + ".forge-tmp" if in_place else _norm(out)
    args = {"doc": orig, "edits": edits, "output": tmp}
    from edit2docs import run_tool
    tmp_written = False
    try:
        r = run_tool("set_doc_text", args)
        applied = r.get("applied", 0)
        if applied and not r.get("error"):
            tmp_written = os.path.exists(tmp) and os.path.getsize(tmp) > 0
        if applied != len(edits) or r.get("error"):
            return {"ok": False, "tool": "patch",
                    "error": r.get("error") or "لم يُطبَّق أي تعديل — تحقق من العناوين أو النص القديم",
                    "applied": applied, "results": r.get("results")}
        if not tmp_written:
            return {"ok": False, "tool": "patch", "error": "فشل كتابة ملف التعديل"}
        if in_place:
            qa = _qa_compare(orig, tmp)
            if not qa["ok"]:
                os.remove(tmp)
                return {"ok": False, "tool": "patch", "error": "رفض التعديل: فحص السلامة لم يجتَز",
                        "qa": qa}
            try:
                os.replace(tmp, orig)
            except PermissionError:
                os.remove(tmp)
                return {"ok": False, "tool": "patch",
                        "error": "تعذّر الحفظ — أغلق الملف في Word/Excel ثم أعد المحاولة"}
            return {"ok": True, "tool": "patch", "applied": applied,
                    "results": r.get("results"), "output_path": orig, "in_place": True,
                    "qa": {"ok": True, "rtl_ok": qa["rtl_ok"]}}
        return {"ok": True, "tool": "patch", "applied": applied,
                "results": r.get("results"), "output_path": tmp, "in_place": False}
    except Exception as e:
        if in_place and os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass
        return {"ok": False, "tool": "patch", "error": str(e)}

def patch(path: str, edits: list[dict], mode: str = "auto", out: str | None = None) -> dict:
    """Auto-pick the patch backend: 'address' -> edit2docs addresses; 'text' -> editdoc exact-match."""
    if mode == "address":
        return patch_oxml(path, edits, out)
    if mode == "text":
        return patch_text(path, edits, out)
    # models often write the address-mode field names for a plain text replacement
    edits = [({**{k: v for k, v in e.items() if k not in ("old_text", "new_text", "action")},
               "old_string": e["old_text"], "new_string": e.get("new_text", e.get("new_string", ""))}
              if isinstance(e, dict) and "old_text" in e and "old_string" not in e
              and not any(k in e for k in ("para", "table", "slide", "cell", "row", "col", "shape_id", "sheet", "start_contains"))
              else e) for e in (edits or [])]
    # auto: edits with para/table/slide addresses go to edit2docs; old_string ones to editdoc
    if edits and all(any(k in e for k in ("para", "table", "slide", "cell", "row", "col", "shape_id", "sheet")) for e in edits):
        return patch_oxml(path, edits, out)
    return patch_text(path, edits, out)

# ---------- VALIDATE ----------

def _zip_hashes(p: str) -> dict:
    with zipfile.ZipFile(p) as z:
        return {n: hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}

def _docx_rtl_counts(p: str) -> dict:
    try:
        with zipfile.ZipFile(p) as z:
            xml = z.read("word/document.xml").decode("utf8")
        return {"bidi": xml.count("<w:bidi"), "rtl": xml.count("<w:rtl")}
    except (zipfile.BadZipFile, KeyError):
        return {}

def validate(original: str, edited: str, *, repair=False) -> dict:
    """Post-edit QA: file opens cleanly, parts intact, untouched parts preserved, RTL preserved."""
    bad = _ensure(original) or _ensure(edited)
    if bad: return {**bad, "tool": "validate"}
    result = {"ok": True, "tool": "validate", "original": original, "edited": edited}
    try:
        if original.lower().endswith(("docx", "xlsx", "pptx")):
            h0, h1 = _zip_hashes(original), _zip_hashes(edited)
            result["parts_total"] = len(h0)
            result["changed_parts"] = sorted(n for n in h0 if h0[n] != h1.get(n))
            result["missing_parts"] = sorted(n for n in h0 if n not in h1)
            result["added_parts"] = sorted(h1.keys() - h0.keys())
            result["parts_preserved"] = not (result["missing_parts"] or result["added_parts"])
            result["byte_preserved"] = h0 == h1
            if not result["parts_preserved"]:
                result.update(ok=False, error="تغيّرت بنية الملف")
            r0, r1 = _docx_rtl_counts(original), _docx_rtl_counts(edited)
            if r0 and r0 != r1 and not repair:
                result["ok"] = False
                result["error"] = f"تغيرت إشارات RTL: {r0} -> {r1}"
            elif r0 and r0 == r1:
                result["rtl_preserved"] = True
        # plain parse-back via the reader (readoc lacks pptx -> edit2docs analyze fallback)
        if edited.lower().endswith(".pptx"):
            from edit2docs import run_tool
            try:
                parsed = run_tool("analyze_doc", {"doc": edited})
                if parsed.get("error"):
                    raise ValueError(parsed["error"])
                result["opens_cleanly"] = True
            except Exception as e:
                result["ok"] = False
                result["error"] = (result.get("error") or "") + f" | pptx parse-back failed: {e}"
        else:
            code, out, err = _io.run_script("readoc", [edited])
            result["opens_cleanly"] = code == 0
            if code != 0:
                result["ok"] = False
                result["error"] = (result.get("error") or "") + (f" | reader failed: {err.strip()}" if err.strip() else "")
    except (zipfile.BadZipFile, FileNotFoundError) as e:
        result.update(ok=False, error=f"فشل التحقق: {e}")
    return result

# ---------- MANIFEST ----------

def manifest(output_dir: str, files: list[str]) -> dict:
    """Arabic manifest for the user: paths to produced files + sizes."""
    output_dir = _norm(output_dir)
    items, missing = [], []
    for f in files:
        f = _norm(f)
        if os.path.exists(f):
            items.append({"path": f, "size": os.path.getsize(f),
                          "modified": datetime.datetime.fromtimestamp(os.path.getmtime(f)).isoformat(timespec="seconds")})
        else:
            missing.append(f)
    m = {
        "folder": output_dir,
        "files": items,
        "missing": missing,
        "unix_dir_message": output_dir,
        "arabic_summary": {
            "message": ("تم إنشاء ملف واحد في المجلد التالي:" if len(items) == 1
                        else (f"تم إنشاء {len(items)} ملفات في المجلد التالي:" if 2 <= len(items) <= 10
                              else f"تم إنشاء {len(items)} ملفًا في المجلد التالي:")),
            "folder": output_dir,
            "files": [i["path"] for i in items],
        },
        "ok": not missing,
    }
    return m
