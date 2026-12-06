# -*- coding: utf-8 -*-
"""تسجيل أخطاء التشخيص في ملف دوّار دون التأثير على الاستخدام."""

import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler

_LOGGER = logging.getLogger("ajouby")
_configured = False


def configure():
    global _configured
    if _configured:
        return
    _configured = True
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "AjoubyPDF")
    try:
        os.makedirs(folder, exist_ok=True)
        handler = RotatingFileHandler(
            os.path.join(folder, "ajouby.log"), maxBytes=512 * 1024,
            backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(message)s"))
        _LOGGER.addHandler(handler)
        _LOGGER.setLevel(logging.ERROR)
        _LOGGER.propagate = False
    except OSError:
        pass


def log_exception(context=""):
    _LOGGER.error("%s\n%s", context, traceback.format_exc())


def log_error(message):
    _LOGGER.error("%s", message)


def install_excepthook():
    previous = sys.excepthook

    def hook(exc_type, exc_value, exc_tb):
        _LOGGER.error("uncaught",
                      exc_info=(exc_type, exc_value, exc_tb))
        previous(exc_type, exc_value, exc_tb)

    sys.excepthook = hook
