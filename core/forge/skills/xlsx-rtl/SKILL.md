---
name: xlsx-rtl
description: Edit and check Arabic Excel workbooks (.xlsx) so sheets read right-to-left, Arabic text, numbers, currency, percentages and dates display correctly, and formulas keep working. Use for any xlsx task with Arabic content, Arabic sheet names, Arabic column headers, or a request about جدول/ورقة/إكسل/خلية/عمود.
---

# Arabic Excel (.xlsx) — right-to-left workbooks

Written for الكاتب. The forge edit tools change cell values in place; this skill is the checklist
that keeps an Arabic workbook correct around those edits.

## Core contract

1. **Sheet direction is a sheet property, not a text trick.** An Arabic sheet has
   `<sheetView rightToLeft="1">` in `xl/worksheets/sheetN.xml`. Never reverse strings, pad with
   spaces, or insert RLM/LRM marks to fake direction. If an Arabic sheet lacks it, report it.
2. **Change values, never structure.** Edit the target cell only (`sheet` + `cell`, e.g. `Sheet1!C4`,
   via `{"sheet", "cell", "value"}`). Do not rewrite rows, re-sort, insert columns, or retype neighbouring cells.
3. **Never overwrite a formula with a value.** If `outline`/`read` shows a formula in the cell
   (`=SUM(...)`), edit its inputs instead, or tell the user the cell is calculated.
4. **Numbers stay numbers.** Write `9.1%` as a percentage the same way the column already stores
   it (number + percent format). Do not store numbers as text, do not add Arabic-Indic digits
   (٠١٢٣) to numeric cells — the cell's number format controls display.
5. **Keep the column's existing format** for currency (ر.س / د.إ / ج.م …), decimals, thousands
   separators and dates. Match neighbouring cells; never invent a new format mid-column.
6. **Dates are serial numbers in Excel.** Keep date cells as dates. If the sheet shows Hijri dates
   as text, keep them as text in the same pattern (`١٤٤٨/٠٧/١٠هـ`) and convert with the `hijri`
   tool — never compute Hijri dates by hand.
7. **Arabic headers and sheet names** stay exactly as written (spelling, hamza, ta marbuta).
   Glossary terms win over synonyms.
8. **Totals must still add up.** After changing an input, re-read the dependent total/summary
   cells and mention the expected new value; flag stale cached values (Excel recalculates on open).

## After editing — QA

- `validate` the workbook (parts preserved, opens cleanly).
- `read` the edited sheet and confirm the new value sits in the intended row/column
  (right-to-left sheets are easy to misread: column A is on the **right**).
- Report: cells changed (`Sheet!Cell: old → new`), formulas affected, anything not changed and why.
