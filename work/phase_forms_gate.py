# Gate: style & forms capture — offline (NullClient) and scripted-LLM paths + samples pane data.
import os, sys, json, shutil
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT = Path(__file__).resolve().parents[1].as_posix()
TEMP = TemporaryDirectory()
SCRATCH = Path(TEMP.name).as_posix()
sys.path.insert(0, ROOT + '/core')
from forge.forms import capture

corpus = ROOT + '/work/phase4_corpus'
out = SCRATCH + '/phase_forms'
shutil.rmtree(out, ignore_errors=True)

class ScriptedLLM:
    """Returns a realistic Arabic form schema for any document."""
    def chat(self, messages, tools=None):
        return {"content": json.dumps({
            "doc_type": "تقرير مبيعات",
            "sections": ["التوقيع", "الملخص", "الجدول", "الملاحق"],
            "fields": [
                {"key": "branch_name", "label": "الفرع", "type": "text", "required": True},
                {"key": "revenue", "label": "الإيرادات", "type": "money", "required": True},
                {"key": "growth_pct", "label": "النمو", "type": "number", "required": False},
                {"key": "report_date", "label": "تاريخ التقرير", "type": "date", "required": True},
            ],
            "tone": "إداري رسمي",
            "phrases": ["يُرفق البيان التفصيلي", "يحتفظ بحق الاطلاع"],
            "rtl_notes": "فقرات bidi كاملة"
        }, ensure_ascii=False)}

# 1) offline path (no LLM) — deterministic only
r0 = capture(corpus, out, "", "")
# 2) LLM path
r = capture(corpus, out, "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "test-key", client=ScriptedLLM())

forms = json.load(open(f'{out}/forge-profile/forms.json', encoding='utf8'))
checks = [
    ("offline capture ok", r0["ok"] and r0["via_llm"] == 0),
    ("llm capture ok", r["ok"] and r["via_llm"] == r["captured"]),
    ("forms.json written with schemas", len(forms["forms"]) >= 2 and forms["forms"][0]["doc_type"] == "تقرير مبيعات"),
    ("fields extracted", any(len(f.get("fields", [])) >= 4 for f in forms["forms"])),
    ("arabic doc_types", "تقرير مبيعات" in forms["doc_types"]),
    ("samples: fonts harvested", len(forms["samples"]["fonts"]) >= 1),
    ("samples: header text harvested", len(forms["samples"]["header_footer"]) >= 1),
    ("samples: theme colors", len(forms["samples"]["colors"]) >= 1),
    ("pane payload has arabic summary", "أنماط ونماذج" in r["arabic_summary"]["message"]),
]
for n, ok in checks: print(("PASS" if ok else "FAIL"), "-", n)
fails = [n for n, ok in checks if not ok]
print("FORMS GATE:", "PASSED" if not fails else f"FAILED {fails}")
sys.exit(0 if not fails else 1)
