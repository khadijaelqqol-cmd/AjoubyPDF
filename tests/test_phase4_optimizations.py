# -*- coding: utf-8 -*-
"""Phase 4 tests: persistent content search, normalized UI search, library
row reuse/staleness, and large-document page geometry parity.

Run standalone:  python tests/test_phase4_optimizations.py
"""
import os
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def make_text_pdf(path, pages):
    import pymupdf as fitz
    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=400, height=600)
        page.insert_text((40, 60), text, fontsize=14)
    doc.save(path)
    doc.close()


def make_arabic_pdf(path):
    import pymupdf as fitz
    font = fitz.Font(fontfile=r"C:\Windows\Fonts\tahoma.ttf")
    doc = fitz.open()
    page = doc.new_page(width=520, height=700)
    tw = fitz.TextWriter(page.rect)
    y = 60
    lines = [
        ("المُحَاسَبَةُ المَالِيَّةُ لِلسَّنَةِ ٢٠٢٦", True),
        ("تقرير عـــام 2026", True),
        ("Rapport financier été — café", False),
        ("RAPPORT FINANCIER ANNUEL", False),
        ("Mixed English and French", False),
        ("العربية", True),
    ]
    for text, rtl in lines:
        if rtl:
            tw.append((40, y), text, font=font, fontsize=16, language="ar",
                      right_to_left=True)
        else:
            tw.append((40, y), text, font=font, fontsize=16)
        y += 38
    tw.write_text(page)
    doc.save(path)
    doc.close()


def test_content_service(tmp):
    from ajoubi import proc_tasks

    a = os.path.join(tmp, "content_a.pdf")
    b = os.path.join(tmp, "content_b.pdf")
    c = os.path.join(tmp, "content_c.pdf")
    make_text_pdf(a, ["alpha invoice 2026", "second page"])
    make_text_pdf(b, ["beta report only", "nothing else"])
    make_text_pdf(c, ["gamma notes", "alpha appears late"])

    items = [{"path": a}, {"path": b}, {"path": c}]
    # First call starts the persistent service; results match the original
    # all-tokens-on-one-page semantics.
    hits = proc_tasks.search_content(items, "alpha 2026")
    assert hits == [a], hits
    assert proc_tasks.content_service_running()
    hits = proc_tasks.search_content(items, "alpha")
    assert hits == [a, c], hits
    hits = proc_tasks.search_content(items, "alpha", is_cancelled=lambda: False)
    assert hits == [a, c], hits

    # Cache invalidation: replace file b with content matching a new query.
    os.remove(b)
    make_text_pdf(b, ["delta appeared", "alpha"])
    hits = proc_tasks.search_content(items, "delta")
    assert hits == [b], hits
    hits = proc_tasks.search_content(items, "alpha")
    assert hits == [a, b, c], hits

    # Cancellation returns None quickly, leaves the service usable.
    t0 = time.perf_counter()
    cancelled = proc_tasks.search_content(
        items, "alpha", is_cancelled=lambda: True)
    elapsed = time.perf_counter() - t0
    assert cancelled is None, cancelled
    assert elapsed < 3.0, elapsed
    assert proc_tasks.content_service_running()
    assert proc_tasks.search_content(items, "alpha 2026") == [a]

    proc_tasks.shutdown_content_service()
    assert not proc_tasks.content_service_running()
    print("CONTENT SERVICE OK: hits, cache invalidation, cancel, shutdown")


def test_library_content_search(tmp):
    from ajoubi.qt_compat import QApplication, QSettings
    from ajoubi import library, proc_tasks

    a = os.path.join(tmp, "dlg_content_a.pdf")
    b = os.path.join(tmp, "dlg_content_b.pdf")
    make_text_pdf(a, ["ordinary page one", "second page"])
    make_text_pdf(b, ["report with hidden needle 555", "last page"])
    settings = QSettings(QSettings.IniFormat, QSettings.UserScope,
                         "AjoubyP4", "DialogContent")
    settings.clear()
    store = library.LibraryStore(settings)
    assert store.add_paths([a, b]) == 2
    dlg = library.LibraryDialog(store)
    dlg.resize(800, 500)
    dlg.show()
    QApplication.processEvents()
    dlg.content_btn.setChecked(True)
    QApplication.processEvents()

    def search(query):
        dlg._search_timer.stop()
        dlg.search.blockSignals(True)
        dlg.search.setText(query)
        dlg.search.blockSignals(False)
        dlg._refresh()
        key = library._search_key(query)
        dlg._start_content_search()
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            QApplication.processEvents()
            if dlg._content_worker is None and dlg._content_query == key:
                break
            time.sleep(0.005)
        assert dlg._content_query == key, ("content search timed out", query)
        return set(dlg._content_matches)

    matches = search("hidden needle 555")
    assert matches == {b}, matches
    assert proc_tasks.content_service_running()
    # Second query reuses the persistent worker and cached page text.
    matches = search("hidden needle")
    assert matches == {b}, matches
    dlg.close()
    QApplication.processEvents()
    assert not proc_tasks.content_service_running()
    print("LIBRARY CONTENT WORKER OK: dialog integration + service shutdown")


