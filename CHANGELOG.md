# سجل التغييرات / Changelog

## 1.8.1 — 2026-12-24

### العربية

- **اللغة والإعدادات**: الإنجليزية هي الآن اللغة الافتراضية للواجهة ووثائق المشروع العامة، مع بقاء العربية واتجاه RTL وجميع اللغات الـ19، وإمكانية تبديل لغة الواجهة من **تحرير ← الإعدادات…** (`Ctrl+,`) مع تطبيق التغيير وحفظه فوراً، وREADME إنجليزي مرتبط بـ `README_AR.md`.
- **تسريع Rust اختياري**: وحدة أصلية `ajoubi._native` لتطبيع الأرقام العربية/الفارسية وتحليل نطاقات الصفحات وتوحيد مفاتيح البحث، مع رجوع تلقائي إلى Python عند غياب الوحدة أو تعطيلها، وتكافؤ مُختبَر مع سلوك 1.8.0.
- **بحث محتوى المكتبة**: بحث داخل نصوص ملفات المكتبة عبر عامل خلفي دائم مع إلغاء فعلي وذاكرة مؤقتة محدودة وإيقاف سريع عند الإغلاق، وبحث مُوحَّد يتجاهل التشكيل وفروق الهمزات.
- **استقرار المكتبة**: إعادة استخدام صفوف القائمة دون بيانات قديمة، وتحديث آمن عند إعادة التسمية/النقل/الحذف، وتحرير حوارات المكتبة وبوابات القوائم عند الإغلاق (إصلاح تسرّب ذاكرة).
- **استقرار البحث والتبويبات**: منع تخزين نتائج جزئية عند الإلغاء، وحماية حالة التبويبات أثناء التبديل أو إعادة الدخول، وإبطال صحيح لذاكرة البحث.
- **موثوقية الواجهة**: ملاءمة النوافذ والحوارات لمساحة الشاشة المتاحة (1280×720) بما في ذلك مقاييس العرض الكسرية في بناء ويندوز 7/8، والإبلاغ عن إنهاء عامل الخلفية غير المتوقع بدل كتمانه.
- **الاختبارات**: اختبارات تكافؤ Rust/Python واختبارات انحدار للمراحل 3–6 واختبار تبديل اللغة من الإعدادات؛ جميع وحدات الاختبار الـ27 تنجح في الوضع الأصلي ووضع Python الاحتياطي.

### English

- **Language and settings**: English is now the default UI and public-documentation language while Arabic RTL and all 19 languages remain, with an interface language switcher in **Edit → Settings…** (`Ctrl+,`) that applies and saves immediately, plus an English README linked to `README_AR.md`.
- **Optional Rust acceleration**: native `ajoubi._native` module for Arabic/Persian digit normalization, page-range parsing and search-key normalization, with automatic Python fallback when the module is missing or disabled; parity-tested against 1.8.0 behavior.
- **Library content search**: searches text inside library PDFs through a persistent background worker with real cancellation, a bounded cache and prompt shutdown; normalized search ignores diacritics and alef variants.
- **Library stability**: reuses list rows without stale data, handles rename/move/delete refreshes safely, and destroys closed Library dialogs and combo popup frames (fixes a memory leak).
- **Search and tab stability**: never caches partial hits on cancellation, protects tab state during switches/re-entrant calls, and invalidates cached search results correctly.
- **UI reliability**: windows and dialogs fit the available screen (1280×720), including fractional display scaling in the Windows 7/8 build, and unexpected background-worker termination is reported instead of swallowed.
- **Tests**: Rust/Python parity tests, Phase 3–6 regression tests and a Settings language-switch test; all 27 test modules pass in native and Python-fallback modes.

## 1.8.0 — 2026-12-18

### العربية

