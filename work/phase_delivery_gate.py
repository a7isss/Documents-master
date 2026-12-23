"""Exercise the CLI over loopback, optionally with the installed desktop Python."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import subprocess
import sys
import tempfile
import threading
from openpyxl import Workbook, load_workbook
from docx import Document
from pptx import Presentation

root = Path(__file__).resolve().parents[1]
python = os.environ.get("FORGE_TEST_PYTHON", sys.executable)
fixture = Path(os.environ.get("FORGE_FIXTURES",root/"work/phase0/out"))
calls = []

def call(name, **args):
    return {"tool_calls":[{"id":"op","type":"function","function":{"name":name,"arguments":json.dumps(args)}}]}

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        calls.append(req)
        messages = req["messages"]
        system = messages[0]["content"]
        done = messages[-1]["role"] == "tool"
        msg = {"content":"تم"}
        if batch_ops is not None and system.startswith("أنت الكاتب") and not done:
            ops = []
            for i, (name, args) in enumerate(batch_ops):
                op = call(name, **args)["tool_calls"][0]
                op["id"] = f"op{i}"
                ops.append(op)
            msg = {"tool_calls": ops}
        elif system.startswith("أنت الكاتب") and not done:
            msg = call("patch", path=file.name, edits=[edit])
        elif system.startswith("أنت المراجع") and not done:
            msg = call("verdict", approved=approval)
        elif system.startswith("أنت مساعد"):
            msg = {"content":"الإجابة مستندة إلى الجدول"} if done else call("read", paths=[file.name])
        data = json.dumps({"choices":[{"message":msg}], "usage":{"total_tokens":100}}).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

def run(task,kind="edit"):
    calls.clear()
    spec = dict(kind=kind,task=task,source=str(file),workdir=str(out),model="scripted",
                base_url=f"http://127.0.0.1:{server.server_port}/v1")
    path = temp/"spec.json"
    path.write_text(json.dumps(spec), encoding="utf8")
    env = dict(os.environ, FORGE_API_KEY="synthetic", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([python,"-m","forge.cli","agent",str(path)],cwd=root/"core",
                       env=env, capture_output=True, encoding="utf8", timeout=90)
    assert r.stdout, r.stderr
    result = json.loads(r.stdout)
    assert result.get("metrics",{}).get("calls") == len(calls), result
    assert result["metrics"]["tokens"] == len(calls)*100
    return result

def output(result):
    assert result["ok"], result
    return Path(result["manifest"]["files"][0]["path"])

with tempfile.TemporaryDirectory() as d, ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    temp = Path(d)
    out = temp/"saved"
    file = temp/"ميزانية.xlsx"
    wb = Workbook()
    wb.active["B2"] = 80
    wb.active["C2"] = "=B2*2"
    wb.save(file)
    batch_ops = None
    approval = True
    edit = dict(sheet="Sheet", cell="B2", value=91)
    first = output(run("set B2 to 91"))
    # The scoped path needs exactly one writer and one independent reviewer call.
    assert [[t["function"]["name"] for t in c["tools"]] for c in calls] == [["patch"], ["verdict"]]
    assert load_workbook(first).active["B2"].value==91
    assert load_workbook(first).active["C2"].value=="=B2*2" and load_workbook(file).active["B2"].value==80
    print("PASS - single-cell shortcut and formula preservation")
    assert run("set B2 to 80")["outcome"]=="unchanged" and not calls
    assert not run("set C2 to 80")["ok"] and not calls
    assert not run("set B2 to 74")["ok"] and len(list(out.iterdir()))==1
    print("PASS - no-op and incorrect target distinguished")
    file = first
    edit["value"] = 93
    assert not run("واجعلها ٩٣٪")["ok"] and not calls and len(list(out.iterdir())) == 1
    print("PASS - request without a cell does not guess a percentage")
    second = output(run("عدّل B2 إلى ٩٣"))
    assert second != first and load_workbook(first).active["B2"].value==91 and load_workbook(second).active["B2"].value==93
    print("PASS - continuation creates independent versions")
    assert run("ما القيمة؟", "answer")["outcome"]=="answer"
    print("PASS - grounded answer without publishing")
    approval = "false"
    assert not run("set B2 to 93")["ok"] and len(list(out.iterdir()))==2
    print("PASS - malformed verdict cannot publish")
    approval = True
    file = fixture/"arabic_deck.pptx"
    edit = dict(slide=0,shape_id=3,para=0,new_text="إيرادات Q4")
    deck = Presentation(output(run("تعديل الشريحة")))
    assert deck.slides[0].shapes[1].text.startswith("إيرادات Q4")
    print("PASS - slide text read back")
    file = fixture/"arabic_report.docx"
    edit = dict(old_string="+8%",new_string="+9%")
    report = Document(output(run("عدّل نسبة جدة")))
    assert report.tables[0].cell(1,2).text=="+9%"
    print("PASS - Word exact replacement read back")
    file = temp/"ambiguous.docx"
    doc = Document()
    doc.add_paragraph("+8%")
    doc.add_paragraph("+8%")
    doc.save(file)
    assert not run("غيّر النسبة")["ok"] and len(list(out.iterdir()))==4
    print("PASS - ambiguous replacement fails closed")
    from zipfile import ZipFile
    from xml.etree import ElementTree as ET
    file = fixture
    batch_ops = [
        ("patch",dict(path="arabic_report.docx", edits=[dict(old_string="+8%",new_string="+9%")])),
        ("patch",dict(path="arabic_budget.xlsx", edits=[dict(sheet="الميزانية",cell="B2",value=165000)])),
        ("patch",dict(path="arabic_deck.pptx", edits=[dict(slide=0,shape_id=3,para=0,new_text="النقطة الأولى: نمو الإيرادات بنسبة 9%")]))
    ]
    request = "عدّل الملفات الثلاثة arabic_report.docx و arabic_budget.xlsx و arabic_deck.pptx"
    result = run(request)
    assert result["ok"] and len(result["manifest"]["files"])==3 and len(calls)==2, result
    assert "تنبيه" in result["arabic_summary"]["message"]
    print("PASS - compact batch and inherited direction warning")
    folder = Path(result["arabic_summary"]["folder"])
    batch_ops = batch_ops[:1]
    failed = run(request)
    assert not failed["ok"] and not failed["manifest"]["files"]
    print("PASS - partial batch withheld")
    file = folder
    batch_ops = [("rtl_repair", dict(path=name)) for name in ["arabic_report.docx","arabic_deck.pptx"]]
    result = run("أصلح اتجاه النص فقط في arabic_report.docx و arabic_deck.pptx")
    assert result["ok"] and len(result["manifest"]["files"])==2, result
    fixed = Path(result["arabic_summary"]["folder"])
    assert not (fixed/"arabic_budget.xlsx").exists()
    with ZipFile(fixed/"arabic_report.docx") as z:
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraph = next(p for p in ET.fromstring(z.read("word/document.xml")).iter(w+"p") if "".join(p.itertext())=="+9%")
        assert paragraph.find(".//"+w+"jc").get(w+"val")=="right"
        assert paragraph.find(".//"+w+"rtl").get(w+"val")=="0"
    print("PASS - signed Word percentage retains column alignment")
    with ZipFile(fixed/"arabic_deck.pptx") as z:
        xml = ET.fromstring(z.read("ppt/slides/slide1.xml"))
        p = next(p for p in xml.iterfind(".//{*}p") if "9%" in "".join(p.itertext()))
        assert p.find("{*}pPr").get("rtl")=="1" and p.find("{*}pPr").get("algn")=="r"
    print("PASS - native PowerPoint RTL bullet and text")
    server.shutdown()
