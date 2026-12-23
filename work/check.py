"""Offline acceptance suite. All generated files belong to this run."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

work = Path(__file__).resolve().parent
failed = []
with tempfile.TemporaryDirectory() as scratch:
    env = dict(os.environ, FORGE_FIXTURES=scratch, FORGE_USER_SKILLS_DIR=str(Path(scratch)/"skills"))
    for path in [work/"phase0/make_samples.py", *sorted(work.glob("phase*gate.py")), work/"review_outcomes.py"]:
        run = subprocess.run([sys.executable, "-I", "-X", "utf8", str(path)], env=env,
                             text=True, encoding="utf8", capture_output=True, timeout=180)
        print(path.name, sum(line.startswith("PASS") for line in run.stdout.splitlines()), "checks", "FAILED" if run.returncode else "OK", flush=True)
        if run.returncode:
            print(run.stdout[-2000:], run.stderr[-1500:], flush=True)
            failed.append(path.name)
        if run.returncode and path.name == "make_samples.py":
            break
sys.exit(bool(failed))
