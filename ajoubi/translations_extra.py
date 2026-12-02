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
        "ocr_auto": "العربية + الفرنسية + الإنجليزية",
        "ocr_missing_lang": "حزم اللغة التالية غير مثبتة في Tesseract: {0}\n"
                            "سيتم استخدام المتوفر فقط.",
        "ocr_no_langs": "لم يتم العثور على حزم لغات Tesseract. ثبّت "
                        "tesseract-ocr وحزم ara/fra/eng للعمل دون إنترنت.",
        "ocr_install_help": "لم يُعثر على Tesseract تلقائياً.\n\n"
                            "التثبيت (مرة واحدة، ثم يعمل دون إنترنت):\n"
                            "1) ثبّت Tesseract-OCR من UB Mannheim.\n"
                            "2) أثناء التثبيت اختر حزم: Arabic، French، English.\n"
                            "3) أعد تشغيل Ajouby PDF.\n\n"
                            "أو أضف مسار tesseract.exe إلى PATH، أو اضبط "
                            "pytesseract.pytesseract.tesseract_cmd.",
        "undo_memory": "حد ذاكرة التراجع",
        "undo_memory_mb": "الحد الأقصى لذاكرة التراجع لكل تبويب (ميغابايت):",
        "undo_memory_set": "تم ضبط حد ذاكرة التراجع على {0} ميغابايت",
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
        "ocr_auto": "Arabic + French + English",
        "ocr_missing_lang": "These Tesseract language packs are not "
                            "installed: {0}\nOnly the available ones will "
                            "be used.",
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
        "undo_memory": "Undo memory limit",
        "undo_memory_mb": "Maximum undo memory per tab (MB):",
        "undo_memory_set": "Undo memory limit set to {0} MB",
        "library_content": "Inside files",
        "library_content_hint": "Search full PDF text (may take a moment "
                                "for large libraries)",
        "library_searching_content": "Searching inside files...",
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
        "ocr_auto": "Arabe + français + anglais",
        "ocr_missing_lang": "Ces packs de langue Tesseract ne sont pas "
                            "installés : {0}\nSeuls les packs disponibles "
                            "seront utilisés.",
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
        "undo_memory": "Limite mémoire d'annulation",
        "undo_memory_mb": "Mémoire d'annulation max par onglet (Mo) :",
        "undo_memory_set": "Limite mémoire d'annulation fixée à {0} Mo",
        "library_content": "Dans les fichiers",
        "library_content_hint": "Rechercher dans le texte complet des PDF "
                                "(peut prendre un moment)",
        "library_searching_content": "Recherche dans les fichiers...",
    },
}
