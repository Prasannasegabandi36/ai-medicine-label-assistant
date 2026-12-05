from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
from PIL import Image, UnidentifiedImageError

from review_dashboard import HERO, STYLE, label_text, practice_image, product_card, warning_card
from utils.ai_summary import select_use_excerpt
from utils.drug_api import MISSING, fetch_label, search_products
from utils.ocr_utils import open_package_photo, original_box, read_package
from utils.report import create_text_report

st.set_page_config(page_title="AI Medicine Label Assistant", page_icon="💊", layout="centered")
st.html(STYLE)
st.html(HERO)
state = st.session_state
SEARCH_KEYS = ("matches", "total", "selection", "confirmed", "label", "lookup_note", "read_error")


def clear_results():
    for key in SEARCH_KEYS:
        state.pop(key, None)


def clear_label():
    for key in ("confirmed", "label", "read_error"):
        state.pop(key, None)


def set_input(identity):
    if state.get("input_identity") != identity:
        clear_results()
        for key in ("query", "scan_result", "ocr_line"):
            state.pop(key, None)
        state.input_identity = identity


@st.cache_data(ttl=3600, show_spinner=False)
def directory(query):
    return search_products(query)


@st.cache_data(ttl=3600, show_spinner=False)
def product_label(code):
    return fetch_label(code)


