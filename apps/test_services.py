import base64
import json
import pathlib
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pymupdf
from forge.app_services import service


class ServiceTests(unittest.TestCase):
    def test_pdfs_and_camera(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)
            text = folder / "synthetic.pdf"
            scanned = folder / "scan.pdf"
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_text((40, 90), "SYNTHETIC NOTE 123", fontsize=32)
                image = page.get_pixmap().tobytes("png")
                doc.save(text)
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_image(page.rect, stream=image)
                doc.save(scanned)
            data = service("files.readSelected", {}, paths=[text, scanned])
            self.assertEqual([i["text"] for i in data], ["SYNTHETIC NOTE 123"] * 2)
            self.assertIn("123", service("camera", {"image": base64.b64encode(image)}))
            self.assertRaises(ValueError, service, "files.readSelected", {}, paths=[text] * 7)

    def test_export(self):
        from docx import Document
        with tempfile.TemporaryDirectory() as tmp:
            for fmt in ("docx", "txt"):
                path = pathlib.Path(tmp) / ("test." + fmt)
                payload = dict(text="Synthetic تجربة", format=fmt)
                self.assertTrue(service("files.saveAs", payload, path=path))
                result = Document(path).paragraphs[0].text if fmt == "docx" else path.read_text("utf8")
                self.assertEqual(result, payload["text"])
                self.assertRaises(FileExistsError, service, "files.saveAs", payload, path=path)

    def test_provider(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                calls.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"synthetic"}}]}')

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            provider = dict(baseUrl=f"http://127.0.0.1:{server.server_port}", model="test", apiKey="fixture")
            try:
                reply = service("ai.generate", dict(system="rules", input="test"), provider=provider)
                self.assertEqual(reply, "synthetic")
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0]["messages"][1]["content"], "test")
                turns = [{"role": "user", "content": "note"}, {"role": "assistant", "content": "reply"}]
                service("ai.generate", dict(system="rules", input="next", history=turns), provider=provider)
                self.assertEqual(calls[1]["messages"][1:3], turns)
                self.assertEqual(calls[1]["messages"][-1], {"role": "user", "content": "next"})
                self.assertRaises(ValueError, service, "ai.generate",
                                  dict(system="rules", input="next", history=turns[::-1]), provider=provider)
                self.assertEqual(len(calls), 2)
            finally:
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
