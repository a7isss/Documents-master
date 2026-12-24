# forge.agents — in-app agent loop + multi-agent roles (Arabic-first).
#
# One OpenAI-compatible client (Groq-first, BYO key), one tool registry (the forge
# facade), and three cooperating role agents:
#   المخطط (Planner)  — reads the corpus/profile, produces an execution plan
#   الكاتب (Writer)   — drafts/edits documents per style profile + glossary
#   المراجع (Reviewer) — validates outputs, enforces glossary/style, requests fixes
# Any OpenAI-compatible client can be injected for offline tests.
#
# Safety rules enforced here (not left to the prompts):
#   * every tool path is confined to the job workspace (no absolute escapes, no ..)
#   * the workspace is a COPY of the user's source folder — originals are never edited
#   * the reviewer's decision is a structured `verdict` tool call, not a phrase match
import os, sys, json, time, shutil, requests, tempfile, uuid, re
from pathlib import Path
from .verification import fingerprint, verify_values, verify_repair

MAX_STEPS = 40

# ---------- progress events (read live by the Tauri bridge) ----------

PROGRESS_PREFIX = "@@forge "


def emit(event: dict) -> None:
    """One JSON progress line on stderr, only when the host asked for it."""
    if os.environ.get("FORGE_PROGRESS") != "1":
        return
    try:
        sys.stderr.write(PROGRESS_PREFIX + json.dumps(event, ensure_ascii=False) + "\n")
        sys.stderr.flush()
    except Exception:
        pass

# ---------- workspace confinement ----------

def confine(workdir: str, p: str) -> str:
    """Resolve p against the workspace; refuse anything that lands outside it."""
    root = os.path.realpath(workdir)
    full = os.path.realpath(p if os.path.isabs(p) else os.path.join(root, p))
    try:
        inside = os.path.normcase(os.path.commonpath([root, full])) == os.path.normcase(root)
    except ValueError:  # different drives on Windows
        inside = False
    if not inside:
        raise PermissionError(f"المسار خارج مجلد العمل وغير مسموح: {p}")
    return full


SKIP_FILES = ("~$",)            # Office lock files
SKIP_SUFFIXES = (".forge-tmp",)


def prepare_workspace(source: str, workdir: str) -> dict:
    """Populate an empty private workspace with the selected documents only."""
    src, dst = Path(source).resolve(), Path(workdir).resolve()
    if not src.exists() or src == dst or (dst.exists() and any(dst.iterdir())):
        return {"ok": False, "error": "اختر مصدرًا صالحًا ومجلد عمل جديدًا"}
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    for path in ([src] if src.is_file() else src.rglob("*")):
        rel = Path(path.name) if src.is_file() else path.relative_to(src)
        if (not path.is_file() or path.resolve() != path or dst in path.parents
                or any(x.startswith((".", "AlKatib-", "~$")) or x == "forge-profile" for x in rel.parts)
                or path.suffix.lower() not in {".docx", ".xlsx", ".pptx", ".pdf"}):
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        copied.append(str(target))
    return {"ok": bool(copied), "copied": copied, "kept": [],
            "error": "" if copied else "لم نجد ملفات مدعومة في المجلد"}

# ---------- tool registry (same verbs as forge.cli) ----------

