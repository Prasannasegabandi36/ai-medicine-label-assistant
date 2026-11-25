"""Read printed package text locally and offer only a tentative lookup term."""

from io import BytesIO
import re

from PIL import Image, ImageOps, UnidentifiedImageError


def read_package(data):
    import pytesseract
    try:
        with Image.open(BytesIO(data)) as original:
            if original.width * original.height > 24_000_000:
                return "", "", "Crop the photo around the package and try again."
            image = ImageOps.exif_transpose(original).convert("RGB")
        image.thumbnail((2400, 2400))
        words = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, timeout=15)
    except (UnidentifiedImageError, OSError, RuntimeError, ValueError, Image.DecompressionBombError):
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
    hint = "" if match else "Check the printed name, strength and form. Retake the photo if any are unclear."
    if not reliable:
        hint = "The text is unclear. Retake the photo in good light or type the details from the package."
    return text, match.group(1) if match else "", hint
