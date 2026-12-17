# forge.agents — in-app agent loop + multi-agent roles (Arabic-first).
#
# One OpenAI-compatible client (Groq-first, BYO key), one tool registry (the forge
# facade), and three cooperating role agents:
#   المخطط (Planner)  — reads the corpus/profile, produces an execution plan
#   الكاتب (Writer)   — drafts/edits documents per style profile + glossary
#   المراجع (Reviewer) — validates outputs, enforces glossary/style, requests fixes
# Any OpenAI-compatible client can be injected for offline tests.
import os, json, time, requests

MAX_STEPS = 40

# ---------- tool registry (same verbs as forge.cli) ----------

def get_tools(workdir: str) -> list[dict]:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from forge import read, search, outline, patch, validate, manifest, bootstrap
    def w(p):  # resolve relative paths against the job workspace
        return p if os.path.isabs(p) else os.path.join(workdir, p)
    def tool_read(paths: list[str]): return read([w(p) for p in paths])
    def tool_search(path: str, query: str): return search(w(path), query)
    def tool_outline(path: str): return outline(w(path))
    def tool_patch(path: str, edits: list[dict], mode: str = "auto", out: str | None = None):
        return patch(w(path), edits, mode=mode, out=w(out) if out else None)
    def tool_validate(original: str, edited: str): return validate(w(original), w(edited))
    def tool_manifest(files: list[str]): return manifest(workdir, [w(f) for f in files])
    def tool_bootstrap(folder: str): return bootstrap(w(folder), workdir)

    registry = {
        "read": tool_read, "search": tool_search, "outline": tool_outline,
        "patch": tool_patch, "validate": tool_validate, "manifest": tool_manifest,
        "bootstrap": tool_bootstrap,
    }
    specs = [
        {"name": "read", "description": "قراءة مستند docx/xlsx/pptx/pdf كنص نظيف", "params": {"paths": {"type": "array", "items": {"type": "string"}}}},
        {"name": "search", "description": "بحث داخل مستند واحد مع عناوين الإصابة", "params": {"path": {"type": "string"}, "query": {"type": "string"}}},
        {"name": "outline", "description": "مخطط عنونة المستند (عناوين/جداول/شرائح) قبل أي تعديل", "params": {"path": {"type": "string"}}},
        {"name": "patch", "description": "تعديل جراحي محفوظ على المستند (قائمة تعديلات JSON)", "params": {"path": {"type": "string"}, "edits": {"type": "array", "items": {"type": "object"}}, "mode": {"type": "string", "enum": ["auto", "address", "text"]}, "out": {"type": "string"}}},
        {"name": "validate", "description": "فحص ما بعد التعديل: سلامة الملف، حفظ الأجزاء، الحفاظ على RTL", "params": {"original": {"type": "string"}, "edited": {"type": "string"}}},
        {"name": "manifest", "description": "بيان المخرجات النهائية مع مسار المجلد للمستخدم", "params": {"files": {"type": "array", "items": {"type": "string"}}}},
        {"name": "bootstrap", "description": "استخراج النمط والمصطلحات والقوالب من مجلد ملفات موجود", "params": {"folder": {"type": "string"}}},
    ]
    return [{"type": "function", "function": {**s, "parameters": {"type": "object", "properties": s["params"], "required": [k for k, v in s["params"].items() if k not in ("mode", "out")]}}} for s in specs], registry

# ---------- roles (Arabic-first system prompts) ----------

ROLES = {
    "planner": {
        "name": "المخطط",
        "system": "أنت المخطط في مصنع المستندات «الكاتب». مهمتك قراءة طلب المستخدم وفحص الملفات المتاحة (read/outline/bootstrap) ثم إنتاج خطة تنفيذ موجزة بالعربية: الملفات المستهدفة، القوالب والنمط المطلوب، وخطوات الكاتب. لا تعدّل ملفات. أنهِ مهمتك بكلمة «الخطة جاهزة».",
        "tools": ["read", "search", "outline", "bootstrap"],
    },
    "writer": {
        "name": "الكاتب",
        "system": "أنت الكاتب في مصنع المستندات «الكاتب». اتبع خطة المخطط والنمط المخزّن في forge-profile/ (إن وجد). القواعد الصارمة: لا تعيد كتابة ملف كاملاً لتعديل سطر؛ استخدم outline قبل أي تعديل؛ استخدم patch بتعديلات محفوظة (old_text/old_value)؛ تحقّق دائماً بـ validate قبل التسليم. اكتب بالعربية الفصحى واضحة واترك الهوية التنظيمية كما هي. أنهِ مهمتك بكلمة «الصياغة جاهزة».",
        "tools": ["read", "search", "outline", "patch", "validate", "manifest"],
    },
    "reviewer": {
        "name": "المراجع",
        "system": "أنت المراجع في مصنع المستندات «الكاتب». افحص مخرجات الكاتب: run validate على كل ملف تم تعديله، وتأكد من الالتزام بالمصطلحات (glossary.json) والنمط (style.json). إن وجدت خللاً اطلب تصحيحاً محدداً من الكاتب بصيغة «تصحيح مطلوب: ...». إن سار كل شيء قل «مقبول» ثم اطلب إصدار البيان النهائي عبر manifest.",
        "tools": ["read", "outline", "validate", "manifest"],
    },
}

