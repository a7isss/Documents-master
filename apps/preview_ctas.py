"""Windows standalone CTAS test window. No server. No patient data in the test logs."""
import asyncio
import json
import os
from pathlib import Path
import sys
import win32crypt
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "core"))
from forge.apps import inspect
from forge.app_services import service

URL = "https://ctas.localhost/index.html"
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def provider():
    path = Path(os.environ["APPDATA"]) / "com.alkatib.app" / "settings-store.json"
    entry = json.loads(path.read_text("utf-8-sig"))["alkatib.settings.v1"]
    if isinstance(entry, dict):
        entry = win32crypt.CryptUnprotectData(bytes(entry["dpapi"]), None, None, None, 1)[1]
    active = next((p for p in json.loads(entry)["providers"] if p.get("active")), None)
    if not active or not active.get("verified") or not active.get("model"):
        raise RuntimeError("Verify the active provider in DocForge.")
    return active


def pick_pdfs():
    import tkinter as tk
    from tkinter.filedialog import askopenfilenames
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return askopenfilenames(parent=root, title="CTAS · Attach PDF(s)", filetypes=[("PDF", "*.pdf")])
    finally:
        root.destroy()


async def main(check=False):
    pkg = inspect((ROOT / "packages/ctas.dfapp").read_bytes())
    if pkg["digest"] != (ROOT / "ctas.sha256").read_text().strip() or pkg["manifest"]["id"] != "org.docforge.ctas":
        raise RuntimeError("Unexpected package")
    assets = pkg["assets"]
    assets["sdk.js"] = (ROOT / "sdk.js").read_text(encoding="utf8")
    assets["index.html"] = assets["index.html"].replace("<head>", '<head><script src="sdk.js"></script>', 1)
    bridge = """window.__TAURI_INTERNALS__ = {invoke: async (command, args) => {
        if(command !== 'app_request') throw Error('Denied');
        const answer = await window.ctasPreview(args.method, args.payload);
        if(answer.error) throw Error(answer.error);
        return answer.value;
    }}"""
    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(
            "", channel="msedge", headless=check, no_viewport=True, service_workers="block",
            args=["--window-size=980,840", "--disable-sync", "--disable-background-networking"] +
            ([] if check else ["--app=about:blank"]))
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        for extra in ctx.pages[1:]:
            await extra.close()
        gate = asyncio.Lock()
        calls = []

        async def route(req):
            name = req.request.url.removeprefix("https://ctas.localhost/")
            if req.request.url != "https://ctas.localhost/" + name or name not in assets:
                return await req.abort()
            mime = {"html":"text/html", "css":"text/css", "js":"text/javascript"}[name.split(".")[-1]]
            await req.fulfill(body=assets[name], content_type=mime+"; charset=utf-8",
                              headers={"Content-Security-Policy":CSP,"Cache-Control":"no-store"})

        async def request(source, method, payload):
            if source["page"] != page or source["frame"] != page.main_frame or page.url != URL or gate.locked():
                return {"error":"Unavailable"}
            async with gate:
                try:
                    if method == "ai.provider":
                        p = provider()
                        return {"value":{"name":p["name"], "model":p["model"]}}
                    if method == "ai.generate":
                        if check:
                            calls.append(payload)
                            answer = "Fixture reply" if payload.get("history") else json.dumps(
                                dict(score=3, chiefComplaint="Fixture", reasoning="Synthetic only"))
                            return {"value":answer}
                        result = await asyncio.to_thread(service, method, payload, provider=provider())
                    elif method == "camera":
                        result = await asyncio.to_thread(service, method, payload)
                    elif method == "files.readSelected":
                        paths = await asyncio.to_thread(pick_pdfs)
                        if not paths:
                            return {"error":"Cancelled"}
                        result = await asyncio.to_thread(service, method, {}, paths=paths)
                    else:
                        return {"error":"Denied"}
                    return {"value":result}
                except Exception as exc:
                    return {"error":str(exc) if type(exc) in (ValueError, RuntimeError) else "Request failed. Please retry."}

        await ctx.route("**/*", route)
        await page.expose_binding("ctasPreview", request)
        await page.add_init_script(bridge)
        await page.goto(URL)
        await page.wait_for_function("document.querySelector('#destination').textContent.length>0")
        if check:
            print(await page.inner_text("#destination"))
            await page.fill("#note", "Synthetic test")
            await page.click("#run")
            await page.fill("#question","Explain")
            await page.click("#send")
            await page.get_by_text("Fixture reply").wait_for()
            assert len(calls)==2 and len(calls[1]["history"])==2
            await page.click("#reset")
            assert await page.input_value("#note")=="" and await page.is_hidden("#discussion")
            print("Standalone CTAS fixture passed. No provider requests.")
            await ctx.close()
        else:
            await page.bring_to_front()
            await page.wait_for_event("close", timeout=0)


if __name__ == "__main__":
    asyncio.run(main("--check" in sys.argv))
