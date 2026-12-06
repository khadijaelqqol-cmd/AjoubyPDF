# -*- coding: utf-8 -*-
"""ترجمات الميزات الجديدة (تبويبات، تراجع، صفحات، وضع ليلي، OCR).

تبقى منفصلة حتى لا تُمس الملفات الكبيرة، وتُدمج في i18n بعدها.
"""

EXTRA = {
    "ar": {
        "tab_new": "فتح في تبويب جديد",
        "undo": "تراجع",
        "redo": "إعادة",
        "undo_done": "تم التراجع",
        "redo_done": "تمت الإعادة",
        "move_page_up": "نقل الصفحة لأعلى",
        "move_page_down": "نقل الصفحة لأسفل",
        "duplicate_page": "تكرار الصفحة",
        "insert_blank_page": "إدراج صفحة فارغة",
        "extract_page": "استخراج الصفحة الحالية",
        "page_moved": "تم نقل الصفحة",
        "page_duplicated": "تم تكرار الصفحة",
        "blank_page_added": "تمت إضافة صفحة فارغة",
        "page_extracted": "تم استخراج الصفحة",
        "dark_mode": "الوضع الليلي",
        "dark_mode_on": "تم تفعيل الوضع الليلي",
        "dark_mode_off": "تم إيقاف الوضع الليلي",
        "search_cancelled": "تم إلغاء البحث",
        "ocr_auto": "العربية + الفرنسية + الإنجليزية",
        "ocr_missing_lang": "حزم اللغة التالية غير مثبتة في Tesseract: {0}\n"
                            "سيتم استخدام المتوفر فقط. لتثبيت الحزمة نزّل ملف "
                            "traineddata المقابل وضعه في مجلد tessdata محلياً.",
        "ocr_offline": "OCR يعمل محلياً فقط؛ لا يُرسل المستند إلى أي خدمة "
                       "على الإنترنت.",
        "ocr_no_langs": "لم يتم العثور على حزم لغات Tesseract. ثبّت "
                        "tesseract-ocr وحزم ara/fra/eng للعمل دون إنترنت.",
        "ocr_install_help": "لم يُعثر على Tesseract تلقائياً.\n\n"
                            "التثبيت (مرة واحدة، ثم يعمل دون إنترنت):\n"
                            "1) ثبّت Tesseract-OCR من UB Mannheim.\n"
                            "2) أثناء التثبيت اختر حزم: Arabic، French، English.\n"
                            "3) أعد تشغيل Ajouby PDF.\n\n"
                            "أو أضف مسار tesseract.exe إلى PATH، أو اضبط "
                            "pytesseract.pytesseract.tesseract_cmd.",
        "signed_save_warning": "هذا المستند يحتوي توقيعاً رقمياً. الحفظ إلى "
                               "مسار مختلف أو إعادة الحفظ الكامل قد يُبطل "
                               "التوقيع. هل تريد المتابعة؟",
        "signed_edit_warning": "هذا المستند يحتوي توقيعاً رقمياً. حفظ "
                               "التعديلات قد يُبطل التوقيع حتى مع الحفظ "
                               "التزايدي. هل تريد المتابعة؟",
        "undo_memory": "حد ذاكرة التراجع والإعادة",
        "undo_memory_mb": "الحد الأقصى لذاكرة التراجع والإعادة معاً لكل تبويب "
                          "(ميغابايت):",
        "undo_memory_set": "تم ضبط حد ذاكرة التراجع والإعادة على {0} ميغابايت",
        "export_word_hint": "تحويل نصي مبسّط: يصدّر النص فقط ولا يضمن الحفاظ "
                            "على التنسيق أو الصور أو الجداول المعقّدة.",
        "export_excel_hint": "تحويل نصي مبسّط: يضع كل سطر في خلية واحدة ولا "
                             "يعيد بناء الجداول أو التنسيق الأصلي.",
        "signature_hint": "إدراج صورة توقيع داخل PDF فقط، وليس توقيعاً "
                          "رقمياً موثقاً أو مصدّقاً.",
        "library_content": "داخل الملفات",
        "library_content_hint": "البحث في النص الكامل لملفات PDF "
                                "(قد يستغرق وقتاً في المكتبات الكبيرة)",
        "library_searching_content": "جارٍ البحث داخل الملفات...",
    },
    "en": {
        "tab_new": "Open in new tab",
        "undo": "Undo",
        "redo": "Redo",
        "undo_done": "Undone",
        "redo_done": "Redone",
        "move_page_up": "Move page up",
        "move_page_down": "Move page down",
        "duplicate_page": "Duplicate page",
        "insert_blank_page": "Insert blank page",
        "extract_page": "Extract current page",
        "page_moved": "Page moved",
        "page_duplicated": "Page duplicated",
        "blank_page_added": "Blank page added",
        "page_extracted": "Page extracted",
        "dark_mode": "Dark mode",
        "dark_mode_on": "Dark mode enabled",
        "dark_mode_off": "Dark mode disabled",
        "search_cancelled": "Search cancelled",
        "ocr_auto": "Arabic + French + English",
        "ocr_missing_lang": "These Tesseract language packs are not "
                            "installed: {0}\nOnly the available ones will "
                            "be used. To add one, place its traineddata file "
                            "in the local tessdata folder.",
        "ocr_offline": "OCR runs locally only; no document is uploaded to any "
                       "online service.",
        "ocr_no_langs": "No Tesseract language packs were found. Install "
                        "tesseract-ocr with ara/fra/eng packs for offline "
                        "use.",
        "ocr_install_help": "Tesseract was not found automatically.\n\n"
                            "One-time setup (then it works fully offline):\n"
                            "1) Install Tesseract-OCR (UB Mannheim build).\n"
                            "2) Select the Arabic, French and English packs.\n"
                            "3) Restart Ajouby PDF.\n\n"
                            "Alternatively add tesseract.exe to PATH or set "
                            "pytesseract.pytesseract.tesseract_cmd.",
        "undo_memory": "Undo/redo memory limit",
        "undo_memory_mb": "Maximum undo+redo memory per tab (MB):",
        "undo_memory_set": "Undo/redo memory limit set to {0} MB",
        "export_word_hint": "Basic text conversion: exports text only and "
                            "does not guarantee complex layout, images or "
                            "tables.",
        "export_excel_hint": "Basic text conversion: one line per cell; it "
                             "does not rebuild the original tables or "
                             "formatting.",
        "signature_hint": "Places a signature image inside the PDF. This is "
                          "not a verified digital signature or certificate.",
        "library_content": "Inside files",
        "library_content_hint": "Search full PDF text (may take a moment "
                                "for large libraries)",
        "library_searching_content": "Searching inside files...",
        "signed_save_warning": "This document contains a digital signature. "
                               "Saving to a different path or a full rewrite "
                               "may invalidate it. Continue anyway?",
        "signed_edit_warning": "This document contains a digital signature. "
                               "Saving changes may invalidate it even with an "
                               "incremental save. Continue anyway?",
    },
    "fr": {
        "tab_new": "Ouvrir dans un nouvel onglet",
        "undo": "Annuler",
        "redo": "Rétablir",
        "undo_done": "Annulé",
        "redo_done": "Rétabli",
        "move_page_up": "Déplacer la page vers le haut",
        "move_page_down": "Déplacer la page vers le bas",
        "duplicate_page": "Dupliquer la page",
        "insert_blank_page": "Insérer une page vierge",
        "extract_page": "Extraire la page courante",
        "page_moved": "Page déplacée",
        "page_duplicated": "Page dupliquée",
        "blank_page_added": "Page vierge ajoutée",
        "page_extracted": "Page extraite",
        "dark_mode": "Mode sombre",
        "dark_mode_on": "Mode sombre activé",
        "dark_mode_off": "Mode sombre désactivé",
        "search_cancelled": "Recherche annulée",
        "ocr_auto": "Arabe + français + anglais",
        "ocr_missing_lang": "Ces packs de langue Tesseract ne sont pas "
                            "installés : {0}\nSeuls les packs disponibles "
                            "seront utilisés. Pour en ajouter un, placez son "
                            "fichier traineddata dans le dossier tessdata "
                            "local.",
        "ocr_offline": "L'OCR fonctionne uniquement en local ; aucun document "
                       "n'est envoyé à un service en ligne.",
        "ocr_no_langs": "Aucun pack de langue Tesseract trouvé. Installez "
                        "tesseract-ocr avec les packs ara/fra/eng pour un "
                        "usage hors ligne.",
        "ocr_install_help": "Tesseract n'a pas été trouvé automatiquement.\n\n"
                            "Installation unique (ensuite tout fonctionne hors "
                            "ligne) :\n"
                            "1) Installez Tesseract-OCR (build UB Mannheim).\n"
                            "2) Cochez les packs arabe, français et anglais.\n"
                            "3) Redémarrez Ajouby PDF.\n\n"
                            "Sinon, ajoutez tesseract.exe au PATH ou définissez "
                            "pytesseract.pytesseract.tesseract_cmd.",
        "undo_memory": "Limite mémoire annuler/rétablir",
        "undo_memory_mb": "Mémoire annuler+rétablir max par onglet (Mo) :",
        "undo_memory_set": "Limite mémoire annuler/rétablir fixée à {0} Mo",
        "export_word_hint": "Conversion texte simple : exporte le texte "
                            "seulement, sans garantir la mise en page, les "
                            "images ni les tableaux complexes.",
        "export_excel_hint": "Conversion texte simple : une ligne par cellule ; "
                             "ne reconstruit pas les tableaux ni le formatage "
                             "d'origine.",
        "signature_hint": "Insère une image de signature dans le PDF. Ce n'est "
                          "pas une signature numérique vérifiée.",
        "library_content": "Dans les fichiers",
        "library_content_hint": "Rechercher dans le texte complet des PDF "
                                "(peut prendre un moment)",
        "library_searching_content": "Recherche dans les fichiers...",
    },
}
