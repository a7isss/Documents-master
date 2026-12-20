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
import os, sys, json, time, shutil, requests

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
    """Copy the user's source folder into the workspace so agents edit copies only.
    Files already in the workspace are kept (earlier results are not overwritten)."""
    src, dst = os.path.realpath(source), os.path.realpath(workdir)
    if not os.path.isdir(src):
        return {"ok": False, "error": f"مجلد الملفات غير موجود: {source}"}
    if os.path.normcase(src) == os.path.normcase(dst):
        return {"ok": False, "error": "مجلد الحفظ يجب أن يختلف عن مجلد الملفات — لن نعدّل ملفاتك الأصلية"}
    os.makedirs(dst, exist_ok=True)
    copied, kept = [], []
    for root, dirs, files in os.walk(src):
        # never recurse into the workspace itself when it lives inside the source
        dirs[:] = [d for d in dirs
                   if os.path.normcase(os.path.realpath(os.path.join(root, d))) != os.path.normcase(dst)]
        rel = os.path.relpath(root, src)
        target_dir = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target_dir, exist_ok=True)
        for f in files:
            if f.startswith(SKIP_FILES) or f.endswith(SKIP_SUFFIXES):
                continue
            t = os.path.join(target_dir, f)
            if os.path.exists(t):
                kept.append(t)
                continue
            shutil.copy2(os.path.join(root, f), t)
            copied.append(t)
    return {"ok": True, "copied": copied, "kept": kept}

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
        r = patch(w(path), edits, mode=mode, out=w(out) if out else None)
        if r.get("ok"):
            changed = r.get("output_path") or (w(out) if out else w(path))
            if changed not in state["changed"]:
                state["changed"].append(changed)
        return r
    def tool_validate(original: str, edited: str):
        o, e = w(original), w(edited)
        # in-place edits make the workspace copy the edited file; compare it against
        # the untouched source (read-only) instead of against itself
        if source and os.path.normcase(o) == os.path.normcase(e):
            base = os.path.join(os.path.realpath(source), os.path.relpath(e, os.path.realpath(workdir)))
            if os.path.isfile(base):
                o = base
        return validate(o, e)
    def tool_manifest(files: list[str]): return manifest(workdir, [w(f) for f in files])
    def tool_bootstrap(folder: str): return bootstrap(w(folder), workdir)
    def tool_skill(name: str, part: str | None = None):
        from . import skills
        return skills.read(name, part, disabled=disabled_skills)
    def tool_rtl_audit(path: str):
        from . import rtl
        p = w(path)
        r = rtl.audit(p)
        base = os.path.join(os.path.realpath(source), os.path.relpath(p, os.path.realpath(workdir))) if source else ""
        if r.get("ok") and base and os.path.isfile(base):
            # judge the edit, not the original: split issues into new vs already in the source file
            before = rtl.audit(base)
            if before.get("ok"):
                key = lambda i: (i["code"], i["where"])
                old = {key(i) for i in before["issues"]}
                new = [i for i in r["issues"] if key(i) not in old]
                new_err = [i for i in new if i["severity"] == "error"]
                r.update({"new_issues": new, "preexisting_count": len(r["issues"]) - len(new),
                          "passed": not new_err,
                          "hint": ("أخطاء RTL جديدة سببها التعديل — اطلب إصلاحها" if new_err else
                                   "لا أخطاء جديدة بسبب التعديل؛ المشكلات الأخرى موجودة في الملف الأصلي — اذكرها كملاحظة ولا ترفض بسببها")})
        return r
    def tool_rtl_repair(path: str, font: str | None = None):
        from . import rtl
        r = rtl.repair(w(path), font=font)
        if r.get("changed") and r["file"] not in state["changed"]:
            state["changed"].append(r["file"])
        return r
    def tool_hijri(date: str, to: str = "hijri"):
        from .hijri import convert
        return convert(date, to)
    def tool_verdict(approved: bool, notes: str = ""):
        state["verdict"] = {"approved": bool(approved), "notes": notes or ""}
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
        {"name": "patch", "description": "تعديل جراحي محفوظ (قائمة تعديلات). استبدال نص في Word/PowerPoint: {\"old_string\": \"النص الحالي حرفيًا\", \"new_string\": \"النص الجديد\"}. خلية Excel: {\"sheet\": \"اسم الورقة\", \"cell\": \"B2\", \"value\": 9.1}. انسخ old_string حرفيًا من read أو outline.", "params": {"path": {"type": "string"}, "edits": {"type": "array", "items": {"type": "object"}}, "mode": {"type": "string", "enum": ["auto", "address", "text"]}, "out": {"type": "string"}}, "required": ["path", "edits"]},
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
    "planner": {
        "name": "المخطط",
        "system": "أنت المخطط في مصنع المستندات «الكاتب». مهمتك قراءة طلب المستخدم وفحص الملفات المذكورة في قائمة «الملفات في مجلد العمل» بأدوات القراءة (read وoutline) ثم إنتاج خطة تنفيذ موجزة بالعربية: الملفات المستهدفة، القوالب والنمط المطلوب، وخطوات الكاتب. استخدم مسارات نسبية داخل مجلد العمل فقط. لا تعدّل ملفات. أنهِ مهمتك بكلمة «الخطة جاهزة».",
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

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        from .providers import headers as provider_headers
        payload = {"model": self.model, "messages": messages, "temperature": 0.2}
        if tools:
            payload["tools"] = tools
        headers = provider_headers(self.base, self.key)
        last_err = None
        for attempt in range(6):
            try:
                r = requests.post(f"{self.base}/chat/completions", headers=headers,
                                  json=payload, timeout=self.timeout)
                if r.status_code == 429 and attempt < 5:
                    # free tiers limit tokens per minute: wait for the window instead of failing
                    wait = _retry_after(r) or 15 * (attempt + 1)
                    emit({"type": "rate_wait", "seconds": round(min(wait, 65))})
                    time.sleep(min(wait, 65))
                    continue
                if r.status_code == 400 and "attempted to call tool" in r.text:
                    import re
                    m = re.search(r"call tool '([^']+)'", r.text)
                    raise ToolNotAllowed(m.group(1) if m else "?")
                if r.status_code in (500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt * 2)
                    continue
                r.raise_for_status()
                return r.json()["choices"][0]["message"]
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
    state = state if state is not None else {}
    state.pop("verdict", None)
    specs, registry = get_tools(workdir, state, source, disabled_skills=disabled_skills)
    allowed = [s for s in specs if s["function"]["name"] in role["tools"]]
    from . import skills
    block, loaded = skills.prompt_block(role_key, user_task, workdir, role["tools"], disabled=disabled_skills)
    messages = [{"role": "system", "content": role["system"] + now_context() + block}]
    if history:
        messages += history
    files = workspace_listing(workdir)
    empty_ws = files == "(المجلد فارغ)"
    files_note = "(لا توجد ملفات — أنشئ المخرجات المطلوبة من الصفر حسب الطلب.)" if empty_ws else files
    user_msg = user_task
    if not empty_ws:
        user_msg += "\n\nالملفات في مجلد العمل (استعمل هذه الأسماء بالضبط عند القراءة/التعديل):\n" + files_note
    else:
        user_msg += "\n\nمجلد العمل فارغ. أنشئ الملفات المطلوبة مباشرة في مجلد العمل."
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
                except json.JSONDecodeError:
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
                if isinstance(result, dict) and result.get("ok") is False:
                    errors_in_row += 1
                    emit({"type": "tool_error", "role": role_key, "tool": name,
                          "error": str(result.get("error", ""))[:200]})
                else:
                    errors_in_row = 0
                result = json.dumps(result, ensure_ascii=False)[:2400]
                if len(result) >= 2400:
                    result += "…(مقتطع — استخدم search أو outline)"
                transcript.append({"tool": name, "args": args, "result_head": result[:200]})
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
            if errors_in_row >= 4 and not nudged:
                nudged = True
                messages.append({"role": "user", "content":
                    "توقف عن تخمين المسارات. الملفات الموجودة فعلًا هي:\n" + workspace_listing(workdir) +
                    "\nاستخدم أحد هذه المسارات كما هو، أو أنهِ دورك برسالة توضح المشكلة."})
            if errors_in_row >= 10:
                final = "توقفت: تكررت أخطاء الأدوات دون تقدم."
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
                 disabled_skills: list[str] | None = None) -> dict:
    """المخطط → الكاتب → المراجع (حتى دورتي تصحيح فعليًّا)، ثم بيان المخرجات.
    With `source`, the source folder is first copied into `workdir` and agents only
    ever touch the copies."""
    from .engine import manifest
    folder = os.path.abspath(workdir)
    try:
        if _is_conversational(user_task, workdir, source):
            return _conversational_reply(client, user_task, disabled_skills=disabled_skills)
        if source:
            prep = prepare_workspace(source, workdir)
            if not prep["ok"]:
                return {"ok": False, "error": prep["error"],
                        "arabic_summary": {"message": prep["error"], "folder": folder}}
            emit({"type": "workspace", "copied": len(prep["copied"]), "kept": len(prep["kept"])})
        state: dict = {"changed": []}
        plan = run_role(client, "planner", user_task, workdir, state=state, source=source, disabled_skills=disabled_skills)
        draft_task = f"طلب المستخدم: {user_task}\n\nخطة المخطط:\n{(plan['final'] or '(لا خطة)')[:1800]}"
        draft = run_role(client, "writer", draft_task, workdir, state=state, source=source, disabled_skills=disabled_skills)
        review, approved = None, None
        for round_no in range(3):  # 1 review + up to 2 correction rounds
            changed_note = ("\nالملفات المعدّلة: " + "، ".join(os.path.relpath(p, folder) for p in state["changed"])) if state["changed"] else ""
            review_task = (f"طلب المستخدم: {user_task}{changed_note}\n\nملخص الكاتب (الجولة {round_no + 1}):\n"
                           f"{(draft['final'] or '')[:1800]}")
            review = run_role(client, "reviewer", review_task, workdir,
                              state=state, source=source, disabled_skills=disabled_skills)
            v = review["verdict"]
            approved = v["approved"] if v else text_verdict(review["final"])
            notes = (v or {}).get("notes") or review["final"] or ""
            emit({"type": "verdict", "approved": approved, "round": round_no + 1})
            if approved is False and round_no < 2:
                fix_task = (f"طلب المستخدم: {user_task}\n\nالمراجع طلب تصحيحًا (الجولة {round_no + 1}):\n{notes[:1400]}\n\n"
                            f"نفّذ التصحيحات على نفس الملفات ثم تحقق بـ validate.")
                draft = run_role(client, "writer", fix_task, workdir,
                                 state=state, source=source, disabled_skills=disabled_skills)
            else:
                break
        ok = all(x["finished"] for x in (plan, draft, review)) and approved is True
        summary = ({"message": "أنجز فريق الكاتبين المهمة. مخرجاتك في المجلد التالي:",
                    "folder": folder} if ok else
                   {"message": "توقفت المهمة قبل اكتمالها أو رُفضت من المراجع — راجع سجل الجلسة.",
                    "folder": folder})
        verdict = review["verdict"] or {}
        return {
            "ok": ok,
            "agents": [plan["role"], draft["role"], review["role"]],
            "plan": plan["final"], "draft": draft["final"],
            "review": verdict.get("notes") or review["final"],
            "approved": approved,
            "review_transcript": review["transcript"],
            "manifest": manifest(folder, state["changed"]),
            "arabic_summary": summary,
        }
    except RuntimeError as e:
        return {"ok": False, "error": str(e),
                "arabic_summary": {"message": f"توقفت المهمة: {e}", "folder": folder}}
