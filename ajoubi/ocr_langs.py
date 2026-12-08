# -*- coding: utf-8 -*-
"""Tesseract OCR language discovery and secure pack manager (1.7).

* discovers ``tesseract`` and every local ``tessdata`` directory;
* lists installed vs installable languages with size/RTL metadata;
* downloads ``tessdata_fast``/``tessdata_best`` from the official
  tesseract-ocr GitHub repositories over HTTPS only;
* verifies SHA-256 when a pinned hash is known and records the computed
  hash in a local manifest for later integrity checks;
* installs atomically (temp file + ``os.replace``) and never downloads
  all languages automatically;
* keeps OCR languages separate from the 19 UI languages.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import tempfile
import urllib.parse
import urllib.request
from dataclasses import dataclass

from . import pdf_ops

FAST_URL = ("https://raw.githubusercontent.com/tesseract-ocr/"
            "tessdata_fast/main/{code}.traineddata")
BEST_URL = ("https://raw.githubusercontent.com/tesseract-ocr/"
            "tessdata_best/main/{code}.traineddata")
MANIFEST_NAME = ".ajouby_ocr.json"
MAX_PACK_BYTES = 256 * 1024 * 1024
ALLOWED_HOSTS = {
    "raw.githubusercontent.com", "github.com", "objects.githubusercontent.com",
    "api.github.com",
}

# code: (English name, native name, RTL, approximate fast size in MB)
OCR_CATALOG = {
    "ara": ("Arabic", "العربية", True, 1.3),
    "eng": ("English", "English", False, 4.1),
    "fra": ("French", "Français", False, 2.0),
    "spa": ("Spanish", "Español", False, 2.2),
    "deu": ("German", "Deutsch", False, 2.7),
    "ita": ("Italian", "Italiano", False, 2.4),
    "por": ("Portuguese", "Português", False, 2.3),
    "tur": ("Turkish", "Türkçe", False, 1.5),
    "rus": ("Russian", "Русский", False, 2.0),
    "chi_sim": ("Chinese (Simplified)", "简体中文", False, 2.5),
    "chi_tra": ("Chinese (Traditional)", "繁體中文", False, 2.6),
    "jpn": ("Japanese", "日本語", False, 2.4),
    "kor": ("Korean", "한국어", False, 1.5),
    "hin": ("Hindi", "हिन्दी", False, 1.4),
    "nld": ("Dutch", "Nederlands", False, 2.1),
    "pol": ("Polish", "Polski", False, 2.0),
    "swe": ("Swedish", "Svenska", False, 1.9),
    "ell": ("Greek", "Ελληνικά", False, 1.3),
    "fas": ("Persian", "فارسی", True, 1.2),
    "ukr": ("Ukrainian", "Українська", False, 1.7),
    "heb": ("Hebrew", "עברית", True, 1.0),
    "urd": ("Urdu", "اردو", True, 1.1),
    "tha": ("Thai", "ไทย", False, 1.0),
    "vie": ("Vietnamese", "Tiếng Việt", False, 1.0),
    "ind": ("Indonesian", "Bahasa Indonesia", False, 1.2),
    "msa": ("Malay", "Bahasa Melayu", False, 1.2),
    "ces": ("Czech", "Čeština", False, 2.2),
    "dan": ("Danish", "Dansk", False, 2.0),
    "fin": ("Finnish", "Suomi", False, 2.4),
    "nor": ("Norwegian", "Norsk", False, 2.1),
    "ron": ("Romanian", "Română", False, 1.8),
    "hun": ("Hungarian", "Magyar", False, 2.2),
    "bul": ("Bulgarian", "Български", False, 1.4),
    "cat": ("Catalan", "Català", False, 1.7),
    "isl": ("Icelandic", "Íslenska", False, 1.7),
    "gle": ("Irish", "Gaeilge", False, 1.5),
    "lit": ("Lithuanian", "Lietuvių", False, 1.7),
    "lav": ("Latvian", "Latviešu", False, 1.7),
    "est": ("Estonian", "Eesti", False, 1.8),
    "slk": ("Slovak", "Slovenčina", False, 2.0),
    "slv": ("Slovenian", "Slovenščina", False, 1.9),
    "hrv": ("Croatian", "Hrvatski", False, 1.9),
    "srp": ("Serbian", "Српски", False, 1.6),
    "bos": ("Bosnian", "Bosanski", False, 1.6),
    "sqi": ("Albanian", "Shqip", False, 1.3),
    "mkd": ("Macedonian", "Македонски", False, 1.3),
    "hye": ("Armenian", "Հայերեն", False, 1.1),
    "kat": ("Georgian", "ქართული", False, 1.2),
    "aze": ("Azerbaijani", "Azərbaycan", False, 1.3),
    "kaz": ("Kazakh", "Қазақ", False, 1.1),
    "uzb": ("Uzbek", "Oʻzbek", False, 1.2),
    "tam": ("Tamil", "தமிழ்", False, 1.1),
    "tel": ("Telugu", "తెలుగు", False, 1.2),
    "kan": ("Kannada", "ಕನ್ನಡ", False, 1.2),
    "mal": ("Malayalam", "മലയാളം", False, 1.2),
    "ben": ("Bengali", "বাংলা", False, 1.3),
    "guj": ("Gujarati", "ગુજરાતી", False, 1.1),
    "pan": ("Punjabi", "ਪੰਜਾਬੀ", False, 1.1),
    "mar": ("Marathi", "मराठी", False, 1.2),
    "sin": ("Sinhala", "සිංහල", False, 1.2),
    "khm": ("Khmer", "ខ្មែរ", False, 1.1),
    "lao": ("Lao", "ລາວ", False, 1.0),
    "mya": ("Burmese", "မြန်မာ", False, 1.1),
    "amh": ("Amharic", "አማርኛ", False, 1.0),
    "swa": ("Swahili", "Kiswahili", False, 1.0),
    "afr": ("Afrikaans", "Afrikaans", False, 1.1),
    "epo": ("Esperanto", "Esperanto", False, 1.0),
    "lat": ("Latin", "Latina", False, 1.0),
    "yid": ("Yiddish", "ייִדיש", True, 1.0),
    # Remaining official tessdata models (kept separate from UI languages).
    "asm": ("Assamese", "অসমীয়া", False, 1.2),
    "aze_cyrl": ("Azerbaijani (Cyrillic)", "Азәрбајҹан", False, 1.3),
    "bel": ("Belarusian", "Беларуская", False, 1.6),
    "bod": ("Tibetan", "བོད་ཡིག", False, 1.0),
    "bre": ("Breton", "Brezhoneg", False, 1.0),
    "ceb": ("Cebuano", "Cebuano", False, 1.0),
    "chi_sim_vert": ("Chinese Simplified (vertical)", "简体中文（竖排）",
                     False, 2.4),
    "chi_tra_vert": ("Chinese Traditional (vertical)", "繁體中文（直排）",
                     False, 2.5),
    "chr": ("Cherokee", "ᏣᎳᎩ", False, 1.0),
    "cos": ("Corsican", "Corsu", False, 1.0),
    "cym": ("Welsh", "Cymraeg", False, 1.0),
    "deu_latf": ("German (Fraktur)", "Deutsch (Fraktur)", False, 2.7),
    "div": ("Dhivehi", "ދިވެހި", True, 1.0),
    "dzo": ("Dzongkha", "རྫོང་ཁ", False, 1.0),
    "enm": ("Middle English", "Middle English", False, 1.0),
    "eus": ("Basque", "Euskara", False, 1.4),
    "fao": ("Faroese", "Føroyskt", False, 1.1),
    "fil": ("Filipino", "Filipino", False, 1.2),
    "frk": ("Frankish", "Fränkisch", False, 1.0),
    "frm": ("Middle French", "Moyen français", False, 1.0),
    "fry": ("Frisian", "Frysk", False, 1.1),
    "gla": ("Scottish Gaelic", "Gàidhlig", False, 1.0),
    "glg": ("Galician", "Galego", False, 1.3),
    "grc": ("Ancient Greek", "Ἀρχαία Ἑλληνική", False, 1.2),
    "hat": ("Haitian Creole", "Kreyòl ayisyen", False, 1.0),
    "iku": ("Inuktitut", "ᐃᓄᒃᑎᑐᑦ", False, 1.0),
    "ita_old": ("Italian (Old)", "Italiano antico", False, 2.2),
    "jav": ("Javanese", "Basa Jawa", False, 1.1),
    "jpn_vert": ("Japanese (vertical)", "日本語（縦書き）", False, 2.2),
    "kat_old": ("Georgian (Old)", "ძველი ქართული", False, 1.1),
    "kir": ("Kyrgyz", "Кыргызча", False, 1.1),
    "kmr": ("Kurdish (Kurmanji)", "Kurdî", False, 1.2),
    "ltz": ("Luxembourgish", "Lëtzebuergesch", False, 1.1),
    "mlt": ("Maltese", "Malti", False, 1.1),
    "mon": ("Mongolian", "Монгол", False, 1.1),
    "mri": ("Maori", "Māori", False, 1.0),
    "nep": ("Nepali", "नेपाली", False, 1.2),
    "oci": ("Occitan", "Occitan", False, 1.1),
    "ori": ("Odia", "ଓଡ଼ିଆ", False, 1.1),
    "pus": ("Pashto", "پښتو", True, 1.0),
    "que": ("Quechua", "Runasimi", False, 1.0),
    "san": ("Sanskrit", "संस्कृतम्", False, 1.1),
    "snd": ("Sindhi", "سنڌي", True, 1.0),
    "srp_latn": ("Serbian (Latin)", "Srpski (latinica)", False, 1.5),
    "sun": ("Sundanese", "Basa Sunda", False, 1.0),
    "syr": ("Syriac", "ܣܘܪܝܝܐ", True, 1.0),
    "tat": ("Tatar", "Татарча", False, 1.1),
    "tgk": ("Tajik", "Тоҷикӣ", False, 1.0),
    "tir": ("Tigrinya", "ትግርኛ", False, 1.0),
    "ton": ("Tongan", "Lea faka-Tonga", False, 1.0),
    "uig": ("Uyghur", "ئۇيغۇرچە", True, 1.0),
    "uzb_cyrl": ("Uzbek (Cyrillic)", "Ўзбекча", False, 1.1),
    "yor": ("Yoruba", "Yorùbá", False, 1.0),
}

# UI language -> Tesseract code(s); used only for a support table.
UI_TO_TESS = {
    "ar": ("ara",), "en": ("eng",), "fr": ("fra",), "es": ("spa",),
    "de": ("deu",), "it": ("ita",), "pt": ("por",), "tr": ("tur",),
    "ru": ("rus",), "zh": ("chi_sim",), "ja": ("jpn",), "ko": ("kor",),
    "hi": ("hin",), "nl": ("nld",), "pl": ("pol",), "sv": ("swe",),
    "el": ("ell",), "fa": ("fas",), "uk": ("ukr",),
}

RTL_CODES = {code for code, meta in OCR_CATALOG.items() if meta[2]}


@dataclass
class OcrDiscovery:
    tesseract: str
    version: str
    tessdata_dirs: list
    installed: set
    manifest: dict

    def installed_languages(self):
        return sorted(self.installed)


def find_tesseract():
    cmd = pdf_ops.configure_tesseract()
    return cmd or ""


def tesseract_version(cmd=None):
    cmd = cmd or find_tesseract()
    if not cmd:
        return ""
    try:
        out = os.popen('"%s" --version' % cmd).read()
        first = out.splitlines()[0] if out else ""
        return first.strip()
    except Exception:
        return ""


def candidate_tessdata_dirs(tesseract_path=None):
    out = []
    env = os.environ.get("TESSDATA_PREFIX", "")
    if env:
        out.append(os.path.join(env, "tessdata")
                   if not env.rstrip("\\/").endswith("tessdata") else env)
    tesseract_path = tesseract_path or find_tesseract()
    if tesseract_path:
        base = os.path.dirname(os.path.abspath(tesseract_path))
        out += [os.path.join(base, "tessdata"),
                os.path.join(base, "share", "tessdata")]
    for root in (os.environ.get("LOCALAPPDATA", ""),
                 os.environ.get("APPDATA", "")):
        if root:
            out.append(os.path.join(root, "AjoubyPDF", "tessdata"))
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out.append(os.path.join(here, "tessdata"))
    seen, unique = set(), []
    for p in out:
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def _manifest_path(tessdata_dir):
    return os.path.join(tessdata_dir, MANIFEST_NAME)


def read_manifest(tessdata_dir):
    try:
        with open(_manifest_path(tessdata_dir), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_manifest(tessdata_dir, manifest):
    os.makedirs(tessdata_dir, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ajouby_ocr_", suffix=".json",
                               dir=tessdata_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, _manifest_path(tessdata_dir))
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def discover():
    tesseract = find_tesseract()
    dirs = [p for p in candidate_tessdata_dirs(tesseract) if os.path.isdir(p)]
    installed = set()
    manifest = {}
    for folder in dirs:
        try:
            for name in os.listdir(folder):
                if name.endswith(".traineddata"):
                    path = os.path.join(folder, name)
                    if os.path.getsize(path) > 1024:
                        installed.add(name[:-len(".traineddata")])
        except OSError:
            pass
        manifest.update(read_manifest(folder))
    return OcrDiscovery(tesseract, tesseract_version(tesseract),
                        dirs, installed, manifest)


def install_target_dir(preferred=None):
    """Pick a writable local tessdata folder (never a system folder)."""
    if preferred:
        return preferred
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AjoubyPDF", "tessdata")


def merged_tessdata_dir():
    """Derived directory that exposes every local pack to Tesseract at once."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AjoubyPDF", "merged", "tessdata")


