# forge.skills — Agent Skills (SKILL.md) bundled with الكاتب + user-installed skills.
#
# Loading is progressive so it stays cheap on every model call:
#   1. index    — one line per enabled skill the role may use (always in the system prompt)
#   2. contract — a short Arabic/domain rule set, auto-injected when the skill's triggers match the
#                 task text or the workspace contains a file type the skill covers
#   3. body     — the full SKILL.md or one of its references, only when an agent calls `skill`
# Bundled skills live in registry.json; user-added / skills.sh skills live in user_skills_dir().
import os
import re
import json
import shutil
import urllib.parse
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
_DIGIT = re.compile(r"[0-9\u0660-\u0669\u06F0-\u06F9]")
_SAFE_NAME = re.compile(r"[^a-zA-Z0-9_-]+")
ALL_ROLES = ["planner", "writer", "reviewer"]


def user_skills_dir() -> str:
    """Writable directory for user-added and skills.sh-installed skills."""
    env = os.environ.get("FORGE_USER_SKILLS_DIR", "").strip()
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), ".alkatib", "skills")


@lru_cache(maxsize=1)
def registry() -> dict:
    with open(os.path.join(HERE, "registry.json"), encoding="utf-8") as f:
        return json.load(f)


def _load_user_skills() -> list[dict]:
    root = user_skills_dir()
    if not os.path.isdir(root):
        return []
    items = []
    for entry in sorted(os.listdir(root)):
        folder = os.path.join(root, entry)
        meta_path = os.path.join(folder, "meta.json")
        if not os.path.isdir(folder) or not os.path.isfile(meta_path):
            continue
        try:
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            if not isinstance(meta, dict) or not meta.get("name"):
                continue
            meta.setdefault("title", meta["name"])
            meta.setdefault("when", meta.get("title", ""))
            meta.setdefault("roles", list(ALL_ROLES))
            meta.setdefault("formats", [])
            meta.setdefault("triggers", [])
            meta.setdefault("auto_formats", False)
            meta.setdefault("tools", [])
            meta.setdefault("contract", "")
            meta.setdefault("entry", "SKILL.md")
            meta.setdefault("references", [])
            meta.setdefault("source", {"type": "custom"})
            meta["_dir"] = folder
            meta["builtin"] = False
            items.append(meta)
        except Exception:
            continue
    return items


def _is_enabled(item: dict, overrides: set[str] | list[str] | None) -> bool:
    """Resolve effective enabled state from JSON `default_enabled` + user overrides.
    In `overrides`: 'name' forces OFF, '+name' forces ON."""
    ov = set(overrides or ())
    name = item["name"]
    if f"+{name}" in ov:
        return True
    if name in ov:
        return False
    return bool(item.get("default_enabled", True))


def _skills(disabled: set[str] | list[str] | None = None, *, include_disabled: bool = False) -> list[dict]:
    out = []
    seen = set()
    for s in registry()["skills"]:
        item = dict(s)
        item["builtin"] = True
        item.setdefault("default_enabled", True)
        item["_dir"] = os.path.join(HERE, item["name"])
        seen.add(item["name"])
        if include_disabled or _is_enabled(item, disabled):
            out.append(item)
    for item in _load_user_skills():
        if item["name"] in seen:
            continue
        item.setdefault("default_enabled", True)
        if include_disabled or _is_enabled(item, disabled):
            out.append(item)
    return out


def get(name: str, disabled: set[str] | list[str] | None = None) -> dict | None:
    return next((s for s in _skills(disabled) if s["name"] == name), None)


def for_role(role: str, disabled: set[str] | list[str] | None = None) -> list[dict]:
    return [s for s in _skills(disabled) if role in s["roles"]]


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


def match(role: str, task: str, formats: set[str], disabled: set[str] | list[str] | None = None) -> list[tuple[dict, str]]:
    """Skills to auto-load for this role, best first, with the reason they matched."""
    text = (task or "").lower()
    hits = []
    for s in for_role(role, disabled):
        words = [t for t in s.get("triggers", []) if t and t.lower() in text]
        fmt = bool(s.get("auto_formats")) and bool(formats & set(s.get("formats", [])))
        digits = bool(s.get("match_digits")) and bool(_DIGIT.search(text))
        if not (words or fmt or digits):
            continue
        score = 2 * len(words) + (3 if fmt else 0) + (1 if digits else 0)
        why = "، ".join(filter(None, [
            ("كلمات: " + "، ".join(words[:3])) if words else "",
            ("ملفات: " + "، ".join(sorted(formats & set(s.get("formats", []))))) if fmt else "",
            "أرقام في الطلب" if digits and not words else "",
        ]))
        hits.append((score, s, why))
    hits.sort(key=lambda h: -h[0])
    return [(s, why) for _, s, why in hits[: registry()["budget"]["max_auto"]]]


