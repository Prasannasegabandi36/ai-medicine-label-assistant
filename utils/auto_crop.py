"""Locate and read printed lines on a package using RapidOCR's bundled PP-OCRv4 models."""

from dataclasses import dataclass
from functools import lru_cache
import logging
import math
import re
from threading import Lock

from PIL import Image

_LOG = logging.getLogger(__name__)
_MODEL_LOCK = Lock()
_STRENGTH = re.compile(r"\d+(?:[.,]\d+)?\s*(?:mcg|[µμu]g|mg|g|ml|iu|units?)\b|\d\s*%", re.I)


@lru_cache(maxsize=1)
def _engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(det_limit_type="max", intra_op_num_threads=1, inter_op_num_threads=1)


@dataclass(frozen=True)
class Line:
    text: str
    box: tuple[int, int, int, int]

    @property
    def thickness(self):
        left, top, right, bottom = self.box
        return min(right - left, bottom - top)


def _nearby_line(anchor, lines):
    """Find lettering in the same column immediately before or after a strength."""
    l, t, r, b = anchor.box
    vertical = b - t > r - l
    if vertical:
        l, t, r, b = t, l, b, r
    candidates = []
    for line in lines:
        if line is anchor or not re.search(r"[^\W\d_]{3}", line.text):
            continue
        x1, y1, x2, y2 = line.box
        if vertical:
            x1, y1, x2, y2 = y1, x1, y2, x2
        overlap = min(r, x2) - max(l, x1)
        if overlap < 0.45 * min(r - l, x2 - x1) or x2 - x1 < y2 - y1:
            continue
        if not 0.5 * anchor.thickness <= line.thickness <= 2.5 * anchor.thickness:
            continue
        before = (y1 + y2) < (t + b)
        gap = t - y2 if before else y1 - b
        if -0.4 * anchor.thickness <= gap <= 1.8 * anchor.thickness:
            distance = max(0, gap) + (0 if before else 0.45 * anchor.thickness)
            candidates.append((distance, line))
    return min(candidates, key=lambda c: c[0])[1] if candidates else None


def _read_lines(image):
    # RapidOCR changes internal preprocessing state during inference.
    with _MODEL_LOCK:
        rows, _ = _engine()(image)
    lines = []
    for points, text, score in rows or []:
        if score < 0.85 or not text.strip():
            continue
        xs, ys = zip(*points)
        box = (max(0, math.floor(min(xs))), max(0, math.floor(min(ys))),
               min(image.width, math.ceil(max(xs))), min(image.height, math.ceil(max(ys))))
        if box[2] > box[0] and box[3] > box[1]:
            lines.append(Line(text.strip(), box))
    return lines


def detect_label_area(image):
    """Return the focus box in source pixels, its lines, and all reliable detected print."""
    width, height = image.size
    if min(width, height) < 12 or max(width, height) > 32 * min(width, height):
        return None, (), ()
    small = image.copy()
    small.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    rotated = False
    try:
        lines = _read_lines(small)
        strengths = [line for line in lines if _STRENGTH.search(line.text)]
        if not strengths:
            sideways = _read_lines(small.transpose(Image.Transpose.ROTATE_270))
            rotated_strengths = [line for line in sideways if _STRENGTH.search(line.text)]
            if rotated_strengths or (sideways and not lines):
                lines, strengths, rotated = sideways, rotated_strengths, True
    except Exception:
        _LOG.exception("Local text detection failed")
        return None, (), ()

    text_lines = tuple(line.text for line in lines)
    candidates = strengths or [line for line in lines if re.search(r"[^\W\d_]{4}", line.text)]
    if not candidates:
        return None, (), text_lines
    anchor = max(candidates, key=lambda line: line.thickness)
    neighbor = _nearby_line(anchor, lines)
    focus = [anchor, neighbor] if neighbor else [anchor]
    # Keep the OCR engine's reading order when composing the text preview.
    focus = [line for line in lines if line in focus]
    padding = max(2, round(anchor.thickness * 0.08))
    left = min(line.box[0] for line in focus) - padding
    top = min(line.box[1] for line in focus) - padding
    right = max(line.box[2] for line in focus) + padding
    bottom = max(line.box[3] for line in focus) + padding
    if rotated:
        left, top, right, bottom = top, small.height - right, bottom, small.height - left
    sx, sy = width / small.width, height / small.height
    crop = (max(0, math.floor(left * sx)), max(0, math.floor(top * sy)),
            min(width, math.ceil(right * sx)), min(height, math.ceil(bottom * sy)))
    return crop, tuple(line.text for line in focus), text_lines
