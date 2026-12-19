# الكاتب 0.1.1 — ملاحظات الإصدار

## الجديد والمُصلَح

- **ملفاتك الأصلية في أمان:** صار الوكلاء يعملون على نسخ من ملفاتك داخل مجلد الحفظ، ولا يلمسون مجلد الملفات الأصلي. واختيار المجلد نفسه للمصدر والحفظ مرفوض.
- **حكم المراجع أدق:** المراجع يصدر حكمه بشكل صريح (اعتماد أو طلب تصحيح)، فلا تُعتمد نتيجة رفضها المراجع.
- **حماية الملفات الأخرى:** لا يستطيع الوكلاء الوصول إلى أي ملف خارج مجلد العمل.
- **الختم يعمل من الواجهة:** يختم كل ملفات PDF في مجلد الملفات ويحفظ النسخ المختومة في مجلد الحفظ، بعد تأكيدك.
- **واجهة لا تتجمّد:** تبقى النافذة مستجيبة أثناء عمل الوكلاء، مع عرض مباشر لما يفعله كل وكيل (قراءة، تعديل، تحقق، حكم المراجع).
- **رسائل أوضح:** أخطاء المحرك تظهر بالعربية بدل المخرجات التقنية.
- **التراخيص:** ملف `THIRD_PARTY_NOTICES.txt` مضمّن في التثبيت.

## حدود معروفة

- «إنشاء مستند جديد» معطّل مؤقتًا (قريبًا).
- المثبّت غير موقّع رقميًا: عند تحذير Windows اختر «معلومات إضافية» ← «تشغيل على أي حال».
- لا تحديث تلقائي في هذا الإصدار.

## ملاحظة للترقية من 0.1.0

ثبّت 0.1.1 فوق الإصدار السابق مباشرة؛ الإعدادات ومفتاح API محفوظان. في 0.1.0 كانت مهام التحرير تعدّل الملفات في مجلد الملفات نفسه — احتفظ بنسخة احتياطية إن كنت استخدمتها.

---

## 0.1.1 — Release notes (English)

- Agents now edit **copies** in the output folder; the input folder is never modified (same input/output folder is refused).
- Reviewer approval is a structured verdict; a rejection can no longer be counted as success.
- Agent file access is confined to the job folder.
- Stamping from the GUI works: every PDF in the input folder is stamped into the output folder after confirmation.
- The window no longer freezes during agent runs; live per-agent progress is shown.
- Core errors surface as Arabic messages instead of raw stderr.
- `THIRD_PARTY_NOTICES.txt` ships with the installer; runtime dependencies are pinned (`app/docforge/scripts/constraints.txt`).
- Known limits: "create new document" disabled; installer unsigned; no auto-update.
