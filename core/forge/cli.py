# forge.cli — command-line entry to the core. Used by tests now, by the skill (Phase 2)
# and the Tauri sidecar (Phase 3) later.
import sys, os, json, argparse
from . import engine

def main(argv=None):
    # belt & braces: never die on a cp1256 console even with zero env
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="forge", description="DocForge core engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("read"); p.add_argument("paths", nargs="+")
    p = sub.add_parser("search"); p.add_argument("path"); p.add_argument("query"); p.add_argument("--context", action="store_true")
    p = sub.add_parser("search_folder"); p.add_argument("folder"); p.add_argument("query")
    p = sub.add_parser("outline"); p.add_argument("path")
    p = sub.add_parser("patch"); p.add_argument("path"); p.add_argument("spec_file",
        help="JSON file with edits (list)"); p.add_argument("--mode", default="auto", choices=["auto", "address", "text"]); p.add_argument("--out")
    p = sub.add_parser("validate"); p.add_argument("original"); p.add_argument("edited")
    p = sub.add_parser("manifest"); p.add_argument("folder"); p.add_argument("files", nargs="+")
    p = sub.add_parser("bootstrap"); p.add_argument("folder"); p.add_argument("out")
    p = sub.add_parser("agent"); p.add_argument("spec_file", help="JSON: {task, workdir, base_url, model, source?} — المفتاح يُقرأ من FORGE_API_KEY؛ مع source تُنسخ الملفات إلى workdir ولا تُعدَّل الأصول")
    p = sub.add_parser("stamp"); p.add_argument("pdf", help="ملف PDF أو مجلد ملفات PDF"); p.add_argument("--text"); p.add_argument("--image"); p.add_argument("--out", help="ملف الإخراج (لملف واحد) أو مجلد الإخراج (لمجلد)"); p.add_argument("--position", default="bottom-left")
    p = sub.add_parser("models", help="فحص مفتاح المزود واختيار موديل تلقائيًا (المفتاح من FORGE_API_KEY)")
    p.add_argument("--base-url", required=True); p.add_argument("--prefer", default=""); p.add_argument("--current", default="")
    p = sub.add_parser("skills", help="قائمة المهارات المضمّنة والمضافة")
    p = sub.add_parser("skill", help="نص مهارة أو أحد مراجعها"); p.add_argument("name"); p.add_argument("part", nargs="?")
    p = sub.add_parser("skills_search", help="البحث عن مهارات في skills.sh"); p.add_argument("query"); p.add_argument("--limit", type=int, default=15)
    p = sub.add_parser("skills_install", help="تثبيت مهارة من skills.sh"); p.add_argument("source"); p.add_argument("skill_id")
    p = sub.add_parser("skills_add", help="إضافة مهارة مخصصة من ملف JSON"); p.add_argument("spec_file")
    p = sub.add_parser("skills_import", help="استيراد ملف SKILL.md محلي"); p.add_argument("path")
    p = sub.add_parser("skills_remove", help="حذف مهارة مضافة"); p.add_argument("name")
    p = sub.add_parser("rtl_audit"); p.add_argument("path")
    p = sub.add_parser("rtl_repair"); p.add_argument("path"); p.add_argument("--font")
    p = sub.add_parser("hijri"); p.add_argument("date"); p.add_argument("--to", default="hijri", choices=["hijri", "gregorian"])
    p = sub.add_parser("capture"); p.add_argument("folder"); p.add_argument("out"); p.add_argument("--base-url"); p.add_argument("--model")
    args = ap.parse_args(argv)

    if args.cmd == "read": r = engine.read(args.paths)
    elif args.cmd == "search": r = engine.search(args.path, args.query, args.context)
    elif args.cmd == "search_folder": r = engine.search_folder(args.folder, args.query)
    elif args.cmd == "outline": r = engine.outline(args.path)
    elif args.cmd == "patch":
        with open(args.spec_file, encoding="utf-8") as f: edits = json.load(f)
        r = engine.patch(args.path, edits, mode=args.mode, out=args.out)
    elif args.cmd == "validate": r = engine.validate(args.original, args.edited)
    elif args.cmd == "manifest": r = engine.manifest(args.folder, args.files)
    elif args.cmd == "bootstrap":
        from .bootstrap import bootstrap
        r = bootstrap(args.folder, args.out)
    elif args.cmd == "agent":
        from .agents import run_pipeline, OpenAICompatClient
        try:
            spec = json.load(open(args.spec_file, encoding="utf-8"))
            missing = [k for k in ("task", "workdir", "base_url", "model") if not spec.get(k)]
            if spec.get("kind") == "local":
                r = run_pipeline(None, spec["task"], spec["workdir"], source=spec.get("source") or None, kind="local")
            elif missing:
                r = {"ok": False, "error": f"حقول ناقصة في ملف المواصفات: {missing}"}
            else:
                api_key = os.environ.get("FORGE_API_KEY") or spec.get("api_key", "")
                client = OpenAICompatClient(spec["base_url"], api_key, spec["model"])
                r = run_pipeline(client, spec["task"], spec["workdir"], source=spec.get("source") or None,
                                 disabled_skills=spec.get("disabled_skills") or None,
                                 kind=spec.get("kind", "auto"), context=spec.get("context", ""),
                                 profile=spec.get("profile"))
        except Exception as e:
            r = {"ok": False, "error": str(e)}
    elif args.cmd == "stamp":
        from .stamp import stamp_pdf, stamp_folder
        if os.path.isdir(args.pdf):
            r = stamp_folder(args.pdf, args.out or args.pdf, text=args.text or None,
                             image=args.image, position=args.position)
        else:
            r = stamp_pdf(args.pdf, text=args.text or None, image=args.image,
                          position=args.position, out=args.out)
        if not r.get("ok"):
            r["error"] = r.get("error") or "فشل الختم"
    elif args.cmd == "models":
        from .providers import check
        r = check(args.base_url, os.environ.get("FORGE_API_KEY", ""),
                  [x for x in args.prefer.split(";;") if x], args.current)
    elif args.cmd == "skills":
        from . import skills
        r = {"ok": True, "skills": skills.listing()}
    elif args.cmd == "skill":
        from . import skills
        r = skills.read(args.name, args.part)
    elif args.cmd == "skills_search":
        from . import skills
        r = skills.search_online(args.query, args.limit)
    elif args.cmd == "skills_install":
        from . import skills
        r = skills.install_online(args.source, args.skill_id)
    elif args.cmd == "skills_add":
        from . import skills
        try:
            spec = json.load(open(args.spec_file, encoding="utf-8"))
            r = skills.add_custom(
                name=spec.get("name", ""),
                title=spec.get("title", ""),
                when=spec.get("when", ""),
                body=spec.get("body", ""),
                contract=spec.get("contract", ""),
                triggers=spec.get("triggers"),
                roles=spec.get("roles"),
                formats=spec.get("formats"),
            )
        except Exception as e:
            r = {"ok": False, "error": str(e)}
    elif args.cmd == "skills_import":
        from . import skills
        r = skills.import_file(args.path)
    elif args.cmd == "skills_remove":
        from . import skills
        r = skills.remove_custom(args.name)
    elif args.cmd == "rtl_audit":
        from . import rtl
        r = rtl.audit(args.path)
    elif args.cmd == "rtl_repair":
        from . import rtl
        r = rtl.repair(args.path, font=args.font)
    elif args.cmd == "hijri":
        from .hijri import convert
        r = convert(args.date, args.to)
    elif args.cmd == "capture":
        from .forms import capture
        r = capture(args.folder, args.out, args.base_url or "", args.model or "")
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
