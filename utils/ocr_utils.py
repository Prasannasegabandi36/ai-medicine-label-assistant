"""Read printed package text locally and offer only a tentative lookup term."""

from io import BytesIO
import re

from PIL import Image, ImageOps, UnidentifiedImageError

from utils.auto_crop import detect_label_area


def open_package_photo(data):
    with Image.open(BytesIO(data)) as original:
        if original.width * original.height > 24_000_000:
            raise ValueError("Crop the photo around the package and try again.")
        return ImageOps.exif_transpose(original).convert("RGB")


def original_box(rect, preview_size, original_size):
    """Map a selection on the preview to the same area on the upright original."""
    pw, ph = preview_size
    ow, oh = original_size
    left = max(0, min(ow, round(rect["left"] * ow / pw)))
    top = max(0, min(oh, round(rect["top"] * oh / ph)))
    right = max(0, min(ow, round((rect["left"] + rect["width"]) * ow / pw)))
    bottom = max(0, min(oh, round((rect["top"] + rect["height"]) * oh / ph)))
    return left, top, right, bottom


def read_package(data, box=None):
    try:
        image = open_package_photo(data)
        if box is not None:
            left, top, right, bottom = box
            if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                return "", "", "Select the printed area and try again."
            image = image.crop(box)
    except (UnidentifiedImageError, OSError, RuntimeError, ValueError, Image.DecompressionBombError):
        return "", "", "Could not read this photo. Retake it or enter the printed details below."
    return _read_image(image)


def _read_image(image):
    import pytesseract
    try:
        if max(image.size) > 2400:
            image = image.copy()
            image.thumbnail((2400, 2400))
        words = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, timeout=15)
    except (OSError, RuntimeError, ValueError):
        return "", "", "Could not read this photo. Retake it or enter the printed details below."
    lines = {}
    for i, token in enumerate(words["text"]):
        if token.strip():
            line = tuple(words[k][i] for k in ("block_num", "par_num", "line_num"))
            lines.setdefault(line, []).append((token.strip(), float(words["conf"][i])))
    text = "\n".join(" ".join(t for t, _ in row) for row in lines.values())
    reliable = [" ".join(t for t, _ in row) for row in lines.values() if min(c for _, c in row) >= 80]
    # Only prefill a printed identifier. Ordinary package text need not be a drug name.
    match = re.search(r"\b(?:NDC\s*[:#-]?\s*)?(\d{4,5}-\d{3,4}(?:-\d{1,2})?)\b", "\n".join(reliable), re.I)
    hint = ""
    if not reliable:
        hint = "The text is unclear. Retake the photo closer to the printed name and strength, or type the details below."
    return text, match.group(1) if match else "", hint


def scan_photo(image):
    """Read the full package for its NDC and automatically crop the detected print."""
    box, focus_lines, detected_lines = detect_label_area(image)
    transcript, code, hint = _read_image(image)
    if box:
        crop_text, _, crop_hint = _read_image(image.crop(box))
        # Use Tesseract's spacing only when both readers agree on the characters.
        expected = "".join("".join(focus_lines).split()).casefold()
        if not crop_hint and "".join(crop_text.split()).casefold() == expected:
            focus_lines = tuple(crop_text.splitlines())
        if hint:
            transcript = "\n".join(detected_lines)
        hint = ""
    return transcript, code, hint, box, focus_lines