@st.cache_data(show_spinner=False)
def practice(name):
    path = Path(__file__).parent / "samples" / (name.lower() + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def copy_line():
    if state.ocr_line:
        state.query = state.ocr_line
        clear_results()


def scan_image():
    capture = st.radio("Image source", ["Upload photo", "Use camera"], horizontal=True)
    if capture == "Use camera":
        file = st.camera_input("Photograph the printed package")
    else:
        file = st.file_uploader("Upload a photo of the package", type=["jpg", "jpeg", "png"],
                                help="Include the medicine name, strength, form and any printed product code.")
    data = file.getvalue() if file else None
    photo_id = sha256(data).hexdigest() if data else None
    identity = ("scan", capture, photo_id)
    if not data:
        set_input(identity)
        st.caption("Use a well-lit photo with the name and strength in focus.")
        return False
    if len(data) > 12_000_000:
        set_input(identity)
        st.warning("Choose a photo smaller than 12 MB, or crop it around the package.")
        return False
    try:
        preview = open_package_photo(data)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        set_input(identity)
        st.warning("Could not open this photo. Try a smaller JPG or PNG, or choose Type a name.")
        return False

    size = preview.size
    preview.thumbnail((640, 640))
    box = None
    if st.checkbox("Select the label area", key=f"crop_{capture}_{photo_id}"):
        from streamlit_cropper import st_cropper

        st.caption("Move the box over the printed name and strength. Drag its corners to fit both lines.")
        rect = st_cropper(preview, return_type="box", box_color="#17674f", should_resize_image=False,
                          key=f"label_box_{capture}_{photo_id}")
        box = original_box(rect, preview.size, size)
    elif capture == "Upload photo":
        st.image(preview, caption="Your package", width=min(340, preview.width))

    set_input((*identity, box))
    if box is not None and (box[2] <= box[0] or box[3] <= box[1]):
        st.info("Enlarge the box to include the printed name and strength.")
        return False
    if "scan_result" not in state:
        if st.button("Read package text", type="primary"):
            with st.spinner("Reading the print…"):
                state.scan_result = read_package(data, box)
                state.query = state.scan_result[1]
    if "scan_result" not in state:
        return False
    transcript, code, hint = state.scan_result
    if hint:
        st.warning(hint)
    elif transcript and not code:
        st.caption("Compare the text with your strip, then choose or type the printed medicine name below.")
    if transcript:
        with st.expander("Text read from the photo", expanded=not code and not hint):
            st.text(transcript)
        st.selectbox("Use a line from the photo", list(dict.fromkeys(transcript.splitlines())),
                     index=None, placeholder="Choose a printed name or edit it below",
                     key="ocr_line", on_change=copy_line)
    return True


def show_search():
    st.caption("Search US product labels by the name or code printed on the package.")
    query = st.text_input("Printed medicine name or US NDC", key="query", on_change=clear_results,
                          max_chars=100, placeholder="e.g. Ibuprofen or 61504-110")
    if st.button("Find matching packages", type="primary", disabled=not query.strip()):
        clear_results()
        try:
            with st.spinner("Searching the US product directory…"):
                state.matches, state.total = directory(query.strip())
        except (requests.RequestException, KeyError):
            state.lookup_note = "The directory is unavailable. Try again, or open a practice label."
        except ValueError as exc:
            state.lookup_note = str(exc)
    if state.get("lookup_note"):
        st.warning(state.lookup_note)
    if "matches" in state and not state.matches:
        st.warning("No package with a verifiable strength and form was found. Check the spelling or printed US NDC. Some products sold outside the US have no US listing.")


def choose_package(products, demo):
    st.subheader("Check the package")
    st.write("Compare the name, strength, form and labeler with the print on your package.")
    by_code = {p["code"]: p for p in products}
    def option(code):
        p = by_code[code]
        return f"{p['name']} · {p['strength']} · {p['form']} · {p['maker']} · {code}"

    if len(products) == 1:
        selected = products[0]
    else:
        code = st.selectbox("Possible packages", list(by_code), index=None, format_func=option,
                            placeholder="Choose the matching package", key="selection", on_change=clear_label)
        if not code:
            return
        selected = by_code[code]
    st.html(product_card(selected))
    confirmed = st.checkbox("I can read the strength and form, and these details match the package.",
                            key="confirmed")
    if not confirmed:
        state.pop("label", None)
        state.pop("read_error", None)
        st.caption("If any detail is unclear, check the physical package or retake the photo.")
        return
    if "label" not in state and st.button("Open this label", type="primary"):
        try:
            with st.spinner("Opening the matching label…"):
                found = demo["label"] if demo else product_label(selected["code"])
            if found and found["sections"]:
                state.label = found
                state.pop("read_error", None)
            else:
                state.read_error = "No label text was available for this exact product. Check the package or ask a pharmacist."
        except (requests.RequestException, KeyError):
            state.read_error = "The label service is unavailable. Please try opening the label again."
    if state.get("read_error"):
        st.warning(state.read_error)
    if state.get("label"):
        render_label(selected, state.label, bool(demo))


def questions_for_pharmacist():
    topics = {"Child": "Is this product appropriate for this child?",
              "Older adult": "Are there special precautions for an older adult?",
              "Kidney disease": "Does my kidney condition change what I should know?",
              "Liver disease": "Does my liver condition change what I should know?",
              "Diabetes": "Are there precautions related to diabetes?",
              "Pregnancy": "What should I know about this medicine during pregnancy?",
              "Medicine allergy": "Could any ingredient be a concern with my allergy?"}
    with st.expander("Prepare questions for a pharmacist"):
        chosen = st.multiselect("Choose topics you want to discuss", list(topics))
        for item in chosen:
            st.write("• " + topics[item])
    return [topics[item] for item in chosen]


@st.cache_data(ttl=3600, show_spinner=False)
def use_excerpt(paragraphs):
    return select_use_excerpt(paragraphs)


def render_label(product, label, demo):
    st.divider()
    st.subheader("Read the label")
    when = label["date"]
    if len(when) == 8:
        when = f"{when[:4]}-{when[4:6]}-{when[6:]}"
    st.caption(f"{'Offline practice copy' if demo else 'US product label'} · {product['name']} · NDC {product['code']} · Label dated {when or 'unknown'}")
    st.link_button("Open full source label ↗", label["source"])
    with st.expander("Explain label terms"):
        st.markdown("**Active ingredient** — the substance in the medicine that produces its intended effect.")
        st.markdown("**Strength** — how much active ingredient is in a tablet, a capsule or a stated amount of liquid.")
        st.markdown("**Contraindications** — situations where the label says the medicine should not be used.")
        st.markdown("**Interactions** — how another medicine, food or substance can change the way a medicine works.")
    sections = label["sections"]
    for title in ("Boxed warning", "Warnings", "Do not use", "Ask a professional"):
        entries = sections.get(title, [])
        if entries:
            st.html(warning_card(title, entries))
    if not sections.get("Warnings") and not sections.get("Boxed warning"):
        st.warning("General warning text was not returned. Read the full source label.")
    st.markdown("### What it is used for")
    uses = sections.get("What it is used for", [])
    if uses:
        st.caption("Selected passage from the product label")
        st.html(label_text([use_excerpt(uses)]))
        with st.expander("View original use section"):
            st.html(label_text(uses))
    else:
        st.write(MISSING)
    for title in ("Possible side effects", "Interactions", "Directions on the label"):
        with st.expander(title):
            st.html(label_text(sections.get(title, [MISSING])))
    st.caption("Ask a pharmacist about treatment or a dose for you.")
    questions = questions_for_pharmacist()
    st.download_button("Download label report", create_text_report(product, label, demo, questions),
                       file_name=f"medicine-label-{product['code']}.txt", mime="text/plain")


def reader():
    mode = st.radio("Start with", ["Scan a label", "Type a name", "Try a sample"], horizontal=True,
                    label_visibility="collapsed")
    demo = None
    if mode == "Try a sample":
        name = st.selectbox("Choose a practice package", ["Ibuprofen", "Metformin"])
        set_input(("practice", name))
        demo = practice(name)
        st.image(practice_image(demo["product"]), caption="Illustrated practice package · saved US label", width="stretch")
        products = [demo["product"]]
    else:
        if mode == "Scan a label":
            if not scan_image():
                return
        else:
            set_input(("manual",))
        show_search()
        products = state.get("matches", [])
        if products and state.total > len(products):
            st.caption(f"Showing {len(products)} of {state.total} directory entries. Search by the printed NDC to narrow the list.")
    if products:
        choose_package(products, demo)


def schedule():
    st.subheader("Medicine schedule")
    st.write("Plan times from your prescription. Entries last for this session. Download a copy to keep them.")
    with st.form("schedule", clear_on_submit=True):
        medicine = st.text_input("Medicine name")
        time = st.selectbox("Time of day", ["Morning", "Afternoon", "Evening", "Night"])
        food = st.selectbox("Food instruction", ["As prescribed", "Before food", "After food", "With food"])
        start = st.date_input("Start date", value=date.today())
        notes = st.text_area("Notes", placeholder="Instructions from your prescription")
        add = st.form_submit_button("Add to schedule", type="primary")
    entries = state.setdefault("reminders", [])
    if add:
        if medicine.strip():
            entries.append({"Medicine": medicine.strip(), "Time": time, "Food Instruction": food,
                            "Start Date": start, "Notes": notes})
            st.success("Added to your schedule.")
        else:
            st.warning("Enter a medicine name.")
    if entries:
        table = pd.DataFrame(entries)
        st.dataframe(table, hide_index=True, width="stretch")
        st.download_button("Download schedule", table.to_csv(index=False), "medicine-schedule.csv", "text/csv")
        if st.button("Clear schedule"):
            entries.clear()
            st.rerun()


read, plan = st.tabs(["Label reader", "My schedule"])
with read:
    reader()
with plan:
    schedule()