def get_tools(workdir: str, state: dict | None = None, source: str | None = None,
              disabled_skills: list[str] | None = None):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from forge import read, search, outline, patch, validate, manifest, bootstrap
    state = state if state is not None else {}
    state.setdefault("changed", [])
    w = lambda p: confine(workdir, p)

    def tool_read(paths: list[str]): return read([w(p) for p in paths])
    def tool_search(path: str, query: str): return search(w(path), query)
    def tool_outline(path: str): return outline(w(path))
    def tool_patch(path: str, edits: list[dict], mode: str = "auto", out: str | None = None):
        if state.get("cell_target"):
            sheet, cell, value = state["cell_target"]
            if (len(edits) != 1 or edits[0].get("sheet") != sheet
                    or edits[0].get("cell", "").upper() != cell
                    or type(edits[0].get("value")) not in (int, float)
                    or edits[0]["value"] != value):
                return {"ok": False, "error": "لا يطابق التعديل الخلية والقيمة المطلوبتين"}
        if out and w(out) != w(path):
            return {"ok": False, "error": "عدّل النسخة مباشرة دون تحديد out"}
        if state.get("literal_target"):
            from .literal import replace_literal
            return mutate(path, lambda p: replace_literal(p, *state["literal_target"], state.get("slide_target")), edits)
        if state.get("cell_target"):
            from .literal import replace_number
            def numeric(p):
                result = replace_number(p, cell, value)
                return result if result is not None else patch(p, edits, mode=mode)
            return mutate(path, numeric, edits)
        return mutate(path, lambda p: patch(p, edits, mode=mode), edits)

    def mutate(path, operation, edits=None):
        from .engine import validate as check
        target = w(path)
        if state.get("batch") and os.path.relpath(target, workdir) not in state["batch"]:
            raise ValueError("الملف خارج نطاق التعديل المطلوب")
        repair = edits is None
        if not repair and (not isinstance(edits, list) or not edits):
            raise ValueError("لا توجد تعديلات")
        if state.get("literal_target"):
            if repair or len(edits) != 1 or state["changed"]:
                raise ValueError("يُسمح باستبدال واحد فقط")
            e = edits[0]
            if "slide_target" in state and e.get("slide") != state["slide_target"]:
                raise ValueError("رقم الشريحة لا يطابق الطلب")
            if (e.get("old_string", e.get("old_text")), e.get("new_string", e.get("new_text"))) != state["literal_target"]:
                raise ValueError("استخدم النصين بين علامتي الاقتباس حرفيًا")
        if not os.path.isfile(target):
            raise ValueError("الملف غير موجود")
        with tempfile.TemporaryDirectory() as d:
            candidate = shutil.copyfile(target, os.path.join(d, os.path.basename(target)))
            r = operation(candidate)
            if not r.get("ok"):
                return r
            qa = check(target, candidate, repair=repair)
            if not qa["ok"]:
                raise ValueError(qa.get("error", "تعذّر التحقق من النسخة"))
            details = (verify_repair(target, candidate, qa["changed_parts"], r) if repair else
                       verify_values(target, candidate, edits, qa["changed_parts"]))
            if not qa["changed_parts"]:
                state.setdefault("unchanged", set()).add(os.path.relpath(target, workdir))
                return {"ok": True, "unchanged": True}
            shutil.copyfile(candidate, target)
            state.setdefault("versions", {})[target] = fingerprint(target)
            state.setdefault("changes", []).extend(dict(file=path, **v) for v in details)
            if repair:
                state.setdefault("repairs", set()).add(target)
            if target not in state["changed"]:
                state["changed"].append(target)
            return {**r, "file": target, "output_path": target}

    def tool_validate(original: str, edited: str):
        o, e = w(original), w(edited)
        # in-place edits make the workspace copy the edited file; compare it against
        # the untouched source (read-only) instead of against itself
        if source and os.path.normcase(o) == os.path.normcase(e):
            base = os.path.join(os.path.realpath(source), os.path.relpath(e, os.path.realpath(workdir)))
            if os.path.isfile(base):
                o = base
        from .engine import validate as check
        return check(o, e, repair=e in state.get("repairs", ()))
    def tool_manifest(files: list[str]): return manifest(workdir, [w(f) for f in files])
    def tool_bootstrap(folder: str): return bootstrap(w(folder), workdir)
    def tool_skill(name: str, part: str | None = None):
        from . import skills
        return skills.read(name, part, disabled=disabled_skills)
    def tool_rtl_audit(path: str):
        from . import rtl
        p = w(path)
        r = rtl.audit(p, limit=None)
        base = os.path.join(os.path.realpath(source), os.path.relpath(p, os.path.realpath(workdir))) if source else ""
        if r.get("ok") and base and os.path.isfile(base):
            # judge the edit, not the original: split issues into new vs already in the source file
            before = rtl.audit(base, limit=None)
            if before.get("ok"):
                key = lambda i: (i["code"], i["where"])
                old = {key(i) for i in before["issues"]}
                new = [i for i in r["issues"] if key(i) not in old]
                new_err = [i for i in new if i["severity"] == "error"]
                r.update({"new_issues": new[:25], "preexisting_count": len(r["issues"]) - len(new),
                          "passed": not new_err,
                          "hint": ("أخطاء RTL جديدة سببها التعديل — اطلب إصلاحها" if new_err else
                                   "لا أخطاء جديدة بسبب التعديل؛ المشكلات الأخرى موجودة في الملف الأصلي — اذكرها كملاحظة ولا ترفض بسببها")})
        if r.get("issues"):
            r["issues"] = r["issues"][:25]
        return r
    def tool_rtl_repair(path: str, font: str | None = None):
        from . import rtl
        return mutate(path, lambda p: rtl.repair(p, font=font))
    def tool_hijri(date: str, to: str = "hijri"):
        from .hijri import convert
        return convert(date, to)
    def tool_verdict(approved: bool, notes: str = ""):
        if type(approved) is not bool or not isinstance(notes, str):
            state.pop("verdict", None)
            raise ValueError("الحكم يتطلب قيمة منطقية")
        state["verdict"] = {"approved": approved, "notes": notes or ""}
        return {"ok": True, "recorded": state["verdict"]}

    registry = {
        "read": tool_read, "search": tool_search, "outline": tool_outline,
        "patch": tool_patch, "validate": tool_validate, "manifest": tool_manifest,
        "bootstrap": tool_bootstrap, "verdict": tool_verdict, "skill": tool_skill,
        "rtl_audit": tool_rtl_audit, "rtl_repair": tool_rtl_repair, "hijri": tool_hijri,
    }
    specs = [
        {"name": "read", "description": "قراءة مستند docx/xlsx/pptx/pdf كنص نظيف", "params": {"paths": {"type": "array", "items": {"type": "string"}}}, "required": ["paths"]},
        {"name": "search", "description": "بحث داخل مستند واحد مع عناوين الإصابة", "params": {"path": {"type": "string"}, "query": {"type": "string"}}, "required": ["path", "query"]},
        {"name": "outline", "description": "مخطط عنونة المستند (عناوين/جداول/شرائح) قبل أي تعديل", "params": {"path": {"type": "string"}}, "required": ["path"]},
        {"name": "patch", "description": "تعديل جراحي محفوظ (قائمة تعديلات). استبدال نص في Word: {\"old_string\": \"النص الحالي حرفيًا\", \"new_string\": \"النص الجديد\"}. في PowerPoint استخدم slide وshape_id وpara وnew_text بالعنونة، يبدأ ترقيم الشرائح والفقرات من صفر. خلية Excel: {\"sheet\": \"اسم الورقة\", \"cell\": \"B2\", \"value\": 9.1}. انسخ old_string حرفيًا من read أو outline.", "params": {"path": {"type": "string"}, "edits": {"type": "array", "items": {"type": "object"}}, "mode": {"type": "string", "enum": ["auto", "address", "text"]}, "out": {"type": "string"}}, "required": ["path", "edits"]},
        {"name": "validate", "description": "فحص ما بعد التعديل: سلامة الملف، حفظ الأجزاء، الحفاظ على RTL", "params": {"original": {"type": "string"}, "edited": {"type": "string"}}, "required": ["original", "edited"]},
        {"name": "manifest", "description": "بيان المخرجات النهائية مع مسار المجلد للمستخدم", "params": {"files": {"type": "array", "items": {"type": "string"}}}, "required": ["files"]},
        {"name": "bootstrap", "description": "استخراج النمط والمصطلحات والقوالب من مجلد ملفات موجود", "params": {"folder": {"type": "string"}}, "required": ["folder"]},
        {"name": "skill", "description": "تحميل نص مهارة كاملًا (أو أحد مراجعها عبر part) من قائمة المهارات المتاحة", "params": {"name": {"type": "string"}, "part": {"type": "string"}}, "required": ["name"]},
        {"name": "rtl_audit", "description": "فحص بنية العربية واتجاه RTL في ملف docx/pptx (قراءة فقط): اللغة، اتجاه الفقرات، المحاذاة، خط النص المعقد", "params": {"path": {"type": "string"}}, "required": ["path"]},
        {"name": "rtl_repair", "description": "إصلاح خصائص العربية وRTL في ملف docx/pptx داخل مجلد العمل مع فحص سلامة قبل الحفظ (لا يغيّر النص)", "params": {"path": {"type": "string"}, "font": {"type": "string"}}, "required": ["path"]},
        {"name": "hijri", "description": "تحويل تاريخ بين الهجري (أم القرى) والميلادي دون إنترنت؛ to = hijri أو gregorian", "params": {"date": {"type": "string"}, "to": {"type": "string", "enum": ["hijri", "gregorian"]}}, "required": ["date"]},
        {"name": "verdict", "description": "حكم المراجع النهائي: approved=true للقبول، أو approved=false مع notes تصف التصحيح المطلوب بدقة", "params": {"approved": {"type": "boolean"}, "notes": {"type": "string"}}, "required": ["approved"]},
    ]
    return [{"type": "function", "function": {"name": s["name"], "description": s["description"],
             "parameters": {"type": "object", "properties": s["params"], "required": s["required"]}}}
            for s in specs], registry