- **مثبّتات Windows الرسمية (Inno Setup)**: `AjoubyPDF_Setup_win10.exe` لويندوز 10/11 (نحو 41 MB) و`AjoubyPDF_Setup_win7.exe` لويندوز 7/8 (نحو 33 MB)، بترقية فوق الإصدار السابق، مع الحفاظ على الإعدادات والاختصارات وإلغاء تثبيت قياسي. المثبّتان **غير موقّعين رقمياً**.
- **تخفيف الحزمة**: إزالة نماذج تحليل التخطيط وملفات التطوير غير المستخدمة من PyMuPDF، ووحدات/ترجمات/إضافات Qt غير المستخدمة (Quick/QML/OpenGL/Network/Svg/Pdf)، وNumPy الاختياري؛ انخفض مجلد التثبيت من نحو 259 MB إلى نحو 124 MB (ويندوز 10/11) دون تغيير جودة العرض أو OCR.
- **أداء الإقلاع**: تطبيق QSS مرة واحدة بدل مرتين، وتخزين مؤقت محدود (256) للأيقونات المرسومة.
- **إدارة الموارد**: تحرير نماذج التحرير وسجل التعديل والبحث وكلمة المرور عند إغلاق التبويب أو النافذة.
- **تأكيد غياب الحذف الذاتي**: لا كود/زر/ترجمة/سكربت/ملف حذف ذاتي أو إلغاء تثبيت مخصص؛ يبقى مثبّت Windows القياسي فقط.
- **الاختبارات**: جميع اختبارات الوحدات + فحص ذاتي للنسخ المبنية (win10 وwin7) + تحديث الإصدار في الكود والتوثيق.

### English

- **Official Windows installers (Inno Setup)**: `AjoubyPDF_Setup_win10.exe` for Windows 10/11 (about 41 MB) and `AjoubyPDF_Setup_win7.exe` for Windows 7/8 (about 33 MB), upgrading in place over the previous version, preserving settings and shortcuts, with standard uninstall. Both installers are **not code-signed**.
- **Smaller bundle**: removed unused PyMuPDF layout-analysis models and development files, unused Qt modules/translations/plugins (Quick/QML/OpenGL/Network/Svg/Pdf), and optional NumPy; the installed folder shrank from about 259 MB to about 124 MB (Windows 10/11) with no change to rendering or OCR quality.
- **Startup performance**: the Qt stylesheet is applied once instead of twice, and drawn icons use a bounded 256-entry cache.
- **Resource handling**: edit models, edit history, search state and passwords are released when a tab or the window closes.
- **Self-delete removal confirmed**: no self-delete or custom-uninstaller code, button, translation, script or build file remains; only the standard Windows uninstaller is kept.
- **Tests**: all unit tests + self-test of the frozen builds (win10 and win7) + version consistency across code and documentation.

## 1.7.1 — 2026-12-08

### العربية

- **الخطوط وRTL/CJK**: سلسلة fallback آمنة (Segoe UI/Tahoma/Arial وخطوط CJK) تُطبَّق عند الإقلاع، مع إصلاح اقتطاع النصوص الفرنسية في قوائم المكتبة.
- **PDF Library باللغات الـ19**: تحقق وظيفي للعنوان والبحث والفرز والفئات والرسائل واتجاه RTL.
- **مدير OCR**: تقدّم رقمي وإلغاء فعلي (بلا ملفات `.part` أو ناقصة)، وحزم تُستخدم فعلياً بعد التنزيل عبر دليل tessdata مدمج، وتستمر بعد التحديث.
- **الأداء**: إعادة استهلاك ذاكرة الإقلاع إلى مستوى 1.6.0 عبر تحميل PyMuPDF كسولاً.
- **إزالة أداة إلغاء التثبيت المخصصة**: الاعتماد على إلغاء التثبيت القياسي في Windows (Settings → Apps)، دون مساس بملفات المستخدم أو حزم OCR.

### English

- **Fonts and RTL/CJK**: safe fallback chain (Segoe UI/Tahoma/Arial plus CJK fonts) applied at startup, and fixed French label truncation in the PDF Library.
- **PDF Library in all 19 languages**: functional checks for title, search, sorting, categories, messages and RTL.
- **OCR manager**: numeric progress and real cancellation (no `.part` or partial files), downloaded packs actually used through a merged tessdata directory, and persistence across updates.
- **Performance**: startup memory restored to the 1.6.0 level via lazy PyMuPDF loading.
- **Custom uninstaller removed**: the standard Windows uninstaller (Settings → Apps) is used instead, with no user files or OCR packs touched.

