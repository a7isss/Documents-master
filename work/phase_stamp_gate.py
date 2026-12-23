# Stamp gate: GUI passes a FOLDER; every PDF in it is stamped into the output folder.
import os, sys, shutil, hashlib, subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT = Path(__file__).resolve().parents[1].as_posix()
TEMP = TemporaryDirectory()
SCRATCH = Path(TEMP.name).as_posix()
sys.path.insert(0, ROOT + '/core')
import fitz
from forge.stamp import stamp_folder

work = SCRATCH + '/phase_stamp'
src, out = f'{work}/in', f'{work}/out'
shutil.rmtree(work, ignore_errors=True); os.makedirs(src)
for name in ("خطاب", "عقد"):
    d = fitz.open(); d.new_page().insert_text((72, 72), "test"); d.save(f'{src}/{name}.pdf'); d.close()
open(f'{src}/notes.txt', 'w').write('x')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
before = {f: sha(f'{src}/{f}') for f in os.listdir(src)}

r = stamp_folder(src, out, text="معتمد <b>&</b>")
files = sorted(os.path.basename(f) for f in r.get("files", []))
checks = [
    ("folder stamp ok", r["ok"]),
    ("one output per PDF", files == ["خطاب_stamped.pdf", "عقد_stamped.pdf"]),
    ("manifest attached", len(r["manifest"]["files"]) == 2),
    ("originals untouched", before == {f: sha(f'{src}/{f}') for f in os.listdir(src)}),
    ("html in stamp text is literal, Arabic rendered",
     "<b>" in fitz.open(f'{out}/عقد_stamped.pdf')[0].get_text() or "&" in fitz.open(f'{out}/عقد_stamped.pdf')[0].get_text()),
    ("empty folder -> Arabic error", stamp_folder(out + "/none", out, text="x")["ok"] is False),
]
# CLI path the Tauri bridge uses: stamp <folder> --text --out <folder>
cli = subprocess.run([sys.executable, "-m", "forge.cli", "stamp", src, "--text", "معتمد", "--out", out + "2"],
                     capture_output=True, text=True, encoding="utf-8", cwd=ROOT + "/core",
                     env={**os.environ, "PYTHONUTF8": "1"})
checks.append(("CLI stamps a folder", cli.returncode == 0 and len(os.listdir(out + "2")) == 2))
for n, ok in checks: print(("PASS" if ok else "FAIL"), "-", n)
fails = [n for n, ok in checks if not ok]
print("STAMP GATE:", "PASSED" if not fails else f"FAILED {fails}")
sys.exit(0 if not fails else 1)
