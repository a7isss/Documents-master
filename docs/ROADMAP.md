# الكاتب | DocForge roadmap from 0.2.0 to 1.0

**Proposed direction** · A free desktop coworker for document work, designed around Arabic and bilingual offices.

Give people a folder of work they can hand off. Let them see what will happen, interrupt it, check the result, and repeat it next month. The first measure of value is whether somebody can finish useful work on a normal Windows PC without buying a subscription.

> اختر ملفاتك، حدّد المطلوب، وراجع ما تغيّر. احتفظ بأصولك وكرّر المهمة وقتما تشاء.

This is the forward plan for the desktop product. The [original engineering plan](PLAN.md) records earlier decisions. The [0.2.0 release notes](RELEASE-NOTES-0.2.0.md) describe the shipped baseline. All milestones below are proposals. Existing work counts once it passes the relevant checks in a packaged build.

## What free means

| How someone starts | What they can finish | Cost and privacy boundary |
| --- | --- | --- |
| **Open الكاتب and skip setup** | Search selected files, run supported exact edits, inspect Arabic formatting, compare results, export and repeat saved workflows | No Kateb account, key, subscription, usage quota or model download. These operations work offline. |
| **Connect an optional local model** | Describe tasks conversationally, ask questions with source references, draft and summarize on compatible hardware | No per-call provider bill. Show download size, memory needs and measured performance before setup. Keep the basic tools available on smaller machines. |
| **Use an existing provider** | Delegate language-heavy work to the user's chosen model using the same file controls and review process | Display the destination and data scope. Provider accounts, prices, limits and terms can change. Never silently switch to a paid or remote model. |

The free product must survive the loss of every third-party free tier. Keep document safety, verification, version history, Arabic repair and reusable workflows available to everyone. Treat “free Claude Cowork” as an internal comparison for ease of delegation. Public claims should name the tasks people can actually complete and the hardware used.

## The workflow we are building toward

A branch manager receives a monthly Excel budget, Word report and PowerPoint deck. She selects those three files and asks in Arabic which numbers disagree. الكاتب shows each conflicting value with its cell, paragraph or slide. She chooses the authoritative source, previews the proposed changes, and approves copies. Next month she runs the saved workflow against fresh files. If a sheet is renamed or the source is ambiguous, the task pauses for her decision.

Every phase below delivers a useful part of that workflow. **Finish one phase, test the packaged result, record a ship or hold decision, then start the next.** Version numbers communicate sequence, not calendar commitments.

| Order | Milestone | What the user gains | Decisive check |
| --- | --- | --- | --- |
| 1 | 0.2.1 · Reliable delivery | The right file and an honest result | No cross-task leakage or false success |
| 2 | 0.3 · Free first task | A finished edit without signup | Fresh install, network off, real Office copy |
| 3 | 0.4 · Delegated tasks | One request across selected files | Scope, progress, stop and resume work |
| 4 | 0.5 · Local AI | Natural-language help without a paid plan | Local model completes a grounded task offline |
| 5 | 0.6 · Review changes | Inspect what changed before accepting | Rejected changes stay out of the output |
| 6 | 0.7 · Arabic Document Doctor | Diagnose and repair RTL problems locally | Fewer defects without layout regressions |
| 7 | 0.8 · Cross-document checks | Reconcile Word, Excel and PowerPoint | Every conflict has evidence |
| 8 | 0.9 · Recurring work | Reuse templates, workflows and add-ins | Next month's run contains only current data |
| 9 | 1.0 · Public readiness | A dependable daily desktop tool | Independent users finish real tasks faster |

## Phase 1 · 0.2.1 · Make delivery dependable

**Why first.** In the published 0.2.0 engine, a shared output folder could carry an earlier document into a new task. An approving reviewer could produce a success message without any edit. The working preview passed six regression checks covering these problems and 238 offline checks overall. A separate scripted test still got the preview to save 19 when the user requested 91 in three of four Arabic phrasings. These probes simulate model errors. They do not estimate how often a live model makes them.

1. Review and integrate the existing preview changes in small commits. Start with task isolation, then publication checks, then the UI. Keep active work by other contributors separate.
2. Give each task a private workspace, explicit input list and unique output version. Treat previous versions and organization profiles as opt-in inputs. Limit provider context to the selected task.
3. Capture explicit targets and values from the request before editing. Normalize Arabic digits, punctuation and routine polite phrasing. Check model proposals against those constraints. If a material target is ambiguous, ask one focused question. Never infer a financial correction from reviewer approval alone.
4. Reopen saved files, check the actual differences, compare source hashes and verify formulas and untouched content. Publish only after validation. Distinguish edited, already correct, waiting for clarification, stopped and failed. Tell the user exactly which checks ran.

