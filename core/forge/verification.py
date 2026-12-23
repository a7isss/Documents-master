"""Read back persisted values independently of the model and patch response."""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import re


def fingerprint(file):
    return sha256(Path(file).read_bytes()).hexdigest()


def paragraphs(file, parts):
    values = {}
    with ZipFile(file) as z:
        for part in parts:
            root = ET.fromstring(z.read(part))
            for i, para in enumerate(root.iterfind(".//{*}p")):
                values[part, i] = "".join(t.text or "" for t in para.iterfind(".//{*}t"))
    return values


def verify_values(before, after, edits, changed):
    ext = Path(after).suffix.lower()
    details = []
    if ext == ".xlsx":
        from openpyxl import load_workbook
        old, new = (load_workbook(f, data_only=False) for f in (before, after))
        try:
            if old.sheetnames != new.sheetnames:
                raise ValueError("تغيّرت أوراق العمل")
            expected = {}
            for e in edits:
                sheet, cell = e["sheet"], e["cell"].upper()
                value = old[sheet][cell].value
                if "old_value" in e and value != e["old_value"]:
                    raise ValueError("القيمة الأصلية مختلفة")
                expected[sheet, cell] = e["value"]
                details.append(dict(location=f"{sheet}!{cell}", before=value, after=e["value"]))
            for sheet in old.sheetnames:
                a, b = old[sheet], new[sheet]
                for pos in set(a._cells) | set(b._cells):
                    cell = a.cell(*pos)
                    if b.cell(*pos).value != expected.get((sheet, cell.coordinate), cell.value):
                        raise ValueError(f"تغيير غير متوقع في {sheet}!{cell.coordinate}")
            allowed = {f"xl/worksheets/sheet{old.sheetnames.index(s)+1}.xml" for s, _ in expected}
            allowed.add("xl/sharedStrings.xml")
        finally:
            old.close()
            new.close()
    else:
        allowed = {"word/document.xml"} if ext == ".docx" else {
            f"ppt/slides/slide{int(e['slide'])+1}.xml" for e in edits}
        original = paragraphs(before, allowed)
        actual = paragraphs(after, allowed)
        expected = original.copy()
        for e in edits:
            previous = e.get("old_string", e.get("old_text"))
            replacement = e.get("new_string", e.get("new_text"))
            if not isinstance(replacement, str):
                raise ValueError("حدّد النص الجديد")
            targets = list(expected)
            if ext == ".pptx":
                part = f"ppt/slides/slide{int(e['slide'])+1}.xml"
                targets = [k for k in targets if k[0] == part]
                if "shape_id" in e:
                    with ZipFile(before) as z:
                        root = ET.fromstring(z.read(part))
                    shape = next(s for s in root.iterfind(".//{*}sp")
                                 if s.find(".//{*}cNvPr").get("id") == str(e["shape_id"]))
                    paras = list(root.iterfind(".//{*}p"))
                    targets = [(part, paras.index(p)) for p in shape.iterfind(".//{*}p")]
            if "table" in e and ext == ".docx":
                with ZipFile(before) as z:
                    root = ET.fromstring(z.read("word/document.xml"))
                table = root.findall(".//{*}tbl")[e["table"]]
                cell = table.findall("{*}tr")[e["row"]].findall("{*}tc")[e["col"]]
                paras = list(root.iterfind(".//{*}p"))
                targets = [("word/document.xml", paras.index(p)) for p in cell.iterfind(".//{*}p")]
            if "para" in e:
                targets = [targets[e["para"]]]
            if previous:
                targets = [k for k in targets if previous in expected[k]]
            if not targets or (not e.get("replace_all") and (len(targets) != 1 or
                    previous and expected[targets[0]].count(previous) != 1)):
                raise ValueError("حدّد الموضع المطلوب بدقة، فقد يكون النص مكرراً")
            for k in targets:
                old = expected[k]
                expected[k] = old.replace(previous, replacement) if previous else replacement
                where = (f"الشريحة {int(e['slide'])+1}، الفقرة {int(e.get('para', 0))+1}" if ext == ".pptx"
                         else f"الجدول {e['table']+1}، الصف {e['row']+1}، العمود {e['col']+1}" if "table" in e
                         else f"الفقرة {k[1]+1}")
                details.append(dict(location=where, before=old, after=expected[k]))
        if expected != actual:
            raise ValueError("النص المحفوظ لا يطابق التعديلات المحددة")
    if set(changed) - allowed:
        raise ValueError("تغيّرت أجزاء أخرى من المستند")
    return [{k: str(v)[:500] for k, v in d.items()} for d in details]


def verify_repair(before, after, changed, result):
    allowed = [n for n in changed if re.fullmatch(
        r"word/(document|header[0-9]+|footer[0-9]+|styles)\.xml|ppt/slides/slide[0-9]+\.xml", n)]
    if set(allowed) != set(changed) or paragraphs(before, allowed) != paragraphs(after, allowed):
        raise ValueError("غيّر إصلاح الاتجاه محتوى المستند")
    if not changed:
        return []
    return [dict(location="اتجاه النص", before=f"أخطاء الاتجاه: {result['before']['error']}",
                 after=f"أُصلح اتجاه النص. الأخطاء المتبقية: {result['after']['error']}. النصوص والأرقام مطابقة للأصل.")]
