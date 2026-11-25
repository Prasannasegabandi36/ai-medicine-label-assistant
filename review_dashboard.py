"""Visual components for the reader and its offline practice packages."""

from html import escape
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

STYLE = """
<style>
[data-testid="stMainBlockContainer"], .block-container {max-width:920px;padding-top:2.65rem;padding-bottom:4rem}
[data-testid="stHeader"] {background:transparent}
[data-testid="stAppViewContainer"] {background:#fafaf6}
[data-testid="stAppViewContainer"] h2, [data-testid="stAppViewContainer"] h3 {color:#173e38;letter-spacing:-.045em}
[data-testid="stVerticalBlockBorderWrapper"] {background:#fff}
div[data-testid="stRadio"] [role="radiogroup"] {gap:.4rem .65rem}
div[data-testid="stRadio"] [role="radiogroup"] label {padding:6px 11px;min-height:42px;
border-radius:9px;border:1px solid #cdd8d0;margin:0;background:#fff}
div[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) {background:#e7f1e9;border-color:#658b7c}
div[data-testid="stRadio"] [role="radiogroup"] label:focus-within {outline:2px solid #216455;outline-offset:2px}
.stButton button, .stDownloadButton button, .stFormSubmitButton button {min-height:44px}
.ml-hero {position:relative;overflow:hidden;background:#123e39;color:#fff;border-radius:22px;
padding:clamp(25px,4.4vw,48px);margin-bottom:.5rem}
.ml-brand{display:flex;align-items:center;gap:9px;color:#e5f2de;font:600 14px/1.4 Arial,sans-serif}
.ml-mark{display:inline-block;border-radius:12px;width:23px;height:12px;border:2px solid #d4ecc4;
background:linear-gradient(90deg,#d4ecc4 50%,transparent 50%);transform:rotate(-36deg)}
.ml-hero h1{font:normal clamp(40px,5.8vw,68px)/1.05 Georgia,serif!important;letter-spacing:-.055em!important;
color:white!important;margin:24px 0 10px;padding:0;max-width:78%;text-wrap:balance}
.ml-hero p{font:normal 16px/1.6 Arial,sans-serif;color:#e4f1e8;max-width:68%;margin:0}
.ml-blister{position:absolute;right:7%;top:23%;width:116px;height:148px;background:#b5c9b9;border-radius:18px;
border:4px solid #dce6d8;display:grid;grid-template-columns:repeat(2,1fr);gap:13px;padding:14px;
box-shadow:8px 10px 0 #092e2b;transform:rotate(13deg)}
.ml-blister i{border-radius:100%;background:radial-gradient(ellipse at 40% 26%,#fffdee 18%,#f3f0dc 55%,#adb4a4 80%);box-shadow:1px 2px 2px #819889}
.ml-product {border-left:4px solid #267862;background:#eff5ed;padding:15px 18px;border-radius:0 8px 8px 0;color:#163b36}
.ml-product b {display:block;font-size:20px}.ml-product span {display:block;margin-top:3px;overflow-wrap:anywhere}
.ml-text {color:#203e39;white-space:pre-line;overflow-wrap:anywhere;font:inherit;line-height:1.6}
.ml-warning {background:#fff5da;border-left:4px solid #946200;padding:14px 17px;border-radius:0 8px 8px 0;margin:7px 0;color:#433817}
.ml-warning .ml-scroll{max-height:12rem;overflow:auto;scrollbar-gutter:stable;padding-right:6px}.ml-warning small{display:block;margin-top:6px;color:#655122}
.ml-warning strong{display:block;margin-bottom:5px}.ml-warning div{white-space:pre-line;overflow-wrap:anywhere}
@media(max-width:600px){[data-testid="stMainBlockContainer"],.block-container{padding:1.75rem 1rem 3rem}
.ml-blister{display:none}.ml-hero h1,.ml-hero p{max-width:100%}.ml-hero{border-radius:15px}}
</style>
"""

HERO = """<header class="ml-hero"><div class="ml-brand"><i class="ml-mark" aria-hidden="true"></i>
AI Medicine Label Assistant</div><h1>Read a medicine label</h1>
<p>Start with the package. Check the match, then explore its uses and warnings.</p>
<div class="ml-blister" aria-hidden="true">""" + "<i></i>" * 6 + "</div></header>"


def product_card(product):
    details = [product["strength"], product["form"].capitalize(),
               f"{product['maker']} · NDC {product['code']}"]
    return ('<div class="ml-product"><b>' + escape(product["name"]) + '</b>' +
            ''.join('<span>' + escape(t) + '</span>' for t in details) + '</div>')


def label_text(paragraphs):
    return '<div class="ml-text">' + escape("\n\n".join(paragraphs)) + '</div>'


def warning_card(title, paragraphs):
    text = "\n\n".join(paragraphs)
    name = escape(title)
    if len(text) > 650:
        body = (f'<div class="ml-scroll" tabindex="0" role="region" aria-label="{name}">'
                f'{escape(text)}</div><small>Scroll inside this box to read the full text.</small>')
    else:
        body = f'<div>{escape(text)}</div>'
    return f'<div class="ml-warning"><strong>{name}</strong>{body}</div>'


def practice_image(product):
    im = Image.new("RGB", (940, 290), "#edf1e9")
    canvas = ImageDraw.Draw(im)
    canvas.rounded_rectangle((12, 12, 928, 278), 18, fill="#fffdf5", outline="#31594f", width=3)
    canvas.rectangle((28, 36, 38, 250), fill="#24765e")
    details = [(36, 22, "PRACTICE PACKAGE"), (72, 42, product["name"]),
               (135, 24, product["strength"]), (176, 24, product["form"]),
               (219, 23, f"NDC {product['code']}   /   {product['maker']}")]
    for y, size, line in details:
        canvas.text((60, y), line, fill="#183f39", font=ImageFont.load_default(size=size))
    output = BytesIO()
    im.save(output, format="PNG")
    return output.getvalue()
