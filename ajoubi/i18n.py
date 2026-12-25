# -*- coding: utf-8 -*-
"""نظام تعدد اللغات - الإنجليزية افتراضية، 19 لغة مع دعم RTL للعربية والفارسية"""

import logging

from .translations_1 import PART1
from .translations_2 import PART2
from .translations_ui import UI_TRANSLATIONS
from .translations_extra import EXTRA
from .translations_19a import PART_A
from .translations_19b import PART_B
from .translations_19c import PART_C
from .translations_phase4 import PART4
from .translations_settings import SETTINGS_I18N

# ملاحظة: بدون إيموجي الأعلام لأن ويندوز لا يدعمها (تظهر حروفاً مثل SA/GB)
LANGUAGES = {
    "ar": ("العربية (Arabic)", True),
    "en": ("English", False),
    "fr": ("Français (French)", False),
    "es": ("Español (Spanish)", False),
    "de": ("Deutsch (German)", False),
    "it": ("Italiano (Italian)", False),
    "pt": ("Português (Portuguese)", False),
    "tr": ("Türkçe (Turkish)", False),
    "ru": ("Русский (Russian)", False),
    "zh": ("中文（简体）(Chinese)", False),
    "ja": ("日本語 (Japanese)", False),
    "ko": ("한국어 (Korean)", False),
    "hi": ("हिन्दी (Hindi)", False),
    "nl": ("Nederlands (Dutch)", False),
    "pl": ("Polski (Polish)", False),
    "sv": ("Svenska (Swedish)", False),
    "el": ("Ελληνικά (Greek)", False),
    "fa": ("فارسی (Persian)", True),
    "uk": ("Українська (Ukrainian)", False),
}


def _merge(*layers):
    """دمج قواميس اللغات طبقة فوق طبقة (دون استبدال جدول اللغة كاملاً)"""
    out = {}
    for layer in layers:
        for code, table in layer.items():
            out.setdefault(code, {}).update(table)
    return out


TRANSLATIONS = _merge(PART1, PART2, UI_TRANSLATIONS, EXTRA,
                      PART_A, PART_B, PART_C, PART4, SETTINGS_I18N)

DEFAULT_LANGUAGE = "en"
_current = DEFAULT_LANGUAGE
_logger = logging.getLogger("ajoubi.i18n")
_missing_logged = set()


def missing_translations():
    """Return {lang: [keys]} against the English key set."""
    base = set(TRANSLATIONS.get("en", {}))
    return {code: sorted(base - set(TRANSLATIONS.get(code, {})))
            for code in LANGUAGES
            if base - set(TRANSLATIONS.get(code, {}))}


def set_language(code):
    global _current
    if code in TRANSLATIONS:
        _current = code


def get_language():
    return _current


def is_rtl(code=None):
    return LANGUAGES.get(code or _current, (None, False))[1]


def available_languages():
    return list(LANGUAGES.keys())


def tr(key, *args):
    """ترجمة مفتاح مع fallback إلى الإنجليزية ثم المفتاح نفسه"""
    s = TRANSLATIONS.get(_current, {}).get(key)
    if s is None:
        # Never silently fall back: register every untranslated key once.
        marker = (_current, key)
        if marker not in _missing_logged:
            _missing_logged.add(marker)
            _logger.warning("missing translation %s:%s (using English)",
                            _current, key)
        s = TRANSLATIONS.get("en", {}).get(key, key)
    if args:
        try:
            return s.format(*args)
        except Exception:
            return s
    return s