# ---------- roles (Arabic-first system prompts) ----------

ROLES = {
    "answer": {"name": "المساعد", "tools": ["read", "outline", "search", "hijri"],
               "system": "أنت مساعد للقراءة فقط. استند إلى الملفات واقتبس موضع الدليل. المسودة النصية ليست ملفاً."},
    "planner": {
        "name": "المخطط",
        "system": "أنت المخطط في مصنع المستندات «الكاتب». مهمتك قراءة طلب المستخدم وفحص الملفات المذكورة في قائمة «الملفات في مجلد العمل» بأدوات القراءة (read وoutline) ثم إنتاج خطة تنفيذ موجزة بالعربية: الملفات المستهدفة، القوالب والنمط المطلوب، وخطوات الكاتب. استخدم مسارات نسبية داخل مجلد العمل فقط. لا تعدّل ملفات. اكتب جملة واحدة بحد أقصى ٤٠ كلمة دون جداول أو تعليمات يدوية أو Markdown. أنهِ مهمتك بكلمة «الخطة جاهزة».",
        "tools": ["read", "search", "outline", "bootstrap", "skill", "hijri"],
    },
    "writer": {
        "name": "الكاتب",
        "system": "أنت الكاتب في مصنع المستندات «الكاتب». اتبع خطة المخطط والنمط المخزّن في forge-profile/ (إن وجد). القواعد الصارمة: اعمل فقط على الملفات داخل مجلد العمل بمسارات نسبية؛ لا تعيد كتابة ملف كاملاً لتعديل سطر؛ استخدم outline قبل أي تعديل؛ استخدم patch: لاستبدال نص {old_string, new_string} مع نسخ old_string حرفيًا كما ظهر في read، ولخلايا Excel {sheet, cell, value}؛ تحقّق دائماً بـ validate قبل التسليم. اكتب بالعربية الفصحى واضحة واترك الهوية التنظيمية كما هي. أنهِ مهمتك بكلمة «الصياغة جاهزة».",
        "tools": ["read", "search", "outline", "patch", "validate", "manifest", "skill", "rtl_audit", "rtl_repair", "hijri"],
    },
    "reviewer": {
        "name": "المراجع",
        "system": "أنت المراجع في مصنع المستندات «الكاتب». افحص مخرجات الكاتب: شغّل validate على كل ملف تم تعديله، وrtl_audit على كل ملف docx/pptx عربي معدّل، وتأكد من الالتزام بالمصطلحات (glossary.json) والنمط (style.json). احكم على التعديل المطلوب فقط: لا ترفض بسبب مشكلات كانت موجودة في الملف الأصلي (يذكرها rtl_audit في preexisting_count) بل اذكرها في notes كملاحظة. يجب أن تنهي مراجعتك دائماً باستدعاء أداة verdict: approved=true إن كان كل شيء سليماً، أو approved=false مع notes تصف التصحيح المطلوب من الكاتب بدقة.",
        "tools": ["read", "outline", "validate", "manifest", "verdict", "skill", "rtl_audit", "hijri"],
    },
}

# ---------- LLM client (OpenAI-compatible, Groq-first) ----------

class ToolNotAllowed(RuntimeError):
    def __init__(self, tool: str):
        super().__init__(tool)
        self.tool = tool


def _retry_after(r) -> float:
    """Seconds to wait from a 429: Retry-After header or 'try again in 7.5s' / '1m2.3s' in the body."""
    import re
    try:
        h = r.headers.get("retry-after")
        if h:
            return float(h) + 0.5
    except ValueError:
        pass
    m = re.search(r"try again in (?:(\d+)m)?([\d.]+)(ms|s)", r.text or "")
    if m:
        secs = (int(m.group(1) or 0) * 60) + float(m.group(2)) / (1000 if m.group(3) == "ms" else 1)
        return secs + 0.5
    return 0.0

class OpenAICompatClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 120):
        self.base = base_url.rstrip("/")
        self.key = api_key
        self.model = model
        self.timeout = timeout
        self.started = time.monotonic()
        self.calls = self.tokens = 0
        self.limit = 60000
        self.estimated = False

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        from .providers import headers as provider_headers
        payload = {"model": self.model, "messages": messages, "temperature": 0.2}
        if tools:
            payload["tools"] = tools
        headers = provider_headers(self.base, self.key)
        last_err = None
        for attempt in range(6):
            remaining = 300 - (time.monotonic() - self.started)
            if self.calls >= 24 or self.tokens >= self.limit or remaining <= 0:
                raise RuntimeError("بلغت المهمة حد الوقت أو الاستخدام")
            self.calls += 1
            try:
                r = requests.post(f"{self.base}/chat/completions", headers=headers,
                                  json=payload, timeout=min(self.timeout, remaining))
                if r.status_code == 429 and attempt < 5:
                    # free tiers limit tokens per minute: wait for the window instead of failing
                    wait = _retry_after(r) or 15 * (attempt + 1)
                    emit({"type": "rate_wait", "seconds": round(min(wait, 65))})
                    time.sleep(min(wait, 65, remaining))
                    continue
                if r.status_code == 400 and "attempted to call tool" in r.text:
                    import re
                    m = re.search(r"call tool '([^']+)'", r.text)
                    raise ToolNotAllowed(m.group(1) if m else "?")
                if r.status_code in (500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt * 2)
                    continue
                r.raise_for_status()
                body = r.json()
                used = (body.get("usage") or {}).get("total_tokens")
                if not used:
                    self.estimated = True
                    used = (len(json.dumps(payload, ensure_ascii=False)) + len(r.text)) // 3 + 1
                self.tokens += int(used)
                return body["choices"][0]["message"]
            except (requests.Timeout, requests.ConnectionError) as e:
                last_err = e
                if attempt >= 2:
                    break
                if attempt < 2:
                    time.sleep(2 ** attempt * 2)
            except requests.HTTPError as e:
                from .providers import explain
                code = e.response.status_code if e.response is not None else 0
                body = e.response.text if e.response is not None else ""
                raise RuntimeError(explain(code, body)) from e
        raise RuntimeError(f"تعذّر الاتصال بالمزود بعد عدة محاولات — تحقق من الشبكة: {last_err}")

