# Ajouby PDF — Windows PDF Reader & Editor

[العربية](README.md) · **English**

A lightweight Windows desktop PDF reader and editor in the spirit of Adobe Acrobat, with a simple, child-friendly interface, full RTL support, and **19 languages**.

`Version 1.7.1` · `Windows 7 / 8 / 10 / 11 (64-bit)` · `19 languages` · `Arabic RTL`

---

## 🚀 Try AjoubyPDF 1.7.1

We invite Windows users to download and try AjoubyPDF 1.7.1.

- **Release:** [AjoubyPDF 1.7.1 source](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases/tag/v1.7.1)
- **Feedback and bugs:** [GitHub Issues](https://github.com/khadijaelqqol-cmd/AjoubyPDF/issues)

> **Source-only release.** 1.7.1 does **not** include a Windows installer (no `.exe`).
> You download the source and start it with `python main.py`.

### Requirements

- Windows 10 or 11, 64-bit (the only platform this release was tested on).
- Python **3.10 or newer** (tested on 3.14). During setup, tick **Add Python to PATH**.
- An internet connection for the first dependency install; the app works offline afterwards.
- OCR is optional and also needs Tesseract; every other feature works without it.

### Run it step by step

1. On the [release page](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases/tag/v1.7.1), download
   **`AjoubyPDF-1.7.1-source.zip`** and verify it against `SHA256SUMS.txt` on the same page.
2. Extract the ZIP to a normal folder, for example `C:\Users\<you>\AjoubyPDF`.
3. Open **Command Prompt** in that folder (type `cmd` in the folder's address bar and press Enter),
   then install the dependencies once:
   ```bat
   python -m pip install -r requirements.txt
   ```
4. Start the app:
   ```bat
   python main.py
   ```

If `python` is not recognised, install Python from [python.org](https://www.python.org/downloads/windows/)
and reopen Command Prompt.

> **Compatibility:** only Windows was tested. Wine, Windows Sandbox and other compatibility
> layers have **not** been tested or verified.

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

## What's new in 1.7.1

- **1.7.1 polish**: reliable Arabic/RTL and CJK fonts via a safe fallback chain, full 19-language PDF Library checks, an OCR manager with real progress/cancellation and packs that survive updates, and startup memory restored to the 1.6.0 level. The standalone custom uninstaller was removed in favour of the standard Windows uninstaller.
- **Element selection and moving**: a new select tool detects text, images, fonts, shapes and annotations, supports click and rubber-band multi-select, maps coordinates correctly across zoom, rotation and CropBox, and integrates with undo/redo. Only annotations can actually be moved; original text and images are selectable without pretending to re-edit original PDF text.
- **Complete 19-language localization**: every PDF Library and UI key is translated in all 19 languages, with RTL support, instant switching, and logging of any key that falls back to English.
- **OCR language manager**: discovers Tesseract and installed or installable packs, offers optional HTTPS downloads with SHA-256 verification and atomic safe installs, supports multiple languages per document and RTL, and keeps OCR fully offline once packs are installed.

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

## No installer in 1.7.1

This release is **source-only**: the Windows installers (`AjoubyPDF_Setup_win10.exe` and
`AjoubyPDF_Setup_win7.exe`) are **not** part of 1.7.1. Any future installers will be attached
to a later release on the [Releases page](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases).
Until then, use the source steps above.

---

## Build from source (developers)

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
1.7.1.

Optional signing requires a real certificate; without one the files stay
unsigned:

```bat
set AJOUBY_SIGN_CERT=C:\secure\ajouby.pfx
set AJOUBY_SIGN_PASSWORD=...
python scripts\release_security.py status
python scripts\release_security.py sign release\installers\*.exe
```

Output: `dist\AjoubyPDF-1.7.1-source.zip` - see [release/README.md](release/README.md).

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

## 🐞 Report a bug

Open an issue at <https://github.com/khadijaelqqol-cmd/AjoubyPDF/issues> and include:

- **Windows version** — for example Windows 11 23H2, 64-bit.
- **Python version** — run `python --version`.
- **Steps to reproduce** — what you did, what you expected, and what actually happened.
- **Error log** — attach `%LOCALAPPDATA%\AjoubyPDF\ajouby.log` (or the relevant lines)
  after removing personal data such as file paths, names and document content.

Screenshots help. Remove PDF content and any personal information before posting.

---

## Notes

- **Antivirus**: the app is not code-signed, and future PyInstaller builds may be flagged. Only add a folder to your exclusions if you trust the build.
- **OCR** requires [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) plus the `ara`, `fra` and `eng` traineddata packs, installed locally and available on `PATH` (or configured explicitly). It runs offline and never uploads documents.
- **Code signing**: no signed binaries are published for 1.7.1. `release_security.py` only signs when a real certificate is supplied and never labels an unsigned file as signed.
- Password-protected PDFs ask for the password once and are saved with the same protection.
- **Memory**: lazy page and thumbnail rendering, with a 12-megapixel zoom cap. A 500-page document measured around 140 MB total, about 110 MB of which is the Qt engine itself.

---

## Links

- [Install guide (for future installer builds)](docs/INSTALL.en.md)
- [دليل التثبيت (عربي)](docs/INSTALL.md)
- [User guide (English)](docs/USER_GUIDE.md)
- [دليل الاستخدام (عربي)](docs/دليل_الاستخدام.md)
- [Changelog](CHANGELOG.md)
- [Latest release](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases/latest)
- [All releases](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases)
- [Issues](https://github.com/khadijaelqqol-cmd/AjoubyPDF/issues)

---

Made with ❤️ — **Ajouby PDF** 1.7.1
