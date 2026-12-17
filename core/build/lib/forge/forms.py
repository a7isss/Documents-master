# forge.forms — LLM-assisted capture of «style and forms» from a corpus folder.
#
# Deterministic bootstrap extracts fonts/sizes/margins (style.json). This module goes
# further: it reads each document's outline + text samples through an LLM and produces
# structured FORM SCHEMAS — document types (عقد/تقرير/خطاب/فاتورة…), their sections,
# fillable fields (key/label/type/required), tone, and reusable phrase blocks.
# Output: <out>/forge-profile/forms.json + samples for the GUI sample pane.
# Works best AFTER forge bootstrap (reuses its read via engine), but runs standalone.
import os, json, re, zipfile
from . import engine
from .agents import OpenAICompatClient  # noqa: F401 (re-exported)

CAPTURE_PROMPT = """أنت محلل مستندات في مصنع المستندات «الكاتب». حلّل هذا المستند من مؤسسة، وأخرج JSON فقط (بدون أي شرح) بالبنية:
{
  "doc_type": "نوع المستند بالعربية (مثل: عقد، تقرير، خطاب، فاتورة، محضر)",
  "sections": ["الأقسام الرئيسية بالترتيب"],
  "fields": [{"key": "snake_case_key", "label": "التسمية بالعربية كما وردت", "type": "text|number|date|money|enum", "required": true}],
  "tone": "وصف الأسلوب في سطر واحد (رسمي/إداري…)",
  "phrases": ["عبارات جاهزة متكررة في هذا النوع من المستندات"],
  "rtl_notes": "ملاحظات اتجاه/تنسيق إن وجدت"
}
استخرج الحقول القابلة للتعبئة (أسماء الأطراف، التواريخ، المبالغ، الأرقام المرجعية…). إذا لم يوجد حقل واضح اترك القائمة فارغة.
"""

SAMPLE_LIMIT = 2500  # chars of text sent per document (keeps context light)


def _doc_payload(path: str) -> dict:
    o = engine.outline(path)
    r = engine.read([path])
    text = (r.get("output") or "")[:SAMPLE_LIMIT]
    return {"path": os.path.basename(path), "outline": o.get("outline"), "text_sample": text}


def capture_document(client, path: str) -> dict:
    payload = _doc_payload(path)
    try:
        msg = client.chat(
            [{"role": "system", "content": CAPTURE_PROMPT},
             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            tools=None)
        raw = (msg.get("content") or "").strip()
        m = re.search(r"\{.*\}", raw, re.S)
        schema = json.loads(m.group(0)) if m else {}
        if not schema.get("doc_type"):
            schema["doc_type"] = os.path.basename(path).rsplit(".", 1)[0]
        schema["_source"] = os.path.basename(path)
        schema["_via_llm"] = True
        return schema
    except Exception as e:
        # graceful degradation: deterministic-only shell
        o = engine.outline(path)
        return {"doc_type": os.path.basename(path).rsplit(".", 1)[0],
                "sections": [], "fields": [], "tone": "", "phrases": [],
                "rtl_notes": f"تعذّر التحليل الذكي: {e}",
                "_source": os.path.basename(path), "_via_llm": False}


def _docx_fonts(path: str) -> set[str]:
    """Harvest every font name (latin + arabic) referenced in styles.xml + document.xml."""
    fonts = set()
    z = zipfile.ZipFile(path)
    for part in ("word/styles.xml", "word/document.xml", "word/theme/theme1.xml"):
        try:
            xml = z.read(part).decode("utf8", "ignore")
        except KeyError:
            continue
        for attr in ("w:ascii", "w:cs", "w:hAnsi", "typeface"):
            for v in re.findall(rf'{attr}="([^"]+)"', xml):
                if v and "+" not in v and v.lower() not in ("none", ""):
                    fonts.add(v)
    return fonts

def _deterministic_samples(folder: str) -> dict:
    """Style samples for the GUI pane — harvested without any LLM."""
    from .bootstrap import _scan, _docx_style, _pptx_style, _pdf_style
    files = _scan(folder)
    samples = {"fonts": set(), "colors": set(), "headings": [], "header_footer": [], "doc_count": sum(len(v) for v in files.values())}
    for p in files["docx"][:5]:
        st = _docx_style(p)
        samples["fonts"].update(_docx_fonts(p))
        if st.get("header_text"): samples["header_footer"] += st["header_text"][:2]
        o = engine.outline(p)
        if o.get("ok"):
            for item in o["outline"].get("outline", [])[:4]:
                if "para" in item and item.get("style") in ("Heading 1", "عنوان 1", "Title"):
                    samples["headings"].append(item["text"][:60])
    for p in files["pptx"][:2]:
        st = _pptx_style(p)
        samples["colors"].update((st.get("theme_colors") or {}).values())
    for p in files["pdf"][:2]:
        st = _pdf_style(p)
        for fnt in st.get("fonts", [])[:2]:
            samples["fonts"].add(fnt["font"])
    samples["fonts"] = sorted(samples["fonts"])[:8]
    samples["colors"] = sorted(samples["colors"])[:8]
    return samples


def capture(folder: str, out: str, base_url: str = "", model: str = "", api_key: str | None = None, client=None) -> dict:
    folder, out = os.path.abspath(folder), os.path.abspath(out)
    api_key = api_key or os.environ.get("FORGE_API_KEY", "")
    from .bootstrap import _scan
    files = _scan(folder)
    # never treat our own outputs (forge-profile templates) as corpus
    targets = [p for p in (files["docx"] + files["pptx"])
               if "forge-profile" not in p and "output" not in os.path.dirname(p).lower()][:12]
    if not targets:
        return {"ok": False, "error": "لا توجد مستندات docx/pptx في المجلد"}

    client = client or (OpenAICompatClient(base_url, api_key, model) if base_url and model else None)
    forms, llm_ok = [], 0
    for p in targets:
        if client:
            schema = capture_document(client, p)
            llm_ok += 1 if schema.get("_via_llm") else 0
        else:
            schema = capture_document(_NullClient(), p)
        forms.append(schema)

    profile_dir = os.path.join(out, "forge-profile")
    os.makedirs(profile_dir, exist_ok=True)
    result = {
        "captured": len(forms), "via_llm": llm_ok,
        "doc_types": sorted({f.get("doc_type", "?") for f in forms}),
        "forms": forms,
        "samples": _deterministic_samples(folder),
    }
    with open(os.path.join(profile_dir, "forms.json"), "w", encoding="utf8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return {"ok": True, "output_path": os.path.join(profile_dir, "forms.json"),
            "captured": result["captured"], "via_llm": llm_ok,
            "doc_types": result["doc_types"], "samples": result["samples"],
            "arabic_summary": {"message": f"تم استخراج أنماط ونماذج {result['captured']} مستندًا",
                               "folder": profile_dir}}


class _NullClient:
    """No-LLM fallback: deterministic structure only."""
    def chat(self, messages, tools=None):
        return {"content": "not-json"}
