"""Provider-free document actions. Unrecognized requests stop here."""
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import uuid

from .cell_intent import parse_cell_edit
from .engine import manifest, search
from .rtl import audit

HELP = ("لم أجد أمرًا محليًا واضحًا. اختر أداة من القائمة أو حدّد الخلية والقيمة، "
        "مثل «عدّل B2 إلى 91». يمكنك اختيار المساعدة بالذكاء الاصطناعي بنفسك.")


def field(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > 500 or "\n" in value or "\r" in value:
        raise ValueError("أدخل نصًا واضحًا في كل حقل، حتى 500 حرف في سطر واحد.")
    return value


def interpret(raw):
    data = json.loads(raw)
    action = data.get("action")
    if action == "command":
        text = field(data, "text").strip()
        if text in ("افحص الاتجاه", "افحص اتجاه النص", "فحص الاتجاه"):
            return {"action": "audit"}
        if text.startswith("ابحث عن "):
            return {"action": "search", "query": text.removeprefix("ابحث عن ").strip().strip("«»")}
        match = re.fullmatch(r"استبدل (?:النص )?«([^«»]+)» ب(?:عبارة )?«([^«»]+)»[.]?", text)
        if match:
            return {"action": "replace", "old": match[1], "new": match[2]}
        direct = parse_cell_edit(text)
        if direct:
            return {"action": "number", "target": direct}
        raise ValueError(HELP)
    if action == "number":
        address, value = field(data, "cell").strip(), field(data, "value").strip()
        if not re.fullmatch(r"[a-zA-Z]{1,3}\d+", address) or not re.fullmatch(
                r"[+−-]?\d+(?:[.٫]\d+)?\s*[%٪]?", value):
            raise ValueError("أدخل عنوان الخلية مثل B2 وقيمة رقمية واحدة.")
        target = parse_cell_edit(f"set {address} to {value}")
        if not target:
            raise ValueError(HELP)
        return {"action": action, "target": target}
    if action not in {"samples", "replace", "audit", "search"}:
        raise ValueError(HELP)
    return data


ISSUE_LABELS = {
    "MISSING_ARABIC_LANGUAGE": "لغة النص العربي غير محددة",
    "MISSING_COMPLEX_FONT": "خط العربية غير محدد",
    "MISSING_PARAGRAPH_BIDI": "اتجاه الفقرة العربية غير مضبوط",
    "MISSING_RUN_RTL": "اتجاه المقطع العربي غير مضبوط",
    "BIDI_CONTROL": "علامة اتجاه مخفية تحتاج إلى مراجعة",
    "INVALID_XML": "بنية المستند غير سليمة",
}


def read_only(data, folder):
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    if data["action"] == "audit":
        files = [p for p in files if p.suffix.lower() in {".docx", ".pptx"}]
        if not files:
            raise ValueError("اختر مستند Word أو عرض PowerPoint لفحص الاتجاه.")
        lines = ["فحص اتجاه النص · لم نغيّر الملفات"]
        for path in files[:12]:
            report = audit(str(path), limit=200)
            if not report["ok"]:
                raise ValueError(report["error"])
            counts = report["counts"]
            lines.append(f"{path.relative_to(folder)} · أخطاء {counts['error']} · تنبيهات {counts['warning']}")
            issues = sorted(report["issues"], key=lambda i: i["severity"] != "error")
            for issue in issues[:5]:
                lines.append(f"  {issue['where']} · {ISSUE_LABELS.get(issue['code'], issue['code'])}")
    else:
        query = field(data, "query").strip()
        if query.startswith("-"):
            raise ValueError("اختر عبارة بحث لا تبدأ بشرطة.")
        lines = [f"نتائج البحث عن «{query}»"]
        for path in files[:12]:
            result = search(str(path), query)
            if not result["ok"]:
                lines.append(f"{path.relative_to(folder)} · تعذّر البحث في الملف")
                continue
            hits = [s.strip()[3:].strip() for s in result["output"].splitlines() if s.strip().startswith(">>>")]
            if hits:
                lines.append(f"{path.relative_to(folder)} · {len(hits)}")
                lines.extend(s[:300] for s in hits[:5])
        if len(lines) == 1:
            lines.append("لم نجد العبارة في النص القابل للبحث.")
    if len(files) > 12:
        lines.append("اقتصر الفحص على أول 12 ملفًا. اختر مجلدًا أصغر لإكمال الفحص.")
    lines.append("نعرض حتى خمس نتائج لكل ملف.")
    reply = "\n".join(lines)
    return dict(ok=True, outcome="answer", reply=reply, manifest={"files": []},
                arabic_summary=dict(message=reply, folder=""))


def make_samples(root: Path):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, PatternFill

    root.mkdir(exist_ok=True, parents=True)
    dest = root / ("AlKatib-" + uuid.uuid4().hex[:12])
    with TemporaryDirectory(dir=root) as temp:
        path = Path(temp) / "samples"
        path.mkdir()
        doc = Document()
        for line, size in [("تقرير الفرع", 19), ("بدأ فريق جدة مراجعة خطة العمل الشهرية.", 13)]:
            p = doc.add_paragraph()
            p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
            run = p.add_run(line)
            run.font.rtl = True
            run.font.name = "Arial"
            props = run._r.get_or_add_rPr()
            props.rFonts.set(qn("w:cs"), "Arial")
            for tag, attr, value in [("szCs", "val", str(size*2)), ("lang", "bidi", "ar-SA")]:
                item = OxmlElement("w:"+tag)
                item.set(qn("w:"+attr), value)
                props.append(item)
        word, excel = path/"تقرير.docx", path/"ميزانية.xlsx"
        doc.save(word)
        book = Workbook()
        sheet = book.active
        sheet.title = "الميزانية"
        sheet.sheet_view.rightToLeft = True
        sheet.append(["الفرع", "ميزانية الشهر", "ميزانية شهرين"])
        sheet.append(["جدة", 150000, "=B2*2"])
        for cell in sheet[1]:
            cell.font = Font(name="Arial", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="11665B")
            sheet.column_dimensions[cell.column_letter].width = 22
        book.save(excel)
        if "جدة" not in Document(word).paragraphs[1].text or load_workbook(excel).active["C2"].value != "=B2*2":
            raise ValueError("تعذّر التحقق من ملفات التجربة.")
        path.rename(dest)
    files = [str(dest / f.name) for f in (word, excel)]
    return dict(ok=True, outcome="edited", manifest=manifest(str(dest), files),
                arabic_summary=dict(folder=str(dest), message="اختر مثالًا لتجربته. يمكنك تعديل القيم قبل التنفيذ."))
