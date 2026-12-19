# forge.skills — Agent Skills (SKILL.md) bundled with الكاتب, loaded by the in-app agents.
#
# Loading is progressive so it stays cheap on every model call:
#   1. index    — one line per skill the role may use (always in the system prompt)
#   2. contract — a short Arabic rule set, auto-injected when the skill's triggers match the
#                 task text or the workspace contains a file type the skill covers
#   3. body     — the full SKILL.md or one of its references, only when an agent calls `skill`
# Triggers, roles, formats and budgets live in registry.json (one place to tune them).
import os, re, json
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
_DIGIT = re.compile(r"[0-9\u0660-\u0669\u06F0-\u06F9]")


@lru_cache(maxsize=1)
def registry() -> dict:
    with open(os.path.join(HERE, "registry.json"), encoding="utf-8") as f:
        return json.load(f)


def _skills() -> list[dict]:
    return registry()["skills"]


def get(name: str) -> dict | None:
    return next((s for s in _skills() if s["name"] == name), None)


def for_role(role: str) -> list[dict]:
    return [s for s in _skills() if role in s["roles"]]


def workspace_formats(workdir: str, limit: int = 2000) -> set[str]:
    """File extensions present in the job workspace (bounded walk)."""
    found, n = set(), 0
    for _, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in dirs if d != "forge-profile"]
        for f in files:
            if "." in f and not f.startswith("~$"):
                found.add(f.rsplit(".", 1)[-1].lower())
            n += 1
            if n >= limit:
                return found
    return found


def match(role: str, task: str, formats: set[str]) -> list[tuple[dict, str]]:
    """Skills to auto-load for this role, best first, with the reason they matched."""
    text = (task or "").lower()
    hits = []
    for s in for_role(role):
        words = [t for t in s["triggers"] if t.lower() in text]
        fmt = s["auto_formats"] and bool(formats & set(s["formats"]))
        digits = s.get("match_digits") and bool(_DIGIT.search(text))
        if not (words or fmt or digits):
            continue
        score = 2 * len(words) + (3 if fmt else 0) + (1 if digits else 0)
        why = "، ".join(filter(None, [
            ("كلمات: " + "، ".join(words[:3])) if words else "",
            ("ملفات: " + "، ".join(sorted(formats & set(s["formats"])))) if fmt else "",
            "أرقام في الطلب" if digits and not words else "",
        ]))
        hits.append((score, s, why))
    hits.sort(key=lambda h: -h[0])
    return [(s, why) for _, s, why in hits[: registry()["budget"]["max_auto"]]]


def prompt_block(role: str, task: str, workdir: str, role_tools: list[str] | None = None) -> tuple[str, list[dict]]:
    """The skills section appended to a role's system prompt, plus what was auto-loaded."""
    skills = for_role(role)
    if not skills:
        return "", []
    cap = registry()["budget"]["contract_chars"]
    lines = ["", "## المهارات المتاحة (حمّل التفاصيل عند الحاجة بأداة skill)"]
    lines += [f"- {s['name']}: {s['title']} — متى: {s['when']}" for s in skills]
    loaded = match(role, task, workspace_formats(workdir))
    if loaded:
        lines += ["", "## مهارات مفعّلة لهذه المهمة — التزم بها"]
        for s, why in loaded:
            lines.append(f"### {s['name']} ({why})\n{s['contract'][:cap]}")
            tools = [t for t in s.get("tools", []) if role_tools is None or t in role_tools]
            missing = [t for t in s.get("tools", []) if role_tools is not None and t not in role_tools]
            if tools:
                lines.append("الأدوات: " + "، ".join(tools))
            if missing:
                lines.append("غير متاح لك: " + "، ".join(missing) + " — لا تستدعِها؛ اطلبها من الكاتب.")
    return "\n".join(lines), [{"name": s["name"], "why": why} for s, why in loaded]


def read(name: str, part: str | None = None) -> dict:
    """Full SKILL.md (frontmatter stripped) or one listed reference file, capped."""
    s = get(name)
    if not s:
        return {"ok": False, "error": f"مهارة غير معروفة: {name}",
                "available": [x["name"] for x in _skills()]}
    rel = s["entry"]
    if part:
        allowed = {r: r for r in s["references"]} | {os.path.basename(r): r for r in s["references"]}
        if part not in allowed:
            return {"ok": False, "error": f"مرجع غير موجود في {name}", "references": s["references"]}
        rel = allowed[part]
    path = os.path.join(HERE, name, rel)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not part and text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            text = text[end + 4:].lstrip()
    cap = registry()["budget"]["skill_chars"]
    out = {"ok": True, "skill": name, "part": rel, "text": text[:cap]}
    if len(text) > cap:
        out["truncated"] = True
    if not part and s["references"]:
        out["references"] = s["references"]
    return out


def listing() -> list[dict]:
    return [{"name": s["name"], "title": s["title"], "when": s["when"], "roles": s["roles"],
             "formats": s["formats"], "tools": s.get("tools", []), "source": s["source"]}
            for s in _skills()]