## 1.7.0 — 2026-12-07

### العربية

- **محرر PDF (أساس)**: كشف النصوص والصور والخطوط والأشكال والتعليقات، تحديد فردي أو متعدد بإطار مرن، تحويل إحداثيات دقيق عبر التكبير والتدوير وCropBox، ونقل التعليقات مع تكامل الإلغاء/الإعادة. النص والصور الأصلية تُحدَّد فقط دون ادّعاء تحرير نص PDF الأصلي.
- **تعريب كامل لـ 19 لغة**: إكمال جميع مفاتيح PDF Library والواجهة، مع RTL وتبديل فوري وتسجيل أي مفتاح يعود إلى الإنجليزية.
- **مدير لغات OCR**: اكتشاف Tesseract والحزم المثبّتة/القابلة للتثبيت، تنزيل اختياري عبر HTTPS مع تحقق SHA-256 وتثبيت ذرّي آمن، دعم عدة لغات لكل مستند واتجاه RTL، وعمل OCR دون إنترنت بعد التثبيت.
- **الاختبارات**: اختبارات جديدة للمحرر وواجهته وتعريب المكتبة ولغات OCR، مع نجاح جميع اختبارات 1.6.0.

### English

- **PDF editor foundation**: detects text, images, fonts, shapes and annotations; click and rubber-band multi-select; accurate coordinates across zoom, rotation and CropBox; annotation moving integrated with undo/redo. Original text and images are only selectable, with no claim of re-editing original PDF text.
- **Complete 19-language localization**: every PDF Library and UI key translated, with RTL, instant switching and logging of any English fallback.
- **OCR language manager**: discovers Tesseract and installed/installable packs, optional HTTPS downloads with SHA-256 verification and atomic safe installs, multiple languages per document and RTL, and fully offline OCR once packs are installed.
- **Tests**: new editor, editor-UI, library-localization and OCR-language tests, with all 1.6.0 tests still passing.

## 1.6.0 — 2026-12-06

### العربية

- **سرعة التشغيل:** تحميل PyMuPDF وفهرس المكتبة والأدلة عند أول استخدام فقط.
- **الذاكرة والتبويبات:** إعادة استخدام عناصر الصفحات، تحرير الصور المصغرة البعيدة وموارد المستند فور إغلاق التبويب.
- **البحث:** إعادة استخدام النتائج الصالحة، إلغاء البحث الطويل، وإبطال الكاش تلقائياً بعد أي تعديل.
- **الاستقرار:** تنظيف عمليات multiprocessing وأنابيبها عند الإغلاق، وسجل أخطاء دوّار بحد 512 KB ونسختين احتياطيتين دون كلمات مرور أو محتوى PDF.
- **الاختبارات:** 14 اختباراً + فحص الذاكرة والبحث والتبويبات والعمليات، مع الحفاظ على وظائف 1.5.1.

### English

- **Startup:** PyMuPDF, the library index and guides load on first use only.
- **Memory and tabs:** page widgets are reused; off-screen thumbnails and document resources are released as soon as a tab closes.
- **Search:** valid results are reused, long searches can be cancelled, and caches are invalidated automatically after edits.
- **Stability:** multiprocessing workers and pipes are cleaned up on close; a rotating 512 KB error log keeps two backups without passwords or PDF contents.
- **Tests:** all 14 project tests plus memory, search, tabs and worker-process validation, preserving every 1.5.1 feature.

## 1.5.1 — 2026-12-05

### العربية

