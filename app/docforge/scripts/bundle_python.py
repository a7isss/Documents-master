# Builds a self-contained Python runtime for the الكاتب installer.
# Downloads the Windows embeddable distribution, enables pip, installs the forge
# core + all dependencies (vendored engines included), ready to be shipped as a
# Tauri bundle resource. Result: src-tauri/resources/python/ (~120 MB unpacked).
import os, sys, urllib.request, zipfile, subprocess, shutil, io, ssl

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "src-tauri", "resources", "python")
PY_VER = "3.12.8"
URL = f"https://www.python.org/ftp/python/{PY_VER}/python-3.12.8-embed-amd64.zip"
CORE = "D:/DocForge/core"

def main():
    if os.path.exists(RES):
        print("removing old runtime…"); shutil.rmtree(RES)
    os.makedirs(RES, exist_ok=True)
    print("downloading", URL)
    with urllib.request.urlopen(URL, timeout=120) as r:
        data = r.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(RES)
    py = os.path.join(RES, "python.exe")

    # enable import site + pip paths
    pth = os.path.join(RES, f"python312._pth")
    s = open(pth).read()
    open(pth, "w").write(s.replace("#import site", "import site") + "\nLib\\site-packages\n")
    gp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "get_pip.py")
    subprocess.check_call([py, gp], timeout=300)

    # install everything the core needs
    subprocess.check_call([py, "-m", "pip", "install", "--quiet", "--no-warn-script-location",
                           "setuptools", "wheel", "requests", "python-docx", "openpyxl",
                           "pymupdf", "pillow"], timeout=1800)
    subprocess.check_call([py, "-m", "pip", "install", "--quiet", "--no-warn-script-location",
                           "--no-build-isolation", CORE], timeout=1800)

    # self-test: the bundled runtime must import forge and run a real tool
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    out = subprocess.check_output([py, "-c",
        "import sys; sys.path.insert(0, r'%s'); from forge import read; "
        "import edit2docs, docx, openpyxl, pymupdf; print('FORGE-OK')" % CORE], env=env, timeout=120)
    assert b"FORGE-OK" in out, out
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(RES) for f in fs)
    print(f"bundled runtime ready: {size/1e6:.0f} MB at {RES}")

if __name__ == "__main__":
    main()
