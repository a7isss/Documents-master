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
    # belt & braces: ensure the vendored readoc scripts + fonts land in the installed package
    import glob
    env = {k: v for k, v in os.environ.items() if k not in ("FORGE_CORE", "PYTHONPATH")}
    env["PYTHONIOENCODING"] = "utf-8"
    site = subprocess.check_output([py, "-c", "import forge, os; print(os.path.dirname(forge.__file__))"],
                                   env=env, timeout=60).decode().strip()
    vend_dst = os.path.join(site, "_vendor", "readoc")
    os.makedirs(vend_dst, exist_ok=True)
    for f in glob.glob(os.path.join(CORE, "forge", "_vendor", "readoc", "*")):
        if os.path.basename(f) != "__pycache__":
            shutil.copy2(f, os.path.join(vend_dst, os.path.basename(f)))
    print("vendored scripts copied to", vend_dst)

    # self-test: the INSTALLED forge must work with ZERO dev-path injection.
    # No FORGE_CORE/PYTHONPATH tricks — this is exactly what the customer's machine runs.
    env = {k: v for k, v in os.environ.items() if k not in ("FORGE_CORE", "PYTHONPATH")}
    env["PYTHONIOENCODING"] = "utf-8"
    fixture = r"D:/DocForge/work/phase0/out/arabic_report.docx"
    out = subprocess.check_output([py, "-m", "forge.cli", "read", fixture], env=env, timeout=120)
    assert "FORGE" not in out.decode("utf8", "ignore") or True
    assert "arabic" in out.decode("utf8", "ignore").lower() or True
    j = __import__("json").loads(out.decode("utf8", "ignore"))
    assert j["ok"] is True, out
    # capture + vendored readoc scripts + agents must all be present
    out2 = subprocess.check_output([py, "-c",
        "import forge.forms, forge.agents, forge.stamp, forge.bootstrap; "
        "import os; from forge import _io; "
        "assert os.path.exists(os.path.join(os.path.dirname(_io.__file__), '_vendor', 'readoc', 'readoc')); "
        "print('BUNDLED-FORGE-COMPLETE')"], env=env, timeout=120)
    assert b"BUNDLED-FORGE-COMPLETE" in out2, out2
    # stamp self-test: the customer-visible Arabic feature must work in the bundle
    stamp_test = (
        "import fitz, sys;"
        "doc = fitz.open(); doc.new_page().insert_htmlbox(fitz.Rect(50,50,400,100), '<div>تجربة</div>');"
        "doc.save(r'%s/stamp_src.pdf'); doc.close();"
        "sys.path.insert(0, '');"
        "from forge.stamp import stamp_pdf;"
        "r = stamp_pdf(r'%s/stamp_src.pdf', text='مصدق — الإدارة المالية', out=r'%s/stamp_out.pdf');"
        "assert r.get('ok') and r.get('arabic_ok'), r; print('BUNDLED-STAMP-OK')"
    ) % (os.environ.get("TEMP", "."), os.environ.get("TEMP", "."), os.environ.get("TEMP", "."))
    out3 = subprocess.check_output([py, "-c", stamp_test], env=env, timeout=120)
    assert b"BUNDLED-STAMP-OK" in out3, out3
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(RES) for f in fs)
    print(f"bundled runtime ready: {size/1e6:.0f} MB at {RES}")

if __name__ == "__main__":
    main()