- **كشف التوقيعات:** فحص `AcroForm` وحقول `/FT /Sig` و`/V` و`/ByteRange` وكل الكائنات، وليس `SigFlags` وحده. يشمل التوقيعات المخفية والمتعددة وغير المسجلة.
- **الحفظ التزايدي الذرّي:** حفظ على نسخة مؤقتة، والتحقق من سلامة الملف وبقاء التوقيعات وعدم تغيّر بايتات الأصل قبل الاستبدال. عند الفشل يبقى الأصل دون تغيير.
- **حدود P=3:** التوقيع يبقى صحيحاً تشفيرياً، لكن إعادة كتابة كائن الصفحة بواسطة PyMuPDF تجعل pyHanko يصنّف التعديل `OTHER`؛ يعرض البرنامج تحذيراً ولا يدّعي قبول DocMDP.
- **OCR:** توثيق متطلبات Tesseract وحزم `ara` و`fra` و`eng`، ورسالة واضحة عند غياب أي حزمة.
- **الاختبارات:** كشف التوقيعات المخفية/المتعددة، الحفظ الذرّي، اختبار EXE المجمّد الفعلي مع multiprocessing وOCR ورسائل غياب الحزم.

### English

- **Signature detection:** scans `AcroForm`, `/FT /Sig`, `/V`, `/ByteRange` and all objects instead of relying on `SigFlags` alone, covering hidden, multiple and unregistered signatures.
- **Atomic incremental save:** saves to a temporary copy and verifies document integrity, retained signatures and unchanged original bytes before replacement; the original is untouched on failure.
- **P=3 limits:** signatures stay cryptographically valid, but PyMuPDF page-object rewrites make pyHanko classify the edit as `OTHER`; the app warns and does not claim DocMDP acceptance.
- **OCR:** documents Tesseract and the `ara`, `fra`, `eng` pack requirements, with a clear message when a pack is missing.
- **Tests:** hidden/multiple signature detection, atomic save, and the actual frozen EXE with multiprocessing, OCR and missing-pack messages.

## 1.4.1 — 2026-12-03

### العربية

- **إصلاح التراجع/الإعادة:** ميزانية ذاكرة واحدة لقائمتي Undo وRedo لكل
  مستند، وتحرير أقدم اللقطات عند تجاوز الحد، مع عدم حذف حالة المستند الحالية.
  إذا فشل تحميل لقطة تُستعاد القوائم كما كانت بدلاً من فقدان السجل.
- **تحسين التبويبات:** حفظ واستعادة نص البحث ونتائجه والصفحة الحالية والتكبير
  لكل تبويب، وعدم اختلاط بيانات المستندات عند التبديل أو الإغلاق.
- **OCR:** التحقق من Tesseract وحزم `ara` و`fra` و`eng`، ورسالة واضحة عند
  غياب أي حزمة، وفشل آمن دون إغلاق البرنامج، مع بقاء المعالجة محلية فقط
  ودعم نصوص عربية RTL.
- **الأمان:** بيان SHA-256 يغطي كل ملفات الإصدار، أداة تحقق، ودعم اختياري
  لتوقيع EXE عند توفر شهادة حقيقية. الملفات الحالية **غير موقعة** ولا يُدّعى
  خلاف ذلك.
- **توضيح الحدود:** تحويل Word/Excel يصدّر النص فقط ولا يضمن التنسيق أو
  الجداول المعقّدة، وأداة التوقيع تدرج صورة داخل PDF وليست توقيعاً رقمياً
  موثقاً.
- **الاختبارات:** اختبارات للتبويبات، Undo/Redo على ملفات كبيرة، الحفظ
  وإعادة الفتح، الصفحات، التعليقات، البحث، OCR، وسلامة الإصدار.

### English

- **Undo/Redo fix:** one shared memory budget for both stacks per document,
  oldest snapshots are freed when the limit is exceeded, and the current
  document state is never discarded. A failed snapshot load restores the
  stacks instead of losing history.
- **Tab improvements:** search text, results, current page and zoom are saved
  and restored per tab; document data no longer leaks between tabs.
- **OCR:** detects Tesseract and the `ara`, `fra`, `eng` packs, shows a clear
  message for missing packs, fails safely without closing the app, stays fully
  offline, and preserves Arabic RTL text output.
- **Security:** SHA-256 manifest covers every release asset, includes a
  verification tool, and optional EXE signing support. Current installers are
  **unsigned** and are not described as signed.
- **Clearer limits:** Word/Excel export is text-only and does not guarantee
  complex layout or tables; the signature tool inserts an image into the PDF
  and is not a verified digital signature.
