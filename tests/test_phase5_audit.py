# -*- coding: utf-8 -*-
"""Phase 5 stability/regression audit tests.

Covers reproducible defects fixed in Phase 5 plus targeted lifecycle stress:
* cancelled/aborted search must not cache partial hits;
* tab switch / re-entrant call during search must not corrupt tab state;
* persistent content-search service cancellation, invalidation, bounds and
  prompt shutdown while a scan is running;
* library refresh/rename/move/delete/thumbnail lifecycle.
"""

import collections
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pymupdf as fitz  # noqa: E402


def make_pdf(path, pages):
    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=400, height=600)
        page.insert_text((40, 60), text)
    doc.save(path)
    doc.close()


def _make_app():
    from ajoubi.qt_compat import QApplication, QSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                      tempfile.mkdtemp(prefix="ajouby_p5_qs_"))
    return QApplication.instance() or QApplication([])


def test_search_cancel_cache(tmp):
    from ajoubi.main_window import MainWindow

    app = _make_app()
    path = os.path.join(tmp, "cancel_many.pdf")
    pages = ["filler %d" % i for i in range(320)]
    pages[2] = "needle page two"
    pages[300] = "needle page three hundred"
    make_pdf(path, pages)

    w = MainWindow()
    w.resize(1100, 750)
    w.show()
    app.processEvents()
    assert w.load_file(path)
    app.processEvents()
    w._refit_timer.stop()
    real_doc = w.doc

    class CancelProxy:
        def __init__(self, doc, owner):
            self._doc = doc
            self._owner = owner

        def __getitem__(self, index):
            if index == 5:
                self._owner._search_cancel = True
            return self._doc[index]

        def __getattr__(self, name):
            return getattr(self._doc, name)

    w.doc = CancelProxy(real_doc, w)
    w.find_edit.setText("needle")
    w.do_search()
    assert sorted(w.search_hits) == [2], sorted(w.search_hits)
    assert w._tab_states[0].search_hits == {}, "partial hits were cached"
    assert w._tab_states[0].search_text == ""
    assert not w._search_cancel
    w.doc = real_doc

    # Repeating the same query must rescan and find both pages.
    w.find_edit.setText("needle")
    w.do_search()
    assert sorted(w.search_hits) == [2, 300], sorted(w.search_hits)
    assert sorted(w._tab_states[0].search_hits) == [2, 300]

    # Same guarantee for normalized mode (accent/case folding).
    arabic = os.path.join(tmp, "cancel_norm.pdf")
    norm_pages = ["filler %d" % i for i in range(40)]
    norm_pages[2] = "Rapport financier été"
    norm_pages[20] = "RAPPORT FINANCIER ÉTÉ"
    make_pdf(arabic, norm_pages)
    assert w.load_file(arabic)
    app.processEvents()
    w._refit_timer.stop()
    real_doc = w.doc
    w.act_normalized_search.setChecked(True)
    w.doc = CancelProxy(real_doc, w)
    w.find_edit.setText("Rapport financier ete")
    w.do_search()
    assert sorted(w.search_hits) == [2], sorted(w.search_hits)
    assert w._tab_states[0].search_hits == {}
    w.doc = real_doc
    w.find_edit.setText("Rapport financier ete")
    w.do_search()
    assert sorted(w.search_hits) == [2, 20], sorted(w.search_hits)
    assert sorted(w._tab_states[0].search_hits) == [2, 20]
    w._refit_timer.stop()
    w.close()
    app.processEvents()
    print("SEARCH CANCEL CACHE OK: exact + normalized rescan after cancel")


