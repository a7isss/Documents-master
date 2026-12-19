// الكاتب — AI provider catalog: endpoints, key pages, model preferences, Arabic setup guides.
// Model choice is automatic: the app lists the provider's models, ranks them by `prefer`
// (regex, newest version first) and keeps the first one that passes a tool-calling probe.

export type ProviderDef = {
  id: string;
  name: string;
  tier: "free" | "paid" | "advanced";
  baseUrl: string;
  needsKey: boolean;
  keyUrl: string;
  keyPrefix?: string;        // shown as a hint, e.g. gsk_
  blurb: string;             // one line under the picker
  prefer: string[];
  steps: string[];           // Arabic how-to for the «؟» guide
  notes: string[];           // limits / privacy / caveats
};

export const PROVIDERS: ProviderDef[] = [
  {
    id: "groq", name: "Groq", tier: "free", baseUrl: "https://api.groq.com/openai/v1", needsKey: true,
    keyUrl: "https://console.groq.com/keys", keyPrefix: "gsk_",
    blurb: "الخيار الموصى به: خطة مجانية سخية وسريعة جدًا، دون بطاقة ائتمان.",
    prefer: ["^openai/gpt-oss-120b$", "^moonshotai/kimi-k2", "^llama-3\\.3-70b-versatile$", "^qwen/qwen3", "^meta-llama/llama-4", "gpt-oss"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح صفحة Groq.",
      "سجّل الدخول بحساب Google أو بريدك الإلكتروني (مجانًا، دون بطاقة).",
      "اضغط ‎Create API Key‎ واكتب أي اسم، مثل: الكاتب.",
      "انسخ المفتاح (يبدأ بـ gsk_) — يظهر مرة واحدة فقط.",
      "ارجع هنا، الصقه في خانة المفتاح، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["الخطة المجانية سخية وتكفي معظم الأعمال اليومية، ولها حد بالدقيقة وحد يومي.",
            "إن ظهر «تجاوزت الحد» انتظر دقيقة ثم أعد المحاولة — يعود الحد تلقائيًا.",
            "للمهام الكبيرة: أعطِ الوكلاء مجلدًا صغيرًا (الملفات المطلوبة فقط) ومهمة واضحة، أفضل من مجلد كامل ومهمة عامة.",
            "تابع استهلاكك وحدودك من حسابك على Groq في صفحة Limits.",
            "لا تشارك مفتاحك مع أحد؛ إن تسرّب احذفه من صفحة المفاتيح وأنشئ غيره."],
  },
  {
    id: "deepseek", name: "DeepSeek", tier: "paid", baseUrl: "https://api.deepseek.com/v1", needsKey: true,
    keyUrl: "https://platform.deepseek.com/api_keys", keyPrefix: "sk-",
    blurb: "تكلفة منخفضة جدًا وجودة عالية — يكفي رصيد صغير لأشهر من الاستخدام المعتاد.",
    prefer: ["^deepseek-chat$", "^deepseek-v\\d", "^deepseek"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح منصة DeepSeek.",
      "سجّل الدخول وأضف رصيدًا صغيرًا من ‎Top up‎.",
      "اضغط ‎Create new API key‎ وانسخ المفتاح.",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["الخوادم خارج منطقتك؛ راجع سياسة مؤسستك قبل إرسال مستندات حساسة."],
  },
  {
    id: "qwen", name: "Qwen (Alibaba Cloud)", tier: "free",
    baseUrl: "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", needsKey: true,
    keyUrl: "https://modelstudio.console.alibabacloud.com/", keyPrefix: "sk-",
    blurb: "رصيد مجاني للحسابات الجديدة (90 يومًا)، ثم تكلفة منخفضة — جيد في العربية.",
    prefer: ["^qwen-plus$", "^qwen-plus-latest$", "^qwen3-max", "^qwen-max", "^qwen3-\\d", "^qwen"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح Alibaba Cloud Model Studio.",
      "أنشئ حساب Alibaba Cloud (قد يُطلب إضافة وسيلة دفع للتحقق)، واختر منطقة سنغافورة (International).",
      "فعّل Model Studio لتحصل على الرصيد المجاني للحسابات الجديدة.",
      "من أعلى الصفحة افتح ‎API-KEY‎ ثم ‎Create API Key‎، وانسخ المفتاح (يبدأ بـ sk-).",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["الرصيد المجاني لكل نموذج ولمدة محدودة؛ فعّل خيار «الرصيد المجاني فقط» في Model Studio لتجنّب أي رسوم مفاجئة.",
            "المفتاح مرتبط بالمنطقة: استخدم منطقة سنغافورة (International) لأن العنوان المضبوط هنا لها."],
  },
  {
    id: "gemini", name: "Google Gemini", tier: "free",
    baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai", needsKey: true,
    keyUrl: "https://aistudio.google.com/apikey", keyPrefix: "AIza",
    blurb: "مجاني للبدء بحساب Google، وجيد جدًا في العربية.",
    prefer: ["^gemini-\\d+(\\.\\d+)?-flash$", "^gemini-[\\d.]+-flash(?!.*(lite|image|tts|live))", "^gemini-[\\d.]+-pro$", "^gemini"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح Google AI Studio.",
      "سجّل الدخول بحساب Google ووافق على الشروط.",
      "اضغط ‎Create API key‎ (اختر أو أنشئ مشروعًا إن طُلب منك).",
      "انسخ المفتاح (يبدأ بـ AIza).",
      "ارجع هنا، الصقه في خانة المفتاح، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["في الخطة المجانية قد تستخدم Google المحتوى المرسل لتحسين خدماتها — لا تستخدمها لمستندات سرية، أو فعّل الفوترة.",
            "للاستخدام المجاني حدود يومية وبالدقيقة."],
  },
  {
    id: "openrouter", name: "OpenRouter", tier: "free", baseUrl: "https://openrouter.ai/api/v1", needsKey: true,
    keyUrl: "https://openrouter.ai/settings/keys", keyPrefix: "sk-or-",
    blurb: "مفتاح واحد لمئات النماذج، بعضها مجاني (المنتهية بـ ‎:free‎).",
    prefer: ["^openrouter/free$", ":free$"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح OpenRouter.",
      "أنشئ حسابًا مجانيًا (Google أو بريد إلكتروني).",
      "اضغط ‎Create API Key‎، ثم انسخ المفتاح (يبدأ بـ sk-or-).",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ» — سنختار نموذجًا مجانيًا يدعم الأدوات تلقائيًا.",
    ],
    notes: ["النماذج المجانية محدودة بعدد طلبات يومي صغير، وتتغير قائمتها من وقت لآخر.",
            "لاستخدام النماذج المدفوعة أضف رصيدًا في حسابك ثم اختر الموديل من «متقدم»."],
  },
  {
    id: "cerebras", name: "Cerebras", tier: "free", baseUrl: "https://api.cerebras.ai/v1", needsKey: true,
    keyUrl: "https://cloud.cerebras.ai/", keyPrefix: "csk-",
    blurb: "مجاني للبدء دون بطاقة، وسريع جدًا.",
    prefer: ["gpt-oss-120b", "^qwen-3.*instruct", "^llama-3\\.3-70b", "^llama"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح Cerebras Cloud.",
      "سجّل الدخول (مجانًا).",
      "من القائمة الجانبية افتح ‎API Keys‎ وأنشئ مفتاحًا، ثم انسخه (يبدأ بـ csk-).",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["الخطة المجانية لها حدود بالدقيقة ويومية، وقد يكون طول السياق فيها أقصر — المستندات الطويلة جدًا قد تحتاج Groq أو Gemini."],
  },
  {
    id: "mistral", name: "Mistral", tier: "free", baseUrl: "https://api.mistral.ai/v1", needsKey: true,
    keyUrl: "https://console.mistral.ai/api-keys",
    blurb: "خطة تجريبية مجانية (Experiment) — شركة أوروبية.",
    prefer: ["^mistral-medium-latest$", "^mistral-large-latest$", "^mistral-small-latest$", "^mistral-(medium|large|small)"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح Mistral Console.",
      "أنشئ حسابًا، ثم من ‎Subscription‎ فعّل خطة ‎Experiment‎ المجانية (قد يُطلب تأكيد رقم الهاتف).",
      "افتح ‎API Keys‎ واضغط ‎Create new key‎، ثم انسخ المفتاح فورًا (يظهر مرة واحدة).",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["في الخطة المجانية قد تُستخدم الطلبات لتدريب نماذج Mistral — لا تستخدمها لمستندات سرية."],
  },
  {
    id: "openai", name: "OpenAI (ChatGPT)", tier: "paid", baseUrl: "https://api.openai.com/v1", needsKey: true,
    keyUrl: "https://platform.openai.com/api-keys", keyPrefix: "sk-",
    blurb: "مدفوع حسب الاستخدام — يحتاج رصيدًا مسبقًا في حساب المطوّر (منفصل عن اشتراك ChatGPT).",
    prefer: ["^gpt-5(\\.\\d+)?-mini$", "^gpt-5(\\.\\d+)?$", "^gpt-4\\.1-mini$", "^gpt-4\\.1$", "^gpt-4o-mini$"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح منصة OpenAI للمطورين.",
      "سجّل الدخول، ثم أضف رصيدًا من ‎Billing‎ (اشتراك ChatGPT Plus لا يكفي للـ API).",
      "اضغط ‎Create new secret key‎ وانسخ المفتاح (يبدأ بـ sk-).",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["تُحتسب التكلفة لكل استخدام؛ يمكنك وضع حد إنفاق شهري من إعدادات الفوترة."],
  },
  {
    id: "anthropic", name: "Anthropic Claude", tier: "paid", baseUrl: "https://api.anthropic.com/v1", needsKey: true,
    keyUrl: "https://platform.claude.com/settings/keys", keyPrefix: "sk-ant-",
    blurb: "مدفوع حسب الاستخدام — ممتاز في العربية والكتابة الرسمية.",
    prefer: ["^claude-sonnet-\\d", "^claude-haiku-\\d", "^claude-opus-\\d"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح منصة Claude للمطورين.",
      "سجّل الدخول وأضف رصيدًا من ‎Billing‎ (اشتراك Claude Pro منفصل ولا يشمل الـ API).",
      "اضغط ‎Create Key‎ وانسخ المفتاح (يبدأ بـ sk-ant-).",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ».",
    ],
    notes: ["يتصل الكاتب عبر طبقة التوافق مع OpenAI التي توفرها Anthropic؛ إن واجهت مشكلة في التحرير جرّب موديلًا آخر من «متقدم»."],
  },
  {
    id: "xai", name: "xAI Grok", tier: "paid", baseUrl: "https://api.x.ai/v1", needsKey: true,
    keyUrl: "https://console.x.ai/", keyPrefix: "xai-",
    blurb: "مدفوع حسب الاستخدام.",
    prefer: ["^grok-\\d+(\\.\\d+)?-fast", "^grok-\\d+(\\.\\d+)?$", "^grok-\\d"],
    steps: [
      "اضغط «احصل على مفتاحك» لتفتح xAI Console.",
      "سجّل الدخول وأضف رصيدًا.",
      "افتح ‎API Keys‎ وأنشئ مفتاحًا، ثم انسخه (يبدأ بـ xai-).",
      "ارجع هنا، الصقه، ثم اضغط «تحقق وابدأ».",
    ],
    notes: [],
  },
  {
    id: "ollama", name: "Ollama (على جهازك)", tier: "advanced", baseUrl: "http://localhost:11434/v1", needsKey: false,
    keyUrl: "https://ollama.com/download",
    blurb: "يعمل دون إنترنت ودون مفتاح — يحتاج جهازًا قويًا (ذاكرة 16GB أو أكثر).",
    prefer: ["qwen3", "qwen2\\.5", "llama3", "gemma3", "mistral", "."],
    steps: [
      "اضغط «تنزيل Ollama» وثبّته على جهازك.",
      "افتح موجه الأوامر (PowerShell) واكتب الأمر: ⁦ollama pull qwen3:8b⁩ ثم انتظر اكتمال التنزيل.",
      "تأكد أن Ollama يعمل (أيقونته بجوار الساعة).",
      "ارجع هنا واضغط «تحقق وابدأ» — لا حاجة لمفتاح.",
    ],
    notes: ["النماذج الصغيرة أضعف في التحرير المعقد؛ اختر أكبر نموذج يتحمله جهازك.",
            "مستنداتك لا تغادر جهازك أبدًا مع هذا الخيار."],
  },
  {
    id: "custom", name: "مزود آخر متوافق مع OpenAI", tier: "advanced", baseUrl: "", needsKey: true,
    keyUrl: "",
    blurb: "لأي خدمة تدعم واجهة OpenAI (Azure، LM Studio، خادم مؤسستك…).",
    prefer: [],
    steps: [
      "اكتب عنوان الخدمة (Base URL) كما يعطيه المزود، وغالبًا ينتهي بـ ‎/v1‎.",
      "الصق المفتاح، ثم اضغط «تحقق وابدأ» — سنعرض النماذج المتاحة ونختار أحدها.",
    ],
    notes: ["يجب أن يدعم الموديل استدعاء الأدوات (tool calling) ليعمل التحرير."],
  },
];

/** Short label shown next to the name in the provider picker (catalog order = recommended order). */
export function pickerLabel(p: ProviderDef): string {
  if (p.id === "groq") return `${p.name} — مجاني، موصى به`;
  if (p.id === "deepseek") return `${p.name} — منخفض التكلفة`;
  if (p.id === "qwen") return `${p.name} — رصيد مجاني للبداية`;
  return `${p.name} — ${TIER_LABEL[p.tier]}`;
}

export const TIER_LABEL: Record<ProviderDef["tier"], string> = {
  free: "مجاني للبدء", paid: "مدفوع", advanced: "متقدم",
};

export function providerDef(id: string | undefined): ProviderDef {
  return PROVIDERS.find(p => p.id === id) ?? PROVIDERS[PROVIDERS.length - 1];
}

/** Map a saved provider without an id (0.1.x settings) to a catalog entry. */
export function guessId(baseUrl: string): string {
  const u = (baseUrl || "").replace(/\/+$/, "").toLowerCase();
  const hit = PROVIDERS.find(p => p.baseUrl && u === p.baseUrl.toLowerCase());
  return hit ? hit.id : "custom";
}
