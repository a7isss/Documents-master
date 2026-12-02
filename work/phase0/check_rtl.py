# Phase 0 RTL survival check: after editdoc, is w:bidi / w:rtl still in the XML?
import zipfile, re, os, sys
here = os.path.dirname(__file__) + "/out/"

def rtl_report(path):
    z = zipfile.ZipFile(path)
    xml = z.read("word/document.xml").decode("utf8")
    return {"bidi": xml.count("<w:bidi"), "rtl": xml.count("<w:rtl"), "sectPr_ok": "<w:sectPr" in xml,
            "bidiVisual": xml.count("bidiVisual")}

for f in ["arabic_report.docx", "test_edit.docx"]:
    print(f, rtl_report(here + f))
