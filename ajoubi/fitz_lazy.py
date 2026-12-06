# -*- coding: utf-8 -*-
"""تحميل PyMuPDF عند أول استخدام فعلي بدل بدء التشغيل."""

class _FitzProxy:
    __slots__ = ("_module",)

    def __init__(self):
        object.__setattr__(self, "_module", None)

    def _load(self):
        module = self._module
        if module is None:
            try:
                import pymupdf as module  # PyMuPDF >= 2.0
            except ImportError:
                import fitz as module  # إصدارات أقدم
            object.__setattr__(self, "_module", module)
        return module

    def __getattr__(self, name):
        return getattr(self._load(), name)


fitz = _FitzProxy()
