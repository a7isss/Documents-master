"""Black-box offline CLI tests. Standalone or run by work/check.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import json
import os
import sys

from docx import Document
from openpyxl import load_workbook

core = Path(__file__).resolve().parents[1] / "core"
python = os.environ.get("FORGE_TEST_PYTHON", sys.executable)


def run(action, src=None, **fields):
    spec = dict(task=json.dumps(dict(action=action, **fields)), kind="local",
                workdir=str(out), source=str(src) if src else None)
    path = root / "local.json"
    path.write_text(json.dumps(spec), encoding="utf8")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    env.pop("FORGE_API_KEY", None)
    proc = subprocess.run([python, "-m", "forge.cli", "agent", str(path)], cwd=core,
                          capture_output=True, encoding="utf8", env=env, timeout=45)
    assert proc.stdout, proc.stderr
    result = json.loads(proc.stdout)
    assert result["metrics"]["calls"] == 0, result
    return result


def output(r):
    assert r["ok"] and len(r["manifest"]["files"]) == 1, r
    return Path(r["manifest"]["files"][0]["path"])


with TemporaryDirectory() as tmp:
    root = Path(tmp)
    out = root / "out"
    samples = run("samples")
    assert samples["ok"], samples
    files = {Path(f["path"]).suffix: Path(f["path"]) for f in samples["manifest"]["files"]}
    word, sheet = files[".docx"], files[".xlsx"]
    originals = {p: p.read_bytes() for p in files.values()}
    print("PASS - samples without account or provider")
    found = run("search", word, query="جدة")
    assert found["ok"] and "جدة" in found["reply"] and not found["manifest"]["files"]
    print("PASS - local search")
    scan = run("audit", word)
    assert scan["ok"] and scan["reply"] and not scan["manifest"]["files"]
    print("PASS - read-only Arabic direction audit")
    report = output(run("replace", word, old="جدة", new="الرياض"))
    assert any("الرياض" in p.text for p in Document(report).paragraphs)
    print("PASS - exact replacement")
    result = output(run("number", sheet, cell="B2", value="١٦٥٠٠٠"))
    wb = load_workbook(result)
    assert wb.active["B2"].value == 165000 and wb.active["C2"].value == "=B2*2"
    print("PASS - numeric form and formula preservation")
    second = output(run("command", result, text="من فضلك عدّل B2 إلى ١٧٠٠٠٠."))
    assert load_workbook(second).active["B2"].value == 170000
    assert load_workbook(result).active["B2"].value == 165000
    print("PASS - Arabic command creates independent version")
    before = set(out.rglob("*"))
    assert run("number", result, cell="B2", value="165000")["outcome"] == "unchanged"
    for r in [run("number", sheet, cell="C2", value="91"), run("command", sheet, text="عدّل B2 إلى 91 أو 19"),
              run("command", word, text="لخص الملف"), run("replace", word, old="missing", new="other"),
              run("command", word, text=""), run("audit", sheet)]:
        assert not r["ok"] and not r["manifest"]["files"], r
    assert set(out.rglob("*")) == before
    assert all(p.read_bytes() == data for p, data in originals.items())
    print("PASS - no unwanted changes or provider fallback")