# ---------- current date & time (from the user's clock) ----------

_AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس",
              "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
_AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def now_context(now=None) -> str:
    """Prompt section telling the model today's date (Gregorian + Hijri) and local time,
    so «اليوم» / «هذا الشهر» / deadlines are computed from the real clock, not training data."""
    import datetime as dt
    now = (now or dt.datetime.now()).astimezone()
    off = now.utcoffset() or dt.timedelta(0)
    mins = int(off.total_seconds() // 60)
    tz = f"UTC{'+' if mins >= 0 else '-'}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}"
    greg = f"{_AR_DAYS[now.weekday()]} {now.day} {_AR_MONTHS[now.month - 1]} {now.year}م ({now:%Y-%m-%d})"
    try:
        from .hijri import convert
        h = convert(now.strftime("%Y-%m-%d"), "hijri")
        hij = f" — {h['text_ar']} ({h['hijri']}، أم القرى)" if h.get("ok") else ""
    except Exception:
        hij = ""
    return ("\n\n## الوقت الحالي (من ساعة جهاز المستخدم)\n"
            f"اليوم: {greg}{hij}\n"
            f"الساعة: {now:%H:%M} ({tz})\n"
            "استخدم هذا التاريخ عند «اليوم» أو «هذا الشهر» أو «العام الحالي» أو حساب المهل والأعمار والمدد، "
            "ولا تعتمد على تاريخ تدريبك. لا تغيّر التواريخ المكتوبة في المستندات إلا إذا طلب المستخدم ذلك.")

# ---------- reviewer verdict ----------

_REJECT_MARKERS = ("غير مقبول", "ليس مقبول", "ليست مقبولة", "غير مقبولة", "مرفوض",
                   "لا يُقبل", "لا يقبل", "تصحيح مطلوب")


def text_verdict(text: str | None) -> bool | None:
    """Fallback for models that answer in prose instead of calling `verdict`.
    Any rejection marker wins over «مقبول» (so «غير مقبول» is a rejection)."""
    import re
    t = text or ""
    if any(m in t for m in _REJECT_MARKERS) or re.search(r"approved\W{0,4}(=|:)\W{0,4}false", t, re.I):
        return False
    if "مقبول" in t or re.search(r"approved\W{0,4}(=|:)\W{0,4}true", t, re.I):
        return True
    return None

# ---------- orchestration ----------

def workspace_listing(workdir: str, limit: int = 40) -> str:
    """Relative paths of the job's files, so agents never have to guess names."""
    rows = []
    for root, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in dirs if d not in ("forge-profile",) and not d.startswith(".")]
        for f in sorted(files):
            if f.startswith("~$") or ".forge-tmp" in f or ".forge-rtl.tmp" in f:
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, workdir).replace("\\", "/")
            rows.append(f"- {rel} ({max(1, os.path.getsize(p) // 1024)} KB)")
            if len(rows) >= limit:
                rows.append("- …")
                return "\n".join(rows)
    return "\n".join(rows) or "(المجلد فارغ)"


_ARG_ALIASES = {"file": "path", "file_path": "path", "filepath": "path", "filename": "path", "document": "path",
                "doc": "path", "file_name": "path", "query": "pattern", "text": "pattern", "dir": "folder",
                "directory": "folder", "original_path": "original", "edited_path": "edited"}


def _call_tool(fn, args: dict):
    """Call a tool, tolerating common argument-name variants models use."""
    import inspect
    params = inspect.signature(fn).parameters
    fixed = {}
    for k, v in args.items():
        if k not in params and _ARG_ALIASES.get(k) in params and _ARG_ALIASES[k] not in args:
            k = _ARG_ALIASES[k]
        fixed[k] = v
    unknown = [k for k in fixed if k not in params]
    if unknown:
        return {"ok": False, "error": f"معاملات غير معروفة: {', '.join(unknown)} — المعاملات الصحيحة: {', '.join(params)}"}
    return fn(**fixed)