def prepare_tessdata_env():
    """Point ``TESSDATA_PREFIX`` at a merged view of all local packs.

    Tesseract reads a single tessdata directory, so packs installed by this
    app under ``LOCALAPPDATA`` would otherwise be ignored because the engine
    keeps using its own install folder. We build a derived directory of
    hardlinks (copying only across volumes) and let Tesseract see the union of
    system + user packs. Existing packs are never modified or removed; only
    the derived cache is refreshed.

    An explicitly-set ``TESSDATA_PREFIX`` that is not our own merged dir is
    honoured unchanged, so callers can keep an isolated tessdata for tests."""
    merged = merged_tessdata_dir()
    current = os.environ.get("TESSDATA_PREFIX", "")
    if current and os.path.normcase(os.path.abspath(current)) != \
            os.path.normcase(os.path.abspath(merged)):
        return current
    merged_key = os.path.normcase(os.path.abspath(merged))
    try:
        os.makedirs(merged, exist_ok=True)
    except OSError:
        return ""

    def _mirror(src_dir, dst_dir):
        try:
            names = os.listdir(src_dir)
        except OSError:
            return
        for name in names:
            if name == MANIFEST_NAME:
                continue
            src = os.path.join(src_dir, name)
            dst = os.path.join(dst_dir, name)
            try:
                if os.path.isdir(src):
                    os.makedirs(dst, exist_ok=True)
                    _mirror(src, dst)
                    continue
                if os.path.exists(dst):
                    if os.path.getsize(dst) == os.path.getsize(src):
                        continue
                    os.remove(dst)
                try:
                    os.link(src, dst)
                except OSError:
                    shutil.copy2(src, dst)
            except OSError:
                continue

    for folder in candidate_tessdata_dirs():
        if not folder or not os.path.isdir(folder):
            continue
        if os.path.normcase(os.path.abspath(folder)) == merged_key:
            continue
        _mirror(folder, merged)
    os.environ["TESSDATA_PREFIX"] = merged
    return merged


