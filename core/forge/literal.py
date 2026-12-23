"""Targeted Office edits that leave unrelated package members byte-identical."""
from pathlib import Path
from zipfile import ZipFile

from lxml import etree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def replace_number(filename, address, value):
    """Single-sheet numeric inputs only. Drop stale caches for automatic recalculation."""
    path = Path(filename)
    part = "xl/worksheets/sheet1.xml"
    with ZipFile(path) as src:
        book = ET.fromstring(src.read("xl/workbook.xml"))
        calc = book.find(X+"calcPr")
        if (len(book.find(X+"sheets")) != 1 or part not in src.namelist()
                or calc is not None and calc.get("calcMode") == "manual"):
            raise ValueError("يلزم ملف بورقة واحدة وحساب تلقائي")
        root = ET.fromstring(src.read(part), ET.XMLParser(resolve_entities=False))
        cell = root.find(f".//{X}c[@r='{address}']")
        if cell is None:
            return None
        if (root.find(X+"sheetProtection") is not None or cell.find(X+"f") is not None
                or cell.get("t", "n") != "n"):
            raise ValueError("اختر خلية إدخال رقمية غير محمية لا تحتوي على صيغة")
        v = cell.find(X+"v")
        if v is None:
            v = ET.SubElement(cell, X+"v")
        v.text = str(value)
        for formula in root.iter(X+"f"):
            parent = formula.getparent()
            cache = parent.find(X+"v")
            if cache is not None:
                parent.remove(cache)
        save_part(path, src, part, root)
    path.with_suffix(".patched").replace(path)
    return {"ok": True}


def save_part(path, src, part, root):
    xml = ET.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
    with ZipFile(path.with_suffix(".patched"), "x") as dest:
        for item in src.infolist():
            dest.writestr(item, xml if item.filename == part else src.read(item))


def replace_literal(filename, old, new, slide=None):
    path = Path(filename)
    part = "word/document.xml" if slide is None else f"ppt/slides/slide{slide+1}.xml"
    ns = W if slide is None else A
    with ZipFile(path) as src:
        root = ET.fromstring(src.read(part), ET.XMLParser(resolve_entities=False))
        candidates = []
        for p in root.iter(ns+"p"):
            nodes = list(p.iter(ns+"t"))
            text = "".join(t.text or "" for t in nodes)
            if old in text:
                candidates.append((p, nodes, text))
        if len(candidates) != 1 or candidates[0][2].count(old) != 1:
            raise ValueError("النص غير محدد بدقة")
        para, nodes, text = candidates[0]
        if any(t.getparent().getparent() != para for t in nodes) or any(
                next(para.iter(ns+tag), None) is not None for tag in
                ("fldChar", "br", "tab", "drawing", "del", "instrText", "fldSimple", "fld")):
            raise ValueError("الفقرة تحتوي على عناصر مركبة لا يمكن استبدالها حرفيًا")
        if old == new:
            return {"ok": True}
        # Keep unchanged prefix and suffix in their original styled runs.
        left = 0
        while left < min(len(old), len(new)) and old[left] == new[left]:
            left += 1
        right = 0
        while right < min(len(old), len(new))-left and old[-right-1] == new[-right-1]:
            right += 1
        start = text.index(old)+left
        end = text.index(old)+len(old)-right
        insert = new[left:len(new)-right]
        pos = 0
        for node in nodes:
            raw = node.text or ""
            stop = pos + len(raw)
            if stop > start and pos < end or start == end and pos <= start <= stop and insert:
                node.text = raw[:max(0, start-pos)] + insert + raw[max(0, end-pos):]
                insert = ""
                if node.text != node.text.strip():
                    node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            pos = stop
        save_part(path, src, part, root)
    path.with_suffix(".patched").replace(path)
    return {"ok": True}
