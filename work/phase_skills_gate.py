# Skills gate: bundled SKILL.md registry, trigger matching, skill/rtl/hijri tools, and
# auto-loading into the agent pipeline (offline scripted LLM).
import os, sys, json, shutil, zipfile, hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT = Path(__file__).resolve().parents[1].as_posix()
TEMP = TemporaryDirectory()
SCRATCH = Path(TEMP.name).as_posix()
FIXTURES = os.environ.get("FORGE_FIXTURES", ROOT + "/work/phase0/out")
sys.path.insert(0, ROOT + '/core')
from forge import skills, rtl
from forge.hijri import convert
from forge.agents import run_pipeline, get_tools, ROLES

checks = []
def check(name, ok): checks.append((name, bool(ok)))

# --- registry integrity ---
reg = skills.registry()
names = [s["name"] for s in reg["skills"]]
check("unique names", len(names) == len(set(names)))
check("8 enabled by default", sum(s.get("default_enabled", True) for s in reg["skills"]) == 8)
for s in reg["skills"]:
    base = os.path.join(skills.HERE, s["name"])
    files = [s["entry"]] + s["references"]
    check(f"{s['name']}: all files present", all(os.path.isfile(os.path.join(base, f)) for f in files))
    repo = s["source"].get("repo")
    check(f"{s['name']}: known source", bool(repo) or s["source"].get("type") == "custom")
    vendored = repo and not repo.startswith("a7isss/")
    check(f"{s['name']}: licence shipped", (not vendored) or os.path.isfile(os.path.join(base, "LICENSE")))
    check(f"{s['name']}: contract within budget", 0 < len(s["contract"]) <= reg["budget"]["contract_chars"])
    check(f"{s['name']}: roles valid", set(s["roles"]) <= set(ROLES))
    check(f"{s['name']}: tools exist", set(s.get("tools", [])) <= {"rtl_audit", "rtl_repair", "hijri"})

# --- trigger matching ---
m = lambda role, task, fmts=set(): [s["name"] for s, _ in skills.match(role, task, fmts)]
check("docx in workspace auto-loads rtl fixer for writer", "arabic-rtl-fixer" in m("writer", "عدّل الفقرة", {"docx"}))
check("xlsx in workspace auto-loads xlsx-rtl", "xlsx-rtl" in m("writer", "غيّر القيمة", {"xlsx"}))
check("Hijri words load hijri-dates", "hijri-dates" in m("writer", "حدّث التاريخ إلى ١٠ رجب ١٤٤٨هـ"))
check("digits load numbers check for reviewer", "numbers-dates-check" in m("reviewer", "النمو إلى 9.1"))
check("translation loads translation review", "translation-review-ar-en" in m("writer", "ترجم الملخص إلى الإنجليزية"))
check("max_auto respected", len(m("writer", "اكتب خطاب ترجمة جدول هـ 2026 rtl", {"docx", "xlsx"})) <= reg["budget"]["max_auto"])
check("planner never gets writer-only skills", "arabic-writing" not in m("planner", "اكتب فقرة"))
check("no trigger -> nothing loaded", m("planner", "hello") == [])
block, loaded = skills.prompt_block("writer", "عدّل الفقرة", FIXTURES)
check("prompt block lists skills + contracts", "## المهارات (" in block and "arabic-rtl-fixer" in block and loaded)
check("prompt block is small (< 4500 chars)", len(block) < 4500)

# --- skill tool ---
r = skills.read("arabic-rtl-fixer")
check("skill body loads without frontmatter", r["ok"] and not r["text"].startswith("---") and "Core contract" in r["text"])
check("skill reference loads by basename", skills.read("arabic-rtl-fixer", "qa.md")["ok"])
check("skill path traversal refused", not skills.read("arabic-rtl-fixer", "../../../agents.py")["ok"])
check("unknown skill refused", not skills.read("nope")["ok"])

# --- hijri ---
h = convert("2026-12-19"); g = convert("١٤٤٨-٠٦-١٤", "gregorian")
check("gregorian -> hijri", h["ok"] and h["hijri"] == "1448-07-10" and h["hijri_month_ar"] == "رجب")
check("hijri (Arabic digits) -> gregorian", g["ok"] and g["gregorian"] == "2026-11-24")
check("out of range is an Arabic error", not convert("1800-01-01")["ok"])

# --- rtl tools through the agent registry, confined to the workspace ---
work = SCRATCH + '/phase_skills'
shutil.rmtree(work, ignore_errors=True); os.makedirs(f'{work}/src')
shutil.copy(FIXTURES + '/arabic_report.docx', f'{work}/src/تقرير.docx')
shutil.copy(FIXTURES + '/arabic_deck.pptx', f'{work}/src/عرض.pptx')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
src_hash = sha(f'{work}/src/تقرير.docx')
out = f'{work}/out'
from forge.agents import prepare_workspace
prepare_workspace(f'{work}/src', out)
specs, reg_tools = get_tools(out, {"changed": []}, f'{work}/src')
check("12 tools exposed", len(specs) == 12)
a = reg_tools["rtl_audit"]("تقرير.docx")
check("rtl_audit finds errors in fixture", a["ok"] and a["counts"]["error"] > 0)
check("rtl_audit compares all findings before truncating the preview",
      a["passed"] and a["new_issues"] == [] and a["preexisting_count"] == sum(a["counts"].values())
      and len(a["issues"]) == min(25, a["preexisting_count"]))
