"""Render structured add-in output with native Word paragraphs and tables."""
from io import BytesIO
from .apps import ensure


def render(blocks):
    from docx import Document
    from docx.enum.table import WD_TABLE_DIRECTION
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    import re

    ensure(isinstance(blocks, list) and 0 < len(blocks) <= 200)
    doc = Document()
    expected, tables = [], []
    remaining = 50000

    def write(p, text, kind):
        nonlocal remaining
        ensure(isinstance(text, str) and len(text) <= remaining)
        remaining -= len(text)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if kind == "bullet":
            text = "•  " + text
        p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        p.paragraph_format.space_after = Pt(7)
        run = p.add_run(text)
        font = run.font
        font.name = "Arial"
        font.size = Pt({"title": 21, "heading": 16}.get(kind, 12))
        font.bold = font.cs_bold = kind in ("title", "heading", "header")
        font.color.rgb = RGBColor.from_string("FFFFFF" if kind == "header" else
                                              "135B55" if font.bold else "21383A")
        props = run._r.get_or_add_rPr()
        props.rFonts.set(qn("w:cs"), "Arial")
        size = OxmlElement("w:szCs")
        size.set(qn("w:val"), str(int(font.size.pt * 2)))
        props.append(size)
        if re.search(r"[ء-ي]", text):
            font.rtl = True
            lang = OxmlElement("w:lang")
            lang.set(qn("w:bidi"), "ar-SA")
            props.append(lang)
        return text

    for block in blocks:
        kind = block["type"]
        if kind == "table":
            rows = block["rows"]
            ensure(isinstance(rows, list) and 1 <= len(rows) <= 150)
            width = len(rows[0])
            ensure(1 <= width <= 8)
            table = doc.add_table(rows=0, cols=width)
            table.style = "Table Grid"
            table.table_direction = WD_TABLE_DIRECTION.RTL
            tables.append([])
            for i, row in enumerate(rows):
                ensure(isinstance(row, list) and len(row) == width)
                cells = table.add_row().cells
                values = []
                for cell, text in zip(cells, row):
                    if not i:
                        shade = OxmlElement("w:shd")
                        shade.set(qn("w:fill"), "135B55")
                        cell._tc.get_or_add_tcPr().append(shade)
                    values.append(write(cell.paragraphs[0], text, "cell" if i else "header"))
                tables[-1].append(values)
        else:
            ensure(kind in ("title", "heading", "paragraph", "bullet"))
            expected.append(write(doc.add_paragraph(), block["text"], kind))
    out = BytesIO()
    doc.save(out)
    out.seek(0)
    check = Document(out)
    ensure([p.text for p in check.paragraphs] == expected, "Export verification failed")
    ensure([[[c.text for c in row.cells] for row in t.rows] for t in check.tables] == tables,
           "Table verification failed")
    return out.getvalue()
