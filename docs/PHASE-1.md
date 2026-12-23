# Phase 1 · Reliable document delivery

**Release decision — hold.** This is a local preview of the first [roadmap milestone](ROADMAP.md). The public 0.2.0 download still has the original engine.

## Execution plan

| Order | Work | Evidence required before advancing |
| --- | --- | --- |
| 1 | Reproduce stale task inputs and false success | Two folders with the same filename, isolated prompts, no deliverable after a failed edit |
| 2 | Pin the requested Excel cell and value before asking the model | All eight original cases pass even when the reviewer approves every response |
| 3 | Check input validity and delivery independently | Reopen files, compare values, formulas and original bytes, refuse stale results |
| 4 | Exercise the combined preview | Offline suite, bundled Python dependencies, desktop UI simulation and Apps tests pass |
| 5 | Validate the Windows candidate | Build once from a reviewed snapshot, run the installed and portable copies on fresh profiles and after an upgrade, test cancellation before delivery, open exported files in Office |
| 6 | Decide whether to ship | Record the build hash, checks, unresolved limitations and rollback result before publishing or beginning Phase 2 |

## First implementation

The original eight-case test produced three false approvals. The writer returned 19 instead of 91 and the reviewer approved it. Courtesy words, punctuation or a longer instruction had bypassed the stricter validation.

The [numeric request parser](../core/forge/cell_intent.py) now recognizes supported Arabic and English commands, normalizes digits and punctuation, and distinguishes a percentage from a plain number. The [pipeline](../core/forge/agents.py) checks model proposals against the parsed request, checks the saved workbook against that same request and checks the original again before publishing changed documents.

The [regression suite](../work/phase_intent_gate.py) covers 25 cases. It simulates an indiscriminately approving reviewer and inspects the saved workbook. It also simulates another person changing the original during a task. The [delivery suite](../work/phase_delivery_gate.py) requires clarification when a follow-up gives a percentage without identifying a cell.

## Preview results

Steps 1–4 passed for this implementation. The full offline run passed 264 checks, including the 25 numeric cases. The 25 cases also passed when the updated source used the embedded 0.2.0 Python runtime and dependencies. The four Apps unit tests, frontend build, Edge UI simulation and meeting-minutes browser tests passed. Steps 5–6 remain open. No updated Windows executable was produced or released in this pass.

## Reproduce from the repository root

Use a Python environment with the preview's dependencies installed. The commands below assume the existing Windows development environment. The full suite generates synthetic fixtures in a temporary directory.

```powershell
work/venv/Scripts/python.exe -I -X utf8 work/phase_intent_gate.py
work/venv/Scripts/python.exe -X utf8 work/check.py
$env:PYTHONPATH = (Resolve-Path core).Path
work/venv/Scripts/python.exe -X utf8 -m unittest discover -s apps
Set-Location app/docforge
npm.cmd run build
npm.cmd run test:ui
npm.cmd run test:apps
```

## Limits to retain in the release decision

- Explicit numeric edits cover a selected single-sheet workbook and one populated numeric cell. Formula targets, ambiguous targets and unsupported percentage formats require a clearer request or different input. Some complex instructions containing cell-like references can be rejected conservatively.
- This check does not establish intent for arbitrary prose, multi-file edits or a target inferred from conversation. Clarification currently returns a message and stops the task. A future interaction should resume from that point.
- The simulated writer and reviewer exercise failure handling. They do not measure a live provider's accuracy. Direct edits still use the existing AI path. Phase 2 introduces the free, zero-call path.
- A source comparison immediately before delivery detects changes during processing. It does not lock the user's files. Test the final desktop publication step independently.
- Keep experimental add-ins, private inputs, provider credentials and test profiles out of the release.