def pack_size(code, variant="fast"):
    meta = OCR_CATALOG.get(code)
    if not meta:
        return 0
    size = meta[3]
    return int(size * (2.6 if variant == "best" else 1.0) * 1048576)


def is_rtl(code):
    return code in RTL_CODES


def normalize_lang_code(value):
    if isinstance(value, (list, tuple, set)):
        parts = list(value)
    else:
        parts = str(value or "").split("+")
    out = []
    for part in parts:
        code = str(part).strip()
        if code and code not in out and re.fullmatch(r"[A-Za-z0-9_]+", code):
            out.append(code)
    return "+".join(out)


def missing_languages(value, installed=None):
    installed = installed if installed is not None else discover().installed
    return [c for c in normalize_lang_code(value).split("+")
            if c and c not in installed]


def languages_table(installed=None):
    """The definitive UI-vs-OCR support table (19 UI languages)."""
    from .i18n import LANGUAGES
    installed = installed if installed is not None else discover().installed
    rows = []
    for ui_code, (name, rtl) in LANGUAGES.items():
        codes = UI_TO_TESS.get(ui_code, ())
        rows.append({
            "ui": ui_code, "name": name, "ui_rtl": bool(rtl),
            "ocr_codes": list(codes),
            "installed": all(c in installed for c in codes),
            "missing": [c for c in codes if c not in installed],
        })
    return rows


