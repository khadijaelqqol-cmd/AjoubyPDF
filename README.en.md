# Ajouby PDF — Windows PDF Reader & Editor

[العربية](README_AR.md) · **English**

A lightweight Windows desktop PDF reader and editor in the spirit of Adobe Acrobat, with a simple, child-friendly interface, full RTL support, and **19 languages**. **English is the default interface and documentation language**; Arabic is fully supported with right-to-left layout.

`Version 1.8.1` · `Windows 7 / 8 / 10 / 11 (64-bit)` · `19 languages` · `English default` · `Arabic RTL`

---

## 🚀 Try AjoubyPDF 1.8.1

We invite Windows users to download, install and try AjoubyPDF 1.8.1.

- **Release:** [AjoubyPDF 1.8.1](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases/tag/v1.8.1)
- **Feedback and bugs:** [GitHub Issues](https://github.com/khadijaelqqol-cmd/AjoubyPDF/issues)
- **Arabic README:** [README_AR.md](README_AR.md)

> **Windows installers are included in 1.8.1.** Download `AjoubyPDF_Setup_win10.exe`
> (Windows 10/11, about 41 MB) or `AjoubyPDF_Setup_win7.exe` (Windows 7/8, about 33 MB)
> and verify it against `SHA256SUMS.txt` on the release page. The installers are **not
> code-signed**. Full steps: [Install guide](docs/INSTALL.en.md).

### Run from source (alternative)

### System requirements

- Windows 10 or 11, 64-bit (the only platform this release was tested on).
- Python **3.10 or newer** (tested on 3.14). During setup, tick **Add Python to PATH**.
- An internet connection for the first dependency install; the app works offline afterwards.
- OCR is optional and also needs Tesseract; every other feature works without it.

### Run it step by step

1. On the [release page](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases/tag/v1.8.1), download
   **`AjoubyPDF-1.8.1-source.zip`** and verify it against `SHA256SUMS.txt` on the same page.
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

## What's new in 1.8.1

- **Optional Rust acceleration**: native `ajoubi._native` module for Arabic/Persian digit normalization, page-range parsing and search-key normalization, with automatic Python fallback when the module is missing or disabled; parity-tested against 1.8.0 behavior.
- **Library content search**: searches text inside library PDFs through a persistent background worker with real cancellation, a bounded cache and prompt shutdown; normalized search ignores diacritics and alef variants.
- **Library stability**: reuses list rows without stale data, handles rename/move/delete refreshes safely, and destroys closed Library dialogs and combo popup frames (fixes a memory leak).
- **Search and tab stability**: never caches partial hits on cancellation, protects tab state during switches/re-entrant calls, and invalidates cached search results correctly.
- **UI reliability**: windows and dialogs fit the available screen (1280×720), including fractional display scaling in the Windows 7/8 build, and unexpected background-worker termination is reported instead of swallowed.
- **Kept from 1.8.0**: official installers, lighter bundle, faster startup and cleaner memory handling.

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
- **Settings**: switch the interface language at any time from **Edit → Settings…** (`Ctrl+,`). English is the default; choosing Arabic switches the whole interface to right-to-left.

---

## Languages

| | | | |
|---|---|---|---|
| 🇬🇧 **English (default)** | 🇸🇦 **العربية (Arabic — RTL)** | 🇫🇷 French | 🇪🇸 Spanish |
| 🇩🇪 German | 🇮🇹 Italian | 🇵🇹 Portuguese | 🇹🇷 Turkish |
| 🇷🇺 Russian | 🇨🇳 Chinese | 🇯🇵 Japanese | 🇰🇷 Korean |
| 🇮🇳 Hindi | 🇳🇱 Dutch | 🇵🇱 Polish | 🇸🇪 Swedish |
| 🇬🇷 Greek | 🇮🇷 Persian (RTL) | 🇺🇦 Ukrainian | |

English is the default interface language. The whole UI flips to right-to-left for Arabic and Persian, and the choice is saved automatically.

To switch between English and Arabic, open **Edit → Settings…** (`Ctrl+,`) and pick the language from the **Interface language** list, then click **OK**. The same choice is available in the **Language** menu for all 19 languages; it applies immediately.

> PDF Library text is available in Arabic and English. Other languages show the library text in English while the rest of the interface stays translated.

---

## Installers for 1.8.1

This release includes both Windows installers on the
[Releases page](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases/tag/v1.8.1):

- `AjoubyPDF_Setup_win10.exe` — Windows 10/11 (64-bit), about **41 MB**
- `AjoubyPDF_Setup_win7.exe` — Windows 7/8 (64-bit), about **33 MB**

Run the new installer over the old version to update: user settings in
`HKCU\Software\Ajouby\Ajouby PDF` are preserved. Uninstall through **Settings → Apps**
(the standard Windows uninstaller). The installers are **not code-signed**, so
SmartScreen may warn you. Steps and silent-install options: [Install guide](docs/INSTALL.en.md).
You can choose the application language during setup, or change it later from **Edit → Settings…** inside the app.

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

The build scripts run `scripts\prune_bundle.py` after PyInstaller to drop
unused layout-analysis models, Qt modules/plugins and optional NumPy from the
bundle (about 110 MB saved on Windows 10/11). `package_release.py` refuses
installers whose Windows `ProductVersion` does not match the application
version, so an old build cannot be published as 1.8.1.

Optional signing requires a real certificate; without one the files stay
unsigned:

```bat
set AJOUBY_SIGN_CERT=C:\secure\ajouby.pfx
set AJOUBY_SIGN_PASSWORD=...
python scripts\release_security.py status
python scripts\release_security.py sign release\installers\*.exe
```

Output: `dist\AjoubyPDF-1.8.1-source.zip` - see [release/README.md](release/README.md).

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
python tests/test_settings_language.py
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
- **Code signing**: no signed binaries are published for 1.8.1. `release_security.py` only signs when a real certificate is supplied and never labels an unsigned file as signed.
- Password-protected PDFs ask for the password once and are saved with the same protection.
- **Memory**: lazy page and thumbnail rendering, with a 12-megapixel zoom cap. The Windows 10/11 build uses about 135 MB working set at idle; opening a 200-page text PDF added about 33 MB and released it on close. The installed folder is about 124 MB (down from about 259 MB in 1.7.1).

---

## Links

- [Install guide (English)](docs/INSTALL.en.md)
- [دليل التثبيت (عربي)](docs/INSTALL.md)
- [User guide (English)](docs/USER_GUIDE.md)
- [دليل الاستخدام (عربي)](docs/دليل_الاستخدام.md)
- [Arabic README / النسخة العربية](README_AR.md)
- [Changelog](CHANGELOG.md)
- [Latest release](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases/latest)
- [All releases](https://github.com/khadijaelqqol-cmd/AjoubyPDF/releases)
- [Issues](https://github.com/khadijaelqqol-cmd/AjoubyPDF/issues)

---

Made with ❤️ — **Ajouby PDF** 1.8.1
