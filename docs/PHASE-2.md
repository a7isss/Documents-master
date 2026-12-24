# Phase 2 · Local document tools

The 0.3.0 Windows preview implements [Phase 2](ROADMAP.md) on top of [verified delivery](PHASE-1.md). It is local and unpublished. Opening a workspace, trying sample files and reopening a task need no account or provider.

## Try the preview

1. Extract the entire portable ZIP and run AlKatib/AlKatib.exe. Choose **تجربة ملفات جاهزة**.
2. Select the Word report. Search for جدة, run the direction check and replace جدة with الرياض. Open the saved copy and compare it with the original.
3. Select the budget workbook. Enter B2 and ١٦٥٠٠٠ in the numeric form or type “من فضلك عدّل B2 إلى 165000.” Verify the new value and the formula in C2.
4. Try a request requiring interpretation. The selection stays in place. Refine the request with the local form or explicitly select AI assistance. A configured provider can incur charges.

The local route receives the selected inputs and action without provider credentials or chat history. It refuses ambiguous edits. Word replacement requires a unique match. Numeric edits require an existing numeric cell in a single-sheet workbook and cannot overwrite formulas. Search reads extractable text in PDF and Office files, with a limit of 12 files and five matches. The basic Word and PowerPoint direction audit is read-only. It does not evaluate visual layout.

## Windows validation

- The full offline suite passed 271 checks, including seven local cases also run against portable Python. Frontend build, UI smoke tests at two window sizes and app tests passed.
- Native WebView tests ran offline with an empty QA profile and again with a synthetic provider. Both completed the sample workflow with zero requests to the provider. The configured run timed out once waiting for Excel during concurrent checks and passed on a separate retry.
- Word reopened the edited paragraph with الرياض. Excel reopened B2 as 165000 and retained the C2 formula =B2*2. A repeat edit created an independent version in the engine tests.
- The preview and then the installed 0.2.1 QA build read the same protected synthetic settings and passed scripted cancellation, wrong-value rejection and three-file delivery. This tests settings compatibility in a separate identity.
- Preview ZIP SHA-256 is `1f4809b9c75aefb7d47796eaae63d07f9bc75b79f44f531e4ef2a2fc7e1aa766`.

## Before release

Use a signed production build on a clean Windows machine with networking disabled system-wide. Repeat installation, upgrade and rollback. Measure all outbound traffic and time to first saved result. Run the five-person unguided trial and record how many save a correct result within five minutes. The automated WebView test and loopback counter do not establish machine-wide network isolation, real-model quality or usability.
