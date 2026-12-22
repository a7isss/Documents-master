"""Validate the portable archive and exercise the embedded runtime without a system Python path."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
parser = argparse.ArgumentParser()
parser.add_argument("archive", type=Path)
parser.add_argument("destination", type=Path)
args = parser.parse_args()
args.destination.mkdir(exist_ok=False)
with ZipFile(args.archive) as package:
    seen = set()
    for item in package.infolist():
        name = item.filename
        path = PurePosixPath(name)
        if (not name.startswith("DocForge-CTAS/") or "\\" in name or ":" in name
                or ".." in path.parts or name.casefold() in seen or len(name) > 235):
            raise RuntimeError("Unexpected archive path " + name)
        seen.add(name.casefold())
        if path.name.lower() in {".env", "settings-store.json", "direct_url.json", "synthetic-test-only"}:
            raise RuntimeError(name)
        if item.file_size < 2000000 and path.suffix.lower() in {".py", ".txt", ".json", ".ini", ".cfg", ".pth", ".js"}:
            payload = package.read(item)
            if any(value in payload.lower() for value in (b"c:\\users\\ahmad younis", b"file:///d:/docforge", b"test-only-provider")):
                raise RuntimeError("Local metadata " + name)
    package.extractall(args.destination)
    print("Validated and extracted", len(seen), "entries", flush=True)
folder = args.destination / "DocForge-CTAS"
exe = folder / "DocForge.exe"
assert exe.read_bytes()[:2] == b"MZ"
assets = folder / "resources"
assert hashlib.sha256((assets / "ctas.dfapp").read_bytes()).hexdigest() == (ROOT / "apps/ctas.sha256").read_text().strip()
env = {key: value for key,value in os.environ.items()
       if not key.upper().startswith(("PYTHON", "FORGE_", "DOCFORGE_"))}
env["PATH"] = os.environ["SystemRoot"] + "\\System32;" + os.environ["SystemRoot"]
subprocess.run([str(assets / "python/python.exe"), "-B", "-X", "utf8", "-c", """
from pathlib import Path
import sys, tempfile, json
import forge, forge.cli, forge.engine, forge.agents, forge.rtl, forge.skills
from forge.app_services import service
from forge.apps import inspect
import docx, pymupdf
assert Path(forge.__file__).resolve().is_relative_to(Path.cwd())
assert (Path(forge.__file__).parent / 'skills/registry.json').exists()
assert inspect(Path('resources/ctas.dfapp').read_bytes())['manifest']['version']=='0.3.0'
with tempfile.TemporaryDirectory() as tmp:
    pdf=Path(tmp)/'sample.pdf'
    with pymupdf.open() as d:
        d.new_page().insert_text((40,90),'SYNTHETIC ONLY')
        d.save(pdf)
    assert service('files.readSelected',{},paths=[pdf])[0]['text']=='SYNTHETIC ONLY'
    word=Path(tmp)/'report.docx'
    service('files.saveAs',{'format':'docx','text':'Sample'},path=word)
    assert docx.Document(word).paragraphs[0].text=='Sample'
print('Bundled DocForge engine, CTAS, PDF extraction and DOCX round trip passed')
"""], cwd=folder, env=env, check=True)
