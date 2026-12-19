# Project PLAN (living document) — D:/DocForge

Status: Phase 0 COMPLETE (2026-…) → Phase 1 starting
Product: Arabic end-to-end AI document toolkit. Two shells (OpenCode skill + Tauri GUI app), one Python core, vendored engines.

## Locked decisions
| Decision | Value |
|---|---|
| Skill shell platform | OpenCode |
| App shell | Tauri (Rust + web frontend, RTL-first) + Python sidecar (loopback IPC) |
| Language/UI | Arabic, end-to-end |
| Sellable | Yes; no DRM now or ever |
| Formats | docx, xlsx, pptx, pdf (+ md/txt/csv) |
| Bootstrap input | MS Office + PDF corpora of one org/office |
| Signing/stamping | Optional module, always behind user confirmation prompt |
| Licensing | No locking; prefer permissive-licensed vendors |

## Vendor verdicts (Phase 0)
| Repo | License | Verdict |
|---|---|---|
| CocoaRoF/edit2docs | Apache-2.0 | ✅ VENDOR — edit engine (set_doc_text deterministic edits, byte-identical untouched parts, analyze_doc outline, doc_guide) + LLM verbs (BYOK) |
| mickzijdel/readoc | MIT | ✅ VENDOR — read/search layer (readoc, readir search w/ Sheet!Cell locations, editdoc). CLIs are PEP723 scripts; dep deps: python-docx/openpyxl/pymupdf only. Note: Windows needs PYTHONIOENCODING=utf-8 (cp1256 console) |
| PasinduSuraweera/altr-oss | MIT | ✅ VENDOR — reference for BYOK/Groq validation+error-feedback loop; parts for Phase 1/3 |
| alisonaquinas/llm-doc-skills | NONE | Reference only — no vendoring |

## Phase 0 results (all gates passed)
- Sample fixture: Arabic-RTL docx (bidi/rtl runs, header/footer, table), xlsx (rightToLeft sheet), pptx — in `work/phase0/out/`
- Round-trip read: readoc read/search docx+xlsx — Arabic clean, cell-level search works
- Surgical edit: readoc editdoc exact-match Arabic replace ✓; edit2docs set_doc_text table cell replace ✓ (with old_text stale-guard)
- Byte-identical preservation: docx edit changed ONLY word/document.xml (19 parts, 18 identical); pptx edit changed ONLY ppt/slides/slide1.xml
- RTL survival: w:bidi/w:rtl counts identical before/after edits in docx
- pptx addresses (slide/shape_id/para) work for Arabic deck edits
- Env gotcha: readon CLIs are PEP723 scripts; run with venv python directly. Windows console encoding must force UTF-8 in our wrapper (core must do this centrally)

## Phase 1 COMPLETE — Core engine (v0.1.0)
- `core/forge`: unified facade `read/search/search_folder/outline/patch/validate/manifest` + CLI (`-m forge.cli`)
- patch auto-mode routes address edits -> edit2docs, text edits -> editdoc; stale guards enforced
- validate: parse-back (pptx falls back to edit2docs analyze), byte-preservence, missing parts, RTL counters
- manifest: file list + Arabic summary ('تم إنشاء N ملف في المجلد: X')
- Gate: D:/DocForge/work/phase1_gate.py — 11/11 PASS on Arabic fixtures (all 3 formats)
- Env gotchas discovered: Windows cp1256 console needs PYTHONIOENCODING/PYTHONUTF8 (handled centrally in forge._io); readoc has no pptx reader (validate falls back); Git-Bash /d/ paths need conversion for Python
- Git: repo initialized, remote origin https://github.com/a7isss/Documents-master.git, Phase0+1 pushed

## Phase 2 COMPLETE — OpenCode skill shell
- OpenCode native layout confirmed: `.opencode/skills/forge/SKILL.md` (project) + installed globally at `~/.config/opencode/skills/forge/` (OpenCode 1.19.4 present on this machine)
- Core made self-contained: readoc scripts vendored into `core/forge/_vendor/readoc/` (no READOC_DIR dependency anymore)
- Smoke test passed: outline -> guarded patch -> validate (byte_preserved + rtl_preserved + opens_cleanly) -> manifest, all green through the CLI the skill teaches