# ---------- LLM client (OpenAI-compatible, Groq-first) ----------

class OpenAICompatClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 120):
        self.base = base_url.rstrip("/")
        self.key = api_key
        self.model = model
        self.timeout = timeout

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        payload = {"model": self.model, "messages": messages, "tools": tools or None,
                   "temperature": 0.2}
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        last_err = None
        for attempt in range(3):
            try:
                r = requests.post(f"{self.base}/chat/completions", headers=headers,
                                  json=payload, timeout=self.timeout)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    wait = float(r.headers.get("retry-after", 2 ** attempt * 2))
                    time.sleep(min(wait, 30))
                    continue
                r.raise_for_status()
                return r.json()["choices"][0]["message"]
            except (requests.Timeout, requests.ConnectionError) as e:
                last_err = e
                if attempt < 2:
                    time.sleep(2 ** attempt * 2)
            except requests.HTTPError as e:
                code = e.response.status_code if e.response is not None else 0
                raise RuntimeError(
                    f"تعذّر الاتصال بالمزود (رمز {code}) — تحقق من المفتاح أو حاول لاحقًا") from e
        raise RuntimeError(f"تعذّر الاتصال بالمزود بعد عدة محاولات — تحقق من الشبكة: {last_err}")

# ---------- orchestration ----------

def run_role(client, role_key: str, user_task: str, workdir: str, history: list[dict] | None = None, max_steps: int = MAX_STEPS) -> dict:
    role = ROLES[role_key]
    specs, registry = get_tools(workdir)
    allowed = [s for s in specs if s["function"]["name"] in role["tools"]]
    messages = [{"role": "system", "content": role["system"]}]
    if history:
        messages += history
    messages.append({"role": "user", "content": user_task})
    transcript, final = [], None
    for _ in range(max_steps):
        msg = client.chat(messages, tools=allowed)
        if msg.get("tool_calls"):
            messages.append({"role": "assistant", "content": msg.get("content") or "",
                             "tool_calls": msg["tool_calls"]})
            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                try:
                    result = registry[name](**args) if name in registry else {"ok": False, "error": "أداة غير معروفة"}
                except Exception as e:
                    result = {"ok": False, "error": f"فشل تنفيذ الأداة {name}: {e}"}
                result = json.dumps(result, ensure_ascii=False)[:4000]
                if len(result) >= 4000:
                    result += "…(مقتطع — استخدم search أو outline لاستهداف الجزء المطلوب)"
                transcript.append({"tool": name, "args": args, "result_head": result[:200]})
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
        else:
            final = msg.get("content") or ""
            messages.append({"role": "assistant", "content": final})
            break
    return {"role": role["name"], "final": final, "transcript": transcript,
            "messages": messages, "finished": final is not None}

def run_pipeline(client, user_task: str, workdir: str) -> dict:
    """المخطط → الكاتب → المراجع (حتى دورتي تصحيح فعليًّا)، ثم بيان المخرجات."""
    try:
        history = []
        plan = run_role(client, "planner", user_task, workdir)
        history += plan["messages"][1:]
        draft_task = f"طلب المستخدم: {user_task}\n\nخطة المخطط:\n{plan['final'] or '(لا خطة)'}"
        draft = run_role(client, "writer", draft_task, workdir, history=history)
        review = None
        for round_no in range(3):  # 1 review + up to 2 correction rounds
            review_task = (f"طلب المستخدم: {user_task}\n\nراجع مخرجات الكاتب (الجولة {round_no + 1}):\n"
                           f"{draft['final'] or ''}")
            review = run_role(client, "reviewer", review_task, workdir,
                              history=draft["messages"][1:])
            if "تصحيح مطلوب" in (review["final"] or ""):
                fix_task = (f"المراجع طلب تصحيحًا في الجولة {round_no + 1}:\n{review['final']}\n\n"
                            f"نفّذ التصحيحات على نفس الملفات ثم تحقق بـ validate.")
                draft = run_role(client, "writer", fix_task, workdir,
                                 history=draft["messages"][1:])
            else:
                break
        ok = all(x["finished"] for x in (plan, draft, review)) and "مقبول" in (review["final"] or "")
        summary = ({"message": "أنجز فريق الكاتبين المهمة. مخرجاتك في المجلد التالي:",
                    "folder": os.path.abspath(workdir)} if ok else
                   {"message": "توقفت المهمة قبل اكتمالها أو رُفضت من المراجع — راجع سجل الجلسة.",
                    "folder": os.path.abspath(workdir)})
        return {
            "ok": ok,
            "agents": [plan["role"], draft["role"], review["role"]],
            "plan": plan["final"], "draft": draft["final"], "review": review["final"],
            "review_transcript": review["transcript"],
            "arabic_summary": summary,
        }
    except RuntimeError as e:
        return {"ok": False, "error": str(e),
                "arabic_summary": {"message": f"توقفت المهمة: {e}", "folder": os.path.abspath(workdir)}}
