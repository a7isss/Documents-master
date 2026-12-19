# الكاتب 0.1.2 — ملاحظات الإصدار

## الجديد

- **إعداد المزود في ثلاث خطوات:** اختر المزود ← الصق المفتاح ← يتحقق «الكاتب» من المفتاح ويختار أفضل موديل تلقائيًا. لم تعد بحاجة إلى كتابة عنوان أو اسم موديل.
- **12 مزودًا بالترتيب الموصى به:** Groq (الافتراضي، مجاني وسخي)، ثم DeepSeek (تكلفة منخفضة جدًا)، ثم Qwen من Alibaba Cloud (رصيد مجاني للحسابات الجديدة)، ثم Google Gemini وOpenRouter وCerebras وMistral (مجانية للبدء)، وOpenAI وAnthropic Claude وxAI Grok (مدفوعة)، وOllama على جهازك دون إنترنت، وأي خدمة أخرى متوافقة مع OpenAI.
- **نصائح لاستخدام Groq المجاني** داخل التطبيق (زر «؟») وفي صفحة المشروع.
- **زر «احصل على مفتاحك»** يفتح صفحة المفاتيح لدى المزود، وزر **«؟»** يعرض خطوات الحصول على المفتاح بالعربية، مع ملاحظات عن الحدود المجانية والخصوصية.
- **اختبار حقيقي للمفتاح:** يتحقق التطبيق أن الموديل يجيب ويستخدم الأدوات (وهذا ما يحتاجه التحرير). إن فشل موديل جرّب التالي تلقائيًا، ويعرض سبب أي خطأ بالعربية (مفتاح خاطئ، تجاوز الحد المجاني، انقطاع الإنترنت…).
- **مهارات عربية مدمجة للوكلاء:** 8 مهارات تُفعَّل تلقائيًا حسب المهمة ونوع الملفات: سلامة العربية واتجاه RTL في Word وPowerPoint، وقواعد مستندات Word العربية، والكتابة العربية الفصيحة، وExcel العربي، والتواريخ الهجرية، ومراجعة الأرقام والتواريخ، ومراجعة الترجمة.
- **أدوات جديدة للوكلاء:** فحص اتجاه النص العربي وإصلاحه في docx/pptx (مع فحص سلامة قبل الحفظ)، وتحويل التاريخ بين الهجري (أم القرى) والميلادي دون إنترنت.
- **الوكلاء يعرفون التاريخ والوقت الحاليين** (ميلادي وهجري، مع اليوم والساعة) من ساعة جهازك.

## الترقية من 0.1.1

ثبّت 0.1.2 فوق الإصدار السابق مباشرة؛ مفتاحك ومزودك محفوظان وينتقلان تلقائيًا إلى الشاشة الجديدة. يُنصح بالضغط على «تحقق وابدأ» مرة واحدة ليُختار أحدث موديل.

## حدود معروفة

- «إنشاء مستند جديد» ما زال معطّلًا (قريبًا).
- المثبّت غير موقّع رقميًا: عند تحذير Windows اختر «معلومات إضافية» ← «تشغيل على أي حال».
- لا تحديث تلقائي في هذا الإصدار.
- الحدود المجانية يحددها كل مزود وتتغير من وقت لآخر.

---

## 0.1.2 — Release notes (English)

- **Three-step provider setup:** pick a provider, paste the key; the app tests the key and picks a working model automatically (lists models, ranks by provider preference, probes tool calling, falls back to the next model).
- **12 providers, in recommended order:** Groq (default, generous free tier), DeepSeek (very low cost), Qwen / Alibaba Cloud (free quota for new accounts), then Google Gemini, OpenRouter, Cerebras, Mistral, OpenAI, Anthropic Claude, xAI Grok; plus Ollama (local) and any OpenAI-compatible endpoint. Groq usage tips in-app and in the README.
- "Get your key" opens the provider's key page; the «؟» button shows Arabic step-by-step setup with free-tier and privacy notes. Settings from 0.1.1 migrate automatically.
- Provider errors are explained in Arabic (wrong key, quota, network, wrong URL/model).
- 8 bundled Arabic Agent Skills, auto-loaded by trigger words and file types; new agent tools `skill`, `rtl_audit`, `rtl_repair`, `hijri`.
- Agents receive the current date (Gregorian + Hijri), weekday, local time and UTC offset.
- Known limits: "create new document" disabled; installer unsigned; no auto-update.