def installable_languages(installed=None):
    installed = installed if installed is not None else discover().installed
    out = []
    for code, (name, native, rtl, _size) in sorted(OCR_CATALOG.items()):
        out.append({
            "code": code, "name": name, "native": native, "rtl": rtl,
            "installed": code in installed,
            "fast_size": pack_size(code, "fast"),
            "best_size": pack_size(code, "best"),
        })
    return out


# ----------------------------------------------------------------------
# Secure download / atomic install
# ----------------------------------------------------------------------
def _check_url(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError("OCR packs must be downloaded over HTTPS")
    if parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("Untrusted OCR download host: %s" % parsed.hostname)
    return url


def _open_url(url, timeout=60):
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "AjoubyPDF/1.7"})
    try:
        ctx = ssl.create_default_context()
        return urllib.request.urlopen(req, timeout=timeout, context=ctx)
    except TypeError:  # older Python without context kwarg
        return urllib.request.urlopen(req, timeout=timeout)


class DownloadCancelled(Exception):
    """Raised when the progress callback asks to stop a download."""


def download_pack(code, dest_dir, variant="fast", expected_sha256=None,
                  opener=None, url=None, progress=None, force=False):
    """Download and atomically install one traineddata file.

    Returns ``{code, path, sha256, size, verified}``. When an expected
    SHA-256 is supplied the download is rejected on mismatch. The computed
    hash is always returned and stored in the local manifest.
    """
    code = normalize_lang_code(code)
    if not code or "+" in code:
        raise ValueError("one OCR language code is required")
    if variant not in ("fast", "best"):
        raise ValueError("variant must be fast or best")
    os.makedirs(dest_dir, exist_ok=True)
    final = os.path.join(dest_dir, code + ".traineddata")
    if os.path.isfile(final) and not force:
        manifest = read_manifest(dest_dir)
        return {"code": code, "path": final,
                "sha256": manifest.get(code, {}).get("sha256", ""),
                "size": os.path.getsize(final), "verified": True,
                "cached": True}
    url = url or (FAST_URL if variant == "fast" else BEST_URL).format(code=code)
    if opener is None:
        opener = _open_url
    fd, tmp = tempfile.mkstemp(prefix="." + code + "_", suffix=".part",
                               dir=dest_dir)
    digest = hashlib.sha256()
    size = 0
    try:
        with os.fdopen(fd, "wb") as out:
            with opener(url, timeout=60) as resp:
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_PACK_BYTES:
                        raise ValueError("OCR pack exceeds the size limit")
                    digest.update(chunk)
                    out.write(chunk)
                    if progress and progress(size) is False:
                        raise DownloadCancelled(
                            "OCR language download cancelled by user")
            out.flush()
            os.fsync(out.fileno())
        if size < 1024:
            raise ValueError("Downloaded OCR pack is empty or truncated")
        actual = digest.hexdigest()
        if expected_sha256 and actual.lower() != expected_sha256.lower():
            raise ValueError("SHA-256 mismatch for %s" % code)
        os.replace(tmp, final)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    manifest = read_manifest(dest_dir)
    manifest[code] = {"sha256": actual, "size": size, "variant": variant,
                      "source": url}
    write_manifest(dest_dir, manifest)
    return {"code": code, "path": final, "sha256": actual, "size": size,
            "verified": bool(expected_sha256), "cached": False}


