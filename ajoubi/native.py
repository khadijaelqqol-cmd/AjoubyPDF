# -*- coding: utf-8 -*-
"""Optional lazy bridge to the Rust extension module ``ajoubi._native``.

The extension is imported only when a migrated function is actually called
(or when :func:`load` / :func:`is_available` is invoked). A missing or
unloadable ``.pyd`` never raises: callers transparently use the original
Python implementations in :mod:`ajoubi.pdf_ops`.

Set ``AJOURY_DISABLE_NATIVE=1`` to force the pure-Python path without
removing the compiled module.
"""

from __future__ import annotations

import os

DISABLE_ENV = "AJOURY_DISABLE_NATIVE"

# Falsy values keep the native module enabled; anything else disables it.
_FALSY = ("", "0", "false", "no", "off")

_loaded = False
_module = None


def _disabled():
    value = os.environ.get(DISABLE_ENV, "")
    return str(value).strip().lower() not in _FALSY


def _import_native():
    # Static relative import: PyInstaller's analysis discovers the extension
    # even though this function only runs on first use.
    from . import _native
    return _native


def load():
    """Return the native module, or ``None`` if disabled/missing.

    Never raises. The import is attempted at most once while enabled.
    """
    global _loaded, _module
    if _disabled():
        return None
    if _loaded:
        return _module
    _loaded = True
    try:
        _module = _import_native()
    except Exception:
        _module = None
    return _module


def function(name):
    """Return a callable exported by the native module, or ``None``.

    Lazy: the first call triggers the one-time import attempt.
    """
    module = load()
    if module is None:
        return None
    candidate = getattr(module, name, None)
    return candidate if callable(candidate) else None


def is_available():
    """True when the optional native extension is loaded and enabled."""
    return load() is not None


def reset():
    """Clear the cached import state (used by tests and diagnostics)."""
    global _loaded, _module
    _loaded = False
    _module = None