def test_normalized_search(tmp):
    import pymupdf as fitz
    from ajoubi.main_window import (
        MainWindow, _norm_search_key, _normalized_page_hits,
    )

    path = os.path.join(tmp, "arabic_french.pdf")
    make_arabic_pdf(path)
    doc = fitz.open(path)
    page = doc[0]

    cases = [
        ("المحاسبة المالية", True),
        ("المُحَاسَبَةُ المَالِيَّةُ", True),
        ("المحاسبه الماليه", True),
        ("عام", True),
        ("عـــام", True),
        ("Rapport financier ete", True),
        ("Rapport financier été", True),
        ("RAPPORT FINANCIER ÉTÉ", True),
        ("cafe", True),
        ("CAFÉ", True),
        ("rapport financier annuel", True),
        ("mixed english", True),
        ("العربية", True),
        ("not-present-anywhere", False),
    ]
    for query, expected in cases:
        key = _norm_search_key(query)
        hits = _normalized_page_hits(page, key)
        assert bool(hits) == expected, (query, key, len(hits))
        for rect in hits:
            assert rect.width > 0 and rect.height > 0, (query, rect)

    # Exact MuPDF search semantics are untouched (diacritics/accent-free
    # query differs from the stored text), proving the modes are distinct.
    assert len(page.search_for("المحاسبة المالية")) == 0
    assert len(page.search_for("Rapport financier ete")) == 0
    assert len(page.search_for("2026")) >= 1
    doc.close()

    # UI mode: exact is default, normalized is opt-in, cache keys by mode,
    # and per-tab state restores the mode.
    w = MainWindow()
    assert w.load_file(path) is True
    assert not w.act_normalized_search.isChecked()
    w.find_edit.setText("Rapport financier ete")
    w.do_search()
    assert not w.search_hits, "exact search must not normalize accents"
    w.act_normalized_search.setChecked(True)
    w.find_edit.setText("Rapport financier ete")
    w.do_search()
    assert w.search_hits, "normalized search should find accent-folded text"
    norm_hits = sum(len(v) for v in w.search_hits.values())
    w.act_normalized_search.setChecked(False)
    w.find_edit.setText("Rapport financier ete")
    w.do_search()
    assert not w.search_hits, "exact mode must not reuse normalized cache"
    w.act_normalized_search.setChecked(True)
    w.find_edit.setText("المُحَاسَبَةُ المَالِيَّةُ")
    w.do_search()
    assert sum(len(v) for v in w.search_hits.values()) == norm_hits

    # Second tab starts exact; switching back restores normalized state.
    w.load_file(path, new_tab=True)
    assert not w.act_normalized_search.isChecked()
    w.tab_bar.setCurrentIndex(0)
    assert w.act_normalized_search.isChecked()
    assert w.find_edit.text() == "المُحَاسَبَةُ المَالِيَّةُ"
    assert sum(len(v) for v in w.search_hits.values()) == norm_hits
    w.tab_bar.setCurrentIndex(1)
    assert not w.act_normalized_search.isChecked()
    w._refit_timer.stop()
    w.close()
    print("NORMALIZED SEARCH OK: Arabic diacritics/tatweel, French accents,"
          " case, mixed, exact default, tab restore")


def test_page_geometry(tmp):
    import pymupdf as fitz
    from ajoubi.main_window import MainWindow

    docs = []
    d = fitz.open()
    p = d.new_page(width=400, height=600)
    p.set_rotation(90)
    p.set_cropbox(fitz.Rect(20, 30, 380, 570))
    docs.append(("rot90-crop", d))

    d = fitz.open()
    p = d.new_page(width=400, height=600)
    p.set_rotation(270)
    docs.append(("rot270", d))

    d = fitz.open()
    p = d.new_page(width=300, height=500)
    px = p.xref
    d.xref_set_key(px, "Rotate", "null")
    d.xref_set_key(2, "Rotate", "90")
    docs.append(("inherited-rot90", d))

    d = fitz.open()
    d.new_page(width=612, height=792)
    docs.append(("letter", d))

    for name, doc in docs:
        expected = []
        for i in range(doc.page_count):
            rect = doc[i].rect
            expected.append((rect.width, rect.height))
        path = os.path.join(tmp, "geom_%s.pdf" % name)
        doc.save(path)
        doc.close()
        w = MainWindow()
        assert w.load_file(path) is True
        assert w._page_sizes == expected, (name, expected, w._page_sizes)
        w._refit_timer.stop()
        w.close()
    print("PAGE GEOMETRY PARITY OK: cropbox, rotation, inherited rotation")