## Phase 3 (in progress) — Tauri GUI shell + stamp/sign module
- Scaffolded `app/docforge` (create-tauri-app, Tauri 2, vanilla-ts, identifier com.docforge.app)
- Arabic RTL UI: index.html (dir=rtl, Arabic copy), styles.css (RTL-first design), main.ts (folder pickers, task select, BYO API key field, output path always shown)
- Rust bridge `lib.rs`: pick_folder (dialog plugin), run_job sidecar dispatch into `forge.cli` (env: PYTHONIOENCODING/PYTHONUTF8/FORGE_CORE), manifest folder path returned to UI; stamp task emits confirm-gate event (never stamps without user confirmation)
- `core/forge/stamp.py`: PDF text/image stamping, new-file-only, position map, optional Arabic TTF via FORGE_ARABIC_FONT env (pymupdf)
- Phase 3 build SUCCEEDED (2026-12-04): freed target cache (D: 1.9G->3.8G free), version-matched @tauri-apps/api ~2.11 and plugin-opener ~2.5.5 to the Rust crates, then `npm run tauri build` produced:
  - `target/release/bundle/msi/docforge_0.1.0_x64_en-US.msi` (2.02 MiB)
  - `target/release/bundle/nsis/docforge_0.1.0_x64-setup.exe` (1.35 MiB)
- D: free space after build: 11 GB (build temp freed + vhdx compact side-effects). Blocker resolved.
- Remaining Phase 3 polish: launch the exe once for a visual RTL check, wire stamp preview confirm dialog fully in UI
- Capabilities fixed: removed invalid event:default, added dialog:default

- `forge/` python package in D:/DocForge/core
  - unified tool façade: `read / search / outline / patch / build / validate / manifest` over vendored engines
  - Central UTF-8 / encoding handling for Windows
  - Reviewer/QA: validate roundtrip, produce manifest JSON + Arabic summary
  - style-profile read/apply (best-effort from docx sectPr/styles; pptx theme)
- Exit gate: any CLI call chain "read → patch → validate → manifest" passes on the 3 fixture types + Arabic

## Phase 2 — OpenCode skill shell (SKILL.md + vendored CLIs) — see status above
## Phase 3 — Tauri GUI shell + signing/stamp module (behind confirm prompt)
## Phase 4 — Bootstrap engine (style + glossary + template extraction, "جاهز" ready flag)
## Phase 4.5 COMPLETE — multi-agent pipeline + review round
- `forge/agents.py`: OpenAI-compatible client (Groq-first, retry/backoff honoring retry-after, Arabic error messages) + tool registry (7 tools, Arabic descriptions) + 3 roles: المخطط (read-only), الكاتب (patch/validate), المراجع (validate/manifest)
- Pipeline: planner → writer → reviewer with up to 2 REAL correction rounds (reviewer requests via «تصحيح مطلوب»); reviewer receives writer history; Arabic summary conditional on ok (no false success)
- Gate: `work/phase_agents_gate.py` 12/12 PASS (offline scripted LLM — loop mechanics proven; real-Groq test pending key)
- patch_oxml redesigned: in-place with QA gate — temp copy → QA (parts + RTL) → promote only on pass; stale/no-op → Arabic error; no tmp orphans; PermissionError → «أغلق الملف» message
- REVIEW ROUND (independent agent): 20 findings, verdict NOT SHIP-READY → 3 blockers + 7 majors FIXED:
  1 ✅ real stamp confirm gate (Rust native dialog, UI asks before anything runs)
  2 ✅ GUI now dispatches the real agent pipeline (spec temp-file, wiped after)
  3 ✅ in-place patch no longer voids validate (QA inside patch, pre-promote)
  4 ✅ replace only on success + orphan cleanup
  5-6 ✅ correction loop + reviewer history
  7-9 ✅ retries, exception guard, requests dep
  10 ✅ settings drive the pipeline (active provider base/model/key → env FORGE_API_KEY, never argv)
  13 ✅ no os.chdir, spec validation with Arabic errors
  17 ✅ SKILL.md refreshed (bootstrap command, agent command, in-place semantics)
  18 ✅ Arabic plural grammar (١١ ملفًا)
  DEFERRED (open): 11 bundled Python runtime (Phase 5 packaging), 12 plaintext settings (documented), 14 CSP/innerHTML hardening, 15 fine (marker added), 19 emoji RTL polish, 20 partial (PermissionError handled)
- Installer rebuilt: `الكاتب_0.1.0_x64-setup.exe` (1.34 MiB) — includes settings page + agent dispatch
- Note: gate fixtures are now copied/edited via explicit --out (in-place default caught a test-harness bug — proof the new semantics work)

## BLOCKERS
- None. Disk blocker resolved (D: has ~11 GB free after cache cleanup + build).

## Open questions / TODO
- User sample docs folder (Phase 4) — pending
- Groq key needed for LLM-verb tests (Phase 1 optional, Phase 3 proper) — request at build time only

