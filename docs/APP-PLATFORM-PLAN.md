# DocForge Apps implementation and acceptance plan

Status — proposed design. All gates are pending. This document does not enable add-ins.

## Decision

Ship one package type for v1. A .dfapp is a ZIP of built web assets and a manifest. Install locally, launch on demand inside الكاتب, and close without leaving a server running. Developers can use plain JavaScript or build with their preferred framework. End users need no development toolchain. A local UI works offline. Cloud scoring needs a configured provider and a connection.

Start with trusted internal apps. Prove isolation before enabling installation outside development builds. Defer hosted apps, executable plugins, arbitrary Python, a marketplace, background jobs, shared persistent app storage and declarative prompt apps. Keep Skills independent. Keep the original CTAS web app as a reference until migration is verified.

**First milestone** — open a synthetic note, request one assessment, validate it, review it and save a report. A second independent app must install without editing DocForge. This is a platform pilot, not a claim of full CTAS parity or clinical readiness.

## Boundaries and ownership

| Component | Owns | Must stay outside |
| --- | --- | --- |
| Trusted shell | Apps sidebar, installer, publisher and permissions display, consent dialogs, stop and uninstall | Add-in HTML and JavaScript in the main page |
| Rust app manager | Package validation, version registry, isolated view lifecycle, caller identity, grants, cancellation, quotas | Clinical logic and app-specific commands |
| App SDK | Typed request and response wrappers, stable errors, mock adapter for development | Keys, native paths, arbitrary native command invocation |
| Host services | User-selected input, provider adapter, controlled save, optional extraction workers | CTAS prompts, payer rules, templates |
| CTAS package | UI, domain rules, prompts, response validation, bundled reference data and report formatting | Credentials, provider URLs, server routes |

Proposed layout — keep the SDK, packer and examples under apps/ outside the desktop build. Keep CTAS independently buildable. Put host code in app/docforge/src/apps/ and app/docforge/src-tauri/src/apps/. Coordinate changes to main.ts, index.html, styles.css, lib.rs, build.rs, capabilities and release scripts with the agent working on the desktop shell. Integrate in a separate worktree from an agreed revision. Do not overwrite concurrent work. Keep Apps behind a disabled-by-default flag until the release gates pass.

## Package and API contract

Example manifest.json at the archive root

```json
{
  "manifestVersion": 1,
  "id": "org.example.ctas",
  "name": "CTAS Score",
  "version": "0.1.0",
  "entry": "index.html",
  "permissions": ["files.readSelected", "ai.generate", "files.saveAs"]
}
```

1. Validate before launching. Require a supported major version, canonical ID, semantic version, known permissions and a relative entry inside the package. Reject duplicate or case-colliding paths, links, traversal, Windows device names, alternate streams, oversized archives and excessive unpacked content. Enforce limits while unpacking. Ship schemas and test vectors with the SDK.
2. Stage into an app-private version directory. Verify against an administrator-approved digest for the internal pilot. A self-declared ID or digest inside a package does not establish trust. Show changes and request new grants before switching versions atomically. Preserve the last accepted version on failure. Recheck integrity on launch. Keep unpacked development mode separate from production profiles and credentials.
3. Use a dedicated child webview per active app with an isolated origin and data profile. Start with one active app. Keep shell controls outside its view. Serve only its immutable assets, with no local HTTP server. Restrict navigation, popups, downloads, external requests, device access, clipboard and persistent browser state. Enforce restrictions in the host as well as the content policy. If the target WebView2 configuration cannot enforce these boundaries, stop at the prototype.
4. Give the main window exclusive access to existing native commands. Explicitly scope registered commands using Tauri's app manifest and capabilities. Bind the one allowed app bridge to a live view, origin, installed version and session. Derive identity from the host. Validate message type, size, grant, user action and request ID on every call. Reject stale replies. Cancel work and invalidate handles on close, revoke or update.
5. Keep grants and user consent distinct. The trusted picker returns only selected content with a size limit. AI accepts bounded text and a requested output schema. The host chooses the approved provider and model, shows the destination and exact outbound content for approval, limits calls and cost, and returns a result or sanitized error. Save As writes only user-approved output. Never expose settings, keys, shell execution or arbitrary paths. Keep notes, prompts and raw responses out of logs and history by default.

