"""Create a self-contained portable preview using the dependency runtime from bundle_python.py."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[3]
APPS = ROOT / "apps"
PREFIX = "DocForge-CTAS/"
RES = PREFIX + "resources/"
SITE = RES + "python/Lib/site-packages/"
README = """DocForge with CTAS Triage 0.3.0 | Windows x64 preview

1. Extract the entire ZIP into a writable folder. Open DocForge.exe.
   Keep the resources folder beside it. This preview is unsigned.
2. Choose CTAS Triage in the sidebar. It is installed automatically on first launch.
   If you already have a verified provider in DocForge, choose لاحقًا (Later)
   on the setup screen. CTAS can use that provider on this Windows account.
   On a new machine, configure and verify your own provider in الإعدادات (Settings).
   A verified provider set in this edition takes priority. Reopen CTAS after changing it.
3. Enter a synthetic note, attach PDFs or capture a photo. Review extracted text.
   Run CTAS sends the case text to the provider displayed in the window.
   If more details are needed, answer the questions and press Reply.
   CTAS can ask again before it returns an assessment. Follow-ups keep the case context.
   New case or closing CTAS clears local discussion. The provider has its own data policy.

No API key, provider account or case history is included.
Requires Windows 10/11 x64, Microsoft Edge WebView2 and an internet connection for AI.
Python is bundled. Photo and scan recognition require Windows OCR language support.
Development preview for synthetic tests only. Not validated for clinical decisions.

الكاتب مع أداة الفرز الطبي
فك الضغط بالكامل وشغّل DocForge.exe ثم اختر CTAS Triage من الشريط الجانبي.
إذا كان لديك مزوّد مفعّل في الكاتب، اختر «لاحقًا». وإلا أضف مزوّدك من الإعدادات.
راجع النص قبل إرساله. عند الحاجة سيطلب المساعد معلومات إضافية قبل إعطاء التقييم.
أجب في نفس النافذة. لبدء حالة جديدة اضغط New case.
هذه نسخة تجريبية للاختبار ببيانات افتراضية فقط.
"""


def package(resources, output, exe):
    runtime = resources / "python"
    package = APPS / "packages/ctas.dfapp"
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    if digest != (APPS / "ctas.sha256").read_text().strip():
        raise ValueError("CTAS approval mismatch")
    if not (runtime / "python.exe").is_file():
        raise ValueError("Missing Python runtime")
    files = subprocess.check_output(["git", "ls-files", "-z", "core/forge"], cwd=ROOT).decode().split("\0")
    with ZipFile(output, "x", ZIP_DEFLATED, compresslevel=5) as z:
        z.writestr(PREFIX + "README.txt", README.replace("\n", "\r\n").encode("utf-8-sig"))
        z.write(package, RES + "ctas.dfapp")
        z.write(resources / "THIRD_PARTY_NOTICES.txt", RES + "THIRD_PARTY_NOTICES.txt")
        for file in files:
            if file:
                z.write(ROOT / file, SITE + file.removeprefix("core/"))
        for dirpath, dirs, names in os.walk(runtime):
            rel = Path(dirpath).relative_to(runtime)
            dirs[:] = sorted(d for d in dirs if d not in {"__pycache__", ".git", "tests", "test", ".pytest_cache"}
                             and (rel / d).as_posix() not in {"Scripts", "Lib/site-packages/forge"}
                             and not d.startswith("forge-") and not d.startswith("~"))
            for name in sorted(names):
                src = Path(dirpath) / name
                if name in {"direct_url.json", "RECORD", "INSTALLER"} or src.suffix.lower() in {".pyc",".pyo",".pdb"}:
                    continue
                if src.is_symlink() or name in {".env", "settings-store.json", "registry.db"} or src.suffix.lower() in {".key",".pfx"}:
                    raise ValueError(f"Unexpected runtime file {src}")
                z.write(src, RES + "python/" + (rel / name).as_posix())
        if exe:
            z.write(exe, PREFIX + "DocForge.exe")
        print("Entries", len(z.namelist()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    package(args.resources, args.output, args.exe)
