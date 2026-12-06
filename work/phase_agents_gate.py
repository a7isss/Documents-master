# Phase 4.5 gate: multi-agent pipeline with an offline scripted LLM (no API key needed).
import os, sys, json, shutil, re
sys.path.insert(0, 'D:/DocForge/core')
from forge.agents import run_pipeline, ROLES, get_tools

work = 'D:/DocForge/work/phase_agents'
os.makedirs(work, exist_ok=True)
src = 'D:/DocForge/work/phase0/out/arabic_report.docx'
target = f'{work}/تقرير.docx'
shutil.copy(src, target)

class FakeLLM:
    """Per-role scripted calls; role detected from the system prompt prefix."""
    def __init__(self):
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
            return calls("c1", "outline", {"path": target}) if n == 1 else {"content": "الخطة جاهزة: تعديل النسبة في الجدول.", "tool_calls": None}
        if role == "writer":
            return calls("c2", "patch", {"path": target, "edits": [{"action": "replace", "table": 0, "row": 1, "col": 2, "new_text": "+9.1%", "old_text": "+8%"}], "mode": "address"}) if n == 1 else {"content": "الصياغة جاهزة.", "tool_calls": None}
        return calls("c3", "validate", {"original": src, "edited": target}) if n == 1 else {"content": "مقبول.", "tool_calls": None}

r = run_pipeline(FakeLLM(), "عدّل نسبة النمو لفرع جدة إلى 9.1%", work)

checks = [
    ("pipeline ok", r["ok"]),
    ("3 roles ran in order", r["agents"] == ["المخطط", "الكاتب", "المراجع"]),
    ("plan produced", "الخطة جاهزة" in (r["plan"] or "")),
    ("writer finished", "الصياغة جاهزة" in (r["draft"] or "")),
    ("reviewer accepted", "مقبول" in (r["review"] or "")),
    ("reviewer actually ran validate", any(t["tool"] == "validate" for t in r["review_transcript"])),
    ("arabic summary folder", "المجلد" in r["arabic_summary"]["message"] and r["arabic_summary"]["folder"]),
    ("planner tool-restricted (no patch/validate)", "patch" not in ROLES["planner"]["tools"] and "validate" not in ROLES["planner"]["tools"]),
    ("reviewer tool-restricted (no patch)", "patch" not in ROLES["reviewer"]["tools"]),
]
from forge import validate
v = validate(src, target)
checks.append(("edit landed on disk + validation green", v["ok"] and v["changed_parts"] == ["word/document.xml"]))
specs, _ = get_tools(work)
checks.append(("7 tools exposed", len(specs) == 7))
checks.append(("tool descriptions are Arabic", all(re.search(r"[\u0600-\u06FF]", s["function"]["description"]) for s in specs)))

for n, ok in checks: print(("PASS" if ok else "FAIL"), "-", n)
fails = [n for n, ok in checks if not ok]
print("AGENTS GATE:", "PASSED" if not fails else f"FAILED {fails}")
sys.exit(0 if not fails else 1)
