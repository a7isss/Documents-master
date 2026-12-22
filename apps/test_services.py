import tempfile
import unittest
from pathlib import Path
from docx import Document
from forge.app_services import service


class Services(unittest.TestCase):
    def test_word(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "minutes.docx"
            blocks = [{"type": "title", "text": "محضر اجتماع"},
                      {"type": "table", "rows": [["المهمة", "الموعد"], ["مراجعة", "10/12"]]}]
            payload = dict(blocks=blocks, format="docx")
            service("files.saveAs", payload, path=path)
            doc = Document(path)
            self.assertEqual(doc.tables[0].cell(1, 1).text, "10/12")
            self.assertIn("w:bidiVisual", doc.tables[0]._tbl.xml)
            self.assertIn("w:bidi", doc.paragraphs[0]._p.xml)
            self.assertIn("w:rtl", doc.paragraphs[0]._p.xml)
            self.assertRaises(FileExistsError, service, "files.saveAs", payload, path=path)
            blocks[1]["rows"].append(["bad"])
            self.assertRaises(ValueError, service, "files.saveAs", payload, path=path)

    def test_pdf(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((72, 72), "Meeting notes")
                pdf.save(path)
            self.assertEqual(service("files.readSelected", {}, paths=[path]),
                             [dict(name="sample.pdf", text="Meeting notes")])