def test_library_reuse(tmp):
    from ajoubi.qt_compat import Qt
    from ajoubi import library

    paths = []
    for i in range(8):
        p = os.path.join(tmp, "lib_%d.pdf" % i)
        make_text_pdf(p, ["library item %d" % i])
        paths.append(p)

    from ajoubi.qt_compat import QSettings
    settings = QSettings(QSettings.IniFormat, QSettings.UserScope,
                         "AjoubyP4", "Reuse")
    settings.clear()
    store = library.LibraryStore(settings)
    assert store.add_paths(paths) == 8
    dlg = library.LibraryDialog(store)
    dlg.resize(900, 600)
    dlg.show()
    from ajoubi.qt_compat import QApplication
    QApplication.processEvents()
    assert dlg.list.count() == 8

    # Filtering to a subset preserves QListWidgetItem identity for kept rows,
    # and clearing the filter reuses the rows again.
    kept = dlg.list.item(0)
    kept_path = kept.data(Qt.UserRole)
    query = os.path.splitext(os.path.basename(kept_path))[0]
    dlg.search.setText(query)
    QApplication.processEvents()
    assert dlg.list.count() == 1
    assert dlg.list.item(0) is kept
    dlg.search.clear()
    QApplication.processEvents()
    assert dlg.list.count() == 8
    assert dlg.list.item(0).data(Qt.UserRole) == kept_path
    assert dlg.list.item(0) is kept

    # Selection survives filter narrowing and restoration.
    dlg.list.setCurrentRow(3)
    selected = dlg.list.item(3).data(Qt.UserRole)
    dlg.search.setText(os.path.splitext(os.path.basename(selected))[0])
    QApplication.processEvents()
    assert dlg.list.currentItem().data(Qt.UserRole) == selected
    dlg.search.clear()
    QApplication.processEvents()
    assert dlg.list.currentItem().data(Qt.UserRole) == selected

    # Sorting changes order without losing identity; sorted cache invalidates
    # when an item is renamed.
    dlg._sort = "name_desc"
    dlg._refresh()
    first_desc = dlg.list.item(0).data(Qt.UserRole)
    dlg._sort = "name_asc"
    dlg._refresh()
    first_asc = dlg.list.item(0).data(Qt.UserRole)
    assert first_desc != first_asc
    target = next(it for it in store.items
                  if it["path"] == first_asc)
    target["name"] = "zzz_renamed.pdf"
    dlg._refresh()
    assert dlg.list.item(0).data(Qt.UserRole) != first_asc

    # Thumbnail staleness: modifying the PDF invalidates the cached pixmap
    # and re-rendering updates the stored signature.
    p0 = paths[0]
    pm_before = store.thumbnail(p0)
    assert not pm_before.isNull()
    assert not store.thumbnail_is_stale(p0)
    time.sleep(0.02)
    import pymupdf as fitz
    d = fitz.open(p0)
    d[0].insert_text((40, 140), "changed content")
    d.saveIncr()
    d.close()
    assert store.thumbnail_is_stale(p0)
    pm_after = store.thumbnail(p0)
    assert not pm_after.isNull()
    assert not store.thumbnail_is_stale(p0)

    dlg.close()
    QApplication.processEvents()
    print("LIBRARY REUSE OK: item identity, selection, sort cache,"
          " thumbnail invalidation")


def test_main_window_lifecycle(tmp):
    from ajoubi.qt_compat import QApplication, QSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                      tempfile.mkdtemp(prefix="ajouby_p4_qs_"))
    app = QApplication.instance() or QApplication([])
    from ajoubi.main_window import MainWindow

    path = os.path.join(tmp, "lifecycle.pdf")
    make_text_pdf(path, ["page %d" % i for i in range(60)])
    w = MainWindow()
    w.resize(1100, 750)
    w.show()
    app.processEvents()
    assert w.load_file(path) is True
    app.processEvents()
    assert len(w.page_labels) == 60
    assert len(w._page_sizes) == 60
    w.goto_page(45)
    app.processEvents()
    # Closing while thumbnails/layout are pending must not raise
    # "document closed" from deferred visibility handlers.
    w._refit_timer.stop()
    w.close()
    app.processEvents()
    assert w.doc is None
    print("MAIN WINDOW LIFECYCLE OK: 60 pages, goto, clean close")


def main():
    from ajoubi.qt_compat import QApplication, QSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                      tempfile.mkdtemp(prefix="ajouby_p4_main_qs_"))
    QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp(prefix="ajouby_p4_")
    test_content_service(tmp)
    test_library_content_search(tmp)
    test_normalized_search(tmp)
    test_page_geometry(tmp)
    test_library_reuse(tmp)
    test_main_window_lifecycle(tmp)
    print("ALL PHASE 4 OPTIMIZATION TESTS PASSED")


if __name__ == "__main__":
    main()