- **Tests:** tabs, undo/redo on large PDFs, save/reopen, page tools,
  annotations, search, OCR, and release integrity.

## 1.4.0 — 2026-12-01

### العربية

- **تبويبات متعددة:** فتح أكثر من PDF في نفس النافذة مع الحفاظ على الصفحة والتكبير
  والبحث وحالة كل مستند عند التبديل (`Ctrl+T` لتبويب جديد، وزر × للإغلاق).
- **تراجع/إعادة:** `Ctrl+Z` و`Ctrl+Y` للتدوير والحذف والإدراج والتعليقات والنماذج،
  مع حدّ ذاكرة آمن لكل تبويب.
- **إدارة صفحات إضافية:** نقل الصفحة لأعلى/أسفل، تكرارها، إدراج صفحة فارغة،
  واستخراج الصفحة الحالية إلى ملف مستقل.
- **وضع ليلي** كامل مع حفظ الاختيار، وأيقونات متوافقة مع الثيم.
- **OCR أفضل:** اختيار العربية+الفرنسية+الإنجليزية معاً، دقة 300DPI، واكتشاف
  حزم Tesseract المثبّتة محلياً والعمل دون إنترنت.
- **بحث المكتبة:** تطبيع عربي (التشكيل/الهمزات/التاء المربوطة) وبحث متعدد الكلمات
  في الاسم والمسار والفئة.
- إصلاحات استقرار متعددة في الحفظ والإغلاق والتبديل بين المستندات.

### English

- **Multiple tabs:** open several PDFs in one window while preserving page, zoom,
  search and edit state per document (`Ctrl+T`, close with ×).
- **Undo/Redo** (`Ctrl+Z` / `Ctrl+Y`) for rotate, delete, insert, annotations and
  forms, with a safe per-tab memory cap.
- **More page tools:** move page up/down, duplicate, insert blank page, and extract
  the current page to a separate file.
- **Full dark mode** with a saved preference and theme-aware icons.
- **Better OCR:** Arabic+French+English selection, 300 DPI, local Tesseract
  language-pack detection, fully offline.
- **Library search:** Arabic normalization (diacritics/hamza/taa marbuta) and
  multi-word matching across name, path and category.
- Stability fixes around saving, closing and switching documents.

## 1.3.0 — 2026-11-30

### العربية

**مكتبة PDF**

- زر «مكتبة PDF» في شريط الأدوات وقائمتي «ملف» و«أدوات» (اختصار `Ctrl+L`).
- إضافة ملفات PDF وعرض الاسم والصورة المصغّرة وعدد الصفحات والحجم وتاريخ الإضافة.
- بحث فوري بالاسم، وتصنيف داخل فئات قابلة للإنشاء، ومفضلة، وترتيب حسب الاسم أو تاريخ الإضافة.
- تبديل العرض بين الشبكة والقائمة، وفتح الملف في القارئ الحالي بنقرة مزدوجة.
- «حذف من المكتبة» يزيل السجل فقط ولا يحذف ملف PDF الأصلي.
- حفظ الفهرس والمفضلة والفئات في `QSettings` الموجود، دون نسخ ملفات PDF أو استخدام أي خدمة إنترنت.
- نصوص المكتبة بالعربية والإنجليزية، مع احتياطي إنجليزي لبقية اللغات.

### English

**PDF Library**

- “PDF Library” button in the toolbar and the File/Tools menus (`Ctrl+L`).
- Add PDFs and see name, thumbnail, page count, size and date added.
- Instant name search, creatable categories, favorites, and sorting by name or date added.
- Grid/list view toggle and double-click to open a file in the current reader.
- “Remove from library” deletes only the entry, never the original PDF.
- The index, favorites and categories are saved in the existing `QSettings` store — no PDFs are copied and no online service is used.
- Library text in Arabic and English, with an English fallback for other languages.

## 1.2.0 — 2026-11-19

### العربية

**المثبّت واللغات**

