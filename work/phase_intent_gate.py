"""Check the exported workbook against the request even when the reviewer approves everything."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from forge.agents import run_pipeline


class Scripted:
    def __init__(self, value, cell):
        self.value, self.cell = value, cell
        self.calls = 0
        self.on_review = None

    def chat(self, messages, tools=None):
        self.calls += 1
        role = messages[0]["content"]
        if messages[-1]["role"] == "tool":
            return {"content": "تم"}
        if role.startswith("أنت الكاتب"):
            name = "patch"
            args = dict(path="budget.xlsx", edits=[dict(sheet="Sheet", cell=self.cell, value=self.value)])
        elif role.startswith("أنت المراجع"):
            if self.on_review:
                self.on_review()
            name, args = "verdict", dict(approved=True)
        else:
            return {"content": "تم"}
        return {"tool_calls": [{"id": "op", "function": {"name": name, "arguments": json.dumps(args)}}]}


def check(request, proposal, expected=None, *, cell="B2", local=False, percent=False, folder=False,
          concurrent=False):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        src, out = root / "source", root / "out"
        src.mkdir()
        file = src / "budget.xlsx"
        book = Workbook()
        book.active["B2"] = 0.80 if percent else 80
        if percent:
            book.active["B2"].number_format = "0%"
        book.active["B3"] = 42
        book.active["C2"] = "=B2*2"
        book.save(file)
        original = file.read_bytes()
        client = Scripted(proposal, cell)
        if concurrent:
            def other_user():
                book.active["B3"] = 999
                book.save(file)
            client.on_review = other_user
        result = run_pipeline(client, request, str(out), str(src if folder else file), kind="edit")
        if concurrent:
            current = load_workbook(file).active
            assert current["B3"].value == 999 and current["B2"].value == 80
        else:
            assert file.read_bytes() == original
        copies = list(out.rglob("*.xlsx"))
        if expected is None:
            passed = not result["ok"] and not copies and not result["manifest"]["files"]
        else:
            passed = result["ok"] and len(copies) == 1
            if passed:
                sheet = load_workbook(copies[0]).active
                passed = (sheet["B2"].value == expected and sheet["B3"].value == 42
                          and sheet["C2"].value == "=B2*2"
                          and (not percent or sheet["B2"].number_format == "0%"))
        passed = passed and (not local or client.calls == 0)
        print("PASS" if passed else "FAIL", request, cell, proposal, result.get("outcome"), client.calls)
        return passed


if __name__ == "__main__":
    cases = []
    for prompt in ("عدّل B2 إلى 91", "من فضلك عدّل B2 إلى 91", "عدّل B2 إلى 91.",
                   "عدّل قيمة الخلية B2 إلى 91 مع الحفاظ على المعادلات"):
        cases.extend([check(prompt, 91, 91), check(prompt, 19)])
    cases.extend([
        check("لو سمحت، عدّل الخلية b٢ إلى −١٢٫٥", -12.5, -12.5),
        check("غيّر B2 إلى ٩١٪", 0.91, 0.91, percent=True),
        check("غيّر B2 إلى ٩١٪", 91, percent=True),
        check("غيّر B2 إلى ٩١٪", 91, local=True),
        check("set B2 to 91", 91, percent=True, local=True),
        check("عدّل B2 إلى 91 أو 19", 91, local=True),
        check("set B2 to 91 and B3 to 19", 91, local=True),
        check("عدّل B2 إلى 91", 91, cell="B3"),
        check("عدّل B2 إلى 91", True),
        check("عدّل B2 إلى 91", 91, concurrent=True),
        check("set B2 to 91", 91, folder=True, local=True),
        check("set XFE1 to 91", 91, local=True),
        check("set B2 to 1234567890123456", 91, local=True),
        check("please set B2 to 0.", 0, 0),
        check("واجعلها ٩٣٪", 93, local=True),
        check("make it 91", 91, local=True),
        check("set D4 to 91", 91, cell="D4", local=True),
    ])
    sys.exit(int(not all(cases)))
