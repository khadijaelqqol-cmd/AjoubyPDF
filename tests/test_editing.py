# -*- coding: utf-8 -*-
"""Phase 1: page analysis, coordinates, selection, move + undo."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pymupdf as fitz  # noqa: E402

from ajoubi import editing  # noqa: E402

tmp = tempfile.mkdtemp(prefix="ajouby_edit_")
path = os.path.join(tmp, "sample.pdf")
doc = fitz.open()
page = doc.new_page(width=600, height=800)
page.insert_text((100, 100), "Original text stays", fontsize=18)
page.draw_rect(fitz.Rect(100, 140, 300, 260), color=(1, 0, 0), width=2)
pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 32, 32), 0)
pix.clear_with(180)
page.insert_image(fitz.Rect(350, 100, 450, 200), pixmap=pix)
page.add_text_annot((120, 300), "Movable note")
doc.save(path)
doc.close()

doc = fitz.open(path)
page = doc[0]
model = editing.analyze_page(page)
counts = model.counts()
assert counts["text"] >= 1, counts
assert counts["image"] >= 1, counts
assert counts["shape"] >= 1, counts
assert counts["annotation"] >= 1, counts
assert any(e.font for e in model.elements if e.kind == "text")
print("PAGE ANALYSIS OK:", counts)

# --- coordinate mapper: zoom, rotation, CropBox round-trips -----------
m = editing.CoordinateMapper(page, zoom=1.75)
p = fitz.Point(120, 90)
back = m.display_to_page(m.page_to_display(p))
assert abs(back.x - p.x) < 0.01 and abs(back.y - p.y) < 0.01, (p, back)
r = editing.normalize_rect(m.display_to_rect(m.rect_to_display(
    fitz.Rect(10, 20, 110, 220))))
assert abs(r.x0 - 10) < 0.01 and abs(r.y1 - 220) < 0.01, r

page.set_rotation(90)
page.set_cropbox(fitz.Rect(20, 30, 580, 770))
m2 = editing.CoordinateMapper(page, zoom=2.0)
p2 = fitz.Point(100, 110)
back2 = m2.display_to_page(m2.page_to_display(p2))
assert abs(back2.x - p2.x) < 0.01 and abs(back2.y - p2.y) < 0.01, (back2)
assert m2.rotation == 90
assert m2.page_to_display(p2).x > 0
print("COORDINATES OK: rotation=%d crop=%s" % (
    page.rotation, tuple(round(v, 1) for v in m2.cropbox)))
page.set_rotation(0)
page.set_cropbox(fitz.Rect(0, 0, 600, 800))

# --- hit testing, multi-select, bounds --------------------------------
model = editing.analyze_page(page)
text_el = next(e for e in model.elements if e.kind == "text")
hit = editing.hit_test(model.elements, text_el.rect().top_left + (2, 2))
assert hit is not None and hit.kind == "text", hit
selection = editing.Selection()
selection.add(text_el)
annot_el = next(e for e in model.elements if e.kind == "annotation")
selection.add(annot_el)
assert len(selection) == 2
assert selection.bounds() is not None
in_box = editing.elements_in_rect(model.elements, text_el.rect())
assert text_el in in_box
selection.add(text_el, toggle=True)
assert len(selection) == 1
print("SELECTION OK: multi-select, toggle, bounds")

# --- generic command stack --------------------------------------------
class Counter(editing.Command):
    def __init__(self):
        self.value = 0

    def apply(self):
        self.value += 1

    def revert(self):
        self.value -= 1


stack = editing.CommandStack(limit=3)
cmd = Counter()
stack.push(cmd)
assert cmd.value == 1 and stack.can_undo
stack.undo()
assert cmd.value == 0 and stack.can_redo
stack.redo()
assert cmd.value == 1
print("COMMAND STACK OK")

# --- move annotation, keep original text intact, undo -----------------
before_text = page.get_text("text")
old = annot_el.rect()
cmd = editing.MoveAnnotationsCommand(page, [annot_el], 40, 25)
cmd.apply()
live = next(a for a in page.annots())
new = live.rect
assert abs(new.x0 - (old.x0 + 40)) < 0.5, (old, new)
assert abs(new.y0 - (old.y0 + 25)) < 0.5, (old, new)
assert page.get_text("text") == before_text
cmd.revert()
live = next(a for a in page.annots())
assert abs(live.rect.x0 - old.x0) < 0.5, (live.rect, old)
assert page.get_text("text") == before_text
print("MOVE + UNDO OK: original content untouched")

# --- text/image elements are not movable (no fake text editing) ------
assert not text_el.movable
assert editing.translate_annotations(page, [text_el], 10, 10) == 0
print("INTEGRITY OK: only annotations are movable")

doc.close()
print("PHASE 1 TESTS PASSED")