- المثبّت يسأل عن اللغة عند البدء: نافذة لغة واجهة التثبيت (العربية/الإنجليزية)، ثم صفحة **لغة البرنامج** بكل اللغات الـ19.
- اختيار اللغة يُكتب في `{app}\language.txt` ويُقرأ عند أول تشغيل.
- عند ترقية البرنامج بلغة مختلفة تُطبّق اللغة الجديدة؛ وإلا يبقى اختيار المستخدم المحفوظ في البرنامج.
- معامل `/APPLANG=` للتثبيت الصامت، و`/LANG=` للغة واجهة التثبيت.
- إزالة `language.txt` تلقائياً عند إلغاء التثبيت.
- توحيد قائمة لغات المثبّت مع قائمة لغات البرنامج، واختبار آلي يمنع اختلافهما.

**الإصلاحات**

- إصلاح انهيار ويندوز 7 عند فتح ملف PDF (عمر كائن الصورة في `_pix_to_qimage`).
- إصلاح الرسم الحر: استبدال `add_freehand_annot` غير الموجودة بـ `add_ink_annot`.
- إصلاح اسم أداة التوقيع الذي كان يظهر كنص خام `tool_sign`.
- حفظ آمن: إذا فشل الحفظ لا يُغلق المستند، وتُعاد فتح النسخة الأصلية، مع إعادة توثيق الملفات المحمية بكلمة مرور.
- سؤال قبل فتح ملف جديد أو إغلاق البرنامج مع تغييرات غير محفوظة.
- إعادة حساب «ملاءمة العرض» بعد استقرار التخطيط، فلا تظهر أشرطة تمرير أفقية غير ضرورية.
- تنظيف أزرار القوائم عند تغيير اللغة (لا تراكم في الذاكرة)، وإغلاق كل ملفات PDF حتى عند حدوث خطأ.
- دعم الأرقام العربية/الفارسية في نطاقات التقسيم (`١-٣`).
- لون الصورة المصغّرة لم يعد يتغير عند تحديدها.

**الواجهة والأداء**

- شاشة بداية جديدة بأربع بطاقات كبيرة، وشريط أدوات يظهر تدريجياً حسب الحالة.
- صور مصغّرة كسولة (حد أقصى ~40 صورة محفوظة) وتُخفى عند ضيق النافذة.
- دليل استخدام داخل البرنامج (F1) بفهرس قابل للنقر، بالعربية والإنجليزية.
- حد أقصى للتكبير 12 مليون بكسل وذاكرة مؤقتة للصور 32 MB.
- استعادة الجلسة: اللغة، حجم النافذة، الشريط الجانبي، وآخر الملفات.

### English

**Installer and languages**

- Setup now asks for the language first: a setup-UI dialog (Arabic/English), then an **Application language** page with all 19 languages.
- The choice is written to `{app}\language.txt` and read on first launch.
- Upgrading with a different installer language applies it; otherwise the user's saved in-app choice is preserved.
- `/APPLANG=` for silent installs and `/LANG=` for the setup UI language.
- `language.txt` is removed automatically on uninstall.
- Installer language list and app language list are kept in sync by an automated test.

**Fixes**

- Fixed the Windows 7 crash when opening a PDF (image object lifetime in `_pix_to_qimage`).
- Fixed freehand drawing by replacing the missing `add_freehand_annot` with `add_ink_annot`.
- Fixed the signature tool label showing the raw `tool_sign` key.
- Safe saving: a failed save keeps the document open, reopens the original, and restores password protection.
- Confirmation before opening another file or closing with unsaved changes.
- “Fit width” is recalculated after the layout settles, removing unnecessary horizontal scrollbars.
- Menu actions are rebuilt cleanly on language changes (no memory growth), and all PDFs are closed even after an error.
- Arabic/Persian digits are accepted in split ranges (`١-٣`).
- Thumbnail colour no longer changes when selected.

**UI and performance**

- New home screen with four large cards and a toolbar that appears progressively.
- Lazy thumbnails (about 40 cached) that hide automatically in narrow windows.
- Built-in user guide (F1) with a clickable index, in Arabic and English.
- 12-megapixel zoom cap and a 32 MB image cache.
- Session restore: language, window geometry, sidebar, and recent files.
