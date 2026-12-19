---
name: hijri-dates
description: Convert and check Hijri (Umm al-Qura) and Gregorian dates in Arabic documents with the offline `hijri` tool, and write them in the conventions Arabic official correspondence expects. Use whenever a document contains or needs a Hijri date, a dual date (هـ / م), a date conversion, or the words هجري، ميلادي، الموافق، هـ.
---

# Hijri and Gregorian dates

Written for الكاتب. Uses the bundled Umm al-Qura tables (hijridate) — no internet.

## Core contract

1. **Never convert dates by hand or from memory.** Call `hijri` for every conversion:
   - `hijri(date="2026-12-19", to="hijri")` → `1448-07-10`, رجب، السبت
   - `hijri(date="1448-06-14", to="gregorian")` → `2026-11-24`
   Supported range: 1343–1500 AH (1924-08-01 to 2077-11-16).
2. **Check every dual date.** When a document says «… هـ الموافق … م», convert one side and confirm
   it matches the other. A mismatch is an error to fix or report — do not silently pick one.
3. **Keep the document's existing style** (digits, separators, month names, order). Common forms:
   - `١٠ رجب ١٤٤٨هـ الموافق ١٩ ديسمبر ٢٠٢٦م`
   - `1448/07/10هـ` · `١٤٤٨/٠٧/١٠هـ`
   Use Arabic-Indic digits only if the surrounding text already does.
4. **Month names (Hijri):** محرم، صفر، ربيع الأول، ربيع الآخر، جمادى الأولى، جمادى الآخرة، رجب،
   شعبان، رمضان، شوال، ذو القعدة، ذو الحجة. Use the tool's Arabic name rather than retyping.
5. **Official dates may differ by a day** from Umm al-Qura where an authority uses moon sighting.
   If the document is about a religious occasion or a deadline counted in Hijri days, say that the
   date follows Umm al-Qura.
6. **Deadlines:** when a period is stated in Hijri months/days, compute the end date in Hijri, then
   convert — do not add 30 days per month.

## QA

List every date you wrote or changed with both calendars, e.g. «الموعد: ١٠ رجب ١٤٤٨هـ = ١٩ ديسمبر ٢٠٢٦م (أُكّد بأداة hijri)».
