"""Opt-in styling for simple Arabic Office documents in the private job workspace."""
import re
from colorsys import rgb_to_hsv
from copy import deepcopy
from zipfile import ZipFile

from lxml import etree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
INK, TEAL, PALE, MIST = "123347", "006D68", "E1F2EF", "F2F6F8"
AR = re.compile("[ء-ي]")
COMMAND = re.compile(r"(?:نسّ?ق الملف(?:ات)?(?: فقط)?|format (?:files?|documents?))", re.I)


def require(condition):
    if not condition:
        raise ValueError("التنسيق متاح للتقارير العربية البسيطة والجداول والعروض النصية فقط.")


def prop(parent, tag, first=False, **attrs):
    node = parent.find(tag)
    if node is None:
        node = ET.Element(tag)
        parent.insert(0 if first else len(parent), node)
    node.attrib.update(attrs)
    return node


def word(root, template=False):
    # Keep Word's property sequence, including the separate complex-script settings.
    from docx.oxml import parse_xml
    from docx.shared import Pt, RGBColor
    from docx.text.paragraph import Paragraph
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    root = parse_xml(ET.tostring(root))
    if template and root.tag != W+"document":
        return root
    if template:
        # A stack of empty paragraphs before a manual break can spill onto
        # a page of its own. Retain the break and all structural markers.
        for br in root.xpath('./w:body/w:p[w:r/w:br[@w:type="page"]]'):
            spacer = br
            while spacer is not None and spacer.tag == W+"p":
                if spacer.xpath(".//w:t | .//w:sectPr | .//w:drawing | .//w:pict | .//w:fldChar | .//w:object"):
                    break
                gap = Paragraph(spacer, None).paragraph_format
                gap.space_before = gap.space_after = Pt(0)
                gap.line_spacing = Pt(1)
                spacer = spacer.getprevious()

    for table in root.iter(W+"tbl"):
        require(table.find(".//"+W+"tbl") is None)
        props = prop(table, W+"tblPr", True)
        if template:
            for border in table.iter(W+"tblBorders", W+"tcBorders"):
                for edge in border:
                    if edge.get(W+"color", "auto") in ("000000", "auto"):
                        edge.set(W+"color", "A0B8C1")
        if not template:
            props.get_or_add_bidiVisual().val = True
        for index, row in enumerate(table.findall(W+"tr")):
            for cell in row.findall(W+"tc"):
                tc = prop(cell, W+"tcPr", True)
                shade = prop(tc, W+"shd")
                fill = INK if not index else (PALE if index % 2 else MIST)
                if template and index:
                    existing = shade.get(W+"fill", "auto").upper()
                    if existing in ("AUTO", "FFFFFF", MIST):
                        fill = "FFFFFF" if index % 2 else MIST
                    elif re.fullmatch("[A-F0-9]{6}", existing):
                        hue, saturation, value = rgb_to_hsv(*(c/255 for c in bytes.fromhex(existing)))
                        if not (0.25 <= hue <= 0.65 and saturation > 0.25 and value > 0.7):
                            continue
                        fill = PALE if hue < 0.5 else "DCE9F5"
                    else:
                        continue
                shade.attrib.clear()
                shade.set(W+"fill", fill)
                tc.insert_element_before(shade, "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText",
                                         "w:vAlign", "w:hideMark", "w:tcPrChange")
    for el in root.iter(W+"p"):
        if next(el.iterancestors(W+"txbxContent"), None) is not None:
            continue
        para = Paragraph(el, None)
        value = para.text.strip()
        if not value:
            continue
        row = next(el.iterancestors(W+"tr"), None)
        header = row is not None and next(row.itersiblings(W+"tr", preceding=True), None) is None
        heading = (el.style or "").startswith(("Title", "Heading"))
        arabic = bool(AR.search(value))
        if row is None and not arabic:
            continue
        fmt = para.paragraph_format
        if template:
            # Keep document-level pagination, numbering, mixed-script direction and artwork.
            if row is None and not heading:
                continue
            if el.xpath(".//w:drawing | .//w:pict | .//w:fldChar | .//w:instrText"):
                continue
            if row is not None:
                if header:
                    fmt.keep_with_next = True
                if len(value) > 65 and para.alignment == WD_ALIGN_PARAGRAPH.CENTER:
                    para.alignment = None
                fmt.space_before = Pt(6 if header else 3)
                fmt.space_after = Pt(6 if header else 3)
            else:
                fmt.keep_with_next = True
            for run in para.runs:
                if not run.text.strip():
                    continue
                if heading or header:
                    run.font.color.rgb = RGBColor.from_string(
                        "FFFFFF" if header else INK if el.style == "Heading1" else TEAL)
                    run.font.bold = run.font.cs_bold = True
                if header:
                    run.font.italic = run.font.cs_italic = False
            continue
        fmt.space_before = Pt(9 if row is not None else 18)
        fmt.space_after = Pt(9 if row is not None else 14)
        fmt.line_spacing = 1.15 if row is not None else 1.4
        para.alignment = (WD_ALIGN_PARAGRAPH.CENTER if row is not None
                          else WD_ALIGN_PARAGRAPH.LEFT)  # logical start under bidi
        pp = el.get_or_add_pPr()
        bidi = prop(pp, W+"bidi")
        bidi.set(W+"val", str(int(arabic)))
        pp.insert_element_before(bidi, "w:spacing", "w:ind", "w:jc")
        masthead = root.tag == W+"hdr"
        footer = root.tag == W+"ftr"
        if masthead or footer:
            fmt.space_before = fmt.space_after = Pt(3)
            fmt.line_spacing = 1.0
            borders = prop(pp, W+"pBdr")
            pp.insert_element_before(borders, "w:bidi", "w:spacing")
            rule = prop(borders, W+("bottom" if masthead else "top"))
            for attr, setting in dict(val="single", sz="12" if masthead else "6",
                                      color=TEAL if masthead else "BED7D6", space="7").items():
                rule.set(W+attr, setting)
        for run in para.runs:
            size = 11 if footer else 13 if masthead else 25 if heading else 14
            emphasis = masthead or heading or header or (row is not None and "%" in value)
            color = "FFFFFF" if header else TEAL if emphasis and not heading else INK
            font = run.font
            font.name = "Arial"
            font.color.rgb = RGBColor.from_string(color)
            font.size = Pt(size)
            if emphasis:
                font.bold = font.cs_bold = True
            font.rtl = bool(AR.search(run.text))
            rp = run._r.get_or_add_rPr()
            rp.rFonts.set(W+"cs", "Arial")
            cs = prop(rp, W+"szCs")
            cs.set(W+"val", str(size*2))
            rp.insert_element_before(cs, "w:highlight", "w:u", "w:rtl", "w:lang")
    return root