rr = reg_tools["rtl_repair"]("تقرير.docx")
check("rtl_repair fixes docx in workspace", rr["ok"] and rr["changed"] and rr["after"]["error"] == 0)
with zipfile.ZipFile(f'{out}/تقرير.docx') as z:
    check("no undeclared mc:Ignorable prefixes after repair",
          not any(rtl._undeclared_ignorable(z.read(n)) for n in z.namelist() if n.endswith(".xml")))
v = reg_tools["validate"]("تقرير.docx", "تقرير.docx")
check("validate vs source after repair: parts kept, opens", v["ok"] and not v["missing_parts"] and v["opens_cleanly"])
check("source original untouched by repair", sha(f'{work}/src/تقرير.docx') == src_hash)
try:
    reg_tools["rtl_repair"](f'{work}/src/تقرير.docx'); escaped = True
except PermissionError:
    escaped = False
check("rtl_repair cannot touch files outside workspace", not escaped)
pr = reg_tools["rtl_repair"]("عرض.pptx")
check("rtl_repair fixes pptx", pr["ok"] and pr["after"]["error"] == 0)

# --- pipeline: skills auto-load and the writer/reviewer can use the new tools ---
seen_prompts = {}
class FakeLLM:
    def __init__(self): self.n = {"planner": 0, "writer": 0, "reviewer": 0}
    def chat(self, messages, tools=None):
        sysm = messages[0]["content"]
        role = "planner" if sysm.startswith("أنت المخطط") else "writer" if sysm.startswith("أنت الكاتب") else "reviewer"
        seen_prompts.setdefault(role, sysm)
        self.n[role] += 1; n = self.n[role]
        tool_names = [t["function"]["name"] for t in tools]
        seen_prompts[role + "_tools"] = tool_names
        call = lambda i, name, args: {"content": None, "tool_calls": [{"id": i, "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}
        if role == "planner":
            return {"content": "الخطة جاهزة.", "tool_calls": None}
        if role == "writer":
            if n == 1: return call("w1", "skill", {"name": "hijri-dates"})
            if n == 2: return call("w2", "hijri", {"date": "2026-12-19"})
            if n == 3: return call("w3", "rtl_repair", {"path": "تقرير.docx"})
            return {"content": "الصياغة جاهزة.", "tool_calls": None}
        if n == 1: return call("r1", "rtl_audit", {"path": "تقرير.docx"})
        if n == 2: return call("r2", "verdict", {"approved": True, "notes": "سليم"})
        return {"content": "انتهى.", "tool_calls": None}

shutil.rmtree(out)
res = run_pipeline(FakeLLM(), "حدّث تاريخ التقرير إلى ١٠ رجب ١٤٤٨هـ واضبط اتجاه النص", out, source=f'{work}/src')
check("pipeline ok with skill tools", res["ok"])
check("writer prompt auto-loaded rtl + hijri skills",
      "### arabic-rtl-fixer" in seen_prompts["writer"] and "### hijri-dates" in seen_prompts["writer"])
check("reviewer prompt has rtl skill + numbers check",
      "### arabic-rtl-fixer" in seen_prompts["reviewer"] and "numbers-dates-check" in seen_prompts["reviewer"])
check("reviewer cannot repair (audit only)", "rtl_repair" not in seen_prompts["reviewer_tools"] and "rtl_audit" in seen_prompts["reviewer_tools"])
check("repaired file listed in manifest", any(f["path"].endswith("تقرير.docx") for f in res["manifest"]["files"]))
check("source still untouched after pipeline", sha(f'{work}/src/تقرير.docx') == src_hash)

# --- current date/time awareness ---
import datetime as dt
from forge.agents import now_context
fixed = dt.datetime(2026, 12, 19, 22, 55, tzinfo=dt.timezone(dt.timedelta(hours=3)))
ctx = now_context(fixed)
check("date context: Gregorian + weekday", "السبت 19 ديسمبر 2026م" in ctx and "2026-12-19" in ctx)
check("date context: Hijri (Umm al-Qura)", "10 رجب 1448هـ" in ctx and "1448-07-10" in ctx)
check("date context: local time + offset", "22:55" in ctx and "UTC+03:00" in ctx)
today = dt.date.today().isoformat()
check("every role prompt carries today's date", all(today in seen_prompts[r] for r in ("planner", "writer", "reviewer")))

for n, ok in checks: print(("PASS" if ok else "FAIL"), "-", n)
fails = [n for n, ok in checks if not ok]
print("SKILLS GATE:", "PASSED" if not fails else f"FAILED {fails}")
sys.exit(0 if not fails else 1)