The SDK exposes files.readSelected, ai.generate and files.saveAs. Use typed errors for denial, cancellation, offline state, timeout, unsupported model, invalid output and limits. Start with text input and text report export. Add PDF extraction and DOCX only after the narrow workflow works. Keep CTAS-specific formatting in the package until a second app needs it.

Design references — [Tauri command scoping](https://v2.tauri.app/security/capabilities/) and [WebView2 security guidance](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/security).

## Phase gates

Run gates in order. At each handoff rerun earlier automated checks, record the revision, package digest, environment, pass/fail counts and redacted evidence. Fix failures and repeat before advancing. Missing evidence is pending. A mocked result cannot pass a native or live-provider gate.

### 0 — Freeze the reference

- Record the shared DocForge baseline and run the existing suites below in a separate checkout. Record pre-existing failures separately. CTAS source ZIP SHA-256 is `757E163D53ECBF79E773463754C58A19DFD716BC3ED7555A286D3BF25630A062`.
- Inventory all 16 Next.js routes, their inputs, model settings, dependencies and intended replacements. Review the 14 CTAS test files and run the original suite in an isolated development environment. Treat existing outputs as comparison material until reviewed. Use synthetic data only.
- Create synthetic scoring cases for all five levels, incomplete information, clarification, malformed responses and provider errors. Capture expected prompt inputs and parsed fields using fixed model replies. Preserve the original prompt and normalization behavior for comparison.
- **Pass when** baseline runs are reproducible, each route has a disposition and expected results are reviewed. Resolve any baseline failures affecting the pilot.

### 1 — Prove the runtime before building the installer

- Load a bundled, zero-permission calculator from the desktop shell. Test resize, Arabic RTL shell, keyboard focus, close, reopen and a second isolated test app in a packaged Windows build.
- Check that app views have no access to shell commands, settings, other app data, arbitrary files or external traffic. Verify by native integration tests and an independent network capture. Test cancellation and cleanup across 20 open/close cycles. Record cold launch time, idle memory and package size against the baseline.
- **Pass when** every denied operation stays denied, local arithmetic works offline, the host remains usable and no app views, jobs or handles remain after closing. If embedded isolation fails, evaluate a dedicated restricted window before expanding scope.

### 2 — Make installing a second app reproducible

- Implement schema, validator, deterministic packer, registry, Apps UI, disable, update, rollback and uninstall. Publish a plain JavaScript template and a compiled React example. Use pinned dependencies, sorted paths and normalized archive metadata.
- Test valid and invalid packages, interrupted installs, same-ID replacements, increased permissions, changed assets, failed launch after update, restart persistence and uninstall while running. Verify portable and installed profiles separately.
- **Pass when** two clean builds of the same template give identical package digests, both examples install without shell edits, invalid packages never execute, and failed updates preserve a working version.

### 3 — Prove the service bridge

- Build a generic text summarizer with the three SDK calls. Verify the existing provider implementation supports the chosen model, structured output and cancellation. Add a narrow adapter where necessary. Do not route analysis through document-editing jobs.
- Exercise the mock SDK, real Rust bridge with a deterministic provider, then an authorized test provider using synthetic text. Cover denied grants, picker cancellation, revoked permission, timeouts, malformed replies, offline launch, duplicate clicks and concurrent core document editing.
- **Pass when** each approved request produces one expected result, denial sends zero data, cancellation produces no late save, logs contain no synthetic markers or credentials, and existing document jobs remain independent.

### 4 — Migrate the CTAS scoring workflow

- Extract prompt construction, parsing, normalization and clarification logic from src/app/api/score/route.ts into testable TypeScript. Replace only transport with the SDK. Reuse compatible React components. Keep the original login and deployment policy under review before allowing sensitive use.
- Compare original and migrated paths with the same fixed replies. Check level, modifiers, routing, missing information, discrepancies and report fields. Invalid or incomplete results must be clearly flagged. Require human review before export and clear the previous case on new input.
- **Pass when** every deterministic case matches reviewed expectations, each discrepancy is resolved, and a packaged build completes the first milestone. Live-model variation requires separate review. Matching a previous model output alone does not validate clinical accuracy.

### 5 — Add document workflows in small increments

| Increment | Required test before moving on |
| --- | --- |
| Text PDFs, then scanned PDFs | Check extraction against synthetic Arabic and English source text. Test blank, corrupt, encrypted and oversized inputs. Require review of uncertain OCR before sending. Verify bundled workers and language assets offline. |
| DOCX reports | Exercise CNHI, GMS and incident templates with approved synthetic fields. Reopen outputs, inspect RTL layout, verify no unresolved tags or previous-case values and confirm source files are unchanged. |
| Audit, HDF, approvals, preauthorization, referrals and follow-up chat | Migrate one workflow at a time. Run its original rules tests, deterministic request and response comparisons, permission checks and packaged UI journey before starting the next. |

Review redistribution rights for templates and policy data. Keep browser-extension page capture outside the desktop pilot. Defer persistent history until retention, access and deletion controls are specified. List every excluded workflow in release notes. Do not label the pilot a full replacement.

### 6 — Final functionality test on release artifacts

Run on clean Windows 10 and 11 profiles with supported WebView2, using both installer and portable packages. No Node.js, separately installed Python or CTAS development server. Use the exact candidate artifacts, synthetic documents and an authorized provider test account.

1. Start offline. Install the calculator and CTAS, restart, open both in turn and verify Arabic labels, focus and navigation. Calculate 17 × 23 and expect 391. CTAS must allow local input and explain unavailable AI without losing the draft.
2. Select a synthetic PDF. Check extracted text. Deny transmission and verify zero requests. Approve once using a deterministic provider. Check the recorded assessment, clarification and reviewed report against the fixture. Cancel one save, then save successfully and reopen the result.
3. Repeat with a scan and a live approved model. Confirm the destination, request count, usable structured response and human review. Compare the saved DOCX with the reviewed result. A qualified reviewer records any unexpected clinical output. No patient data is used.
4. Start a second case. Confirm no carryover. Disconnect during scoring, cancel, retry, then close during processing. Confirm no stale result, duplicate request, partial file or orphan job. Check original file hashes and sanitized logs.
5. Disable CTAS, reject a permission-expanding update, install a valid update, simulate a failed update and verify rollback. Uninstall, restart and confirm the calculator, DocForge skills, settings and ordinary document editing still work.
6. Give a developer only the SDK and template. Have them build a new unit converter, package it and install it on the clean machine without modifying DocForge. Check 1 inch equals 25.4 mm. Record any undocumented steps.

**Release gate** — all applicable rows pass on the candidate, all earlier suites are green, no unexplained data transfer or cross-app access occurs, and outstanding scope is documented. Report each platform, package type and provider separately. A skipped live test blocks a claim of live functionality. Real clinical use requires separate clinical, data-handling and access-control review.

## Regression commands

Run from the agreed DocForge checkout using the pinned environment in [DEVELOPERS.md](DEVELOPERS.md).

```powershell
python -X utf8 work/check.py
Set-Location app/docforge
npm ci
npm run build
npm run test:ui
Set-Location src-tauri
cargo test --release --locked --lib
```

The existing Edge smoke test mocks Tauri. Add native integration coverage and packaged acceptance runs separately. For the original CTAS checkout, use npm ci and npm test after reviewing the source and dependency scripts. Keep test evidence outside app packages. Record pass, fail or pending for each case with expected and actual results, reviewer, date and artifact digest.