def statement(root, styles, register, book):
    """Retain native accounting formats and merges on single-sheet reports."""
    from openpyxl.utils import column_index_from_string, get_column_letter
    rows = root.findall(X+"sheetData/"+X+"row")
    def col(c):
        return column_index_from_string(re.match("[A-Z]+", c.get("r"))[0])
    cells = [c for c in root.iter(X+"c") if len(c)]
    require(cells and len(book.find(X+"sheets")) == 1)
    last = max(map(col, cells))
    bottom = max(int(re.search(r"\d+$", c.get("r"))[0]) for c in cells)
    require(last <= 16 and bottom <= 100)
    titles = set()
    for m in root.find(X+"mergeCells"):
        start, end = m.get("ref").split(":")
        if start.startswith("A") and end.startswith(get_column_letter(last)):
            titles.add(int(start[1:]))
    require(1 in titles)
    for row in rows:
        i = int(row.get("r"))
        if i > bottom:
            continue
        total = any(c.find(X+"f") is not None and col(c)==last for c in row.findall(X+"c"))
        band = i in titles
        row.set("ht", str(max(float(row.get("ht", 0)), 24.0 if band else 20.0 if total else 17.0)))
        row.set("customHeight", "1")
        for c in row.findall(X+"c"):
            if col(c) > last:
                continue
            xf = deepcopy(styles.find(X+"cellXfs")[int(c.get("s","0"))])
            font = ET.Element(X+"font")
            prop(font, X+"name", val="Arial")
            if band or total or c.find(X+"f") is not None:
                prop(font, X+"b")
            prop(font, X+"sz", val="13" if band else "10")
            prop(font, X+"color", rgb="FF"+("FFFFFF" if band else TEAL if total else INK))
            fill = ET.Element(X+"fill")
            bg = (INK if i <= 3 else TEAL) if band else PALE if total else "FFFFFF"
            prop(prop(fill, X+"patternFill", patternType="solid"), X+"fgColor", rgb="FF"+bg)
            xf.attrib.update(dict(fontId=register("fonts", font), fillId=register("fills", fill),
                                  applyFont="1", applyFill="1", applyAlignment="1"))
            prop(xf, X+"alignment", True, vertical="center")
            c.set("s", register("cellXfs", xf))
    for c in root.findall(X+"cols/"+X+"col"):
        if int(c.get("min")) <= last and float(c.get("width",0)) >= 9:
            c.set("width", str(max(16.0, float(c.get("width")))))
    names = book.find(X+"definedNames")
    if names is None:
        names = ET.Element(X+"definedNames")
        book.find(X+"sheets").addnext(names)
    if not any(n.get("name") == "_xlnm.Print_Area" for n in names):
        title = book.find(X+"sheets")[0].get("name").replace("'", "''")
        area = ET.SubElement(names, X+"definedName", name="_xlnm.Print_Area", localSheetId="0")
        area.text = "'%s'!$A$1:$%s$%d" % (title, get_column_letter(last), bottom)
    prop(prop(root, X+"sheetPr", True), X+"pageSetUpPr", fitToPage="1")
    setup = root.find(X+"pageSetup")
    if setup is None:
        setup = ET.Element(X+"pageSetup")
        root.find(X+"mergeCells").addnext(setup)
        for name in ("printOptions", "pageMargins"):
            if root.find(X+name) is not None:
                root.find(X+name).addnext(setup)
    setup.attrib.pop("scale", None)
    setup.attrib.update(dict(orientation="portrait", paperSize="9", fitToWidth="1", fitToHeight="1"))


