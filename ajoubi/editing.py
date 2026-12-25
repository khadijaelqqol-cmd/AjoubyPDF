# -*- coding: utf-8 -*-
"""AjoubyPDF 1.7 editing foundation.

Page-object analysis, an exact display<->PDF coordinate mapper (zoom,
rotation and CropBox aware), selection/hit-testing and an extensible
command stack for editing operations.

The module never rewrites the original page content.  Text/image/shape
elements are selectable and inspectable; only PDF annotations are moved
by :func:`translate_annotations`, so there is no fake "text editing".
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .fitz_lazy import fitz


# ----------------------------------------------------------------------
# Data model
# ----------------------------------------------------------------------
@dataclass
class Element:
    """One selectable object on a page (all boxes in unrotated page space)."""

    kind: str                      # text | image | shape | annotation | font
    bbox: tuple                    # (x0, y0, x1, y1) page coordinates
    page_index: int = 0
    text: str = ""
    font: str = ""
    size: float = 0.0
    color: int = 0
    xref: int = 0
    subtype: str = ""
    movable: bool = False
    meta: dict = field(default_factory=dict)

    def rect(self):
        return fitz.Rect(*self.bbox)

    def display_rect(self, page, zoom=1.0):
        """Bounding box in widget pixels (rotation applied, then zoom)."""
        r = self.rect() * page.rotation_matrix
        return fitz.Rect(*(v * zoom for v in (r.x0, r.y0, r.x1, r.y1)))


@dataclass
class PageModel:
    width: float
    height: float
    rotation: int
    cropbox: tuple
    elements: list = field(default_factory=list)
    fonts: list = field(default_factory=list)

    def counts(self):
        out = {"text": 0, "image": 0, "shape": 0, "annotation": 0, "font": 0}
        for el in self.elements:
            out[el.kind] = out.get(el.kind, 0) + 1
        out["font"] = len(self.fonts)
        return out


class CoordinateMapper:
    """Exact mapping between widget pixels and unrotated PDF coordinates.

    ``zoom`` is the render scale, ``page.rotation`` is applied by MuPDF,
    and CropBox offsets are already reflected by ``page.rect``/text
    coordinates, so rotation is the only extra transform needed.
    """

    def __init__(self, page, zoom=1.0):
        self.page = page
        self.zoom = float(zoom)
        self.rotation = int(getattr(page, "rotation", 0) or 0)
        self.rect = page.rect
        self.cropbox = tuple(page.cropbox)

    def page_to_display(self, point):
        p = fitz.Point(point) * self.page.rotation_matrix
        return fitz.Point(p.x * self.zoom, p.y * self.zoom)

    def display_to_page(self, point):
        p = fitz.Point(point.x / self.zoom, point.y / self.zoom)
        return p * self.page.derotation_matrix

    def rect_to_display(self, rect):
        r = fitz.Rect(rect) * self.page.rotation_matrix
        return fitz.Rect(r.x0 * self.zoom, r.y0 * self.zoom,
                         r.x1 * self.zoom, r.y1 * self.zoom)

    def display_to_rect(self, rect):
        r = fitz.Rect(rect.x0 / self.zoom, rect.y0 / self.zoom,
                      rect.x1 / self.zoom, rect.y1 / self.zoom)
        return r * self.page.derotation_matrix

    def delta_to_page(self, dx, dy):
        p = fitz.Point(dx / self.zoom, dy / self.zoom)
        d = p * self.page.derotation_matrix
        return d.x, d.y


# ----------------------------------------------------------------------
# Page analysis
# ----------------------------------------------------------------------
_MOVABLE_ANNOTS = {
    "Text", "FreeText", "Stamp", "Square", "Circle", "Polygon", "Caret",
    "FileAttachment", "Sound", "Movie", "Screen", "Widget",
}


def _bbox_ok(bbox):
    try:
        r = fitz.Rect(bbox)
        return (not r.is_empty and not r.is_infinite and
                r.width < 100000 and r.height < 100000)
    except Exception:
        return False


def analyze_page(page, index=0, include_empty_text=False):
    """Recognise text runs, images, vector shapes, fonts and annotations."""
    model = PageModel(
        width=float(page.rect.width), height=float(page.rect.height),
        rotation=int(getattr(page, "rotation", 0) or 0),
        cropbox=tuple(page.cropbox))

    try:
        for block in page.get_text("dict").get("blocks", []):
            if block.get("type") == 1:      # embedded image block
                bbox = block.get("bbox")
                if _bbox_ok(bbox):
                    model.elements.append(Element(
                        "image", tuple(bbox), index,
                        xref=int(block.get("number", 0)),
                        subtype="inline"))
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "")
                    bbox = span.get("bbox")
                    if not _bbox_ok(bbox):
                        continue
                    if not include_empty_text and not text.strip():
                        continue
                    model.elements.append(Element(
                        "text", tuple(bbox), index, text=text,
                        font=str(span.get("font", "")),
                        size=float(span.get("size", 0) or 0),
                        color=int(span.get("color", 0) or 0),
                        subtype="span"))
    except Exception:
        pass

    # Image XObjects: one element per placement rectangle.
    try:
        for info in page.get_images(full=True):
            xref, w, h = int(info[0]), int(info[2]), int(info[3])
            for r in page.get_image_rects(xref):
                if _bbox_ok(tuple(r)):
                    model.elements.append(Element(
                        "image", tuple(r), index, xref=xref,
                        subtype="xobject",
                        meta={"width": w, "height": h}))
    except Exception:
        pass

    try:
        for d in page.get_drawings():
            bbox = d.get("rect")
            if _bbox_ok(tuple(bbox) if bbox else None):
                model.elements.append(Element(
                    "shape", tuple(bbox), index,
                    subtype=str(d.get("type", "path")),
                    meta={"fill": d.get("fill"), "color": d.get("color"),
                          "width": d.get("width")}))
    except Exception:
        pass

    try:
        for annot in page.annots() or []:
            rect = annot.rect
            subtype = annot.type[1] if annot.type else ""
            model.elements.append(Element(
                "annotation", tuple(rect), index,
                text=str(annot.info.get("content", "") or ""),
                xref=int(getattr(annot, "xref", 0) or 0),
                subtype=subtype, movable=subtype in _MOVABLE_ANNOTS,
                meta={"flags": int(getattr(annot, "flags", 0) or 0)}))
    except Exception:
        pass

    try:
        for f in page.get_fonts(full=True):
            model.fonts.append({
                "xref": int(f[0]), "ext": f[1], "type": f[2],
                "basefont": f[3], "name": f[4], "encoding": f[5]})
    except Exception:
        pass

    return model


# ----------------------------------------------------------------------
# Selection and hit testing
# ----------------------------------------------------------------------
_KIND_ORDER = {"annotation": 5, "text": 4, "image": 3, "shape": 2, "font": 1}


class Selection:
    """Multi-page selection with additive/toggle semantics."""

    def __init__(self):
        self.items = []

    def clear(self):
        self.items = []

    def add(self, element, toggle=False):
        if toggle and element in self.items:
            self.items.remove(element)
            return False
        if element not in self.items:
            self.items.append(element)
        return True

    def set(self, elements):
        self.items = list(elements)

    def remove_page(self, page_index):
        self.items = [e for e in self.items if e.page_index != page_index]

    def for_page(self, page_index):
        return [e for e in self.items if e.page_index == page_index]

    def page_indices(self):
        return sorted({e.page_index for e in self.items})

    def bounds(self, page=None):
        items = ([e for e in self.items if e.page_index == page.index]
                 if page is not None else self.items)
        if not items:
            return None
        r = fitz.Rect(items[0].bbox)
        for el in items[1:]:
            r |= fitz.Rect(el.bbox)
        return r

    def movable_items(self):
        return [e for e in self.items if e.movable]

    def __len__(self):
        return len(self.items)


def hit_test(elements, point, tolerance=2.0):
    """Topmost element under a page-space point."""
    p = fitz.Point(point)
    px, py = p.x, p.y
    best, best_score = None, -1
    for el in elements:
        if type(el) is Element:
            x0, y0, x1, y1 = el.bbox
        else:
            # Preserve duck-typed/custom elements that override rect().
            r = el.rect()
            x0, y0, x1, y1 = r.x0, r.y0, r.x1, r.y1
        if (x0 - tolerance <= px <= x1 + tolerance and
                y0 - tolerance <= py <= y1 + tolerance):
            width = max(0.0, x1 - x0)
            height = max(0.0, y1 - y0)
            score = _KIND_ORDER.get(el.kind, 0) * 1_000_000
            score -= width * height        # prefer the smallest match
            if score > best_score:
                best, best_score = el, score
    return best


def elements_in_rect(elements, rect):
    r = fitz.Rect(rect).normalize()
    out = []
    for el in elements:
        if r.contains(el.rect()) or r.intersects(el.rect()):
            out.append(el)
    return out


# ----------------------------------------------------------------------
# Editing commands (extensible undo/redo foundation)
# ----------------------------------------------------------------------
class Command:
    label = "edit"

    def apply(self):
        raise NotImplementedError

    def revert(self):
        raise NotImplementedError


class CommandStack:
    def __init__(self, limit=100):
        self.limit = max(1, int(limit))
        self._undo = []
        self._redo = []

    def push(self, command):
        command.apply()
        self._undo.append(command)
        if len(self._undo) > self.limit:
            self._undo.pop(0)
        self._redo.clear()

    def undo(self):
        if not self._undo:
            return False
        cmd = self._undo.pop()
        cmd.revert()
        self._redo.append(cmd)
        return True

    def redo(self):
        if not self._redo:
            return False
        cmd = self._redo.pop()
        cmd.apply()
        self._undo.append(cmd)
        return True

    def clear(self):
        self._undo.clear()
        self._redo.clear()

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)


def _find_annot(page, element):
    if element.kind != "annotation":
        return None
    try:
        for annot in page.annots() or []:
            if int(getattr(annot, "xref", 0) or 0) == element.xref:
                return annot
    except Exception:
        pass
    return None


def translate_annotations(page, elements, dx, dy, scale=1.0):
    """Move movable annotations by a page-space delta. Returns count moved.

    Original text/image/shape content is deliberately untouched.
    ``scale`` converts a widget delta to page space when needed; pass
    ``1 / zoom`` and the raw (unrotated) screen dx/dy.
    """
    dx, dy = float(dx) * scale, float(dy) * scale
    moved = 0
    for el in elements:
        if not el.movable or el.kind != "annotation":
            continue
        annot = _find_annot(page, el)
        if annot is None:
            continue
        r = annot.rect
        try:
            annot.set_rect(fitz.Rect(r.x0 + dx, r.y0 + dy,
                                     r.x1 + dx, r.y1 + dy))
            annot.update()
            moved += 1
        except Exception:
            continue
    return moved


class MoveAnnotationsCommand(Command):
    label = "move"

    def __init__(self, page, elements, dx, dy):
        self.page = page
        self.elements = list(elements)
        self.dx, self.dy = float(dx), float(dy)

    def apply(self):
        return translate_annotations(self.page, self.elements, self.dx, self.dy)

    def revert(self):
        return translate_annotations(self.page, self.elements,
                                     -self.dx, -self.dy)


# ----------------------------------------------------------------------
# Geometry helpers
# ----------------------------------------------------------------------
def normalize_rect(rect):
    r = fitz.Rect(rect).normalize()
    if r.is_empty or r.is_infinite:
        return None
    return r


def rotated_size(width, height, rotation):
    return (height, width) if int(rotation) % 180 else (width, height)


def union_rect(rects):
    rects = [fitz.Rect(r) for r in rects]
    if not rects:
        return None
    r = rects[0]
    for other in rects[1:]:
        r |= other
    return r


def zoom_for_pixels(width, height, max_pixels):
    """Clamp a render scale so a page never exceeds ``max_pixels``."""
    if width <= 0 or height <= 0:
        return 1.0
    return min(1.0, math.sqrt(float(max_pixels) / (width * height)))
