# forge.providers — check an AI provider key and pick a working model automatically.
#
# check(base_url, api_key, prefer):
#   1. GET {base}/models            -> proves the key works, lists models
#   2. rank models by `prefer` (regex list, newest version first), skipping non-chat models
#   3. probe the best candidates with a tiny tool call -> the agents need tool calling
# Returns Arabic, user-facing errors (wrong key, quota, network, URL).
import re, requests

NON_CHAT = re.compile(r"embed|whisper|tts|transcri|guard|moderation|image|imagen|veo|dall-e|audio|realtime|"
                      r"speech|rerank|ocr|search-preview|aqa|computer-use|codex|sora|playai|orpheus|prompt-guard|"
                      r"-vl\b|-vl-|-mt-|omni|-math|deep-research|livetranslate", re.I)


def headers(base_url: str, api_key: str) -> dict:
    h = {"Authorization": f"Bearer {api_key or 'none'}", "Content-Type": "application/json"}
    if "anthropic.com" in base_url:
        h.update({"x-api-key": api_key, "anthropic-version": "2023-06-01"})
    if "openrouter.ai" in base_url:
        h.update({"HTTP-Referer": "https://github.com/a7isss/Documents-master", "X-Title": "AlKatib"})
    return h


def explain(code: int, body: str = "") -> str:
    """Arabic message for a provider HTTP error."""
    detail = ""
    m = re.search(r'"message"\s*:\s*"([^"]{1,160})', body or "")
    if m:
        detail = f" (رد المزود: {m.group(1)})"
    if code in (401, 403):
        return "المفتاح غير صحيح أو لا يملك صلاحية — انسخه من جديد من صفحة المفاتيح" + detail
    if code == 402:
        return "الرصيد في حساب المزود غير كافٍ — أضف رصيدًا أو اختر مزودًا مجانيًا" + detail
    if code == 429:
        return "تجاوزت حد الاستخدام المسموح مؤقتًا — انتظر دقيقة ثم أعد المحاولة" + detail
    if code == 404:
        return "عنوان الخدمة أو اسم الموديل غير صحيح" + detail
    if code >= 500:
        return f"خدمة المزود متعطلة حاليًا (رمز {code}) — حاول لاحقًا"
    return f"رفض المزود الطلب (رمز {code}){detail}"


def _version(mid: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"(?<![\d])\d{1,3}(?![\d])", mid))


def rank(models: list[dict], prefer: list[str]) -> list[str]:
    """Candidate model ids, best first."""
    ids = [m["id"] for m in models if not NON_CHAT.search(m["id"])]
    tools_known = {m["id"]: m["tools"] for m in models if m.get("tools") is not None}
    ids = [i for i in ids if tools_known.get(i, True)]
    out = []
    for pat in prefer:
        rx = re.compile(pat, re.I)
        hits = sorted((i for i in ids if rx.search(i) and i not in out), key=_version, reverse=True)
        out += hits
    return out + [i for i in ids if i not in out]


def list_models(base_url: str, api_key: str, timeout: int = 20) -> list[dict]:
    r = requests.get(base_url.rstrip("/") + "/models", headers=headers(base_url, api_key), timeout=timeout)
    if r.status_code >= 400:
        raise ProviderError(explain(r.status_code, r.text), r.status_code)
    data = r.json()
    items = data.get("data", data.get("models", [])) if isinstance(data, dict) else data
    out = []
    for m in items or []:
        mid = (m.get("id") or m.get("name") or "") if isinstance(m, dict) else str(m)
        mid = mid.removeprefix("models/")
        if not mid:
            continue
        sp = m.get("supported_parameters") if isinstance(m, dict) else None
        out.append({"id": mid, "tools": ("tools" in sp) if isinstance(sp, list) else None})
    return out


class ProviderError(Exception):
    def __init__(self, msg: str, code: int = 0):
        super().__init__(msg)
        self.code = code


_PING_TOOL = [{"type": "function", "function": {
    "name": "ping", "description": "Reply to a connectivity check.",
    "parameters": {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}}}]


def probe(base_url: str, api_key: str, model: str, timeout: int = 45) -> dict:
    """One tiny tool-call request: does this model answer and call tools?"""
    payload = {"model": model, "temperature": 0, "max_tokens": 200, "tools": _PING_TOOL,
               "messages": [{"role": "system", "content": "You are a connectivity check. Always call the ping tool."},
                            {"role": "user", "content": "اختبار الاتصال: استدعِ الأداة ping مع ok=true"}]}
    r = requests.post(base_url.rstrip("/") + "/chat/completions", headers=headers(base_url, api_key),
                      json=payload, timeout=timeout)
    if r.status_code >= 400:
        return {"ok": False, "code": r.status_code, "error": explain(r.status_code, r.text)}
    msg = (r.json().get("choices") or [{}])[0].get("message") or {}
    return {"ok": True, "tools": bool(msg.get("tool_calls"))}


def check(base_url: str, api_key: str, prefer: list[str] | None = None, current: str = "",
          max_probes: int = 3) -> dict:
    base_url = (base_url or "").strip()
    if not base_url.startswith(("http://", "https://")):
        return {"ok": False, "error": "عنوان الخدمة غير صالح"}
    try:
        models = list_models(base_url, api_key)
    except ProviderError as e:
        return {"ok": False, "error": str(e), "code": e.code}
    except (requests.ConnectionError, requests.Timeout):
        local = "localhost" in base_url or "127.0.0.1" in base_url
        return {"ok": False, "error": "تعذّر الوصول إلى Ollama — تأكد أنه يعمل على جهازك" if local
                else "تعذّر الاتصال بالخدمة — تحقق من الإنترنت"}
    except ValueError:
        return {"ok": False, "error": "رد غير متوقع من الخدمة — تحقق من العنوان"}
    candidates = rank(models, prefer or [])
    if current and current in [m["id"] for m in models]:
        candidates = [current] + [c for c in candidates if c != current]
    if not candidates:
        return {"ok": False, "error": "لا توجد نماذج محادثة متاحة لهذا المفتاح", "models": []}
    tried, last_err = [], ""
    for mid in candidates[:max_probes]:
        try:
            p = probe(base_url, api_key, mid)
        except (requests.ConnectionError, requests.Timeout):
            last_err = "انتهت مهلة الاتصال أثناء اختبار الموديل"
            continue
        tried.append({"model": mid, **p})
        if p["ok"] and p.get("tools"):
            return {"ok": True, "model": mid, "tools": True, "tried": tried,
                    "models": [c for c in candidates]}
        if not p["ok"]:
            last_err = p["error"]
            if p.get("code") in (401, 402, 403, 429):
                break
    ok_no_tools = next((t for t in tried if t["ok"]), None)
    if ok_no_tools:
        return {"ok": True, "model": ok_no_tools["model"], "tools": False, "tried": tried, "models": candidates,
                "warning": "المفتاح يعمل، لكن الموديل لم يستخدم الأدوات في الاختبار — قد لا يعمل التحرير جيدًا؛ جرّب موديلًا آخر من «متقدم»"}
    return {"ok": False, "error": last_err or "تعذّر تشغيل أي موديل", "tried": tried, "models": candidates}