def verify_installed(dest_dir):
    """Re-check manifest hashes against local traineddata files."""
    manifest = read_manifest(dest_dir)
    bad = []
    for code, meta in manifest.items():
        path = os.path.join(dest_dir, code + ".traineddata")
        if not os.path.isfile(path):
            bad.append((code, "missing"))
            continue
        if meta.get("sha256"):
            h = hashlib.sha256()
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
            if h.hexdigest() != meta["sha256"]:
                bad.append((code, "sha256 mismatch"))
    return bad


def install_languages(codes, dest_dir=None, variant="fast", confirmed=False,
                      expected_hashes=None, opener=None, progress=None):
    """Install several packs; refuses to run without user confirmation."""
    if not confirmed:
        raise PermissionError("OCR language installation requires consent")
    dest_dir = install_target_dir(dest_dir)
    expected_hashes = expected_hashes or {}
    results = []
    for code in normalize_lang_code(codes).split("+"):
        if not code:
            continue
        results.append(download_pack(
            code, dest_dir, variant=variant,
            expected_sha256=expected_hashes.get(code), opener=opener,
            progress=progress))
    return results


def pytesseract_config(lang_code, psm=3):
    lang = normalize_lang_code(lang_code) or "eng"
    return "--psm %d -l %s" % (int(psm), lang)


def remote_catalog(variant="fast", opener=None):
    """Optional refresh of available codes from the official GitHub API."""
    url = ("https://api.github.com/repos/tesseract-ocr/tessdata_%s/"
           "contents" % variant)
    _check_url(url)
    opener = opener or _open_url
    with opener(url, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    codes = set()
    for row in data if isinstance(data, list) else []:
        name = str(row.get("name", ""))
        if name.endswith(".traineddata"):
            codes.add(name[:-len(".traineddata")])
    return sorted(codes)