## UX overhaul (post-review, user feedback) — 2026-12
- WORK SCREEN was a bare form shown every launch — unacceptable. Redesigned as an agent workspace:
  - Sessions sidebar (الجلسات السابقة): last 100 jobs with task, date, status; click to review outputs; «مهمة جديدة» resets
  - Transcript pane: pipeline narration (المخطط/الكاتب/المراجع steps) + manifest with the output folder highlighted
  - Hero-style task description box as the primary input
- First-run onboarding modal (أهلًا بك في الكاتب): prompts for API key → jumps to Settings; marked onboarded once key saved (or skipped)
- API key REMOVED from work screen — providers/keys live in Settings only (professional flow)
- Fixes found during visual verification: [hidden] CSS guard (empty settings pane was rendering beside work area), stale tab listener crash on startup
- Installer: الكاتب_0.1.0_x64-setup.exe (138 MB, bundled Python, zero prerequisites) — rebuilt & pushed

## DELIVERY — SHIP verdict (2026-12-17)
- Review round 1: NO-SHIP (2 blockers + 6 majors) → all fixed
- Review round 2: NO-SHIP (stale bundled runtime caught; 4 findings) → all fixed
- Review round 3: **SHIP** — all round-2 blockers verified fixed by execution; gates green (11/11, 12/12, 9/9); bundled runtime passes read/capture/stamp self-tests with zero env injection; Arabic stamping produces shaped RTL glyphs; server-side stamp gate in lib.rs
- Round-3 polish applied: cli stdout reconfigure (cp1256 belt-and-braces), dead confirm_stamp command removed
- Final artifact: الكاتب_0.1.0_x64-setup.exe (139 MB, NSIS, bundled Python 3.12.8 + all engines + Amiri)
- Disclosed deferrals: live agent-step streaming in GUI, A2A protocol, plain-JSON local key storage, bootstrap tuning on real corpus

## Release 0.1.1 (2026-12-19)
- Review bugs 1–5 fixed (structured reviewer verdict, folder stamping, agents edit copies in the output folder, workspace path confinement, async commands + live `forge-progress` events); gates: phase1, agents (extended), forms, stamp — all PASS
- Runtime deps pinned: `app/docforge/scripts/constraints.txt` (frozen from the 0.1.0 runtime); bundler paths made repo-relative; self-test builds its own fixture
- `THIRD_PARTY_NOTICES.txt` generated by the bundler and shipped as a bundle resource; Amiri OFL + readoc MIT licences vendored
- "Create new document" disabled in the UI (no create tool yet)
- OPEN before selling: AGPL components in the runtime — pymupdf (+ pymupdf4llm/pymupdf_layout, Artifex), EbookLib, pyhwp (via edit2docs). Needs a licensing decision (AGPL compliance or commercial licence / dependency removal)
- OPEN: installer unsigned (SmartScreen), no auto-updater, API key stored in plain JSON

## 0.1.2 — bundled Agent Skills + provider setup
- 8 skills in `core/forge/skills/` (6 vendored MIT/Apache, pinned commits; 2 written for الكاتب: xlsx-rtl, hijri-dates), one registry with roles/formats/triggers/contracts/budgets
- Progressive loading: skill index always in the role prompt; matching contracts auto-injected (max 3, ≤700 chars); full SKILL.md/references on demand via the `skill` tool
- New agent tools: `skill`, `rtl_audit` (read-only), `rtl_repair` (QA-gated, workspace-only), `hijri` (Umm al-Qura, offline)
- Vendored DOCX repair drops namespace declarations referenced by mc:Ignorable (Word "unreadable content"); `forge/rtl.py` re-registers original prefixes and restores dropped declarations before the QA gate. Worth reporting upstream.
- Agents now get the current date (Gregorian + Hijri), weekday, local time and UTC offset from the PC clock in every role prompt (`now_context()`)
- Gate: `work/phase_skills_gate.py`
- Provider setup: 12-provider catalog in the owner's order (Groq default, DeepSeek, Qwen, then Western providers; 6 free to start), key page links, Arabic «؟» guides, automatic key check + model choice (`forge.cli models`: list → rank by provider preference → tool-call probe → fall back); 0.1.1 settings migrate. Gate: `work/phase_providers_gate.py` (offline fake server). Live-tested on Groq (openai/gpt-oss-120b, free tier 8K TPM): key check + full planner→writer→reviewer edit approved; fixes from that run listed in RELEASE-NOTES-0.1.2. Other providers not live-tested.