def run_role(client, role_key: str, user_task: str, workdir: str, history: list[dict] | None = None,
             max_steps: int = MAX_STEPS, state: dict | None = None, source: str | None = None,
             disabled_skills: list[str] | None = None) -> dict:
    role = ROLES[role_key]
    if role_key == "answer":
        role = {**role, "system": role["system"] + " أجب عن السؤال مباشرة. اطلب توضيحاً عند الغموض."}
    state = state if state is not None else {}
    state.pop("verdict", None)
    specs, registry = get_tools(workdir, state, source, disabled_skills=disabled_skills)
    allowed = [s for s in specs if s["function"]["name"] in role["tools"]]
    from . import skills
    block, loaded = skills.prompt_block(role_key, state.get("request", user_task), workdir, role["tools"], disabled=disabled_skills)
    messages = [{"role": "system", "content": role["system"] + now_context() + block}]
    batch = state.get("batch")
    if batch and role_key in ("writer", "reviewer"):
        from .batch import instructions
        name = ("rtl_repair" if state.get("direction_only") else "patch") if role_key == "writer" else "verdict"
        role = {**role, "tools": [name]}
        allowed = [t for t in allowed if t["function"]["name"] == name]
        messages[0]["content"] = instructions(role_key, batch, state.get("changes", []))
        if "slide_target" in state:
            index = state["slide_target"]
            messages[0]["content"] += (
                f"\nالشريحة {index+1} في طلب المستخدم تقابل slide={index} في الأداة لأن الفهرسة تبدأ من الصفر. "
                "استخدم slide وshape_id وpara كما في البيانات مع old_text وnew_text داخل edits.")
        if state.get("direction_only") and role_key == "writer":
            messages[0]["content"] = "أنت الكاتب. استخدم rtl_repair لكل ملف مذكور في الطلب مرة واحدة فقط. لا تغيّر المحتوى."
        loaded = []
    if state.get("draft_only"):
        allowed = []
        role = {**role, "tools": []}
    if history:
        messages += history
    files = workspace_listing(workdir)
    empty_ws = files == "(المجلد فارغ)"
    files_note = "(لا توجد ملفات — أنشئ المخرجات المطلوبة من الصفر حسب الطلب.)" if empty_ws else files
    user_msg = user_task
    if not empty_ws:
        user_msg += "\n\nالملفات في مجلد العمل (استعمل هذه الأسماء بالضبط عند القراءة/التعديل):\n" + files_note
    else:
        user_msg += "\n\nلا توجد ملفات. لا تدّع إنشاء ملف."
    messages.append({"role": "user", "content": user_msg})
    transcript, final, errors_in_row, nudged = [], None, 0, False
    emit({"type": "role_start", "role": role_key, "name": role["name"]})
    if loaded:
        emit({"type": "skills", "role": role_key, "skills": [x["name"] for x in loaded]})
    for _ in range(max_steps):
        try:
            msg = client.chat(messages, tools=allowed)
        except ToolNotAllowed as e:
            # the provider refused a call to a tool this role does not have: tell the model and go on
            errors_in_row += 1
            emit({"type": "tool_error", "role": role_key, "tool": e.tool, "error": "أداة غير متاحة لهذا الدور"})
            messages.append({"role": "user", "content":
                f"الأداة {e.tool} غير متاحة لك. أدواتك فقط: {', '.join(role['tools'])}."
                + (" إن احتاج الملف إصلاحًا فاطلبه من الكاتب عبر verdict." if "verdict" in role["tools"] else "")})
            if errors_in_row >= 10:
                break
            continue
        if msg.get("tool_calls"):
            messages.append({"role": "assistant", "content": msg.get("content") or "",
                             "tool_calls": msg["tool_calls"]})
            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                    if not isinstance(args, dict):
                        args = {}
                except (TypeError, json.JSONDecodeError):
                    args = {}
                emit({"type": "tool", "role": role_key, "tool": name,
                      "target": args.get("path") or args.get("edited") or args.get("folder")
                                or args.get("name") or args.get("date") or ""})
                try:
                    if name not in registry or name not in role["tools"]:
                        result = {"ok": False, "error": "أداة غير معروفة أو غير مسموحة لهذا الدور"}
                    else:
                        result = _call_tool(registry[name], args)
                except Exception as e:
                    result = {"ok": False, "error": f"فشل تنفيذ الأداة {name}: {e}"}
                if name in ("patch", "rtl_repair") and role_key == "writer":
                    pending = state.setdefault("failed_edits", set())
                    operation = (name, str(args.get("path", args.get("file", ""))))
                    if result.get("ok"):
                        pending.discard(operation)
                    else:
                        pending.add(operation)
                if isinstance(result, dict) and result.get("ok") is True and name in ("read", "outline", "search"):
                    state["read"] = True
                if isinstance(result, dict) and result.get("ok") is False:
                    errors_in_row += 1
                    emit({"type": "tool_error", "role": role_key, "tool": name,
                          "error": str(result.get("error", ""))[:200]})
                else:
                    errors_in_row = 0
                if batch and name == "patch" and result.get("ok"):
                    result = {"ok": True, "file": args.get("path"), "verified": True}
                result = json.dumps(result, ensure_ascii=False)[:2400]
                if len(result) >= 2400:
                    result += "…(مقتطع — استخدم search أو outline)"
                transcript.append({"tool": name, "args": args, "result_head": result[:200]})
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
            if batch and role_key == "reviewer" and state.get("verdict"):
                final = state["verdict"]["notes"]
                break
            if batch and role_key == "writer" and not state.get("failed_edits"):
                updated = {Path(p).name for p in state["changed"]}
                if updated | state.get("unchanged", set()) == set(batch):
                    final = "تم فحص القيم المحفوظة."
                    break
            if errors_in_row >= 4 and not nudged:
                nudged = True
                messages.append({"role": "user", "content":
                    "توقف عن تخمين المسارات. الملفات الموجودة فعلًا هي:\n" + workspace_listing(workdir) +
                    "\nاستخدم أحد هذه المسارات كما هو، أو أنهِ دورك برسالة توضح المشكلة."})
            if errors_in_row >= 10:
                final = None
                emit({"type": "tool_error", "role": role_key, "tool": "-", "error": final})
                break
        else:
            final = msg.get("content") or ""
            messages.append({"role": "assistant", "content": final})
            break
    emit({"type": "role_end", "role": role_key, "finished": final is not None})
    return {"role": role["name"], "final": final, "transcript": transcript,
            "messages": messages, "finished": final is not None,
            "verdict": state.get("verdict"), "skills": loaded}


_GREETING_RE = None