def test_search_tab_and_reentry(tmp):
    from ajoubi.main_window import MainWindow

    app = _make_app()
    p1 = os.path.join(tmp, "tabs_many.pdf")
    pages = ["filler %d" % i for i in range(50)]
    pages[2] = "needle two"
    pages[30] = "needle thirty"
    make_pdf(p1, pages)
    p2 = os.path.join(tmp, "tabs_second.pdf")
    make_pdf(p2, ["other document"])

    w = MainWindow()
    w.resize(1100, 750)
    w.show()
    app.processEvents()
    assert w.load_file(p1)
    app.processEvents()
    assert w.load_file(p2, new_tab=True)
    app.processEvents()
    w._refit_timer.stop()
    w.tab_bar.setCurrentIndex(0)
    app.processEvents()
    w.find_edit.setText("needle")
    real_doc0 = w.doc

    class SwitchProxy:
        def __init__(self, doc, owner):
            self._doc = doc
            self._owner = owner
            self._done = False

        def __getitem__(self, index):
            if index == 5 and not self._done:
                self._done = True
                # Simulate a real tab switch: the window now owns the other
                # document and the previous state stores the real document.
                self._owner.doc = self._doc
                self._owner.tab_bar.setCurrentIndex(1)
            return self._doc[index]

        def __getattr__(self, name):
            return getattr(self._doc, name)

    w.doc = SwitchProxy(real_doc0, w)
    w.do_search()
    assert w._active_tab == 1
    assert w._tab_states[1].search_hits == {}
    assert w._tab_states[1].search_text == ""
    assert w._tab_states[0].search_hits == {}
    assert w._tab_states[0].search_text == ""
    assert w.search_hits == {}
    assert not w._search_cancel

    w.tab_bar.setCurrentIndex(0)
    app.processEvents()
    w.find_edit.setText("needle")
    w.do_search()
    assert sorted(w.search_hits) == [2, 30], sorted(w.search_hits)

    # Re-entrant do_search during processEvents must not clobber the outer
    # search state.
    p3 = os.path.join(tmp, "reentry.pdf")
    pages = ["filler %d" % i for i in range(50)]
    pages[2] = "needle two"
    pages[20] = "other twenty"
    make_pdf(p3, pages)
    assert w.load_file(p3)
    app.processEvents()
    w._refit_timer.stop()
    real_doc = w.doc

    class ReenterProxy:
        def __init__(self, doc, owner):
            self._doc = doc
            self._owner = owner
            self._done = False

        def __getitem__(self, index):
            if index == 5 and not self._done:
                self._done = True
                self._owner.find_edit.setText("other")
                self._owner.do_search()
            return self._doc[index]

        def __getattr__(self, name):
            return getattr(self._doc, name)

    w.doc = ReenterProxy(real_doc, w)
    w.find_edit.setText("needle")
    w.do_search()
    assert sorted(w.search_hits) == [2], sorted(w.search_hits)
    assert w._tab_states[0].search_text == "needle"
    assert sorted(w._tab_states[0].search_hits) == [2]
    w.doc = real_doc
    w.find_edit.setText("other")
    w.do_search()
    assert sorted(w.search_hits) == [20], sorted(w.search_hits)

    # Replacing the document mid-search must abort and not leak hits into the
    # newly loaded document's tab state.
    p4 = os.path.join(tmp, "replace_mid.pdf")
    pages = ["filler %d" % i for i in range(50)]
    pages[2] = "needle two"
    make_pdf(p4, pages)
    p5 = os.path.join(tmp, "replace_new.pdf")
    make_pdf(p5, ["brand new document"])

    class ReplaceProxy:
        def __init__(self, doc, owner):
            self._doc = doc
            self._owner = owner
            self._done = False

        def __getitem__(self, index):
            if index == 5 and not self._done:
                self._done = True
                self._owner.doc = self._doc
                self._owner.load_file(p5)
            return self._doc[index]

        def __getattr__(self, name):
            return getattr(self._doc, name)

    assert w.load_file(p4)
    app.processEvents()
    w._refit_timer.stop()
    real_doc = w.doc
    w.doc = ReplaceProxy(real_doc, w)
    w.find_edit.setText("needle")
    w.do_search()
    assert w.file_path == p5
    assert w.search_hits == {}
    assert w._tab_states[0].search_hits == {}
    assert w._tab_states[0].search_text == ""
    assert not w._search_cancel
    w.find_edit.setText("brand")
    w.do_search()
    assert sorted(w.search_hits) == [0], sorted(w.search_hits)
    w._refit_timer.stop()
    w.close()
    app.processEvents()
    print("SEARCH TAB/REENTRY OK: no cross-tab cache corruption")


