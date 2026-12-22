# Local apps for الكاتب

Open **التطبيقات** in the sidebar. A fresh profile includes [محضر الاجتماع](examples/minutes). The app runs in its own WebView2 window. You can edit and export without AI. Drafts live only in this window.

## Build your first add-in

From the repository root in PowerShell, with Python 3.11 or newer installed, copy the example into a new directory.

```powershell
Copy-Item -Recurse apps/examples/minutes my-app
```

Edit `my-app/manifest.json`. Choose a unique reverse-domain ID such as `org.example.brief`, a display name and a three-part version. Request only permissions you need. Replace the UI and script. The four UTF-8 files must be named exactly as in the example. Keep a literal `<head>` tag for the injected SDK. Use external local CSS and JavaScript files. There is no npm build step for an add-in.

```powershell
$env:PYTHONPATH = (Resolve-Path core).Path
$digest = python -m forge.apps pack my-app my-app.dfapp
if ($LASTEXITCODE -ne 0) { throw "Packaging failed" }
$env:DOCFORGE_APP_DIGESTS = $digest
& 'C:\Tools\AlKatib\AlKatib.exe'
```

Substitute your executable path. Close existing instances before starting. Choose **التطبيقات** then **تثبيت تطبيق أو تحديثه** and select your package. Check the requested permissions and digest. For a team deployment, review the source and distribute the approved SHA-256 digests as a comma-separated environment variable on **each launch**. Include previous digests for rollback. Increment the version for updates. The host checks package bytes when opening. Only run reviewed code. Digest approval does not establish publisher identity.

## Host API

Each call returns a promise and may reject on cancellation, missing configuration or limits. Only one add-in and one host request at a time are supported. No server is required. The host supplies `window.docforge` from [sdk.js](sdk.js).

| Permission | API | Result |
| --- | --- | --- |
| files.readSelected | `docforge.files.readSelected()` | Native PDF picker, up to six files, 10 MB and 30 pages each, 30,000 characters total. Returns an array of objects with name and text. Image-only pages need Windows OCR languages. |
| files.saveAs | `docforge.files.saveAs(text, "txt")` | Native save dialog for a new TXT or DOCX file. |
| files.saveAs | `docforge.files.saveDocument(blocks)` | Arabic Word document. Supply title, heading, paragraph or bullet objects with type and text, or a table with rows of strings including a header row. |
| ai.generate | `docforge.ai.provider()` | Active verified provider name and model. |
| ai.generate | `docforge.ai.generate(system, input)` | Text reply through the configured provider. The host asks before sending for third-party add-ins. The bundled minutes example sends notes on an explicit button click. |
| camera | `docforge.camera.recognize(base64Png)` | Windows OCR on supplied image bytes, up to 2400 pixels per side. |

## Verify changes

With core dependencies installed, run `python -m unittest discover -s apps` with the PYTHONPATH above. From `app/docforge`, run `npm ci` and `npm run test:apps` with Edge installed. For a native smoke test use `node scripts/apps-native-test.mjs path/to/docforge.exe` only with a dedicated bundled build using identifier `com.alkatib.minutestest`.

After editing the bundled sample, regenerate both the archive and its pinned digest before rebuilding the desktop shell.

```powershell
python -m forge.apps pack apps/examples/minutes apps/packages/minutes.dfapp | Set-Content -Encoding ascii apps/minutes.sha256
```
