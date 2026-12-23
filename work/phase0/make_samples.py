# Phase 0 spike: create Arabic RTL Office samples
import sys
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Pt, Cm
from openpyxl import Workbook
import copy, os

OUT = os.environ.get("FORGE_FIXTURES", os.path.dirname(__file__) + "/out")
os.makedirs(OUT, exist_ok=True)

def set_rtl(paragraph):
    pPr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    pPr.append(bidi)
    for run in paragraph.runs:
        rPr = run._r.get_or_add_rPr()
        rtl = OxmlElement("w:rtl"); rtl.set(qn("w:val"), "1")
        rPr.append(rtl)

doc = Document()
sec = doc.sections[0]
sec.right_margin = Cm(2.5); sec.left_margin = Cm(2.5)
# header/footer conventions
sec.header.paragraphs[0].text = "شركة أبو الوليد"
sec.header.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
sec.footer.paragraphs[0].text = "صفحة ١"
h = doc.add_heading("تقرير المبيعات الربع الأول", level=1)
set_rtl(h)
style = doc.styles["Heading 1"]
style.font.name = "Traditional Arabic"; style.font.size = Pt(18)
style._element.rPr.rFonts.set(qn("w:cs"), "Traditional Arabic")

p1 = doc.add_paragraph("تم تسجيل نمو مبدئي بنسبة 12% خلال الفترة الجارية مقارنة بالعام السابق.")
set_rtl(p1)
p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT

t = doc.add_table(rows=3, cols=3)
hdr = ["الفرع", "الإيرادات", "النمو"]
for i, htxt in enumerate(hdr):
    t.rows[0].cells[i].text = htxt
rows = [("جدة", "٤٥٠,٠٠٠ ريال", "+8%"), ("الرياض", "٧٢٠,٠٠٠ ريال", "+15%")]
for r, row in enumerate(rows, start=1):
    for c, v in enumerate(row):
        t.rows[r].cells[c].text = v
for row in t.rows:
    for cell in row.cells:
        for par in cell.paragraphs:
            set_rtl(par)

p2 = doc.add_paragraph("يُرفق البيان التفصيلي في الملحق أ، ويحتفظ المدير المالي بحق الاطلاع على كافة الفروع النائية.")
set_rtl(p2)
p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT

doc.save(OUT + "/arabic_report.docx")

# xlsx with Arabic content
wb = Workbook()
ws = wb.active; ws.title = "الميزانية"
ws.sheet_view.rightToLeft = True
ws.append(["البند", "المبلغ", "ملاحظات"])
ws.append(["رواتب", 150000, "شامل البدلات"])
ws.append(["إيجار", 40000, "دفعة ربع سنوية"])
ws.append(["مصاريف تشغيل", 62000, None])
for c in ws["A1:C1"]: c[0].font = __import__("openpyxl").styles.Font(bold=True, name="Arial", size=12)
wb.save(OUT + "/arabic_budget.xlsx")
from pptx import Presentation
deck = Presentation()
slide = deck.slides.add_slide(deck.slide_layouts[1])
slide.shapes.title.text = "ملخص الإيرادات"
slide.placeholders[1].text = "النقطة الأولى: نمو الإيرادات بنسبة 8%"
deck.save(OUT + "/arabic_deck.pptx")
print("samples created:", os.listdir(OUT))