def test_content_service_phase5(tmp):
    from ajoubi import proc_tasks

    a = os.path.join(tmp, "svc_a.pdf")
    b = os.path.join(tmp, "svc_b.pdf")
    make_pdf(a, ["alpha one", "beta two"])
    make_pdf(b, ["gamma three", "delta four"])
    corrupt = os.path.join(tmp, "svc_corrupt.pdf")
    with open(corrupt, "wb") as handle:
        handle.write(b"%PDF-1.4\nnot really a pdf\n")
    blank = os.path.join(tmp, "svc_blank.pdf")
    make_pdf(blank, [""])
    missing = os.path.join(tmp, "svc_missing.pdf")
    items = [{"path": a}, {"path": b}, {"path": corrupt},
             {"path": blank}, {"path": missing}, {"bad": 1}]

    assert proc_tasks.search_content(items, "alpha") == [a]
    assert proc_tasks.search_content(items, "gamma") == [b]
    assert proc_tasks.search_content([{"path": corrupt}], "anything") == []
    assert proc_tasks.search_content([{"path": missing}], "anything") == []
    assert proc_tasks.content_service_running()

    # Rapid sequential requests return the right result every time.
    for i in range(60):
        if i % 2 == 0:
            assert proc_tasks.search_content(items, "alpha") == [a]
        else:
            assert proc_tasks.search_content(items, "gamma") == [b]

    # Delete / recreate / modify invalidation.
    os.remove(b)
    assert proc_tasks.search_content(items, "gamma") == []
    make_pdf(b, ["replacement text"])
    assert proc_tasks.search_content(items, "replacement") == [b]
    make_pdf(b, ["changed content"])
    assert proc_tasks.search_content(items, "changed") == [b]
    assert proc_tasks.search_content(items, "replacement") == []

    # Bounded cache helper.
    cache = collections.OrderedDict()
    state = [0]
    for i in range(10):
        proc_tasks._cache_store(cache, state, "p%d" % i,
                                {"chars": 100}, 250, 3)
    assert len(cache) == 2 and state[0] == 200, (len(cache), state[0])
    proc_tasks._cache_store(cache, state, "big", {"chars": 300}, 250, 3)
    assert len(cache) == 2 and state[0] == 200

    # Large document: cancellation leaves service usable, and shutdown while
    # a search is running does not wait for the whole scan.
    big = os.path.join(tmp, "svc_big.pdf")
    doc = fitz.open()
    for i in range(450):
        page = doc.new_page(width=595, height=842)
        page.insert_text((20, 30), ("word%d " % i) * 160, fontsize=4)
    doc.save(big)
    doc.close()
    t0 = time.perf_counter()
    assert proc_tasks.search_content([{"path": big}], "notthere",
                                     is_cancelled=lambda: True) is None
    assert time.perf_counter() - t0 < 3.0
    assert proc_tasks.content_service_running()

    result = {}

    def run_big():
        result["hits"] = proc_tasks.search_content([{"path": big}], "notthere")

    thread = threading.Thread(target=run_big)
    thread.start()
    time.sleep(0.15)
    t0 = time.perf_counter()
    proc_tasks.shutdown_content_service()
    shutdown_elapsed = time.perf_counter() - t0
    thread.join(8)
    assert not thread.is_alive()
    assert result.get("hits") is None, result
    assert shutdown_elapsed < 1.5, shutdown_elapsed
    assert not proc_tasks.content_service_running()

    # Service restarts cleanly after shutdown.
    assert proc_tasks.search_content([{"path": a}], "alpha") == [a]
    proc_tasks.shutdown_content_service()

    # Cold-start shutdown: worker not yet ready, shutdown must still return
    # promptly instead of waiting for the full scan.
    result = {}

    def run_big_cold():
        result["hits"] = proc_tasks.search_content([{"path": big}],
                                                   "notthere")

    thread = threading.Thread(target=run_big_cold)
    thread.start()
    time.sleep(0.05)
    t0 = time.perf_counter()
    proc_tasks.shutdown_content_service()
    cold_elapsed = time.perf_counter() - t0
    thread.join(8)
    assert not thread.is_alive()
    assert result.get("hits") is None, result
    assert cold_elapsed < 2.0, cold_elapsed
    assert not proc_tasks.content_service_running()

    # Idle timeout: a standalone service exits after the configured idle gap.
    import multiprocessing
    ctx = multiprocessing.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe(duplex=True)
    cancel = ctx.Event()
    proc = ctx.Process(target=proc_tasks.content_search_service,
                       args=(child_conn, cancel), kwargs={"idle_timeout": 0.4})
    proc.start()
    child_conn.close()
    proc.join(5)
    alive = proc.is_alive()
    if alive:
        proc.terminate()
        proc.join(2)
    parent_conn.close()
    assert not alive and proc.exitcode == 0, (alive, proc.exitcode)
    print("CONTENT SERVICE OK: rapid/invalidation/cancel/prompt shutdown/"
          " idle timeout (shutdown %.3fs)" % shutdown_elapsed)