C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def chart_layout(root):
    line = root.find(".//"+C+"lineChart")
    if line is None:
        return
    for manual in list(root.iter(C+"manualLayout")):
        manual.getparent().remove(manual)
    for overlay in root.iter(C+"overlay"):
        overlay.set("val", "0")
    for bounds in root.iter(C+"scaling"):
        for limit in list(bounds):
            if limit.tag in (C+"min", C+"max"):
                bounds.remove(limit)
    for grid in root.iter(C+"majorGridlines", C+"minorGridlines"):
        stroke = prop(prop(grid, C+"spPr"), A+"ln")
        stroke.clear()
        stroke.set("w", "6500")
        prop(prop(stroke, A+"solidFill"), A+"srgbClr", val="DCE7EC")
    for i, ser in enumerate(line.findall(C+"ser")):
        style = ser.find(C+"spPr")
        if style is None:
            style = ET.Element(C+"spPr")
            ser.insert(3 if ser.find(C+"tx") is not None else 2, style)
        stroke = prop(style, A+"ln")
        stroke.clear()
        stroke.set("w", "33000")
        prop(prop(stroke, A+"solidFill"), A+"srgbClr", val=(TEAL, "CB5C27", INK)[i%3])
    for rp in root.iter(A+"rPr", A+"defRPr", A+"endParaRPr"):
        rp.set("sz", "1200")


def arabic_direction(root):
    for body in root.iter(P+"txBody", A+"txBody", C+"rich"):
        for p in body.findall(A+"p"):
            if AR.search("".join(t.text or "" for t in p.iter(A+"t"))):
                prop(body, A+"bodyPr", True, rtlCol="1")
                pp = prop(p, A+"pPr", True, rtl="1")
                if pp.get("algn") in (None, "l"):
                    pp.set("algn", "r")
                for r in p.findall(A+"r"):
                    if not AR.search(r.findtext(A+"t") or ""):
                        continue
                    rp = prop(r, A+"rPr", True)
                    cs = rp.find(A+"cs")
                    if cs is None:
                        cs = ET.Element(A+"cs")
                        following = next((node for node in rp if node.tag in
                                          (A+"sym", A+"hlinkClick", A+"hlinkMouseOver", A+"rtl", A+"extLst")), None)
                        rp.insert(rp.index(following) if following is not None else len(rp), cs)
                    if not cs.get("typeface"):
                        cs.set("typeface", "Arial")


