# DocForge Apps pilot

This branch adds an opt-in Apps sidebar and a dedicated Tauri window. One app runs at a time. No hosted service or Node server is required. Use reviewed internal packages and synthetic inputs only. Native release testing remains open.

## Try the pilot

Use this branch and its matching Python engine. Install the DocForge development prerequisites and prepare the bundled resources first. From the repository root in PowerShell run

```powershell
$env:DOCFORGE_APPS = "1"
$env:FORGE_CORE = (Resolve-Path ./core).Path
Set-Location app/docforge
npm ci
npm run tauri dev
```

Choose **التطبيقات** then **تثبيت تطبيق أو تحديثه**. Pick a file in [packages](packages/). Confirm the digest and permissions. Close the app window before changing installed packages.

- Calculator and converter work offline with no SDK grants.
- CTAS Triage contains only the opening triage tool. Type a synthetic note, select up to six PDFs or take a photo. Review and edit extracted text. Select **Run CTAS** and approve the provider destination. A verified active OpenAI-compatible provider is required. Answer clarifications and run again if needed. New case clears the form.
- Windows OCR uses installed recognition languages. Only PDF pages without text invoke OCR. Review mixed scans manually. Camera access depends on WebView2 and device permissions. The optional cloud normalization stage is omitted. The original CTAS prompt and parser are reused. Provider responses may differ. No clinical validation has been performed.

## Build an add-in

Copy [examples/calculator](examples/calculator/) and edit the four UTF-8 files. Supply a lowercase reverse-domain ID, name, three-part version and explicit permissions in manifest.json. Use a literal lowercase head tag, one classic external script named app.js and one stylesheet named style.css. Bundle dependencies ahead of time. Keep the uncompressed archive under 2 MiB. Do not include secrets or development servers.

```powershell
$env:PYTHONPATH = (Resolve-Path ./core).Path
python -m forge.apps pack ./apps/examples/calculator ./calculator.dfapp
```

The packer prints a SHA-256 digest. After independent review add a build to the launch environment with `$env:DOCFORGE_APP_DIGESTS = "approved-hex-digest"`. Separate values with commas. Restart the host. Bundled examples are pinned in [pilot-digests.txt](pilot-digests.txt). Increment versions to update and retain the previous digest during rollback. The registry is local to this Windows user. These pins are a pilot allowlist. They do not establish publisher identity.

| Grant | SDK call | Behavior |
| --- | --- | --- |
| files.readSelected | await docforge.files.readSelected() | Native multi-PDF picker returns name and text pairs |
| camera | await docforge.camera.recognize(base64Png) | Local PNG OCR. Use getUserMedia for preview and stop all tracks after capture |
| ai.generate | await docforge.ai.generate(system, input) | Provider confirmation and text response |
| files.saveAs | await docforge.files.saveAs(text, "txt") | Save new text or simple DOCX output without overwriting files |

Handle rejected promises. The host supplies [sdk.js](sdk.js). See [triage.js](triage.js) for an example. To regenerate CTAS after editing its UI logic run `node apps/import-ctas.mjs <extracted-ctas-score-main>` from the root with desktop dependencies installed. Repack, review and update the digest.

## Verification

```powershell
$env:PYTHONPATH = (Resolve-Path ./core).Path
python -m unittest discover -s apps -p "test_*.py"
Set-Location app/docforge
npm run build
npm run test:apps
```

Edge, Windows OCR and Python dependencies are required. Browser tests use real package data with simulated native IPC, a fake camera and fixed provider outputs. The service suite uses Windows OCR and a loopback provider. See [release gates](../docs/APP-PLATFORM-PLAN.md) and [Rust disk management](../docs/RUST-STORAGE.md).

## Small independent coder task

> Build one offline Arabic RTL inch/mm converter in apps/examples/converter only. Copy the calculator manifest format, use org.example.converter and zero permissions. Keep the four-file structure, support Arabic digits and reset, use no libraries or network, and verify 1 inch equals 25.4 mm in both directions. Leave all host code untouched.

## Native smoke test

Run only on a disposable development profile. The test writes synthetic settings and seeds a registry under a separate application ID. It launches a dedicated WebView2 test session with a temporary local debugging port. Never use a regular release executable for this test.

From app/docforge after the frontend build, prepare resources as described above. In a fresh PowerShell session run

```powershell
$env:TAURI_CONFIG = '{"identifier":"com.alkatib.appspilotverify","productName":"DocForge Apps Test"}'
./scripts/isolated-cargo.ps1 -Mode build -OutputDirectory ./dist-test
node scripts/apps-native-test.mjs ./dist-test/docforge.exe
```

The test uses the checkout Python engine, a deterministic loopback provider and native window close events. It does not verify the physical camera, an installer, a live model or clinical accuracy. The test profile and output binary are separate from the disposable Cargo target.

## Verification record

The original CTAS source passed 202 tests across 14 files. The pilot passed five package and service tests, the frontend build, 20 alternating Edge cycles, simulated camera capture, all five fixture scores, malformed response handling, clarification and reset. Native checks passed on a Windows test build with release profile optimizations disabled. The calculator returned 391, the converter returned 25.4, a missing SDK grant was denied, image OCR worked, cancel produced zero provider calls, approval produced one, and the CTAS result, reset, disable and enable checks passed. The native test used preinstalled packages. Registry installation was covered separately.

The final UI adjustment drops a redundant registry refresh when opening the Apps sidebar. A fresh locked frontend build and browser suite passed after that change. The native executable was tested before that one-line UI adjustment. Release remains pending the clean-machine, packaged-runtime, network isolation and human validation gates.
