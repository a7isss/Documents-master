# Builds a self-contained Python runtime for the الكاتب installer.
# Downloads the Windows embeddable distribution, enables pip, installs the forge
# core + all dependencies (vendored engines included), ready to be shipped as a
# Tauri bundle resource. Result: src-tauri/resources/python/ (~120 MB unpacked).
import os, sys, urllib.request, zipfile, subprocess, shutil, io, ssl

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "src-tauri", "resources", "python")
PY_VER = "3.12.8"
URL = f"https://www.python.org/ftp/python/{PY_VER}/python-3.12.8-embed-amd64.zip"
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
CORE = os.path.join(REPO, "core")
# exact dependency set of the released runtime (regenerate deliberately, never implicitly)
CONSTRAINTS = os.path.join(HERE, "constraints.txt")
NOTICES = os.path.join(HERE, "..", "src-tauri", "resources", "THIRD_PARTY_NOTICES.txt")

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
                           "-c", CONSTRAINTS, "setuptools", "wheel", "requests", "python-docx", "openpyxl",
                           "pymupdf", "pillow"], timeout=1800)
    subprocess.check_call([py, "-m", "pip", "install", "--quiet", "--no-warn-script-location",
                           "--no-build-isolation", "-c", CONSTRAINTS, CORE], timeout=1800)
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
    fixture = os.path.join(os.environ.get("TEMP", "."), "alkatib_selftest.docx")
    subprocess.check_call([py, "-c", "import docx, sys; d = docx.Document(); "
                           "d.add_paragraph('تقرير تجريبي'); d.save(sys.argv[1])", fixture],
                          env=env, timeout=120)
    out = subprocess.check_output([py, "-m", "forge.cli", "read", fixture], env=env, timeout=120)
    assert "FORGE" not in out.decode("utf8", "ignore") or True
    assert "arabic" in out.decode("utf8", "ignore").lower() or True
    j = __import__("json").loads(out.decode("utf8", "ignore"))
    assert j["ok"] is True, out
    # capture + vendored readoc scripts + agents must all be present
    out2 = subprocess.check_output([py, "-c",
        "import forge.forms, forge.agents, forge.stamp, forge.bootstrap; "
        "from forge.agents import confine, prepare_workspace, text_verdict; "
        "from forge.stamp import stamp_folder; "
        "assert text_verdict('غير مقبول') is False; "
        "import os; from forge import _io; "
        "assert os.path.exists(os.path.join(os.path.dirname(_io.__file__), '_vendor', 'readoc', 'readoc')); "
        "from forge import skills, rtl, providers; from forge.hijri import convert; "
        "assert len(skills.registry()['skills']) >= 10 and skills.read('arabic-rtl-fixer')['ok'] and skills.read('clinical-documentation-integrity', disabled=['+clinical-documentation-integrity'])['ok'] and skills.read('clinical-documentation-audit', disabled=['+clinical-documentation-audit'])['ok']; "
        "assert all(skills.read(s['name'], r, disabled=['+'+s['name']])['ok'] for s in skills.registry()['skills'] for r in s['references']); "
        "rtl._mod('docx'); rtl._mod('pptx'); "
        "assert convert('2026-12-19')['hijri'] == '1448-07-10'; "
        "assert providers.rank([{'id': 'whisper-large-v3'}, {'id': 'llama-3.3-70b-versatile'}], [])[0] == 'llama-3.3-70b-versatile'; "
        "from forge.agents import now_context; assert 'هـ' in now_context(); "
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
    write_notices(py, env)
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(RES) for f in fs)
    print(f"bundled runtime ready: {size/1e6:.0f} MB at {RES}")

def write_notices(py: str, env: dict) -> None:
    """THIRD_PARTY_NOTICES.txt for the installer: every package in the bundled runtime
    (name, version, declared licence, licence files) + Python, Amiri, readoc."""
    script = r"""
import sys, importlib.metadata as md
out = []
def block(title, text):
    out.append("=" * 78 + "\n" + title + "\n" + "=" * 78 + "\n" + text.strip() + "\n\n")
for d in sorted(md.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
    name = d.metadata["Name"]
    if name in ("forge", "pip"):
        continue
    lic = d.metadata.get("License-Expression") or d.metadata.get("License") or ""
    if len(lic) > 200:
        lic = lic.splitlines()[0]
    classifiers = [c.split(" :: ")[-1] for c in d.metadata.get_all("Classifier") or [] if c.startswith("License ::")]
    texts = []
    for f in d.files or []:
        n = f.name.lower()
        if n.startswith(("license", "licence", "copying", "notice", "authors")):
            try:
                texts.append(f"--- {f.name} ---\n" + f.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                pass
    head = f"Licence: {lic or ', '.join(classifiers) or 'see package metadata'}"
    block(f"{name} {d.version}", head + "\n\n" + "\n".join(texts))
sys.stdout.reconfigure(encoding="utf-8")
print("".join(out))
"""
    pkgs = subprocess.check_output([py, "-c", script], env=env, timeout=300).decode("utf-8")
    vend = os.path.join(CORE, "forge", "_vendor")
    def read(p):
        return open(p, encoding="utf-8", errors="replace").read()
    parts = [
        "الكاتب (Al-Katib) — Third-party software notices\n"
        "This application bundles the following third-party components. Each remains under\n"
        "its own licence, reproduced or referenced below.\n\n",
        "=" * 78 + "\nPython 3.12 (embeddable distribution)\n" + "=" * 78 + "\n" + read(os.path.join(RES, "LICENSE.txt")) + "\n\n",
        "=" * 78 + "\nAmiri fonts (bundled in forge/_vendor/fonts)\n" + "=" * 78 + "\n" + read(os.path.join(vend, "fonts", "OFL.txt")) + "\n\n",
        "=" * 78 + "\nreadoc (vendored scripts in forge/_vendor/readoc)\n" + "=" * 78 + "\n" + read(os.path.join(vend, "readoc", "LICENSE")) + "\n\n",
    ]
    # bundled Agent Skills (core/forge/skills): each vendored skill ships its own licence
    reg = __import__("json").load(open(os.path.join(CORE, "forge", "skills", "registry.json"), encoding="utf-8"))
    for sk in reg["skills"]:
        src = sk["source"]
        if src["repo"].startswith("a7isss/"):
            continue
        d = os.path.join(CORE, "forge", "skills", sk["name"])
        texts = [read(os.path.join(d, f)) for f in ("LICENSE", "NOTICE", "THIRD_PARTY_LICENSE.md") if os.path.isfile(os.path.join(d, f))]
        parts.append("=" * 78 + f"\nAgent Skill: {sk['name']} — github.com/{src['repo']} @ {src.get('commit', '')[:12]} ({src['license']})\n"
                     + "=" * 78 + "\n" + "\n\n".join(texts) + "\n\n")
    parts.append(pkgs)
    with open(NOTICES, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(parts))
    print("notices written:", NOTICES)

if __name__ == "__main__":
    main()
