# Ajouby PDF — Windows PDF Reader & Editor

[العربية](README.md) · **English**

A lightweight Windows desktop PDF reader and editor in the spirit of Adobe Acrobat, with a simple, child-friendly interface, full RTL support, and **19 languages**.

`Version 1.5.1` · `Windows 7 / 8 / 10 / 11 (64-bit)` · `19 languages` · `Arabic RTL`

---

## ⬇️ Download

> Download the build for your Windows version directly from the **latest release**. All releases are on the **Releases** page.

| Windows version | Installer | Size | Download |
|---|---|---|---|
| **Windows 10 / 11** — 64-bit | `AjoubyPDF_Setup_win10.exe` | ≈ 102 MB | **[Direct download](../../releases/latest/download/AjoubyPDF_Setup_win10.exe)** |
| **Windows 7 / 8** — 64-bit (Win7 needs SP1) | `AjoubyPDF_Setup_win7.exe` | ≈ 46 MB | **[Direct download](../../releases/latest/download/AjoubyPDF_Setup_win7.exe)** |

- **Not sure which one?** Windows 10/11 → `win10`. Windows 7/8 → `win7`.
- **Windows 7** requires Service Pack 1 and [KB2999226](https://support.microsoft.com/help/2999226) (Universal C Runtime).
- **Windows XP is not supported.**
- The current installers are **not code-signed** (no signing certificate), so **SmartScreen** may warn you: click **More info** → **Run anyway**.
- Verify every release file with [SHA256SUMS.txt](release/SHA256SUMS.txt), or run
  `python scripts\release_security.py verify`.

Step-by-step: [Install guide](docs/INSTALL.en.md) · [دليل التثبيت بالعربية](docs/INSTALL.md)

---

## A simpler interface

![Home screen](docs/screenshots/04_home_en.png)

- **Clear home screen**: four large cards (Open, Images to PDF, Merge, User guide) instead of scattered menus.
- **Smart toolbar**: before a document is open only “Open”, “PDF Library” and “Guide” appear. Reading tools appear when a document opens, and drawing tools get their own row.
- **Drag and drop**: drop a PDF to open it, several images to make a PDF, or several PDFs to merge them.
- **Recent files** on the home screen and in the File menu, with a clear action.
- **PDF Library**: add files once, then search by name, sort by name or date added, group them into categories, mark favorites, and switch between grid and list views. Files stay where they are — the library never copies a PDF.
- **Thumbnails drawn only when needed**, and hidden automatically when the window is narrow.
- **Built-in user guide** (Guide button or `F1`) with a clickable table of contents.
- Large icons and hints, non-blocking success messages, and session restore (language, geometry, sidebar).

![Document view](docs/screenshots/05_document_en.png)

---

## What's new in 1.5.1

- **Stronger signature detection**: no longer relies on `SigFlags` alone; it scans `AcroForm`, `/FT /Sig`, `/V` and `/ByteRange` fields plus all objects, so hidden, multiple and unregistered signatures are detected.
- **Atomic incremental save**: a signed document is saved to a temporary copy, then checked for validity, retained signatures and unchanged original bytes before replacement. On failure the original stays untouched.
- **Clear P=3 limits**: signatures remain cryptographically valid after an edit, but PyMuPDF's incremental update rewrites the page object, so pyHanko classifies the P=3 edit as `OTHER`. The app never claims the edit is DocMDP-accepted; it warns explicitly before saving.
- **OCR documentation**: Tesseract and the `ara`, `fra`, `eng` pack requirements are documented in the README and install guide, with a clear message when a pack is missing.
- **Final EXE test**: the actual frozen build was exercised with multiprocessing, OCR and missing-pack messages, alongside the signature and save tests.
- **Release security**: SHA-256 for every release asset, a verification tool, and optional EXE signing support when a real certificate is available. Current files are unsigned.

Full history: [CHANGELOG.md](CHANGELOG.md)

---

## Features

- **Read**: zoom, fit width/page, page navigation, thumbnails, in-document search with highlighted hits.
- **Library**: a local PDF library with thumbnails, name search, categories, favorites, sorting, grid/list views, and opening files in the reader. Only original paths are stored.
- **Edit**: highlight text, sticky notes, freehand drawing, add text (**correct Arabic shaping and RTL via insert_htmlbox**), insert/delete/rotate pages, fill forms.
- **Sign**: insert a transparent PNG signature at a sensible size while keeping its aspect ratio. This is a **signature image inside the PDF**, not a verified or certificate-backed digital signature.
- **File tools**: merge, split (every N pages or ranges), compress, password-protect (AES-256), remove protection.
- **Convert**: pages to PNG/JPG, text export, **basic text export to Word and Excel**, images to PDF. Complex layout, images and tables are not guaranteed to be preserved.
- **OCR**: turn scanned documents into searchable PDFs locally (requires Tesseract and its language packs). No document is uploaded to an online service.

---

## Languages

| | | | |
|---|---|---|---|
| 🇸🇦 Arabic (primary — RTL) | 🇬🇧 English | 🇫🇷 French | 🇪🇸 Spanish |
| 🇩🇪 German | 🇮🇹 Italian | 🇵🇹 Portuguese | 🇹🇷 Turkish |
| 🇷🇺 Russian | 🇨🇳 Chinese | 🇯🇵 Japanese | 🇰🇷 Korean |
| 🇮🇳 Hindi | 🇳🇱 Dutch | 🇵🇱 Polish | 🇸🇪 Swedish |
| 🇬🇷 Greek | 🇮🇷 Persian (RTL) | 🇺🇦 Ukrainian | |

The whole UI switches to right-to-left for Arabic and Persian, and the choice is saved automatically.

> PDF Library text is available in Arabic and English. Other languages show the library text in English while the rest of the interface stays translated.

---

## Install in 3 steps

1. Download the right installer from the [Releases page](../../releases/latest).
2. Run it, then:
   - choose the **setup UI language** (English or العربية) and click OK;
   - choose the **application language** from the list and click Next;
   - finish the wizard.
3. Launch **Ajouby PDF** from the Start menu or the desktop shortcut.

You can change the app language at any time from the **Language** menu, or by reinstalling with another language.

### Silent install

```bat
AjoubyPDF_Setup_win10.exe /SILENT /CURRENTUSER /APPLANG=en
```

- `/APPLANG=` accepts `ar, en, fr, es, de, it, pt, tr, ru, zh, ja, ko, hi, nl, pl, sv, el, fa, uk`.
- Without `/APPLANG=` the installer uses the setup UI language, then Windows, then English.
- `/CURRENTUSER` installs without admin rights; omit it for a per-machine install.

---

## Run from source

```bash
python -m pip install -r requirements.txt
python main.py
```

Requires Python 3.10+ on Windows 10/11 (tested on Python 3.14).

### Windows 7/8 build

```bat
scripts\build_win7.bat
```

The script uses `Python38\python.exe` when present, otherwise `py -3.8`:

```bat
Python38\python.exe -m pip install -r requirements-win7.txt
```

### Build EXEs and installers

```bat
scripts\build_win10.bat
scripts\build_win7.bat
scripts\build_installers.bat
```

- `build_win10.bat` → `dist\AjoubyPDF_win10\AjoubyPDF.exe`
- `build_win7.bat` → `dist\AjoubyPDF_win7\AjoubyPDF_win7.exe`
- `build_installers.bat` → `dist\installers\` (requires [Inno Setup 6](https://jrsoftware.org/isdl.php))

Create a clean source archive for uploading through the GitHub website:

```bat
python scripts\make_source_zip.py
```

Prepare release assets and SHA-256 checksums for every file (including the
source archive when present), then verify them:

```bat
python scripts\package_release.py
python scripts\release_security.py verify
```

`package_release.py` refuses installers whose Windows `ProductVersion` does
not match the application version, so an old build cannot be published as
1.5.1.

Optional signing requires a real certificate; without one the files stay
unsigned:

```bat
set AJOUBY_SIGN_CERT=C:\secure\ajouby.pfx
set AJOUBY_SIGN_PASSWORD=...
python scripts\release_security.py status
python scripts\release_security.py sign release\installers\*.exe
```

Output: `dist\AjoubyPDF-1.5.1-source.zip` - see [release/README.md](release/README.md).

---

## Project layout

```
├── main.py                     # entry point + initial language logic
├── requirements.txt            # Windows 10/11 dependencies (PySide6)
├── requirements-win7.txt       # Windows 7/8 dependencies (pinned PySide2)
├── ajoubi/                     # application package
├── assets/                     # icon and logo
├── docs/                       # guides + screenshots
├── installer/                  # Inno Setup scripts (incl. 19-language page)
├── scripts/                    # build, packaging and helper scripts
├── tests/                      # UI, language and PDF operation tests
└── release/                    # release assets + SHA256SUMS.txt
```

> `build/`, `dist/` and `Python38/` are local build folders and are ignored by Git.

---

## Tests

```bash
python tests/test_ui.py
python tests/test_ui_home.py
python tests/test_library.py
python tests/test_lazy.py
python tests/test_word_excel.py
python tests/test_tabs_undo.py
python tests/test_tabs_state.py
python tests/test_ocr.py
python tests/test_release_security.py
python tests/test_version_consistency.py
python tests/test_language.py
python tests/test_installer_languages.py
```

---

## Notes

- **Antivirus** software may flag PyInstaller executables — add the install folder to your exclusions if that happens. The current app is not code-signed.
- **OCR** requires [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) plus the `ara`, `fra` and `eng` traineddata packs, installed locally and available on `PATH` (or configured explicitly). It runs offline and never uploads documents.
- **Code signing** is not enabled in the current installers. `release_security.py` only signs when a real certificate is supplied and never labels an unsigned file as signed.
- Password-protected PDFs ask for the password once and are saved with the same protection.
- **Memory**: lazy page and thumbnail rendering, with a 12-megapixel zoom cap. A 500-page document measured around 140 MB total, about 110 MB of which is the Qt engine itself.

---

## Links

- [Install guide (English)](docs/INSTALL.en.md)
- [دليل التثبيت (عربي)](docs/INSTALL.md)
- [User guide (English)](docs/USER_GUIDE.md)
- [دليل الاستخدام (عربي)](docs/دليل_الاستخدام.md)
- [Changelog](CHANGELOG.md)
- [Latest release](../../releases/latest)
- [All releases](../../releases)

---

Made with ❤️ — **Ajouby PDF** 1.5.1
