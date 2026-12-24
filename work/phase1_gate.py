# Phase 1 gate: full chain read -> outline -> patch -> validate -> manifest on 3 formats
import os, sys, json
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT = Path(__file__).resolve().parents[1].as_posix()
TEMP = TemporaryDirectory()
SCRATCH = Path(TEMP.name).as_posix()
FIXTURES = os.environ.get("FORGE_FIXTURES", ROOT + "/work/phase0/out")
sys.path.insert(0, ROOT + '/core')

from forge import read, search, outline, patch, validate, manifest

base = FIXTURES
orig = {'docx': f'{base}/arabic_report.docx', 'xlsx': f'{base}/arabic_budget.xlsx', 'pptx': f'{base}/arabic_deck.pptx'}
checks = []

checks.append(("read docx+arabic", read([orig['docx']])['ok']))
checks.append(("search xlsx+arabic w/ Sheet!Cell", 'الميزانية!A3' in search(orig['xlsx'], 'إيجار')['output']))
checks.append(("outline docx", outline(orig['docx'])['ok']))
checks.append(("outline pptx", outline(orig['pptx'])['ok']))

edited = {}
e1 = patch(orig["docx"], [{"action": "replace", "table": 0, "row": 1, "col": 2, "new_text": "+9.1%", "old_text": "+8%"}], mode="address", out=f"{SCRATCH}/docx_edited.docx")
edited['docx'] = e1.get('output_path'); checks.append(("patch docx address-guarded", e1['ok']))
e2 = patch(orig["xlsx"], [{"action": "set_cell", "sheet": "الميزانية", "cell": "B2", "value": 165000, "old_value": 150000}], mode="address", out=f"{SCRATCH}/xlsx_edited.xlsx")
edited['xlsx'] = e2.get('output_path'); checks.append(("patch xlsx address-guarded", e2['ok']))
e3 = patch(orig["pptx"], [{"slide": 0, "shape_id": 3, "para": 0, "new_text": "النقطة الأولى: نمو الإيرادات بنسبة 17.4%"}], mode="address", out=f"{SCRATCH}/pptx_edited.pptx")
edited['pptx'] = e3.get('output_path'); checks.append(("patch pptx address-guarded", e3['ok']))

for k in ('docx', 'xlsx', 'pptx'):
    v = validate(orig[k], edited[k])
    checks.append((f"validate {k} [parts preserved, rtl, opens]", v['ok'] and v.get('parts_preserved') and not v['byte_preserved'] and v.get('opens_cleanly', True)))

m = manifest(base, list(edited.values()))
checks.append(("manifest 3 files + arabic summary", m['ok'] and len(m['files']) == 3 and 'مجلد' in m['arabic_summary']['message']))

failed = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("PASS" if ok else "FAIL"), "-", n)
print("\nPHASE 1 GATE:", "PASSED" if not failed else f"FAILED: {failed}")
sys.exit(0 if not failed else 1)