def prompt_block(role: str, task: str, workdir: str, role_tools: list[str] | None = None,
                 disabled: set[str] | list[str] | None = None) -> tuple[str, list[dict]]:
    """The skills section appended to a role's system prompt, plus what was auto-loaded."""
    skills = for_role(role, disabled)
    if not skills:
        return "", []
    cap = registry()["budget"]["contract_chars"]
    lines = ["", "## المهارات (حمّل التفاصيل عند الحاجة بأداة skill)"]
    lines += [f"- {s['name']}: {s['title']}" for s in skills]
    loaded = match(role, task, workspace_formats(workdir), disabled)
    if loaded:
        lines += ["", "## مهارات مفعّلة لهذه المهمة"]
        for s, why in loaded:
            lines.append(f"### {s['name']}\n{s['contract'][:cap]}")
            tools = [t for t in s.get("tools", []) if role_tools is None or t in role_tools]
            missing = [t for t in s.get("tools", []) if role_tools is not None and t not in role_tools]
            if tools:
                lines.append("الأدوات: " + "، ".join(tools))
            if missing:
                lines.append("غير متاح لك: " + "، ".join(missing) + " — لا تستدعِها؛ اطلبها من الكاتب.")
    return "\n".join(lines), [{"name": s["name"], "why": why} for s, why in loaded]


def read(name: str, part: str | None = None, disabled: set[str] | list[str] | None = None) -> dict:
    """Full SKILL.md (frontmatter stripped) or one listed reference file, capped."""
    s = get(name, disabled)
    if not s:
        return {"ok": False, "error": f"مهارة غير معروفة أو غير مفعّلة: {name}",
                "available": [x["name"] for x in _skills(disabled)]}
    rel = s["entry"]
    refs = s.get("references", [])
    if part:
        allowed = {r: r for r in refs} | {os.path.basename(r): r for r in refs}
        if part not in allowed:
            return {"ok": False, "error": f"مرجع غير موجود في {name}", "references": refs}
        rel = allowed[part]
    path = os.path.join(s["_dir"], rel)
    if not os.path.isfile(path):
        return {"ok": False, "error": f"ملف المهارة غير موجود: {rel}"}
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
    if not part and refs:
        out["references"] = refs
    return out


def listing() -> list[dict]:
    return [
        {
            "name": s["name"],
            "title": s["title"],
            "when": s["when"],
            "roles": s["roles"],
            "formats": s.get("formats", []),
            "triggers": s.get("triggers", []),
            "tools": s.get("tools", []),
            "source": s.get("source", {}),
            "builtin": bool(s.get("builtin", True)),
            "default_enabled": bool(s.get("default_enabled", True)),
        }
        for s in _skills(include_disabled=True)
    ]


# ---------- user skill management (add / import / remove) ----------

def _slugify(name: str) -> str:
    s = _SAFE_NAME.sub("-", (name or "").strip().lower()).strip("-_")
    return s[:64] or "custom-skill"


def parse_skill_md(text: str, fallback_name: str = "custom-skill") -> dict:
    """Parse YAML frontmatter (name, description) and body from a SKILL.md string."""
    meta: dict = {}
    body = text or ""
    if body.startswith("---"):
        end = body.find("\n---", 3)
        if end != -1:
            fm = body[3:end]
            body = body[end + 4:].lstrip()
            for line in fm.splitlines():
                if ":" in line and not line.startswith(" ") and not line.startswith("\t"):
                    k, v = line.split(":", 1)
                    k = k.strip().lower()
                    v = v.strip().strip('"').strip("'")
                    if k in ("name", "title", "description", "when") and v:
                        meta[k] = v
    # Also try first markdown heading as title if none in frontmatter
    heading = ""
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("#"):
            heading = s.lstrip("#").strip()
            break
    name = _slugify(meta.get("name") or fallback_name)
    title = meta.get("title") or heading or meta.get("name") or name
    when = meta.get("description") or meta.get("when") or title
    # Build concise contract from description + first non-empty lines of body
    plain_lines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    snippet = " ".join(plain_lines)[:550]
    contract = (when + ("\n" + snippet if snippet and snippet not in when else "")).strip()[:680]
    # Extract simple keyword triggers from name & description
    raw_words = re.findall(r"[A-Za-z\u0600-\u06FF]{3,}", f"{name.replace('-', ' ')} {title} {when}")
    stop = {"the", "and", "for", "with", "that", "this", "from", "use", "when", "skill", "skills", "guide", "about", "into"}
    triggers: list[str] = []
    for w in raw_words:
        wl = w.lower()
        if wl not in stop and wl not in triggers:
            triggers.append(wl)
        if len(triggers) >= 12:
            break
    return {
        "name": name,
        "title": title[:120],
        "when": when[:240],
        "contract": contract,
        "triggers": triggers,
        "body": text,
    }


