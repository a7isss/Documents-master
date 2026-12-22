# DocForge Apps pilot

This branch adds an opt-in Apps sidebar and a dedicated Tauri window. One app runs at a time. No hosted service or Node server is required. Use reviewed internal packages and synthetic inputs only. Native release testing remains open.

## DocForge CTAS portable edition 0.3.0

Extract the full ZIP and open DocForge.exe on Windows x64 with WebView2. The CTAS shortcut appears in the sidebar. The first launch of this edition installs the pinned CTAS package into a separate user registry. Removing CTAS deliberately leaves the registry in place. Reinstall from resources/ctas.dfapp if needed.

The portable edition uses its own verified active provider if configured. Otherwise CTAS reads the verified main DocForge provider for this Windows account. Skip setup with لاحقًا if using that existing provider. No account, key or case data ships with the ZIP.

The model can reply with a message and clarificationQuestions instead of a score. Reply in the discussion panel to reassess. Successive answers are included in the next request. A supported assessment may still have optional clarification questions. New case or closing the window clears the local conversation.

Build the desktop binary with identifier com.alkatib.ctasportable, the tauri/custom-protocol feature and the current frontend dist. Run scripts/ctas_portable.py with --resources pointing to the bundled Windows resource directory, --exe pointing to that binary, and --output pointing to a new ZIP. Run scripts/verify_ctas_zip.py with the ZIP and an unused extraction directory. On a disposable profile run node scripts/apps-native-test.mjs <extracted-exe> --portable from app/docforge. This checks automatic installation, OCR, clarification, follow-ups and new-case behavior with a loopback provider.

The 0.3.0 Windows x64 preview passed archive extraction, embedded engine imports, PDF and DOCX checks, and the native test with a local fixture. The host installed CTAS on first use. Questions before scoring, contextual replies, case reset, reopen and OCR passed. Clinical accuracy, physical camera hardware and live model quality were not evaluated.

## Try the development pilot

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
- CTAS Triage contains only the opening triage tool. Type a synthetic note, select up to six PDFs or take a photo. Review and edit extracted text. The active provider and model appear inline. **Run CTAS** sends the reviewed text directly to the verified provider from the main DocForge profile. Use **Discuss this case** to ask follow-ups. Enter sends and Shift+Enter adds a line. The current note, assessment, clarifications and discussion stay in memory while the window is open. **New case** clears the session. Changing the source text invalidates the old assessment and discussion. The provider receives the case context on each follow-up and has its own retention policy.
- Windows OCR uses installed recognition languages. Only PDF pages without text invoke OCR. Review mixed scans manually. Camera access depends on WebView2 and device permissions. The optional cloud normalization stage is omitted. The original CTAS prompt and parser are reused. Provider responses may differ. No clinical validation has been performed.

## Standalone CTAS preview on Windows

Run `python apps/preview_ctas.py` from the repository root with DocForge Python dependencies, pywin32, Playwright and Edge installed. This opens an isolated Edge window using the local CTAS package, no HTTP server, and the main verified DocForge provider. The preview is for development and synthetic cases. Keep the Python process running until you close the window. Run `python apps/preview_ctas.py --check` to verify provider selection and exercise scoring, chat and reset using synthetic replies without calling the provider.

Version 0.2.0 passed the standalone check, the five package and service tests and the browser suite. The browser suite covers two follow-ups, a late response after reset, and isolation between cases. Native verification of this version is pending because the Rust build ran out of disk space.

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

Handle rejected promises. Only the bundled CTAS package with the exact ID and pinned [digest](ctas.sha256) can use the main provider directly. The native host reads the main profile with Windows DPAPI in read-only mode. It gives the add-in only the provider name and model. Other packages still require the review dialog. A CTAS update needs both digest files refreshed after review and a new host build. The host supplies [sdk.js](sdk.js). See [triage.js](triage.js) for an example. To regenerate CTAS after editing its UI logic run `node apps/import-ctas.mjs <extracted-ctas-score-main>` from the root with desktop dependencies installed. Repack, review and update the digest.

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
$env:TAURI_CONFIG = '{"identifier":"com.alkatib.ctaspilot","productName":"DocForge Apps Test"}'
./scripts/isolated-cargo.ps1 -Mode build -OutputDirectory ./dist-test
node scripts/apps-native-test.mjs ./dist-test/docforge.exe
```

The test sets DOCFORGE_APPS_FIXTURE=1 on the dedicated test profile, uses the checkout Python engine, a deterministic loopback provider and native window close events. Do not run the test against a profile used for manual testing. It does not verify the physical camera, an installer, a live model or clinical accuracy. The test profile and output binary are separate from the disposable Cargo target.

## Initial verification record for v0.1.0

The original CTAS source passed 202 tests across 14 files. The pilot passed five package and service tests, the frontend build, 20 alternating Edge cycles, simulated camera capture, all five fixture scores, malformed response handling, clarification and reset. Native checks passed on a Windows test build with release profile optimizations disabled. The calculator returned 391, the converter returned 25.4, a missing SDK grant was denied, image OCR worked, cancel produced zero provider calls, approval produced one, and the CTAS result, reset, disable and enable checks passed. The native test used preinstalled packages. Registry installation was covered separately.

The final UI adjustment drops a redundant registry refresh when opening the Apps sidebar. A fresh locked frontend build and browser suite passed after that change. The native executable was tested before that one-line UI adjustment. Release remains pending the clean-machine, packaged-runtime, network isolation and human validation gates.