**Release test.** Run folders A and B with identically named reports and a file visible only in A. Inspect B's prompts, working files and outputs. Simulate approval without editing, a verdict containing the string `"false"`, cancellation and a changed source. Require zero leaks, overwritten originals, invalid approvals or failed copies in the delivery folder.

For the numeric regression, use a workbook with B2 equal to 80 and C2 equal to `=B2*2`. For each request below, simulate a writer returning 91 and then 19 with the reviewer approving both. Reopen each delivered workbook. All four correct cases must produce 91. All four incorrect proposals must be rejected or corrected before delivery. Preserve C2 and the original bytes in every case.

- عدّل B2 إلى 91
- من فضلك عدّل B2 إلى 91
- عدّل B2 إلى 91.
- عدّل قيمة الخلية B2 إلى 91 مع الحفاظ على المعادلات

Repeat with Arabic-Indic digits, negative numbers, percentages, decimals and conflicting targets. Put the probe in the versioned acceptance suite. Until this gate passes, keep the published build out of sensitive multi-client workflows.

## Phase 2 · 0.3 · Deliver value in the first five minutes

1. Open directly into a workspace with **Choose files**, **Try sample files** and **Open recent task**. Make provider setup optional. Show which actions run locally before the user starts.
2. Offer local search, exact text replacement, numeric cell edits and a basic RTL scan. Use simple fields as well as recognized commands. Share the phase 1 checks across both entry points.
3. For clear instructions, execute locally with zero model calls. If a task needs language reasoning, preserve the selection and offer a local form, a local model or the user's provider. Explain what each option can do.

**Release test.** On a clean Windows profile with networking disabled, complete a Word replacement, an Excel change and an RTL scan. Open the resulting files in Office. Measure first launch, time to first saved result and outbound requests. Aim for at least four of five first-time users completing one task within five minutes without guidance. Require zero provider calls and no setup wall.

## Phase 3 · 0.4 · Make a folder of work delegable

1. Show the selected files, exclusions and output location beside the request. Start with small, explicitly selected batches. Let users exclude files and see unsupported formats before processing.
2. Turn requests into a short editable plan with file names, actions and expected outputs. Give routine local operations a direct path. Pause for ambiguous targets, changes in scope or sending content to a new destination.
3. Show progress by file, completed steps, blockers and a working Stop button. Save task state locally. Resume from the last verified step only after rechecking source versions. Let users clear history while retaining exported documents.

**Release test.** Run one request over a report, workbook and deck. Include a locked file, cancel during the second step, restart the app, modify one input and resume. Require accurate status for every file, no repeated edits, no silent partial success and no changes outside the selection. Repeat with the network disconnected during a provider call.

## Phase 4 · 0.5 · Make conversational help affordable

1. Support one documented local inference runtime first. Check availability, model size, license and device requirements. Avoid bundling large model weights with the desktop installer.
2. Route deterministic requests locally, simple language tasks to one model call when possible, and complex requests to planning or review when needed. Keep file verification independent of the chosen model.
3. Support questions with clickable source locations, summaries and follow-ups within the same task. Show elapsed time, provider, calls and usage. Cap retries and give users a useful recovery path when quotas run out.

**Release test.** Compare a CPU-only office laptop and a higher-memory machine. Record hardware, model, cold start, peak memory, latency and task accuracy. After setup, disconnect networking and ask a question about a selected file in Arabic. Require a correct source reference, a useful follow-up and no cross-task context. Test missing models and exhausted cloud quotas. No automatic cloud fallback.

## Phase 5 · 0.6 · Give users control over changes

1. Build a common change record containing file, location, before, after, reason and verification status. Show Word paragraphs and tables, Excel cells and formulas, and PowerPoint slides.
2. Let users approve or reject individual changes and export a separate version. Revalidate the accepted set. Keep dependent edits together when accepting only one would break consistency.
3. Add rendered before-and-after previews where a renderer is available. Clearly label checks limited to text and structure. Evaluate native Word revisions after the basic comparison works reliably.

**Release test.** Propose ten changes, reject three and compare the saved files with the seven accepted changes. Confirm reopening, version recovery and original hashes. Include an overflowing slide and a shifted table. Structural checks alone must never produce a claim of visual fidelity.

## Phase 6 · 0.7 · Arabic Document Doctor

1. Turn existing RTL inspection into an offline report with navigable locations. Cover paragraph direction, right-side bullets, mixed Arabic and English, dates, percentages, table direction and complex-script fonts.
2. Separate mechanical repairs from editorial choices. Offer selected fixes, explain uncertain findings and compare the result with the original. Retain intentional English sections and organization-specific conventions.
3. Track known defects before and after repair. Show remaining issues explicitly. Include templates with logos, headers, footers, stamps and bilingual tables.

