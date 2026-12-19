---
name: forge
description: Read, search, inspect, surgically edit, validate, and produce Arabic/English MS Office documents (docx, xlsx, pptx) and PDFs. Use when the user asks to create, edit, fix, review, or restyle documents from templates; when working with RTL/Arabic document content; or when asked to extract house styles, glossaries, and templates from a folder of existing files. Ensures untouched document parts stay byte-identical after edits and always reports the output folder path in the final answer.
---

# Document Forge (forge)

You are operating on real Office documents (OOXML). Follow these rules exactly.

## Non-negotiable rules

1. **NEVER rewrite a whole document to change one piece of text.** Always use the
   surgical patch tools. Regenerate `word/document.xml` content only if patch verbs
   genuinely cannot express the edit.
2. **Read before edit.** Run `outline` (or `read`) on the target first; take edit
   addresses (para / table / row / col / slide / shape_id / sheet / cell) from the
   outline, never guessed.
3. **Guard edits.** When the edit replaces existing text, include `old_text` (docx)
   or `old_value` (xlsx) so a stale edit fails loudly instead of corrupting.
4. **Validate after every edit.** Run `validate original edited` and only deliver the
   output if `ok: true` (opens cleanly, untouched parts byte-identical, RTL markers
   preserved). If validation fails, do not deliver the file; retry with corrected
   parameters or report the failure.
5. **Always end with the output folder path.** Use `manifest` and put the folder path
   and the produced files in your final message, e.g.:
   'تم إنشاء الملفات في المجلد: D:\\Output\\Fix' followed by the file list.

## Setup (first use in a session)

```bash
set FORGE_PY=<path to the venv python that has edit2docs + python-docx + openpyxl Installed>
set READOC_DIR=<path to the readoc repository bin/ folder>
set PATH=%PATH%;<forge package dir>
```
All commands use: `%FORGE_PY% -m forge.cli ...` (forge must be importable; PYTHONPATH
can point at the core folder). The CLI already forces UTF-8 internally on Windows.

When editing Arabic content, the CLI and all engines handle bidi/rtl automatically —
never "fix" Arabic strings, never reorder them, and keep them in logical order.

## Tool reference (`py -m forge.cli <cmd>`)

| Command | Use | Notes |
|---|---|---|
| `read <files...>` | plain-text read of docx/xlsx/xlsm/pdf | no truncation |
| `search <file> <query>` | grep inside one doc | hits show addresses |
| `search_folder <folder> <query>` | grep a whole folder | Sheet!Cell locations |
| `outline <docx/xx/pptx>` | addressable outline + charts | run first, deterministic |
| `patch <file> <spec.json> --out out.ext` | surgical edits | spec = JSON list; mode auto |
| `validate <orig> <edited>` | post-edit QA | deliver only if ok:true |
| `manifest <folder> <files...>` | final output manifest | include in your final message |

Patch spec shapes (auto mode detects backend by keys):

- docx (address): `[{"action":"replace","table":0,"row":1,"col":1,"new_text":"٥١٠,٠٠٠ ريال","old_text":"٤٥٠,٠٠٠ ريال"}]`
- docx (text): `[{"old_string":"بنسبة 12%","new_string":"بنسبة 17.4%"}]` (unique match or `replace_all`)
- xlsx (address): `[{"action":"set_cell","sheet":"الميزانية","cell":"B2","value":165000,"old_value":150000}]`
  - also `append_rows`, `add_sheet`
- pptx (address): `[{"slide":0,"shape_id":3,"para":0,"new_text":"..."}]` (tables allow row/col)
- docx paragraphs: `{"action":"insert_after","para":i,"markdown":"..."}` / `{"action":"delete","para":i}`

## Workflow

**Creating a document** (from template when templates exist):
1. Check available templates (house template folder of the workspace).
2. `outline` the template to learn its structure/addresses.
3. Fill content with `patch` (address mode), then `validate`, then `manifest`.

**Editing a document**: outline → guarded patch → validate → manifest.

**Searching**: use `search`/`search_folder` before reading whole files.

**Bootstrap (extract from a folder of sample files):** run `py -m forge.cli bootstrap <folder> <out>`
— it extracts the style profile, glossary, and template shells, validates them, and returns
`ready: true` with the Arabic message «الإعداد اكتمل — جاهز للاستخدام». Review `style.json`
and `glossary.json` with the user before generation; treat them as binding conventions.

**Multi-agent pipeline (GUI parity):** `forge.cli agent <spec.json>` runs
المخطط → الكاتب → المراجع with bounded correction rounds. Spec: `{task, workdir, base_url, model, source}`;
with `source`, the source folder is copied into `workdir` first and the agents edit only those
copies (source == workdir is refused). Agent tools cannot touch paths outside `workdir`. The reviewer
decides with a `verdict` tool call (approved true/false + notes), not a phrase.
The API key is read from the `FORGE_API_KEY` environment variable — never put keys in the spec file.

**Stamping:** `forge.cli stamp <file.pdf|folder> --text … [--out file|folder]` — a folder stamps every
PDF in it into `--out` as `<name>_stamped.pdf`. Always confirm with the user before stamping.

**Bundled Arabic skills (auto-loaded by the in-app agents):** `forge.cli skills` lists them; `forge.cli skill <name> [reference.md]`
prints one. Load the matching skill before working on that kind of file:
`arabic-rtl-fixer` (any Arabic docx/pptx), `arabic-rtl-docs` (Word alignment/tables/lists/fonts), `arabic-word-production`
(creating/repairing Word files), `arabic-writing` (any Arabic prose), `xlsx-rtl` (Arabic Excel), `hijri-dates` (any Hijri or dual date),
`numbers-dates-check` (reviewing numbers, amounts, dates), `translation-review-ar-en` (Arabic↔English).

**Provider key check:** `FORGE_API_KEY=… forge.cli models --base-url <url>` tests a key and picks a tool-calling model.

**RTL and dates tools:** `forge.cli rtl_audit <file.docx|pptx>` (read-only), `forge.cli rtl_repair <file>` (in place, QA-gated,
never changes the text), `forge.cli hijri <YYYY-MM-DD> [--to gregorian]` — never convert Hijri dates from memory.

**In-place patching:** `patch` without `--out` now edits the file in place after an
internal QA gate (all package parts preserved, RTL markers intact). Pass `--out` when the
user wants a separate output file. Never patch a file that is open in Word/Excel.

Speak to the user in Arabic. Keep technical identifiers (paths, addresses, JSON)
as-is.