def add_custom(
    name: str,
    title: str,
    when: str,
    body: str,
    contract: str = "",
    triggers: list[str] | None = None,
    roles: list[str] | None = None,
    formats: list[str] | None = None,
    source: dict | None = None,
    references: dict[str, str] | None = None,
) -> dict:
    """Save a custom or downloaded skill into user_skills_dir()."""
    slug = _slugify(name)
    builtin_names = {s["name"] for s in registry()["skills"]}
    if slug in builtin_names:
        return {"ok": False, "error": f"يوجد مهارة مضمّنة بنفس الاسم: {slug} — اختر اسمًا آخر"}
    if not (body or "").strip():
        return {"ok": False, "error": "محتوى المهارة فارغ"}

    root = user_skills_dir()
    folder = os.path.join(root, slug)
    os.makedirs(folder, exist_ok=True)

    with open(os.path.join(folder, "SKILL.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(body)

    ref_list: list[str] = []
    if references:
        ref_dir = os.path.join(folder, "references")
        os.makedirs(ref_dir, exist_ok=True)
        for rel_name, content in references.items():
            safe_ref = os.path.basename(rel_name)
            if not safe_ref.endswith(".md"):
                continue
            with open(os.path.join(ref_dir, safe_ref), "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            ref_list.append(f"references/{safe_ref}")

    clean_roles = [r for r in (roles or ALL_ROLES) if r in ALL_ROLES] or list(ALL_ROLES)
    clean_triggers = [t.strip() for t in (triggers or []) if t and t.strip()]
    clean_formats = [ft.strip().lower().lstrip(".") for ft in (formats or []) if ft and ft.strip()]
    cap = registry()["budget"]["contract_chars"]
    final_contract = (contract or when or body).strip()[:cap]

    meta = {
        "name": slug,
        "title": (title or slug).strip(),
        "when": (when or title or slug).strip(),
        "roles": clean_roles,
        "formats": clean_formats,
        "triggers": clean_triggers,
        "auto_formats": False,
        "tools": [],
        "contract": final_contract,
        "entry": "SKILL.md",
        "references": ref_list,
        "source": source or {"type": "custom"},
    }
    with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    return {"ok": True, "skill": {**meta, "builtin": False}}


def import_file(path: str) -> dict:
    """Import a local SKILL.md (or any .md) file as a custom user skill."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        return {"ok": False, "error": f"الملف غير موجود: {path}"}
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except Exception as e:
        return {"ok": False, "error": f"تعذّر قراءة الملف: {e}"}
    base = os.path.basename(path)
    parent = os.path.basename(os.path.dirname(path))
    fallback = parent if base.lower() == "skill.md" and parent else os.path.splitext(base)[0]
    parsed = parse_skill_md(text, fallback_name=fallback)
    return add_custom(
        name=parsed["name"],
        title=parsed["title"],
        when=parsed["when"],
        body=parsed["body"],
        contract=parsed["contract"],
        triggers=parsed["triggers"],
        source={"type": "local", "file": base},
    )


def remove_custom(name: str) -> dict:
    """Delete a user-installed skill (built-in skills cannot be deleted)."""
    slug = _slugify(name)
    builtin_names = {s["name"] for s in registry()["skills"]}
    if slug in builtin_names:
        return {"ok": False, "error": "لا يمكن حذف مهارة مضمّنة — يمكنك تعطيلها بدلًا من ذلك"}
    folder = os.path.join(user_skills_dir(), slug)
    if not os.path.isdir(folder):
        return {"ok": False, "error": f"المهارة غير موجودة: {slug}"}
    shutil.rmtree(folder)
    return {"ok": True, "removed": slug}


# ---------- online search & install from skills.sh ----------

SKILLS_SH_SEARCH = "https://skills.sh/api/search"


def search_online(query: str, limit: int = 15) -> dict:
    """Search the public skills.sh Agent Skills directory."""
    import requests
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "اكتب كلمة للبحث في skills.sh"}
    try:
        r = requests.get(
            SKILLS_SH_SEARCH,
            params={"q": q, "limit": max(1, min(int(limit), 30))},
            headers={"User-Agent": "AlKatib-DocForge/1.0", "Accept": "application/json"},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        installed = {s["name"] for s in _skills(include_disabled=True)}
        results = []
        for item in data.get("skills", []):
            sid = item.get("skillId") or item.get("name") or ""
            src = item.get("source") or ""
            full_id = item.get("id") or f"{src}/{sid}"
            slug = _slugify(sid or item.get("name") or "")
            results.append({
                "id": full_id,
                "source": src,
                "skillId": sid,
                "name": item.get("name") or sid,
                "slug": slug,
                "installs": item.get("installs", 0),
                "installed": slug in installed,
                "url": f"https://skills.sh/{full_id}" if full_id else "https://skills.sh",
            })
        return {"ok": True, "query": q, "results": results}
    except Exception as e:
        return {"ok": False, "error": f"تعذّر البحث في skills.sh: {e}"}


def _fetch_github_skill(source: str, skill_id: str) -> tuple[str | None, dict[str, str], str]:
    """Fetch SKILL.md (and up to 5 reference .md files) from a GitHub repo `owner/repo`."""
    import requests
    repo = source.strip().strip("/")
    if repo.count("/") != 1:
        return None, {}, "صيغة المستودع غير صالحة (المطلوب owner/repo)"
    sid = skill_id.strip().strip("/")
    hdrs = {"User-Agent": "AlKatib-DocForge/1.0"}

    # 1. Fast path: try common SKILL.md locations on main / master
    candidates = [
        f"skills/{sid}/SKILL.md",
        f"{sid}/SKILL.md",
        f".claude/skills/{sid}/SKILL.md",
        f".agents/skills/{sid}/SKILL.md",
        "SKILL.md",
    ]
    for branch in ("main", "master"):
        for rel in candidates:
            url = f"https://raw.githubusercontent.com/{repo}/{branch}/{urllib.parse.quote(rel)}"
            try:
                r = requests.get(url, headers=hdrs, timeout=10)
                if r.status_code == 200 and r.text.strip():
                    return r.text, {}, ""
            except Exception:
                pass

    # 2. Fallback: GitHub Trees API to locate exact SKILL.md + references/*.md
    try:
        tree_url = f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1"
        tr = requests.get(tree_url, headers={**hdrs, "Accept": "application/vnd.github+json"}, timeout=12)
        if tr.status_code == 200:
            blobs = [t["path"] for t in tr.json().get("tree", []) if t.get("type") == "blob"]
            sid_low = sid.lower()
            skill_md_path = None
            for p in blobs:
                pl = p.lower()
                if pl.endswith("/skill.md") and (f"/{sid_low}/skill.md" in f"/{pl}"):
                    skill_md_path = p
                    break
            if not skill_md_path:
                for p in blobs:
                    if p.lower() == "skill.md" or p.lower().endswith("/skill.md"):
                        skill_md_path = p
                        break
            if skill_md_path:
                raw_url = f"https://raw.githubusercontent.com/{repo}/HEAD/{urllib.parse.quote(skill_md_path)}"
                r = requests.get(raw_url, headers=hdrs, timeout=12)
                if r.status_code == 200 and r.text.strip():
                    refs: dict[str, str] = {}
                    skill_dir = os.path.dirname(skill_md_path)
                    ref_prefix = f"{skill_dir}/references/" if skill_dir else "references/"
                    for p in blobs:
                        if p.startswith(ref_prefix) and p.lower().endswith(".md") and len(refs) < 5:
                            try:
                                rr = requests.get(
                                    f"https://raw.githubusercontent.com/{repo}/HEAD/{urllib.parse.quote(p)}",
                                    headers=hdrs, timeout=10,
                                )
                                if rr.status_code == 200 and rr.text.strip():
                                    refs[os.path.basename(p)] = rr.text
                            except Exception:
                                pass
                    return r.text, refs, ""
    except Exception as e:
        return None, {}, f"تعذّر جلب الملف من GitHub: {e}"

    return None, {}, f"لم يُعثر على ملف SKILL.md للمهارة {sid} في {repo}"


def install_online(source: str, skill_id: str) -> dict:
    """Download and install a skill from skills.sh (backed by GitHub)."""
    text, refs, err = _fetch_github_skill(source, skill_id)
    if not text:
        return {"ok": False, "error": err or "تعذّر تنزيل المهارة"}
    parsed = parse_skill_md(text, fallback_name=skill_id)
    slug = _slugify(skill_id or parsed["name"])
    return add_custom(
        name=slug,
        title=parsed["title"],
        when=parsed["when"],
        body=parsed["body"],
        contract=parsed["contract"],
        triggers=parsed["triggers"],
        source={"registry": "skills.sh", "repo": source, "skillId": skill_id, "url": f"https://skills.sh/{source}/{skill_id}"},
        references=refs,
    )
