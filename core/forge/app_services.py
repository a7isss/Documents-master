"""Bounded host operations. Called only after the desktop broker grants access."""
from pathlib import Path
import io
import base64
from .app_ocr import recognize
import os
import json
import tempfile
import requests
from .apps import ensure
from .providers import headers


def read_selected(path):
    ensure(path.stat().st_size <= 10_000_000, "File too large")
    if path.suffix.lower() == ".txt":
        text = path.read_text("utf-8-sig")
    elif path.suffix.lower() == ".pdf":
        import pymupdf as fitz
        with fitz.open(path, filetype="pdf") as doc:
            ensure(not doc.needs_pass and 0 < len(doc) <= 30, "Locked or oversized PDF")
            pages = []
            for page in doc:
                part = page.get_text().strip()
                if not part:
                    zoom = min(2.5, 2400 / max(page.rect.width, page.rect.height))
                    part = recognize(page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png"))
                pages.append(part)
            text = "\n\n".join(pages)
    else:
        raise ValueError("Unsupported file")
    ensure(0 < len(text.strip()) and len(text) <= 30000, "Empty or oversized text")
    return text


def save(path, text, fmt):
    ensure(fmt in ("docx", "txt") and path.suffix.lower() == "." + fmt, "Wrong extension")
    ensure(0 < len(text) <= 50000)
    if fmt == "txt":
        data = text.encode()
    else:
        from docx import Document
        doc = Document()
        for line in text.splitlines():
            doc.add_paragraph(line)
        out = io.BytesIO()
        doc.save(out)
        out.seek(0)
        ensure([p.text for p in Document(out).paragraphs] == text.splitlines(), "Export verification failed")
        data = out.getvalue()
    # Never overwrite an existing document, including the source.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def generate(provider, system, input, history=None):
    base = provider["baseUrl"].rstrip("/")
    ensure(base.startswith("https://") or base.startswith("http://127.0.0.1:"), "Unsupported destination")
    ensure(len(system) <= 50000 and 0 < len(input) <= 40000)
    history = history or []
    ensure(isinstance(history, list) and len(history) % 2 == 0)
    turns = []
    for i, turn in enumerate(history):
        role = "assistant" if i % 2 else "user"
        ensure(turn.get("role") == role and isinstance(turn.get("content"), str))
        turns.append({"role": role, "content": turn["content"]})
    ensure(sum(len(t["content"]) for t in turns) + len(input) <= 80000, "Case too long")
    body = {"model": provider["model"], "max_tokens": 2000, "messages": [
        {"role": "system", "content": system}, *turns, {"role": "user", "content": input}]}
    with requests.post(base + "/chat/completions", json=body, headers=headers(base, provider["apiKey"]),
                       allow_redirects=False, stream=True, timeout=(5, 55)) as r:
        ensure(r.status_code == 200, "Provider rejected request")
        raw = r.raw.read(500001, decode_content=True)
        ensure(len(raw) <= 500000, "Response too large")
        answer = json.loads(raw)["choices"][0]["message"]["content"]
        ensure(isinstance(answer, str) and len(answer) <= 50000)
        return answer


def service(method, payload, path=None, provider=None, paths=None):
    if method == "files.readSelected":
        ensure(0 < len(paths) <= 6, "Select up to six PDFs")
        items = [{"name": Path(p).name, "text": read_selected(Path(p))} for p in paths]
        ensure(sum(len(i["text"]) for i in items) <= 30000, "Too much text")
        return items
    if method == "camera":
        from PIL import Image
        data = base64.b64decode(payload["image"], validate=True)
        with Image.open(io.BytesIO(data)) as image:
            ensure(image.format == "PNG" and max(image.size) <= 2400)
        return recognize(data)
    if method == "files.saveAs":
        return save(Path(path), payload["text"], payload["format"])
    if method == "ai.generate":
        return generate(provider, payload["system"], payload["input"], payload.get("history"))
    raise ValueError("Unknown method")