def _is_conversational(user_task: str, workdir: str, source: str | None) -> bool:
    """Detect simple greetings or general chat/help questions so the app replies
    naturally instead of forcing the 3-agent file-editing pipeline."""
    import re
    t = (user_task or "").strip()
    if not t:
        return True
    tl = t.lower().strip(" ?!.,،؟!؛")
    exact_greetings = {
        "hi", "hello", "hey", "yo", "sup", "good morning", "good evening", "good afternoon",
        "how are you", "thanks", "thank you", "ok", "okay", "test", "ping",
        "مرحبا", "مرحباً", "اهلا", "أهلا", "أهلاً", "هلا", "السلام عليكم", "سلام",
        "صباح الخير", "مساء الخير", "كيف حالك", "كيفك", "شخبارك", "شكرا", "شكراً",
        "تجربة", "اختبار", "مساعدة", "ساعدني", "من انت", "من أنت", "وش تقدر تسوي",
        "ماذا تفعل", "ما هي مهاراتك", "what can you do", "who are you", "help",
    }
    if tl in exact_greetings:
        return True
    # Short message (< 6 words) with no source folder, no files in workdir, and no document-action keywords
    words = t.split()
    doc_hints = (
        "عدّل", "عدل", "حرّر", "حرر", "أنشئ", "انشئ", "اكتب", "صغ", "راجع", "دقق", "افحص",
        "ختم", "ترجم", "لخص", "ملف", "تقرير", "خطاب", "جدول", "مستند", "وثيقة", "ملخص",
        "word", "excel", "pdf", "pptx", "docx", "xlsx", "edit", "create", "write", "review",
        "audit", "fix", "translate", "summarize", "stamp", "cdi", "cchi", "file", "document",
    )
    if len(words) <= 5 and not source and not any(h in tl for h in doc_hints):
        return True
    return False


def _conversational_reply(client, user_task: str, disabled_skills: list[str] | None = None) -> dict:
    """Fast, friendly 1-turn reply for greetings and general questions (matches user's language)."""
    from . import skills
    enabled = [s["title"] for s in skills._skills(disabled_skills)]
    skills_summary = "، ".join(enabled[:6])
    sys_prompt = (
        "أنت «الكاتب» (Al-Katib)، مساعد ذكي ودود ومحترف لتحرير ومراجعة المستندات "
        "(Word وExcel وPowerPoint وPDF) بالعربية والإنجليزية دون تعديل الملفات الأصلية. "
        f"لديك مهارات مفعّلة منها: {skills_summary}. "
        "ردّ على المستخدم بأسلوب طبيعي وودود ومختصر وبنفس لغة المستخدم (عربي أو إنجليزي). "
        "رحّب به واسأله بماذا يريد أن يعمل اليوم (مثل تحرير ملف، مراجعة توثيق سريري، تحسين صياغة، أو ختم PDF). "
        "لا تذكر أي أخطاء تقنية أو مجلدات أو مراجعين."
    )
    emit({"type": "role_start", "role": "writer", "name": "الكاتب"})
    msg = client.chat([
        {"role": "system", "content": sys_prompt + now_context()},
        {"role": "user", "content": user_task},
    ])
    reply = (msg.get("content") or "").strip() or "أهلًا بك! أنا الكاتب — كيف أساعدك اليوم في مستنداتك؟"
    emit({"type": "role_end", "role": "writer", "finished": True})
    return {
        "ok": True,
        "conversational": True,
        "reply": reply,
        "agents": ["الكاتب"],
        "manifest": {"files": []},
        "arabic_summary": {"message": reply, "folder": ""},
    }