def deck_layout(root, width, height):
    canvas = root.find(P+"cSld")
    tree = canvas.find(P+"spTree")
    if canvas.find(P+"bg") is None:
        bg = prop(canvas, P+"bg", True)
        prop(prop(prop(bg, P+"bgPr"), A+"solidFill"), A+"srgbClr", val="F7FAFB")
    arabic_direction(root)
    tables = [f for f in tree.findall(P+"graphicFrame") if f.find(".//"+A+"tbl") is not None]
    # Some activity slides position a floating table in a run of empty
    # paragraphs. Keep the question and prompt together above the table.
    if len(tables) == 1:
        transform = tables[0].find(P+"xfrm")
        if transform is not None:
            size = transform.find(A+"ext")
            position = transform.find(A+"off")
            body = next((s.find(P+"txBody") for s in tree.findall(P+"sp")
                         if len(s.findall(P+"txBody/"+A+"p")) >= 6), None)
            if body is not None and size is not None and position is not None:
                rows = ["".join(t.text or "" for t in p.iter(A+"t")).strip()
                        for p in body.findall(A+"p")]
                if (sum(not t for t in rows) >= 4 and len("".join(rows)) < 160
                        and int(size.get("cy")) < height*.42 and int(size.get("cx")) < width*.85):
                    position.set("x", str((width-int(size.get("cx")))//2))
                    position.set("y", str(round(height*.51)))
    for shape in tree.findall(P+"sp"):
        body = shape.find(P+"txBody")
        if body is None or shape.find(P+"spPr/"+A+"solidFill") is not None:
            continue
        content = "".join(t.text or "" for t in body.iter(A+"t"))
        if not AR.search(content):
            continue
        frame = shape.find(P+"spPr/"+A+"xfrm")
        if frame is None or frame.find(A+"ext") is None or frame.find(A+"off") is None:
            continue
        ext, off = frame.find(A+"ext"), frame.find(A+"off")
        if int(ext.get("cx")) < width*.85:
            continue
        off.set("x", str(round(width*.055)))
        ext.set("cx", str(round(width*.89)))
        if int(ext.get("cy")) > height*.65:
            off.set("y", str(round(height*.05)))
            ext.set("cy", str(round(height*.86)))
        props = prop(body, A+"bodyPr", True, wrap="square")
        for auto in list(props):
            if auto.tag in (A+"noAutofit", A+"spAutoFit"):
                props.remove(auto)
        prop(props, A+"normAutofit", True)
        cap = 2100 if len(content) > 400 else 2400 if len(content)>220 else 2700
        for index, p in enumerate(body.findall(A+"p")):
            text = "".join(t.text or "" for t in p.iter(A+"t"))
            if not text.strip():
                pp = prop(p, A+"pPr", True)
                line = prop(pp, A+"lnSpc", True)
                line.clear()
                prop(line, A+"spcPts", val="400")
                for rp in p.iter(A+"rPr", A+"endParaRPr", A+"defRPr"):
                    rp.set("sz", "600")
                continue
            title = index == 0 and len(text) <= 55 and int(off.get("y")) < height*.4
            pp = prop(p, A+"pPr", True)
            spacing = prop(pp, A+"lnSpc", True)
            spacing.clear()
            prop(spacing, A+"spcPct", val="110000")
            for r in p.findall(A+"r"):
                rp = prop(r, A+"rPr", True)
                rp.set("sz", "3200" if title else str(min(cap, int(rp.get("sz", cap)))))
                if title:
                    rp.set("b","1")
                if not any(t.tag in (A+"noFill", A+"gradFill") for t in rp):
                    color = prop(rp, A+"solidFill", True)
                    red = color.find(A+"srgbClr")
                    emphasis = red is not None and red.get("val") in ("FF0000","B64027")
                    color.clear()
                    prop(color, A+"srgbClr", val="B64027" if emphasis else TEAL if title else INK)
                prop(rp, A+"cs", typeface="Arial")


def sheet(root, styles, book):
    from openpyxl.utils import column_index_from_string
    require(not any(root.find(X+t) is not None for t in
                    ("sheetProtection", "tableParts")))
    rows = root.findall(X+"sheetData/"+X+"row")
    require(len(rows) >= 2 and rows[0].get("r") == "1")
    view = root.find(X+"sheetViews/"+X+"sheetView")
    require(view is not None and view.get("rightToLeft") in ("true", "1"))
    view.set("showGridLines", "0")
    cols = root.find(X+"cols")
    if cols is None:
        cols = ET.Element(X+"cols")
        root.find(X+"sheetData").addprevious(cols)

    def signature(node):
        return (node.tag, tuple(sorted(node.items())), node.text, tuple(map(signature, node)))

    indexes = {}
    def register(group, node):
        items = styles.find(X+group)
        if group not in indexes:
            indexes[group] = {signature(item): str(i) for i, item in enumerate(items)}
        key = signature(node)
        if key not in indexes[group]:
            indexes[group][key] = str(len(items))
            items.append(node)
            items.set("count", str(len(items)))
        return indexes[group][key]

    if root.find(X+"mergeCells") is not None:
        return statement(root, styles, register, book)
    require(root.find(X+"drawing") is None)
    cache = {}
    for i, row in enumerate(rows):
        require(row.get("hidden") not in ("1", "true"))
        row.set("ht", str(max(float(row.get("ht", 0)), 38.0 if not i else 31.0)))
        row.set("customHeight", "1")
        for cell in row.findall(X+"c"):
            col = column_index_from_string(re.match("[A-Z]+", cell.get("r"))[0])
            if not i:
                require(cell.get("t") in ("inlineStr", "s", "str"))
                if not any(int(c.get("min")) <= col <= int(c.get("max")) for c in cols):
                    ET.SubElement(cols, X+"col", min=str(col), max=str(col),
                                  width="26" if col == 1 else "30", customWidth="1")
            num = cell.get("t", "n") == "n" and cell.find(X+"v") is not None
            key = (cell.get("s", "0"), i and 1+i%2, num)
            if key not in cache:
                xf = deepcopy(styles.find(X+"cellXfs")[int(key[0])])
                font = ET.Element(X+"font")
                prop(font, X+"name", val="Arial")
                if not i or num:
                    prop(font, X+"b")
                prop(font, X+"color", rgb="FF"+("FFFFFF" if not i else TEAL if num else INK))
                prop(font, X+"sz", val="14" if not i else "12")
                fill = ET.Element(X+"fill")
                bg = INK if not i else (PALE if i%2 else MIST)
                prop(prop(fill, X+"patternFill", patternType="solid"), X+"fgColor", rgb="FF"+bg)
                xf.attrib.update(dict(fontId=register("fonts", font), fillId=register("fills", fill),
                                      applyFont="1", applyFill="1", applyAlignment="1"))
                prop(xf, X+"alignment", True, vertical="center", horizontal="right", indent="1")
                if num and xf.get("numFmtId","0") == "0" and cell.find(X+"f") is None:
                    raw = cell.findtext(X+"v") or ""
                    if re.fullmatch(r"-?\d{4,}", raw):
                        xf.attrib.update(dict(numFmtId="3", applyNumberFormat="1"))
                cache[key] = register("cellXfs", xf)
            cell.set("s", cache[key])


def slide(root, width, height):
    canvas = root.find(P+"cSld")
    tree = canvas.find(P+"spTree")
    shapes = tree.findall(P+"sp")
    require(len(tree) == 4 and len(shapes) == 2)
    require(canvas.find(P+"bgRef") is None and root.find(P+"timing") is None)
    for i, shape in enumerate(shapes):
        placeholder = shape.find(".//"+P+"ph")
        require(placeholder is not None and placeholder.get("type", "obj") in
                (("title", "ctrTitle") if not i else ("obj", "body")))
        body = shape.find(P+"txBody")
        lines = body.findall(A+"p")
        require(1 <= len(lines) <= (2 if i else 1))
        require(body.find(".//"+A+"br") is None and body.find(".//"+A+"fld") is None)
        value = "".join(t.text or "" for t in body.iter(A+"t"))
        require(len(value) <= (52 if i else 25) and (AR.search(value) or (i and "%" in value)))
        sp = shape.find(P+"spPr")
        transform = prop(sp, A+"xfrm", True)
        prop(transform, A+"off", x=str(int(width*.09)), y=str(int(height*(.30 if i else .09))))
        prop(transform, A+"ext", cx=str(int(width*.82)), cy=str(int(height*(.62 if i else .16))))
        frame = prop(body, A+"bodyPr", True, rtlCol="1", anchor="t")
        for auto in list(frame):
            if auto.tag in (A+"spAutoFit", A+"noAutofit"):
                frame.remove(auto)
        prop(frame, A+"normAutofit", True)
        if i and len(lines) == 1:
            runs = lines[0].findall(A+"r")
            match = re.search(r"(?<![\d.,٫])[+-]?\d{1,3}(?:[.,٫]\d+)?[%٪]$", value)
            if match and value[:match.start()].endswith(" ") and len(runs) == 1:
                stat = deepcopy(runs[0])
                runs[0].find(A+"t").text = value[:match.start()]
                stat.find(A+"t").text = match[0]
                lines.append(ET.SubElement(body, A+"p"))
                lines[-1].append(stat)
        for line in lines:
            text = "".join(t.text or "" for t in line.iter(A+"t"))
            metric = bool(re.fullmatch(r"[+-]?\d{1,3}(?:[.,٫]\d+)?[%٪]", text))
            pp = prop(line, A+"pPr", True)
            pp.clear()
            pp.attrib.update(dict(rtl="0" if metric else "1", algn="r", marL="0", marR="0", indent="0"))
            prop(prop(pp, A+"spcBef"), A+"spcPts", val="1200" if metric else "0")
            prop(pp, A+"buNone")
            prop(pp, A+"defRPr", lang="ar-SA")
            points = (108 if len(text) <= 4 else 78) if metric else (29 if i else 22)
            for run in line.findall(A+"r"):
                rp = prop(run, A+"rPr", True, lang="ar-SA", b="1" if metric or not i else "0",
                          sz=str(round(points * min(width/9144000, height/6858000)*100)))
                for child in list(rp):
                    require(child.tag in (A+"solidFill", A+"latin", A+"ea", A+"cs"))
                    rp.remove(child)
                prop(prop(rp, A+"solidFill"), A+"srgbClr", val="FFFFFF" if i and not metric else "74E2CD")
                for script in ("latin", "cs"):
                    prop(rp, A+script, typeface="Arial")
    bg = prop(canvas, P+"bg", True)
    bg.clear()
    prop(prop(prop(bg, P+"bgPr"), A+"solidFill"), A+"srgbClr", val=INK)


def format_copy(path):
    """Rewrite only affected XML parts and verify content before staging."""
    changed = {}
    with ZipFile(path) as archive:
        def parse(name):
            return ET.fromstring(archive.read(name), ET.XMLParser(resolve_entities=False))

        def update(name, node):
            raw = ET.tostring(node, encoding="UTF-8", xml_declaration=True, standalone=True)
            old = parse(name)
            if ET.tostring(old) == ET.tostring(node):
                return
            def content(xml):
                if name.startswith("ppt/charts/"):
                    return [(t.tag, t.text) for t in xml.iter(C+"f", C+"v", A+"t")]
                if name.startswith("xl/worksheets"):
                    return [(c.get("r"), c.get("t"), tuple(ET.tostring(k) for k in c))
                            for c in xml.iter(X+"c")]
                return "".join(t.text or "" for t in xml.iter(W+"t", A+"t"))
            require(content(old) == content(ET.fromstring(raw)))
            changed[name] = raw

        kind = path.suffix.lower()
        if kind == ".docx":
            main = parse("word/document.xml")
            template = (len(list(main.iter(W+"sectPr"))) > 1 or
                        any(next(main.iter(W+t), None) is not None
                            for t in ("drawing", "pict", "txbxContent", "gridSpan", "vMerge", "numPr")) or
                        len(list(main.iter(W+"p"))) > 35)
            for name in archive.namelist():
                if re.fullmatch(r"word/(document|header\d+|footer\d+)\.xml", name):
                    update(name, word(parse(name), template))
        elif kind == ".xlsx":
            book = parse("xl/workbook.xml")
            styles = parse("xl/styles.xml")
            for name in archive.namelist():
                if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name):
                    node = parse(name)
                    sheet(node, styles, book)
                    update(name, node)
            update("xl/workbook.xml", book)
            update("xl/styles.xml", styles)
        elif kind == ".pptx":
            charts = [n for n in archive.namelist() if re.fullmatch(r"ppt/charts/chart\d+\.xml", n)]
            for chart in charts:
                data = parse(chart)
                arabic_direction(data)
                chart_layout(data)
                update(chart, data)
            size = parse("ppt/presentation.xml").find(P+"sldSz")
            for name in archive.namelist():
                if charts and re.fullmatch(r"ppt/(slideLayouts/slideLayout|slideMasters/slideMaster)\d+\.xml", name):
                    template = parse(name)
                    arabic_direction(template)
                    update(name, template)
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name):
                    node = parse(name)
                    if charts:
                        deck_layout(node, int(size.get("cx")), int(size.get("cy")))
                    else:
                        slide(node, int(size.get("cx")), int(size.get("cy")))
                    update(name, node)
        else:
            require(False)
        if not changed:
            return False
        tmp = path.with_suffix(path.suffix+".styled")
        with ZipFile(tmp, "x") as out:
            for item in archive.infolist():
                data = changed[item.filename] if item.filename in changed else archive.read(item)
                out.writestr(item, data)
    tmp.replace(path)
    return True
