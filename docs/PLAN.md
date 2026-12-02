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

## Phase 2 (in progress) — OpenCode skill shell
- `app/skill/forge/SKILL.md` written (frontmatter, non-negotiable rules, tool table, workflows, bootstrap contract, Arabic user-facing rules)
- TODO: installation instructions into OpenCode form, packaging, smoke test in a real OpenCode session

- `forge/` python package in D:/DocForge/core
  - unified tool façade: `read / search / outline / patch / build / validate / manifest` over vendored engines
  - Central UTF-8 / encoding handling for Windows
  - Reviewer/QA: validate roundtrip, produce manifest JSON + Arabic summary
  - style-profile read/apply (best-effort from docx sectPr/styles; pptx theme)
- Exit gate: any CLI call chain "read → patch → validate → manifest" passes on the 3 fixture types + Arabic

## Phase 2 — OpenCode skill shell (SKILL.md + vendored CLIs) — see status above
## Phase 3 — Tauri GUI shell + signing/stamp module (behind confirm prompt)
## Phase 4 — Bootstrap engine (style + glossary + template extraction, "جاهز" ready flag)
## Phase 5 — Tests, packaging, Arabic samples

## Open questions / TODO
- User sample docs folder (Phase 4) — pending
- Groq key needed for LLM-verb tests (Phase 1 optional, Phase 3 proper) — request at build time only
