# Al-Katib 0.1.4 · Product and engineering review

**Historical baseline.** Findings and source locations below refer to the pre-implementation revision. See [developer checks](DEVELOPERS.md#run-the-gates) for current acceptance tests.

Reviewed commit `4f04a57d` on Windows. **Keep this build in supervised testing with synthetic documents.** The first public promise worth making is that a person can select an Arabic Office document, request a precise change, see exactly what changed and take away a verified copy. The current build can choose a stale document and can announce success without producing a file.

## What to keep

Keep Tauri, the Python document engine, Arabic-first prompts, role-specific tools, guarded edits, and native confirmation for PDF stamping. The strongest evidence is the working combination of Arabic fixtures, addressed edits across Word, Excel and PowerPoint, and checks on the saved files. That is the basis for a useful specialist product. Defer more providers, specialized skills and additional agent roles until the basic workflow is dependable.

I used [Cowork's documented user controls](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork) as a product comparison for visible plans, progress and steering. For reliability, [Anthropic's agent evaluation guidance](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) distinguishes what the agent said from the outcome in the environment. These are reference points. The release criteria below are recommendations for this product.

## Release blockers in order

### 1. A new task can operate on the previous customer's document

**Reproduced.** In a temporary directory I created two valid Word documents named `report.docx` with different contents in folders A and B, plus a file unique to A. I ran A, then prepared B against the same output directory. B copied zero files. The working report still contained A's text and the listing included A's extra filename.

[The desktop bridge](../app/docforge/src-tauri/src/lib.rs#L204) uses the selected save folder as the working directory. [Workspace preparation](../core/forge/agents.py#L52) keeps existing names, and [each role](../core/forge/agents.py#L355) receives a listing. This can put unrelated filenames in a provider request. The reproduction used a local scripted client and did not transmit documents. [New task](../app/docforge/src/main.ts#L259) clears the transcript but retains the input selection, which is hidden under options.

Give each new task a fresh working directory and an explicit list of selected files. Keep the save destination separate. Copy only the selection, exclude previous outputs, and publish verified copies under unique names. Reuse prior versions only through an explicit continuation. Show the current selection beside Send with a Remove action. Keep reusable organization profiles separate and opt in per task.

**Pass when** A then B, a rerun after changing the original, and a fresh task with no selection all use exactly the intended inputs. Inspect the scripted provider's captured messages as well as file contents. Earlier outputs and sources must remain unchanged.

### 2. The green check can mean nothing happened

**Reproduced.** For the request “عدّل التقرير إلى 91%”, a scripted client returned “مقبول” without tool calls. [The pipeline](../core/forge/agents.py#L522) returned `ok=True`, `approved=True` and an empty file list. Separately, [the verdict tool](../core/forge/agents.py#L141) recorded the string `"false"` as true through Python truthiness. The current [agent gate](../work/phase_agents_gate.py#L79) expects a correction round to pass on approval without requiring validation in that round.

Define the expected result before dispatch. An answer needs text. An edit needs an actual changed file or a distinct “already matches” result backed by a read. Require a real boolean verdict, successful checks on the final version of every deliverable, and a complete manifest before publishing. Prose can explain a decision. It should never authorize delivery. Preserve failed drafts separately and explain what the user can retry.

[Validation](../core/forge/engine.py#L171) calls a file byte-preserved when no original ZIP member is missing. That alone says nothing about unintended changes to existing members. Missing parts also do not directly fail `ok`. Track expected changes per operation, check unrelated parts and verify the target value by reading it back. Distinguish intentional RTL repair from accidental direction changes.

**Pass when** no tool call, malformed approval, missing output, failed validation, an unexpected change elsewhere, and an edit after the last validation each prevent a green result. Include a successful edit and an answer-only request as positive controls.

### 3. First use promises an unavailable action

[Onboarding and the default mode](../app/docforge/index.html#L55) offer creation while the dedicated option is disabled. [The empty workspace prompt](../core/forge/agents.py#L358) directs the model to create files, but the writer has no general Office creation tool. The README correctly describes creation as upcoming.

Until creation works end to end, offer **تعديل ملف** and **سؤال عن مستند** alongside the existing offline actions. A request to create something can offer a clearly labeled text draft. For an edit without a file, open the picker before making a model call. Make single-file selection the primary action and folder selection available for batches.

**Pass when** a first-time user can locate a file, understand where its contents will be processed and open the result without finding a hidden setting or copying a path.

## The next user experience

For “غيّر نسبة الإنجاز إلى ٩١٪”, the screen should answer four questions.

1. **Which file?** Show the selected filename, a removable selection, the provider, and where the copy will go. Explain in Arabic when document text will leave the device. If two tables match, ask which table.
2. **What is happening?** Show one line of intent, then reading, editing and checking. Retain the steps in an expandable activity log. Add Stop, backed by cancellation of the running job and retries. A stopped job must never publish.
3. **What changed?** Show the document, page or table location, old and new values, and the checks performed. Offer **فتح النسخة** and **فتح المجلد**. For mixed Arabic and Latin content isolate filenames, dates and numbers visually and confirm reading order with keyboard and screen reader tests.
4. **Can I continue?** “واجعلها ٩٣٪” should target the last verified copy in this task. Today [history](../app/docforge/src/main.ts#L56) appends a summary and [dispatch](../app/docforge/src/main.ts#L166) sends the latest request. Store a task ID, selected file versions, accepted changes and unresolved questions. Reopening should restore that task. New task should start empty.

## Engineering priorities after the blockers

- **Privacy and distribution.** [Settings](../app/docforge/src/settings.ts#L65) serialize provider keys with ordinary preferences and [Rust](../app/docforge/src-tauri/src/settings.rs#L12) writes the JSON. Move keys behind a native interface using [Windows user-scoped data protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata), migrate existing settings, and verify migration before removing legacy values. Provide history deletion and explain what remains on disk. Sign the installer before broad distribution. The README currently instructs users to bypass a publisher warning.
- **Cost and responsiveness.** Measure elapsed time, calls, tokens and correction rounds per task. Compare the three-role pipeline with a shorter path for a single unambiguous edit using the same outcome tests. Keep independent file checks in both. Put a job-level time and cost limit around retries.
- **Repeatable delivery.** Repair [the skills gate](../work/phase_skills_gate.py#L15). It assumes eight registered skills and a repository field on every source. There are eleven entries including a custom source. Test enabled defaults separately from inventory and check provenance according to source type. Resolve paths from the checkout, generate missing phase-zero fixtures, use temporary outputs and run all gates on a clean Windows runner.

## Decision for the next release

Start with the two reproduced failures as automated acceptance tests. Fix workspace ownership first, then enforce completion in Python and pass typed outcomes through Rust to the UI. Build the file picker and result card against those outcomes. This sequence avoids polishing a success state that users cannot trust.

Before widening the pilot, run a small benchmark with synthetic Arabic and bilingual documents. Include duplicate names, an ambiguous percentage, a spreadsheet with formulas, a slide with mixed direction, a cancelled stamp, a provider timeout and a follow-up edit. Repeat each model-dependent task across the supported default configurations. Record actual task completion, wrong-file edits, false successes, time and cost. Require zero wrong-file edits, altered originals and false successes in the suite. Report sample sizes and failures alongside rates. Observe five first-time users attempting the same edit without coaching and record where they need help.

## Verification scope

The Rust desktop bridge passed `cargo check --locked --offline`.

Run the [offline reproduction](../work/review_outcomes.py) from the repository root with `work\venv\Scripts\python.exe -I -X utf8 work\review_outcomes.py`. It creates temporary DOCX files and runs both jobs with a scripted client. All five initial assertions failed on the reviewed revision. The current regression test also checks that failed copies stay unpublished. If workspace allocation moves to the desktop bridge, move the two-job test to that boundary.

I ran the six Python gate scripts with temporary output paths and copies of phase-zero fixtures. Document operations (11 checks), agents (28), forms (9), providers (38) and stamping (7) passed. Skills stopped at line 20 with `KeyError: 'repo'`. The frontend production build passed. These checks used local fixtures, scripted clients and a loopback provider. They establish no live-model success rate. I did not test a packaged installer, visually inspect rendered Office output, or conduct user or accessibility testing.
