# الكاتب 0.1.3 — ملاحظات الإصدار

## الجديد

- **نسخة محمولة بدون تثبيت:** ملف `AlKatib_0.1.3_x64-portable.zip` لمن لا يستطيع التثبيت (أجهزة العمل مثلًا) أو يفضّل ذلك. فك الضغط في مكان دائم وشغّل `AlKatib.exe`.
- **اختصارات من داخل البرنامج:** في أول تشغيل للنسخة المحمولة يعرض «الكاتب» إضافة اختصار على سطح المكتب وفي قائمة ابدأ. وفي **الإعدادات ← النسخة المحمولة** يمكنك إعادة إنشائها أو إزالتها.
- **نقل المجلد بأمان:** إذا نقلت مجلد البرنامج فشغّله من مكانه الجديد مرة واحدة وسيحدّث الاختصارات تلقائيًا.

## أيّهما أختار؟

- **المثبّت (`_x64-setup.exe`)** — الخيار الموصى به لمعظم المستخدمين: يضيف الاختصارات، ويظهر في «إضافة البرامج أو إزالتها»، ويثبّت مكوّن WebView2 إن لم يكن موجودًا.
- **النسخة المحمولة (`_x64-portable.zip`)** — بدون تثبيت. تحتاج WebView2 الموجود في ويندوز 11 ومعظم أجهزة ويندوز 10.

الإعدادات والمفتاح مشتركة بين النسختين (محفوظة في حساب ويندوز الخاص بك).

## حدود معروفة

- الملفات غير موقّعة رقميًا: عند تحذير Windows اختر «معلومات إضافية» ← «تشغيل على أي حال» (للنسختين).
- «إنشاء مستند جديد» ما زال معطّلًا (قريبًا). لا تحديث تلقائي.

---

## 0.1.3 — Release notes (English)

- **Portable build:** `AlKatib_0.1.3_x64-portable.zip`, no install needed. Extract to a permanent folder and run `AlKatib.exe`.
- **In-app shortcuts:** on first launch the portable build offers Desktop and Start-menu shortcuts; Settings → Portable version re-creates or removes them. If the folder is moved, launching it from the new place repairs the shortcuts.
- Installer vs portable: the installer remains the recommended download (uninstall entry, WebView2 bootstrap). Both share the same settings in the user profile.
- Known limits: unsigned (SmartScreen "More info → Run anyway"); "create new document" disabled; no auto-update.