**Release test.** Use a reviewed corpus with known defects and intentionally correct examples. Require no changed numbers, missing images or new severe layout defects. Target at least 98% of supported RTL cases passing. Report missed defects and unnecessary fixes separately. Inspect representative pages in desktop Office.

## Phase 7 · 0.8 · Reconcile a complete reporting pack

1. Extract facts with file and location references. Compare periods, units, currency, signs, Arabic numerals, rounding and percentages. Keep matching rules visible.
2. Show conflicting values in one table. Ask which source to trust when sources disagree. Offer a read-only discrepancy report before any edits.
3. Apply approved corrections to copies, preserve formulas and rerun the comparison. Mark unresolved conflicts and unsupported charts explicitly.

**Release test.** Seed a Word report, Excel workbook and slide deck with known mismatches, legitimate rounding differences and two reporting periods. Measure missed and false conflicts. Require evidence for every proposed correction, zero unapproved changes and an accurate final discrepancy report.

## Phase 8 · 0.9 · Let teams repeat and extend the work

1. Save an approved task as a parameterized workflow. Store rules and input placeholders separately from source text, file paths, secrets and previous results.
2. Add opt-in organization profiles for templates, terminology, typography and date conventions. Preview the profile's effect and allow overrides per task.
3. Use the existing Apps platform for team tools. Provide a starter project, permission explanations, version compatibility checks, update and rollback tests, and a straightforward way to review trusted packages. Keep meeting minutes as the public example.

**Release test.** Rerun last month's workflow with new files, a renamed sheet and a different organization. Require fresh inputs and a clear question for the missing sheet. Install, update, disable, roll back and remove a sample app. Check that the exported workflow contains no credentials, previous document contents or machine-specific paths.

## Phase 9 · 1.0 · Prove the product earns a place on the desktop

Run the same anonymized tasks with الكاتب, a manual Office workflow and, where available, Claude Cowork, Microsoft Copilot and ChatGPT. Record product versions, plan costs, model, hardware, setup time, failed attempts, human corrections and time to an accepted result. Include both first-time and repeat use. Publish unsupported cases and failures alongside successes.

| Proposed release criterion | How to decide |
| --- | --- |
| Trust | Zero overwritten originals, cross-task leaks, silently wrong numeric results or false successes in the release suite. Any occurrence blocks release. |
| Exact edits | At least 99% correct across 100 or more supported cases. Count refusals on valid tasks as failures. Ambiguous tasks should ask for clarification. |
| Free utility | Every core offline workflow completes on a clean machine without an account, provider or network. No model calls for deterministic edits. |
| Speed | Target under two seconds at the 95th percentile for simple edits on the documented small-file fixture set, with startup measured separately. |
| User value | At least eight of ten independent users complete the monthly reporting task correctly. Aim for a median 30% reduction in time versus their manual baseline, including review and corrections. |
| Distribution | Test signed Windows installer, portable ZIP, upgrade, rollback, uninstall and settings migration on clean profiles. Verify checksums and record package size and disk use. |

If the main workflow fails the time or accuracy comparison, fix the most expensive failure before expanding scope. Avoid broad claims of competitor parity from a single demo.

## Engineering and release routine for every phase

- Start from an identified commit in an isolated worktree. Preserve other contributors' work. Keep the Tauri desktop, TypeScript UI and Python engine. Move task state, operation parsing, verification and publication into separately tested modules as those areas change.
- Write each failing example before changing behavior. Use generated fixtures and scripted providers in continuous integration. Reserve opt-in live tests for synthetic data. Record which checks ran on source, bundled Python and the installed application.
- Use the project virtual environment. Run the preview's `python -X utf8 work/check.py` after integration, the Apps unit tests, TypeScript checks, browser smoke tests and targeted Rust checks. Carry forward prior phase tests. A skipped or broken test environment is an incomplete result.
- Use incremental checks while coding. Build the Windows package after the phase checks pass. Test the actual installer and ZIP, then clean only the isolated build artifacts. Keep the verified downloads and hashes.
- Record the commit, fixture set, expected and actual outputs, screenshots when layout matters, failures, timings, model calls, costs and release decision. Update user-facing documentation and the free-feature list only after the packaged behavior is confirmed.

**First implementation handoff** — Take phase 1 only. Reproduce the eight numeric cases, add them to the existing offline suite, and repair request validation without broadening file access. Return the failing and passing evidence, remaining limitations and a release recommendation before moving on.
