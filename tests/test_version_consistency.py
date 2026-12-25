# -*- coding: utf-8 -*-
"""التحقق من تطابق الإصدار 1.8.1 في الكود والتوثيق والمثبّتات."""

import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)

from ajoubi import __version__  # noqa: E402

VERSION = "1.8.1"
assert __version__ == VERSION, __version__


def read(relative):
    with open(os.path.join(root, relative), "r", encoding="utf-8") as fh:
        return fh.read()


versioned = [
    "README.md",
    "README.en.md",
    "README_AR.md",
    "CHANGELOG.md",
    "docs/INSTALL.md",
    "docs/INSTALL.en.md",
    "release/README.md",
]
for relative in versioned:
    text = read(relative)
    assert VERSION in text, "%s does not mention %s" % (relative, VERSION)

for relative in ("installer/installer_win10.iss", "installer/installer_win7.iss"):
    text = read(relative)
    assert "AppVersion=%s" % VERSION in text, relative
    assert "AppVerName=Ajouby PDF %s" % VERSION in text, relative
    assert "VersionInfoVersion=%s.0" % VERSION in text, relative
    assert "VersionInfoProductVersion=%s" % VERSION in text, relative

# لا تبقى إشارات قديمة داخل ملفات المستخدم الحالية (السجل ودليل النشر يستثنيان).
for relative in ("README.md", "README.en.md", "README_AR.md",
                 "docs/INSTALL.md", "docs/INSTALL.en.md"):
    assert not re.search(r"1\.4\.0", read(relative)), relative

# دليل النشر يجب أن يوضح أن المثبّتات الحالية 1.8.1 وغير موقّعة.
release_doc = read("release/README.md")
assert VERSION in release_doc and "ProductVersion" in release_doc
assert "غير موقّعة" in release_doc
assert "1.4.0" not in release_doc

# توضيح حدود التحويل والتوقيع في الواجهة/التوثيق، والإنجليزية افتراضية والعربية RTL.
ar = read("README_AR.md")
en = read("README.md")
assert "غير موقّعة" in ar and "ليست توقيعاً رقمياً" in ar
assert "not code-signed" in en.lower() and "not a verified" in en
assert "لا يضمن" in ar
assert "not guaranteed" in en
assert "[README_AR.md](README_AR.md)" in en
assert "[English](README.md)" in ar
assert "English is the default" in en
assert "الإنجليزية هي اللغة الافتراضية" in ar
install_ar = read("docs/INSTALL.md")
install_en = read("docs/INSTALL.en.md")
for code in ("ara", "fra", "eng"):
    assert code in install_ar and code in install_en, code

print("VERSION CONSISTENCY OK:", VERSION)
print("DOCUMENTED LIMITS + UNSIGNED STATUS OK")
print("ALL VERSION TESTS PASSED")
