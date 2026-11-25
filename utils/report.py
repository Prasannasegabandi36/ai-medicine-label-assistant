"""Export the same identity, source and complete label sections shown in the reader."""

from utils.drug_api import MISSING, SECTIONS


def create_text_report(product, label, practice=False, cautions=()):
    lines = ["AI Medicine Label Assistant", "Practice package" if practice else "Selected package",
             product["name"], product["strength"], product["form"], product["maker"],
             f"Product NDC {product['code']}", label["source"], f"Label date {label['date']}",
             "Check treatment or dosing questions with a pharmacist."]
    for title in SECTIONS:
        lines.extend(["", title, *label["sections"].get(title, [MISSING])])
    if cautions:
        lines.extend(["", "Questions for your pharmacist", *cautions])
    return "\n".join(lines)
