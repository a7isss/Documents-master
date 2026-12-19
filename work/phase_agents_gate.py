# Phase 4.5 gate: multi-agent pipeline with an offline scripted LLM (no API key needed).
import os, sys, json, shutil, re
sys.path.insert(0, 'D:/DocForge/core')
from forge.agents import run_pipeline, ROLES, get_tools

work = 'D:/DocForge/work/phase_agents'
src_dir = f'{work}/source'            # the user's originals (must never change)
out_dir = f'{work}/out'               # the agents' workspace (copies)
shutil.rmtree(work, ignore_errors=True)
os.makedirs(src_dir)
fixture = 'D:/DocForge/work/phase0/out/arabic_report.docx'
src = f'{src_dir}/تقرير.docx'
shutil.copy(fixture, src)
target = f'{out_dir}/تقرير.docx'
import hashlib
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
src_hash = sha(src)

class FakeLLM:
    """Per-role scripted calls; role detected from the system prompt prefix."""
    def __init__(self, review_script=None):
        self.review_script = review_script
        self.counters = {"planner": 0, "writer": 0, "reviewer": 0}
    def _role(self, sysm: str) -> str:
        if sysm.startswith("أنت المخطط"): return "planner"
        if sysm.startswith("أنت الكاتب"): return "writer"
        if sysm.startswith("أنت المراجع"): return "reviewer"
        raise AssertionError("unknown role prompt")
    def chat(self, messages, tools=None):
        role = self._role(messages[0]['content'])
        self.counters[role] += 1
        n = self.counters[role]
        calls = lambda i, name, args: {"content": None, "tool_calls": [{"id": i, "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}
        if role == "planner":
            return calls("c1", "outline", {"path": "تقرير.docx"}) if n == 1 else {"content": "الخطة جاهزة: تعديل النسبة في الجدول.", "tool_calls": None}
        if role == "writer":
            return calls("c2", "patch", {"path": "تقرير.docx", "edits": [{"action": "replace", "table": 0, "row": 1, "col": 2, "new_text": "+9.1%", "old_text": "+8%"}], "mode": "address"}) if n == 1 else {"content": "الصياغة جاهزة.", "tool_calls": None}
        if self.review_script:
            return self.review_script(n, calls)
        if n == 1: return calls("c3", "validate", {"original": "تقرير.docx", "edited": "تقرير.docx"})
        if n == 2: return calls("c4", "verdict", {"approved": True, "notes": "مقبول — التعديل سليم"})
        return {"content": "انتهت المراجعة.", "tool_calls": None}

r = run_pipeline(FakeLLM(), "عدّل نسبة النمو لفرع جدة إلى 9.1%", out_dir, source=src_dir)

checks = [
    ("pipeline ok", r["ok"]),
    ("3 roles ran in order", r["agents"] == ["المخطط", "الكاتب", "المراجع"]),
    ("plan produced", "الخطة جاهزة" in (r["plan"] or "")),
    ("writer finished", "الصياغة جاهزة" in (r["draft"] or "")),
    ("reviewer accepted via verdict tool", r["approved"] is True),
    ("manifest lists the edited copy", [f["path"] for f in r["manifest"]["files"]] == [os.path.abspath(target)]),
    ("source original untouched", sha(src) == src_hash),
    ("reviewer actually ran validate", any(t["tool"] == "validate" for t in r["review_transcript"])),
    ("arabic summary folder", "المجلد" in r["arabic_summary"]["message"] and r["arabic_summary"]["folder"]),
    ("planner tool-restricted (no patch/validate)", "patch" not in ROLES["planner"]["tools"] and "validate" not in ROLES["planner"]["tools"]),
    ("reviewer tool-restricted (no patch)", "patch" not in ROLES["reviewer"]["tools"]),
]
from forge import validate
v = validate(src, target)
checks.append(("edit landed on disk + validation green", v["ok"] and v["changed_parts"] == ["word/document.xml"]))
specs, _ = get_tools(work)
checks.append(("12 tools exposed (incl. verdict, skill, rtl, hijri)", len(specs) == 12))
checks.append(("tool descriptions are Arabic", all(re.search(r"[\u0600-\u06FF]", s["function"]["description"]) for s in specs)))

# --- bug 1: «غير مقبول» must be a rejection ---
from forge.agents import text_verdict, confine, prepare_workspace
checks.append(("text verdict: «غير مقبول» rejects", text_verdict("التعديل غير مقبول.") is False))
checks.append(("text verdict: English 'approved = false' rejects", text_verdict("**Verdict:** approved = false") is False))
checks.append(("text verdict: 'approved: true' accepts", text_verdict("approved: true") is True))
checks.append(("text verdict: «مقبول» accepts", text_verdict("مقبول.") is True))
checks.append(("text verdict: silence is undecided", text_verdict("انتهيت.") is None))

def reject_in_prose(n, calls):
    return {"content": "التعديل غير مقبول.", "tool_calls": None}
shutil.rmtree(out_dir); 
fake = FakeLLM(reject_in_prose)
r2 = run_pipeline(fake, "عدّل", out_dir, source=src_dir)
checks.append(("prose rejection -> pipeline not ok", r2["ok"] is False and r2["approved"] is False))
checks.append(("rejection triggers 2 correction rounds", fake.counters["reviewer"] == 3 and fake.counters["writer"] >= 3))

def reject_then_approve(n, calls):
    if n == 1: return calls("r1", "verdict", {"approved": False, "notes": "النسبة خاطئة"})
    if n == 2: return {"content": "انظر الحكم.", "tool_calls": None}
    if n == 3: return calls("r2", "verdict", {"approved": True})
    return {"content": "تم.", "tool_calls": None}
shutil.rmtree(out_dir)
fake = FakeLLM(reject_then_approve)
r3 = run_pipeline(fake, "عدّل", out_dir, source=src_dir)
checks.append(("verdict false -> fix round -> verdict true -> ok", r3["ok"] is True and fake.counters["reviewer"] == 4 and fake.counters["writer"] == 3))

# --- bug 3: output folder == input folder is refused ---
r4 = run_pipeline(FakeLLM(), "عدّل", src_dir, source=src_dir)
checks.append(("same input/output folder refused", r4["ok"] is False and sha(src) == src_hash))

# --- bug 4: tools cannot leave the workspace ---
def refused(p):
    try: confine(out_dir, p); return False
    except PermissionError: return True
checks.append(("absolute path outside workspace refused", refused(fixture)))
checks.append(("../ escape refused", refused("../source/تقرير.docx")))
checks.append(("other drive refused", refused("C:/Windows/win.ini")))
checks.append(("relative path inside workspace allowed", not refused("تقرير.docx")))
_, reg = get_tools(out_dir)
pr = None
try: reg["patch"](src, [{"old_string": "x", "new_string": "y"}])
except PermissionError: pr = "refused"
checks.append(("patch tool refuses the source original", pr == "refused" and sha(src) == src_hash))

for n, ok in checks: print(("PASS" if ok else "FAIL"), "-", n)
fails = [n for n, ok in checks if not ok]
print("AGENTS GATE:", "PASSED" if not fails else f"FAILED {fails}")
sys.exit(0 if not fails else 1)
