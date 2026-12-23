"""Exercise the local styling path without Office or a provider."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))
from forge.agents import run_pipeline
from forge.formatting import COMMAND, format_copy
from forge.literal import replace_literal
from forge.agents import get_tools
from zipfile import ZipFile

with TemporaryDirectory() as tmp:
    fixtures = Path(os.environ.get("FORGE_FIXTURES", Path(tmp) / "fixtures"))
    if "FORGE_FIXTURES" not in os.environ:
        subprocess.run([sys.executable, "-I", "-X", "utf8", str(ROOT / "work/phase0/make_samples.py")],
                       env=dict(os.environ, FORGE_FIXTURES=str(fixtures)), check=True)
    src = Path(tmp) / "source"
    src.mkdir()
    out = Path(tmp) / "results"
    for name in ("arabic_report.docx", "arabic_budget.xlsx", "arabic_deck.pptx"):
        shutil.copyfile(fixtures / name, src / name)
    originals = {p.name: p.read_bytes() for p in src.iterdir()}
    assert COMMAND.fullmatch("نسق الملف") and not COMMAND.fullmatch("نسق الملف وغير الرقم")
    result = run_pipeline(None, "نسّق الملفات", str(out), str(src), kind="edit")
    assert result["ok"], result
    published = Path(result["arabic_summary"]["folder"])
    assert {p.name for p in published.iterdir()} == set(originals)
    assert all((src / k).read_bytes() == v for k, v in originals.items())
    print("PASS one styled copy per original")
    doc = Document(published / "arabic_report.docx")
    assert doc.tables[0].table_direction and doc.tables[0].cell(1, 2).text == "+8%"
    assert doc.paragraphs[0].runs[0].font.size.pt == 25
    print("PASS Word RTL and title")
    deck = Presentation(published / "arabic_deck.pptx")
    paragraphs = deck.slides[0].shapes[1].text_frame.paragraphs
    assert paragraphs[-1].text == "8%" and paragraphs[-1].runs[0].font.size.pt >= 72
    print("PASS PowerPoint metric")
    book = load_workbook(published / "arabic_budget.xlsx")
    ws = book.active
    assert ws["B2"].value == 150000 and ws["B2"].number_format == "#,##0"
    assert ws.column_dimensions["A"].width >= 24 and ws.sheet_view.rightToLeft
    print("PASS Excel numeric format and widths")
    again = run_pipeline(None, "نسّق الملفات", str(out), str(published), kind="edit")
    assert again["outcome"] == "unchanged" and list(out.iterdir()) == [published], again
    print("PASS repeated formatting produces no copies")
    ws["B5"] = "=SUM(B2:B4)"
    ws["B5"].number_format = "#,##0.00"
    custom = src / "formula.xlsx"
    book.save(custom)
    format_copy(custom)
    cell = load_workbook(custom).active["B5"]
    assert cell.value == "=SUM(B2:B4)" and cell.number_format == "#,##0.00"
    print("PASS preserved formula and existing numeric style")
    ws.merge_cells("A6:C6")
    book.save(custom)
    failed = run_pipeline(None, "نسق الملفات", str(out), str(src), kind="edit")
    assert not failed["ok"] and list(out.iterdir()) == [published]
    print("PASS complex layout fails without partial publication")

    report = Document()
    report.add_heading("تقرير سنوي", level=1)
    line = report.add_paragraph()
    line.add_run("الدورة الثالثة").bold = True
    line.add_run(" والثلاثون")
    table = report.add_table(rows=3, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "ملخص المشروع"
    table.cell(1, 0).text = "العنوان"
    table.cell(1, 1).text = "مؤشرات الأداء"
    report.sections[0].header.paragraphs[0].text = "ترويسة رسمية"
    report.add_section()
    file = src / "complex.docx"
    report.save(file)
    with ZipFile(file) as z:
        parts = {name: z.read(name) for name in z.namelist()}
    assert format_copy(file) and not format_copy(file)
    with ZipFile(file) as z:
        assert [k for k in parts if parts[k] != z.read(k)] == ["word/document.xml"]
    assert len(Document(file).sections) == 2
    print("PASS merged RTL table with preserved sections and headers")
    old = line.text
    new = old + " (مراجعة)"
    state = {"literal_target": (old, new)}
    _, tools = get_tools(str(src), state)
    try:
        tools["patch"](file.name, [{"old_string": old, "new_string": "تعديل مختلف"}])
    except ValueError:
        pass
    else:
        raise AssertionError("unexpected replacement accepted")
    assert tools["patch"](file.name, [{"old_string": old, "new_string": new}])["ok"]
    saved = Document(file).paragraphs[1]
    assert saved.text == new and saved.runs[0].bold and saved.runs[0].text == "الدورة الثالثة"
    print("PASS exact replacement respects original styled runs and requested value")
    replace_literal(file, new, "الدورة الجديدة")
    assert Document(file).paragraphs[1].text == "الدورة الجديدة"
    with ZipFile(file) as z:
        assert [k for k in parts if parts[k] != z.read(k)] == ["word/document.xml"]
    print("PASS cross-run deletion and unrelated package parts")

    from forge import rtl
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    inherited = Document()
    inherited.styles["Normal"].element.get_or_add_pPr().append(OxmlElement("w:bidi"))
    inherited.add_paragraph("العنوان الرئيسي")
    inherited.add_paragraph("عنوان فرعي", style="Heading 1")
    inherited.add_page_break()
    inherited.add_section()
    inherited.save(file)
    assert rtl.audit(str(file))["counts"]["error"] == 0
    off = OxmlElement("w:bidi")
    off.set(qn("w:val"), "0")
    inherited.paragraphs[1]._p.get_or_add_pPr().append(off)
    inherited.save(file)
    assert rtl.audit(str(file))["counts"]["error"] == 1
    print("PASS inherited RTL and explicit override")
    assert format_copy(file) and not format_copy(file)
    last = Document(file).paragraphs[2]
    assert last._p.xpath('.//w:br[@w:type="page"]') and last.paragraph_format.line_spacing.pt == 1
    print("PASS compact break spacer retains manual page boundary")

    from openpyxl import Workbook
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches
    statement = Workbook()
    page = statement.active
    page.title = "الميزانية"
    page.sheet_view.rightToLeft = True
    page.merge_cells("A1:C1")
    page["A1"] = "الأصول"
    page["B2"] = 100
    page["C3"] = "=SUM(B2:B2)"
    page["C3"].number_format = "#,##0.00"
    finance = src / "statement.xlsx"
    statement.save(finance)
    _, tools = get_tools(str(src), {"cell_target": (page.title, "B2", 250)})
    assert tools["patch"](finance.name, [{"sheet":page.title, "cell":"B2", "value":250}])["ok"]
    assert format_copy(finance) and not format_copy(finance)
    sheet = load_workbook(finance).active
    assert sheet["B2"].value == 250 and sheet["C3"].value == "=SUM(B2:B2)"
    assert sheet["C3"].number_format == "#,##0.00" and "$C$3" in sheet.print_area
    assert "A1:C1" in sheet.merged_cells and sheet.sheet_view.rightToLeft
    print("PASS merged financial statement, retained formula and print area")

    ppt = Presentation()
    page = ppt.slides.add_slide(ppt.slide_layouts[5])
    page.shapes.title.text = "الطلب"
    data = CategoryChartData()
    data.categories = ["أ", "ب"]
    data.add_series("القيمة", [10, 15])
    page.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(1), Inches(2), Inches(7), Inches(4), data)
    file = src / "chart.pptx"
    ppt.save(file)
    with ZipFile(file) as archive:
        embedded = {n:archive.read(n) for n in archive.namelist() if "/embeddings/" in n}
    _, tools = get_tools(str(src), {"literal_target": ("الطلب", "منحنى الطلب"), "slide_target":0})
    assert tools["patch"](file.name, [dict(slide=0, shape_id=page.shapes.title.shape_id, para=0,
                                           old_text="الطلب", new_text="منحنى الطلب")])["ok"]
    assert format_copy(file) and not format_copy(file)
    slide = Presentation(file).slides[0]
    assert slide.shapes.title.text == "منحنى الطلب"
    assert tuple(slide.shapes[1].chart.series[0].values) == (10, 15)
    with ZipFile(file) as archive:
        assert embedded and all(archive.read(k)==v for k,v in embedded.items())
    print("PASS targeted slide edit retains chart and embedded workbook")
