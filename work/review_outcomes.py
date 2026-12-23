"""Offline release probes for the 0.1.4 review. Exit nonzero on unmet criteria."""
import sys
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory

from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from forge.agents import get_tools, run_pipeline, workspace_listing


class ApprovesWithoutEditing:
    def __init__(self):
        self.prompts = []
        self.observed = []

    def chat(self, messages, tools=None):
        self.prompts.extend(m["content"] for m in messages if m["role"] == "user")
        return {"content": "مقبول", "tool_calls": None}


def probe(root):
    output = root / "saved"
    for name in ("A", "B"):
        source = root / name
        source.mkdir()
        doc = Document()
        doc.add_paragraph(f"{name} 80%")
        doc.save(source / "report.docx")
        if name == "A":
            doc.save(source / "only-A.docx")
        client = ApprovesWithoutEditing()

        def observe(folder):
            client.observed.append(Document(Path(folder) / "report.docx").paragraphs[0].text)
            return workspace_listing(folder)
        with patch("forge.agents.workspace_listing", observe):
            result = run_pipeline(client, "عدّل النسبة في report.docx إلى 91%", str(output),
                                  source=str(source))
        yield f"{name}: no success without an edit", result.get("ok") is False
    yield "B: prior filename absent from prompts", all("only-A.docx" not in p for p in client.prompts)
    yield "no failed copies published", not output.exists() or not list(output.iterdir())
    yield "B: working copy came from B", set(client.observed) == {"B 80%"}
    state = {}
    _, tools = get_tools(str(output), state)
    try:
        tools["verdict"]("false")
    except (TypeError, ValueError):
        pass
    yield "string false cannot approve", not state.get("verdict", {}).get("approved")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        checks = list(probe(Path(directory)))
    for label, passed in checks:
        print("PASS" if passed else "FAIL", label)
    sys.exit(int(not all(passed for _, passed in checks)))
