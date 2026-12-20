# Central UTF-8 handling for Windows consoles (cp1256 trap discovered in Phase 0)
import os, sys, subprocess, json

READOC_DIR = os.environ.get("READOC_DIR") or os.path.join(os.path.dirname(__file__), "_vendor", "readoc")

def utf8_env():
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env

def run_script(script_name: str, args: list[str], stdin: str | None = None, timeout: int = 120):
    """Run a PEP723 python script (readoc family: readoc/readir/editdoc) with our env python."""
    if not READOC_DIR:
        raise RuntimeError(
            "READOC_DIR is not set. Point it at the readoc repository 'bin/' directory "
            "(containing the readoc, readir and editdoc scripts)."
        )
    script = os.path.join(READOC_DIR, script_name)
    if not os.path.exists(script):
        raise RuntimeError(f"readoc script not found: {script}")
    p = subprocess.run([sys.executable, script, *args], input=stdin,
                       capture_output=True, text=True, encoding="utf-8",
                       env=utf8_env(), timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return p.returncode, p.stdout, p.stderr

def jdump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
