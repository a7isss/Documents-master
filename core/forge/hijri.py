# forge.hijri — offline Hijri (Umm al-Qura) <-> Gregorian conversion for the agents.
import re

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _parse(date: str) -> tuple[int, int, int]:
    s = (date or "").translate(_AR_DIGITS)
    nums = [int(n) for n in re.findall(r"\d+", s)]
    if len(nums) != 3:
        raise ValueError("اكتب التاريخ بصيغة سنة-شهر-يوم، مثل 2026-12-19 أو 1448-07-10")
    y, m, d = nums
    if d > 31 and y <= 31:  # day-first input (19/12/2026)
        y, d = d, y
    return y, m, d


def convert(date: str, to: str = "hijri") -> dict:
    """date: YYYY-MM-DD (Western or Arabic-Indic digits). to: 'hijri' | 'gregorian'."""
    from hijridate import Gregorian, Hijri
    try:
        y, m, d = _parse(date)
        if to == "hijri":
            h = Gregorian(y, m, d).to_hijri()
            return {"ok": True, "tool": "hijri", "gregorian": f"{y:04d}-{m:02d}-{d:02d}",
                    "hijri": h.isoformat(), "hijri_month_ar": h.month_name("ar"), "weekday_ar": h.day_name("ar"),
                    "text_ar": f"{h.day} {h.month_name('ar')} {h.year}هـ", "calendar": "أم القرى"}
        if to == "gregorian":
            g = Hijri(y, m, d).to_gregorian()
            h = Hijri(y, m, d)
            return {"ok": True, "tool": "hijri", "hijri": f"{y:04d}-{m:02d}-{d:02d}",
                    "gregorian": g.isoformat(), "hijri_month_ar": h.month_name("ar"), "weekday_ar": h.day_name("ar"),
                    "text_ar": f"{g.day}/{g.month}/{g.year}م", "calendar": "أم القرى"}
        return {"ok": False, "tool": "hijri", "error": "قيمة to يجب أن تكون hijri أو gregorian"}
    except OverflowError:
        return {"ok": False, "tool": "hijri", "error": "التاريخ خارج نطاق تقويم أم القرى (1343–1500هـ / 1924–2077م)"}
    except ValueError as e:
        return {"ok": False, "tool": "hijri", "error": f"تاريخ غير صالح: {e}"}
