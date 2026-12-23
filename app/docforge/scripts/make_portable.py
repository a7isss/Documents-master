"""Build the portable zip of الكاتب from an existing release build.

Run after `npm run tauri build` (which compiles the exe and copies the bundled
resources next to it in src-tauri/target/release):

    python scripts/make_portable.py [--out DIR]

Produces AlKatib_<version>_x64-portable.zip containing one folder:

    AlKatib/
      AlKatib.exe              the app (same binary the installer ships)
      portable.flag            switches on portable mode (shortcut offer)
      resources/python/...     bundled Python runtime + forge core
      resources/THIRD_PARTY_NOTICES.txt
      README-portable.txt      Arabic + English instructions

Names inside the zip are ASCII on purpose: some unzip tools garble Arabic file
names. The shortcuts the app creates are called «الكاتب (محمول)».
"""
from __future__ import annotations

import argparse
import json
import os
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
REL = Path(os.environ.get("CARGO_TARGET_DIR", APP / "src-tauri" / "target")) / "release"

README = """\
الكاتب — النسخة المحمولة (بدون تثبيت)
=====================================

1) فك الضغط عن الملف في مكان دائم، مثل «المستندات» (وليس داخل ملف الـ zip نفسه).
2) افتح المجلد AlKatib وشغّل AlKatib.exe.
   افتح «محضر الاجتماع» من الشريط الجانبي لتجربة التطبيقات.
3) في أول تشغيل سيعرض عليك البرنامج إضافة اختصار على سطح المكتب وفي قائمة ابدأ.

• نقل المجلد: شغّل البرنامج من مكانه الجديد مرة واحدة وسيحدّث الاختصارات تلقائيًا.
• الإزالة: الإعدادات ← النسخة المحمولة ← «إزالة الاختصارات»، ثم احذف المجلد.
• إعداداتك ومفتاحك محفوظة في حساب ويندوز الخاص بك، فتبقى بعد التحديث لنسخة أحدث.
• يحتاج البرنامج مكوّن Microsoft Edge WebView2 الموجود في ويندوز 11 ومعظم أجهزة ويندوز 10.
  إن لم تظهر نافذة البرنامج إطلاقًا فثبّت WebView2 من:
  https://developer.microsoft.com/microsoft-edge/webview2/
  أو استخدم المثبّت العادي (AlKatib_x.y.z_x64-setup.exe) الذي يثبّته تلقائيًا.

-------------------------------------------------------------------------------

Al-Katib — portable version (no install)

1) Extract the zip to a permanent place, e.g. Documents (don't run it from inside the zip).
2) Open the AlKatib folder and run AlKatib.exe.
   Open the meeting minutes app from the sidebar to try Apps.
3) On first launch the app offers to add Desktop and Start-menu shortcuts.

- Moved the folder? Run the app once from the new place; it repairs the shortcuts.
- Uninstall: Settings -> Portable version -> "Remove shortcuts", then delete the folder.
- Settings and API key live in your Windows profile, so they survive upgrades.
- Needs Microsoft Edge WebView2 (built into Windows 11 and most Windows 10 PCs).
  If no window appears at all, install WebView2 from the link above, or use the
  regular installer, which installs it automatically.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REL / "bundle" / "portable")
    args = ap.parse_args()

    version = json.loads((APP / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))["version"]
    exe = REL / "docforge.exe"
    res = REL / "resources"
    for need in (exe, res / "python" / "python.exe", res / "THIRD_PARTY_NOTICES.txt"):
        if not need.exists():
            raise SystemExit(f"missing {need} — run `npm run tauri build` first")

    source = APP.parents[1] / "core" / "forge"
    installed = res / "python" / "Lib" / "site-packages" / "forge"
    for item in source.rglob("*"):
        if not item.is_file() or item.suffix not in (".py", ".md", ".json"):
            continue
        bundled = installed / item.relative_to(source)
        if not bundled.is_file() or bundled.read_bytes() != item.read_bytes():
            raise SystemExit(f"Bundled engine differs from {item}. Rebuild the runtime first.")
    args.out.mkdir(parents=True, exist_ok=True)
    zpath = args.out / f"AlKatib_{version}_x64-portable.zip"
    root = "AlKatib/"
    n = 0
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(exe, root + "AlKatib.exe"); n += 1
        z.writestr(root + "portable.flag", "portable\n"); n += 1
        z.writestr(root + "README-portable.txt", README.replace("\n", "\r\n").encode("utf-8-sig")); n += 1
        for f in sorted(res.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                z.write(f, root + f.relative_to(REL).as_posix()); n += 1
    mb = zpath.stat().st_size / 2**20
    print(f"{zpath}  ({n} files, {mb:.1f} MiB)")


if __name__ == "__main__":
    main()