def run_pipeline(client, user_task: str, workdir: str, source: str | None = None,
                 disabled_skills: list[str] | None = None, kind="auto", context="", profile=None):
    from .engine import manifest
    start = time.monotonic()
    root = Path(workdir).resolve()
    def fail(reason):
        return {"ok": False, "outcome": "failed", "error": reason, "manifest": {"files": []},
                "arabic_summary": {"message": reason, "folder": ""}}

    def execute(temp):
        if kind == "auto" and _is_conversational(user_task, workdir, source):
            return _conversational_reply(client, user_task, disabled_skills)
        local = None
        if kind == "local":
            from . import local as offline
            local = offline.interpret(user_task)
            if local["action"] == "samples":
                return offline.make_samples(root)
            if local["action"] in {"number", "replace"} and (not source or not Path(source).is_file()):
                return fail("اختر ملفًا واحدًا للتعديل المحلي.")
        if kind not in ("auto", "edit", "answer", "draft", "local"):
            return fail("نوع المهمة غير مدعوم")
        if kind == "draft":
            source_path = None
        else:
            source_path = Path(source).resolve() if source else None
        if source_path == root:
            return fail("اختر مجلد حفظ مختلفًا عن المصدر")
        if kind != "draft" and not source_path:
            return fail("اختر ملفًا أو مجلدًا أولاً")
        base, folder = temp / "original", temp / "work"
        if source_path:
            prep = prepare_workspace(str(source_path), str(base))
            if not prep["ok"]:
                return fail(prep["error"])
            shutil.copytree(base, folder)
            emit({"type": "workspace", "copied": len(prep["copied"]), "kept": 0})
        else:
            folder.mkdir()
        if local and local["action"] in {"search", "audit"}:
            return offline.read_only(local, folder)
        task = user_task
        if context:
            task += "\nسياق سابق للمساعدة فقط، لا تكرر التعديلات السابقة:\n" + context[-1800:]
        if profile:
            if not (Path(profile) / "style.json").is_file():
                return fail("اختر مجلد forge-profile الذي يحتوي على style.json أو أزل النمط")
            for name in ("style.json", "glossary.json"):
                path = Path(profile) / name
                if path.is_file():
                    task += "\n" + name + " " + path.read_text(encoding="utf8")[:900]
        state = {"changed": [], "request": user_task, "draft_only": kind == "draft"}
        def role(name, prompt):
            return run_role(client, name, prompt, str(folder), state=state, source=str(base),
                            disabled_skills=disabled_skills)
        if kind in ("answer", "draft"):
            if kind == "draft":
                task = "اكتب رداً نصياً فقط ولا تستخدم أدوات الملفات.\n" + task
            answer = role("answer", task)
            reply = (answer["final"] or "").strip()
            if not reply or (kind == "answer" and not state.get("read")):
                return fail("تعذّر استخراج إجابة موثّقة. حدّد الملف والسؤال.")
            return {"ok": True, "outcome": kind, "reply": reply, "conversational": True,
                    "manifest": {"files": []}, "arabic_summary": {"message": reply, "folder": ""}}
        from .formatting import COMMAND, format_copy
        if kind == "edit" and COMMAND.fullmatch(user_task.strip()):
            if profile:
                return fail("أزل النمط المخصص لاستخدام التنسيق المدمج.")
            emit({"type": "plan", "message": "تنسيق الملفات والتحقق من بقاء المحتوى كما هو."})
            names = []
            state.update(versions={}, changes=[], repairs=set())
            for path in sorted(folder.rglob("*")):
                if not path.is_file() or not format_copy(path):
                    continue
                name = str(path.relative_to(folder))
                names.append(name)
                state["changed"].append(str(path))
                state["versions"][str(path)] = fingerprint(str(path))
                state["repairs"].add(str(path))
                state["changes"].append(dict(file=name, location="التنسيق", before="النمط السابق",
                                             after="تنسيق عربي موحّد مع الحفاظ على المحتوى"))
            if not names:
                return {"ok": True, "outcome": "unchanged", "manifest": {"files": []},
                        "arabic_summary": {"message": "التنسيق مطابق بالفعل. لم تُنشأ نسخة.", "folder": ""}}
            return publish(folder, base, state, names, {"agents": ["التنسيق المحلي"]})
        from .cell_intent import check_input, parse_cell_edit
        workbooks = [p for p in base.rglob("*") if p.is_file() and p.suffix.lower() == ".xlsx"]
        try:
            if local:
                direct = local.get("target")
                if direct and not workbooks:
                    return fail("اختر ملف Excel لتعديل الخلية.")
            else:
                direct = parse_cell_edit(user_task) if workbooks else None
        except ValueError as exc:
            return fail(str(exc))
        if direct and not source_path.is_file():
            return fail("اختر ملف Excel واحدًا لتعديل خلية محددة.")
        batch = None
        if kind == "edit" and not profile and not disabled_skills and re.match(r"^(?:أصلح|اصلح|اضبط|صحح) (?:اتجاه النص|اتجاه العربية|RTL) فقط", user_task.strip(), re.I):
            selected = [p for p in folder.iterdir() if p.suffix.lower() in (".docx", ".pptx")
                        and p.name.casefold() in user_task.casefold()]
            if selected:
                state["direction_only"] = True
                batch = state["batch"] = {p.name: [] for p in selected}
                task = user_task
        elif kind == "edit" and not direct and not profile and not context and not disabled_skills:
            from .batch import describe_batch
            batch = describe_batch(folder, user_task)
            # A unique, explicitly quoted replacement only needs one source paragraph.
            if source_path.is_file() and source_path.suffix.lower() == ".docx":
                literal = re.fullmatch(
                    r"(?:في ملف " + re.escape(source_path.name) + r" )?استبدل (?:العنوان |النص )?"
                    r"«([^«»\n]{1,300})» ب(?:عبارة )?«([^«»\n]{1,300})»(?: فقط)?(?: مع الحفاظ على التنسيق)?[.]?",
                    user_task.strip())
                if literal:
                    from .verification import paragraphs
                    original, replacement = literal.groups()
                    rows = paragraphs(base / source_path.name, ["word/document.xml"]).values()
                    matches = [row for row in rows if original in row]
                    if len(matches) != 1 or matches[0].count(original) != 1:
                        return fail("حدّد نصاً موجوداً في موضع واحد فقط.")
                    if len(matches[0]) <= 800:
                        batch = {source_path.name: matches}
                        state["literal_target"] = (original, replacement)
            if source_path.is_file() and source_path.suffix.lower() == ".pptx":
                literal = re.fullmatch(r"في الشريحة (\d{1,4}) استبدل «([^«»\n]{1,300})» ب(?:عبارة )?«([^«»\n]{1,300})»(?: فقط)?[.]?", user_task.strip())
                if literal:
                    from pptx import Presentation
                    number, old, new = literal.groups()
                    slides = Presentation(base / source_path.name).slides
                    if not 1 <= int(number) <= len(slides):
                        return fail("رقم الشريحة غير موجود")
                    index = int(number)-1
                    matches = [dict(slide=index, shape_id=s.shape_id, para=i, text=p.text)
                               for s in slides[index].shapes if s.has_text_frame
                               for i, p in enumerate(s.text_frame.paragraphs) if old in p.text]
                    if len(matches) != 1 or matches[0]["text"].count(old) != 1:
                        return fail("حدّد نصاً موجوداً في موضع واحد فقط.")
                    batch = {source_path.name: matches}
                    state.update(literal_target=(old, new), slide_target=index)
            if batch:
                state["batch"] = batch
        if direct:
            from openpyxl import load_workbook
            book = load_workbook(base / source_path.name, read_only=True)
            try:
                if len(book.sheetnames) != 1:
                    return fail("يحتوي الملف على عدة أوراق. اذكر اسم الورقة المطلوب تعديلها.")
                cell = book.active[direct.address]
                try:
                    check_input(cell, direct)
                except ValueError as exc:
                    return fail(str(exc))
                state["cell_target"] = (book.active.title, direct.address, direct.value)
                batch = state["batch"] = {source_path.name: [{book.active.title: {
                    direct.address: str(cell.value)}}]}
                if cell.value == direct.value:
                    return {"ok": True, "outcome": "unchanged", "manifest": {"files": []},
                            "arabic_summary": {"message": "القيمة مطابقة بالفعل. لم تُنشأ نسخة.", "folder": ""}}
            finally:
                book.close()
        if local:
            name = source_path.name
            if direct:
                edits = [dict(sheet=state["cell_target"][0], cell=direct.address, value=direct.value)]
            else:
                if source_path.suffix.lower() != ".docx":
                    return fail("اختر مستند Word للاستبدال الحرفي.")
                old, new = offline.field(local, "old"), offline.field(local, "new")
                state["literal_target"] = (old, new)
                edits = [dict(old_string=old, new_string=new)]
            _, tools = get_tools(str(folder), state, str(base))
            result = tools["patch"](name, edits)
            if not result["ok"]:
                return fail(result.get("error", "تعذّر تنفيذ التعديل المحلي."))
            if result.get("unchanged"):
                return {"ok": True, "outcome": "unchanged", "manifest": {"files": []},
                        "arabic_summary": {"message": "لم يتغيّر المحتوى. لم ننشئ نسخة.", "folder": ""}}
            return publish(folder, base, state, [name], {"agents": ["التحرير المحلي"]})
        if direct and direct.percent:
            task += f"\nالقيمة المطلوب تخزينها في Excel بعد تحويل النسبة هي {direct.value}."
        plan = ({"finished": True, "role": "تحرير مباشر", "final": "حدّد الورقة والخلية وتحقق من القيمة قبل تعديلها. عند تعدد الأوراق اطلب توضيحاً."}
                if direct else {"finished": True, "role": "فحص الملفات", "final":
                                "سأراجع المواضع المطلوبة وأتحقق من القيم بعد التعديل في " + "، ".join(batch)}
                if batch else role("planner", task))
        if not plan["finished"]:
            return fail("لم تكتمل الخطة")
        first_line = next((l for l in plan["final"].splitlines() if l.strip() and "|" not in l), "")
        preview = re.sub(r"[*#`]|<[^>]+>", "", first_line).strip()
        if len(preview) > 220:
            preview = preview[:215].rsplit(" ", 1)[0] + "…"
        emit({"type": "plan", "message": preview or "فحص المستندات وتطبيق التعديلات ثم مراجعتها."})
        draft = role("writer", f"{task}\nخطة العمل: {plan['final'][:1800]}")
        for round_no in range(3):
            if not draft["finished"]:
                return fail("توقفت الكتابة قبل اكتمالها")
            names = [os.path.relpath(p, folder) for p in state["changed"]]
            review = role("reviewer", f"{task}\nالملفات المعدّلة: {names}\nملخص الكاتب: {draft['final'][:1800]}")
            verdict = review["verdict"]
            approved = verdict["approved"] if verdict else (False if text_verdict(review["final"]) is False else None)
            notes = (verdict or {}).get("notes") or review["final"] or ""
            emit({"type": "verdict", "approved": approved, "round": round_no + 1})
            if approved is not False or round_no == 2:
                break
            draft = role("writer", f"{task}\nصحّح الملفات وفق ملاحظات المراجع: {notes[:1400]}")
        info = dict(agents=[plan["role"], draft["role"], review["role"]], plan=plan["final"],
                    draft=draft["final"], review=notes, approved=approved,
                    review_transcript=review["transcript"], rounds=round_no+1)
        if approved is not True or not review["finished"]:
            return {**info, **fail("لم يعتمد المراجع النتيجة. راجع الملاحظات وأعد المحاولة.")}
        if state.get("failed_edits"):
            return {**info, **fail("لم تنجح كل التعديلات. حدّد الموضع أو النص بدقة.")}
        if batch and (set(names) | state.get("unchanged", set())) != set(batch):
            return {**info, **fail("لم يكتمل تعديل جميع الملفات المحددة. لم تُحفظ نسخ جزئية.")}
        if not names:
            if state.get("unchanged"):
                return {**info, "ok": True, "outcome": "unchanged", "manifest": {"files": []},
                        "arabic_summary": {"message": "القيمة مطابقة بالفعل. لم تُنشأ نسخة.", "folder": ""}}
            return {**info, **fail("لم يُنفّذ تعديل. حدّد الملف والموضع والقيمة المطلوبة.")}
        return publish(folder, base, state, names, info)

    def publish(folder, base, state, names, info):
        emit({"type": "checking"})
        _, tools = get_tools(str(folder), state, str(base))
        rtl_warnings = []
        for path in state["changed"]:
            if fingerprint(path) != state["versions"][path]:
                return fail("تغيّرت النسخة بعد التحقق")
            qa = tools["validate"](path, path)
            if not qa["ok"] or not qa.get("changed_parts") or not qa.get("opens_cleanly"):
                return fail(qa.get("error") or "لم يجتز الملف الفحص النهائي")
            if state.get("cell_target"):
                sheet, address, expected = state["cell_target"]
                verify_values(base / Path(path).name, path,
                              [dict(sheet=sheet, cell=address, value=expected)], qa["changed_parts"])
            if path.lower().endswith((".docx", ".pptx")):
                audit = tools["rtl_audit"](path)
                if not audit.get("ok") or not audit.get("passed"):
                    return fail("تعذّر التحقق من اتجاه النص")
                if audit.get("counts", {}).get("error"):
                    rtl_warnings.append(Path(path).name)
        root.mkdir(parents=True, exist_ok=True)
        destination = root / ("AlKatib-" + uuid.uuid4().hex[:12])
        with tempfile.TemporaryDirectory(dir=root, prefix=".forge-") as staging:
            bundle = Path(staging) / "files"
            for name in names:
                target = bundle / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(folder / name, target)
                if fingerprint(target) != state["versions"][str(folder / name)]:
                    return fail("تعذّر التحقق من النسخة المحفوظة")
            report = manifest(str(bundle), [str(bundle / n) for n in names])
            if not report["ok"] or len(report["files"]) != len(names):
                return fail("ملفات التسليم غير مكتملة")
            selected = Path(source).resolve()
            for name in names:
                current = selected / name if selected.is_dir() else selected
                if not current.is_file() or fingerprint(current) != fingerprint(base / name):
                    return fail("تغيّر الملف الأصلي أثناء العمل. راجع النسخة الحالية وأعد المحاولة.")
            bundle.rename(destination)
        message = "تم التعديل والتحقق من النسخة المحفوظة."
        if rtl_warnings:
            message += "\nتنبيه: بقيت مشكلات اتجاه من الأصل. لإصلاحها اكتب «أصلح اتجاه النص فقط في " + " و".join(rtl_warnings) + "»."
        return {**info, "ok": True, "outcome": "edited", "changes": state["changes"],
                "manifest": manifest(str(destination), [str(destination / n) for n in names]),
                "arabic_summary": {"message": message, "folder": str(destination)}}

    try:
        with tempfile.TemporaryDirectory(prefix="alkatib-") as d:
            result = execute(Path(d))
    except Exception as e:
        result = fail(str(e))
    result["metrics"] = dict(seconds=round(time.monotonic()-start, 2), calls=0 if kind == "local" else getattr(client,"calls",None),
                             tokens=getattr(client,"tokens",None), estimated=getattr(client, "estimated", False), corrections=max(0,result.get("rounds",1)-1))
    return result