def test_library_lifecycle(tmp):
    from ajoubi.qt_compat import Qt
    from ajoubi import library

    app = _make_app()
    paths = []
    for i in range(24):
        path = os.path.join(tmp, "lib_life_%02d.pdf" % i)
        make_pdf(path, ["library life item %d" % i])
        paths.append(path)
    from ajoubi.qt_compat import QSettings
    settings = QSettings(QSettings.IniFormat, QSettings.UserScope,
                         "AjoubyP5", "LibraryLife")
    settings.clear()
    store = library.LibraryStore(settings)
    assert store.add_paths(paths) == len(paths)
    assert store.add_paths(paths) == 0
    assert store.add_paths([paths[0].replace("\\", "/")]) == 0

    dlg = library.LibraryDialog(store)
    dlg.resize(900, 600)
    dlg.show()
    app.processEvents()
    assert dlg.list.count() == len(paths)
    first_row = dlg.list.item(0)
    first_path = first_row.data(Qt.UserRole)
    category = store.add_category("Work")
    assert store.toggle_favorite(first_path) is True
    assert store.assign_category(first_path, category) is True
    dlg._reload_categories()
    dlg._refresh()
    app.processEvents()
    index = dlg.category.findData(category)
    assert index >= 0
    dlg.category.setCurrentIndex(index)
    app.processEvents()
    assert dlg.list.count() == 1
    assert dlg.list.item(0) is first_row
    assert "★" in dlg.list.item(0).text()
    dlg.category.setCurrentIndex(dlg.category.findData(library.FILTER_ALL))
    app.processEvents()
    assert dlg.list.count() == len(paths)

    # Selection survives sort changes.
    dlg.list.setCurrentRow(5)
    selected = dlg.list.item(5).data(Qt.UserRole)
    dlg._sort = "name_desc"
    dlg._refresh()
    assert dlg.list.currentItem().data(Qt.UserRole) == selected
    dlg._sort = "date_asc"
    dlg._refresh()
    assert dlg.list.currentItem().data(Qt.UserRole) == selected
    for _ in range(40):
        dlg._refresh()
    assert dlg.list.count() == len(paths)

    # Thumbnail invalidation for delete / recreate / move.
    victim = paths[1]
    assert not store.thumbnail(victim).isNull()
    assert not store.thumbnail_is_stale(victim)
    os.remove(victim)
    assert store.thumbnail_is_stale(victim)
    pm = store.thumbnail(victim)
    assert pm is not None and not pm.isNull()
    assert not store.thumbnail_is_stale(victim)
    make_pdf(victim, ["recreated content"])
    assert store.thumbnail_is_stale(victim)
    store.thumbnail(victim)
    assert not store.thumbnail_is_stale(victim)
    moved = victim + ".moved.pdf"
    os.rename(victim, moved)
    assert store.thumbnail_is_stale(victim)
    store.thumbnail(victim)
    dlg._refresh()
    app.processEvents()
    assert dlg.list.count() == len(paths)

    # Removing a library entry clears its thumbnail caches and row.
    removed = paths[2]
    assert store.remove(removed) is True
    dlg._refresh()
    app.processEvents()
    assert dlg.list.count() == len(paths) - 1
    key = library._norm(removed)
    assert key not in store.thumbs and key not in store._thumb_sigs
    dlg.close()
    app.processEvents()
    print("LIBRARY LIFECYCLE OK: refresh/selection/thumbnail/delete/move")


def main():
    tmp = tempfile.mkdtemp(prefix="ajouby_p5_audit_")
    test_search_cancel_cache(tmp)
    test_search_tab_and_reentry(tmp)
    test_content_service_phase5(tmp)
    test_library_lifecycle(tmp)
    print("ALL PHASE 5 AUDIT TESTS PASSED")


if __name__ == "__main__":
    main()
