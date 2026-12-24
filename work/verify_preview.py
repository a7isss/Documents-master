"""Verify the built preview ZIP and exercise its extracted engine on loopback."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from hashlib import sha256
import os
import sys
import subprocess

archive = Path(sys.argv[1]).resolve()
work = Path(__file__).resolve().parent
with TemporaryDirectory(dir=archive.parent) as d:
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert "AlKatib/portable.flag" in z.namelist()
        assert len(z.namelist()) == len(set(z.namelist()))
        z.extractall(d)
    app = Path(d)/"AlKatib"
    exe = app/"AlKatib.exe"
    assert exe.read_bytes() == (work.parent/"app/docforge/src-tauri/target/release/docforge.exe").read_bytes()
    py = app/"resources/python/python.exe"
    env = dict(os.environ, FORGE_TEST_PYTHON=str(py), TEMP=d, TMP=d)
    subprocess.run([sys.executable, "-X", "utf8", str(work/"check.py")], env=env, check=True)
    print("ZIP verified", sha256(archive.read_bytes()).hexdigest())
