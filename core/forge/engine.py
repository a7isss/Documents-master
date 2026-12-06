# forge.engine — unified tool facade over vendored engines.
# Tools: read / search / outline / patch / validate / manifest
import os, json, zipfile, hashlib, datetime
from . import _io

def _norm(p: str) -> str:
    return os.path.abspath(p)

def _ensure(p: str, exts: tuple[str, ...] | None = None):
    p = _norm(p)
    if not os.path.exists(p):
        return {"ok": False, "error": f"file not found: {p}"}
    if exts and p.rsplit(".", 1)[-1].lower() not in exts:
        return {"ok": False, "error": f"unsupported file type for this tool (needs one of {exts})"}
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
    return {"ok": code == 0, "tool": "patch", "output": stdout, "stderr": err.strip() or None}

def patch_oxml(path: str, edits: list[dict], out: str | None = None) -> dict:
    """Address-based deterministic edits (edit2docs set_doc_text) for docx/xlsx/pptx.
    Edits come from outline() addresses. Untouched package parts stay byte-identical.
    Each edit may include old_text/old_value stale-guards; stale edits are reported, not applied."""
    bad = _ensure(path, ("docx", "xlsx", "pptx"))
    if bad: return {**bad, "tool": "patch"}
    args = {"doc": _norm(path), "edits": edits}
    in_place = out is None
    if in_place:
        out = _norm(path) + ".forge-tmp"
    else:
        out = _norm(out)
    args["output"] = out
    from edit2docs import run_tool
    try:
        r = run_tool("set_doc_text", args)
        if in_place:
            os.replace(out, _norm(path))
            out = _norm(path)
        return {"ok": bool(r.get("applied")) and not r.get("error"), "tool": "patch",
                "applied": r.get("applied"), "results": r.get("results"),
                "output_path": out, "in_place": in_place, "error": r.get("error")}
    except Exception as e:
        return {"ok": False, "tool": "patch", "error": str(e)}

def patch(path: str, edits: list[dict], mode: str = "auto", out: str | None = None) -> dict:
    """Auto-pick the patch backend: 'address' -> edit2docs addresses; 'text' -> editdoc exact-match."""
    if mode == "address":
        return patch_oxml(path, edits, out)
    if mode == "text":
        return patch_text(path, edits, out)
    # auto: edits with para/table/slide addresses go to edit2docs; old_string ones to editdoc
    if edits and all(any(k in e for k in ("para", "table", "slide", "cell", "row", "col", "shape_id", "sheet")) for e in edits):
        return patch_oxml(path, edits, out)
    return patch_text(path, edits, out)

# ---------- VALIDATE ----------

def _zip_hashes(p: str) -> dict:
    z = zipfile.ZipFile(p)
    return {n: hashlib.md5(z.read(n)).hexdigest() for n in z.namelist()}

def _docx_rtl_counts(p: str) -> dict:
    try:
        xml = zipfile.ZipFile(p).read("word/document.xml").decode("utf8")
        return {"bidi": xml.count("<w:bidi"), "rtl": xml.count("<w:rtl")}
    except (zipfile.BadZipFile, KeyError):
        return {}

def validate(original: str, edited: str) -> dict:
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
            result["byte_preserved"] = not result["missing_parts"]
            r0, r1 = _docx_rtl_counts(original), _docx_rtl_counts(edited)
            if r0 and r0 != r1:
                result["ok"] = False
                result["error"] = f"RTL markers changed: {r0} -> {r1}"
            elif r0:
                result["rtl_preserved"] = True
        # plain parse-back via the reader (readoc lacks pptx -> edit2docs analyze fallback)
        if edited.lower().endswith(".pptx"):
            from edit2docs import run_tool
            try:
                run_tool("analyze_doc", {"doc": edited})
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
        result.update(ok=False, error=f"validation failed: {e}")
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
            "message": (f"تم إنشاء ملف واحد في المجلد التالي:" if len(items) == 1
                        else f"تم إنشاء {len(items)} ملفات في المجلد التالي:"),
            "folder": output_dir,
            "files": [i["path"] for i in items],
        },
        "ok": not missing,
    }
    return m
