"""Interpret explicit numeric workbook edits independently of provider proposals."""
from dataclasses import dataclass
from decimal import Decimal
import re

from openpyxl.utils.cell import column_index_from_string


@dataclass(frozen=True)
class CellEdit:
    address: str
    value: float
    percent: bool


_TRANSLATE = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٪−", "01234567890123456789.%-")
_ADDRESS = r"[a-z]{1,3}[1-9][0-9]{0,6}"
_ASSIGNMENT = re.compile(
    rf"(?:(?:من فضلك|لو سمحت|رجاء|please)[،,]?\s+)?"
    rf"(?:set|change|update|غير|عدل|اجعل|ضع)\s+"
    rf"(?:(?:قيمة\s+)?(?:الخلية|خلية|cell)\s+|قيمة\s+)?"
    rf"(?P<address>{_ADDRESS})\s*(?:to|إلى|الى|=|:)\s*"
    r"(?P<number>[+-]?[0-9]+(?:\.[0-9]+)?)\s*(?P<percent>%)?"
    r"(?:\s+(?:فقط|من فضلك|لو سمحت|please|مع الحفاظ على (?:المعادلات|الصيغ|التنسيق)))*[.!،,]?",
    re.I,
)
_CLARIFY = "حدّد خلية واحدة وقيمة واحدة بوضوح، مثل «عدّل B2 إلى 91»."


def parse_cell_edit(request: str) -> CellEdit | None:
    """Stop on unsupported numeric cell instructions instead of trusting a guessed value."""
    text = re.sub(r"[\u064b-\u0652\u0640]", "", request.translate(_TRANSLATE))
    text = " ".join(text.split())
    match = _ASSIGNMENT.fullmatch(text)
    if not match:
        # A prior chat turn does not identify a unique current cell.
        if re.fullmatch(r"(?:و?اجعلها|و?غيرها|و?عدلها|make it|change it)(?:\s+(?:إلى|الى|to))?\s*"
                        r"[+-]?[0-9]+(?:[.][0-9]+)?\s*%?[.!]?", text, re.I):
            raise ValueError(_CLARIFY)
        # A reference plus a separate number could be a range, alternative,
        # currency, condition or calculation. Never silently drop the extra words.
        remaining, count = re.subn(rf"(?<![a-z0-9]){_ADDRESS}(?![a-z0-9])", " ", text, flags=re.I)
        if count and (re.search(r"\d", remaining) or re.search(r"(?:إلى|الى|\bto\b|=)", remaining, re.I)):
            raise ValueError(_CLARIFY)
        return None

    address = match["address"].upper()
    col, row = re.fullmatch(r"([A-Z]+)([0-9]+)", address).groups()
    if column_index_from_string(col) > 16384 or int(row) > 1048576:
        raise ValueError(_CLARIFY)
    number = match["number"]
    if len(number) > 64:
        raise ValueError(_CLARIFY)
    value = Decimal(number)
    # Excel preserves at most 15 significant decimal digits.
    if len(value.normalize().as_tuple().digits) > 15:
        raise ValueError("القيمة تتجاوز دقة الأرقام المدعومة. استخدم 15 رقمًا معنويًا كحد أقصى.")
    percent = bool(match["percent"])
    return CellEdit(address, float(value / 100 if percent else value), percent)


def check_input(cell, edit: CellEdit):
    if cell.value is None:
        raise ValueError("اختر خلية تحتوي على قيمة رقمية.")
    if cell.data_type == "f":
        raise ValueError("هذه الخلية تحتوي على صيغة. اختر خلية إدخال.")
    if cell.data_type != "n" or isinstance(cell.value, bool) or cell.is_date:
        raise ValueError("اختر خلية إدخال رقمية.")
    fmt = cell.number_format or "General"
    if "%" in fmt and not re.fullmatch(r"0(?:[.]0+)?%", fmt):
        raise ValueError("تنسيق النسبة المئوية مخصص. اختر تنسيق نسبة قياسيًا أولًا.")
    if edit.percent != ("%" in fmt):
        raise ValueError("تنسيق الخلية لا يطابق القيمة. استخدم علامة النسبة المئوية للخلايا المنسّقة كنسبة فقط.")
