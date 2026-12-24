# Windows preview acceptance

This local build retains the repository version 0.1.4. It is an unsigned engineering preview. Keep it separate from earlier downloads that carry the same version number. Do not publish this ZIP as a production release.

## Behavior to verify

| Scenario | Expected behavior |
|---|---|
| Two folders contain report.docx | Selecting the second folder uses its contents and excludes the first folder’s filenames. |
| A reviewer approves without editing | No copy is published. The application asks for a more specific edit. |
| A reviewer sends a string instead of a boolean | The tool rejects the decision. |
| A single-sheet budget contains a formula | A numeric cell edit preserves the formula and the source. Repeating an existing value reports no change. |
| Two paragraphs contain the same phrase | A single exact replacement needs a unique target. |
| A follow-up requests 93% | The previous verified copy remains intact and a separate version is created. |
| Stop is used before publication | The desktop process terminates the core and refuses publication. |
| A task is reopened or history is cleared | The selected version and recent turns return on reopen. Clearing history keeps published files. |
| Legacy settings are read | The native store verifies a DPAPI round-trip before replacing the settings file. Older builds cannot read the new format. |

## Live desktop check on Windows

The release executable ran against the configured Groq provider using synthetic Arabic business documents. The original three-file request repeatedly met provider rate limits and was stopped before publication. The revised small-batch path completed the same request in 10.03 seconds with four provider calls and 3,787 reported tokens. It changed the Jeddah row from +8% to +9%, updated الميزانية!B2 from 150000 to 165000, and changed the first slide’s revenue growth to 9%. All three original hashes matched. Only the expected Word document, worksheet and slide XML parts changed in that pass.

Excel opened through the desktop result action. Windows offered an application chooser for Word and PowerPoint, so their files were opened through Office’s Open dialog. No file associations were changed. The first slide retained a pre-existing left-hand bullet. The reviewer initially rejected an RTL follow-up because the tool described the repair as just an audit. With before/after error counts and read-back evidence, the follow-up completed in 6.36 seconds with three calls and 1,495 tokens. PowerPoint showed the corrected right-hand bullet. A final local adjustment preserved alignment of signed percentages in Word, verified by reopening the document in Word. The Word audit still reports missing explicit complex-script font choices. Numeric values and Arabic letters were readable with the installed fonts.

These timings are individual observations. They do not include earlier unsuccessful attempts and are not a provider benchmark. The compact content path is bounded to 2–6 small explicitly named files and uses the normal publication checks. Larger tasks can still encounter provider limits.

## Evidence and limits

Run `work/check.py` to exercise synthetic inputs. The CLI delivery suite runs against a loopback provider, with generated replies and real Office edits. Edge tests use simulated IPC. Rust tests cover Windows user-scoped storage and stopping a child process. A successful programmatic read-back does not establish identical page layout in Office or accuracy of the model’s interpretation.

Before general availability, run the signed installer on a clean profile. Exercise the native file picker, stamp confirmation and cancellation, open each delivered document in Office, and inspect mixed-language runs, page breaks and formulas. Repeat against approved live models with synthetic documents. Capture provider billable usage separately because token counts may be estimated and pricing differs by provider.

For the usability pilot, ask five first-time users to find a file, update one value, inspect the copy, follow up, stop a job and reopen a task. Record time, assistance, errors and whether each person understood the provider disclosure. Block rollout on any wrong-file edit, changed source or false completion.
