"""Look up US directory entries, then fetch the label for a confirmed product code."""

import re
from uuid import UUID

import requests

BASE = "https://api.fda.gov/drug"
PRODUCT_CODE = re.compile(r"\d{4,5}-\d{3,4}")
PACKAGE_CODE = re.compile(r"\d{4,5}-\d{3,4}-\d{1,2}")
MISSING = "This section was not returned. Check the full product label."


def _records(dataset, search, limit, **extra):
    response = requests.get(f"{BASE}/{dataset}.json",
                            params={"search": search, "limit": limit, **extra}, timeout=12)
    if response.status_code == 404:
        return [], 0
    response.raise_for_status()
    data = response.json()
    return data["results"], data["meta"]["results"]["total"]


def product_details(record):
    ingredients = record.get("active_ingredients", [])
    if not (record.get("dosage_form") and ingredients and
            all(i.get("name") and i.get("strength") for i in ingredients)):
        return None
    code = record.get("product_ndc", "")
    name = record.get("brand_name") or record.get("generic_name")
    if not name or not PRODUCT_CODE.fullmatch(code):
        return None
    return {
        "name": name, "generic": record.get("generic_name", ""),
        "strength": " + ".join(f"{i['name']} {i['strength']}" for i in ingredients),
        "form": record["dosage_form"], "maker": record.get("labeler_name", ""),
        "code": code,
    }


def search_products(query):
    query = " ".join(query.strip().split())
    if PRODUCT_CODE.fullmatch(query):
        search = f'product_ndc:"{query}"'
    elif PACKAGE_CODE.fullmatch(query):
        search = f'packaging.package_ndc:"{query}"'
    else:
        if not re.fullmatch(r"[\w][\w .,'()/+%-]{1,99}", query) or not any(c.isalpha() for c in query):
            raise ValueError("Enter a printed medicine name or a US NDC with its hyphens.")
        if query.casefold() == "paracetamol":
            query = "acetaminophen"
        search = f'(brand_name:"{query}" OR generic_name:"{query}")'
    records, total = _records("ndc", f'({search}) AND (product_type:"HUMAN OTC DRUG" OR product_type:"HUMAN PRESCRIPTION DRUG")', 30)
    products = {}
    for record in records:
        product = product_details(record)
        if product:
            products[product["code"]] = product
    return list(products.values()), total


# Each reader section uses complete paragraphs from the same label record.
SECTIONS = {
    "Boxed warning": ("boxed_warning",),
    "Warnings": ("warnings", "warnings_and_cautions", "warnings_and_precautions"),
    "Do not use": ("do_not_use", "contraindications"),
    "Ask a professional": ("ask_doctor", "ask_doctor_or_pharmacist", "stop_use",
                           "pregnancy_or_breast_feeding", "keep_out_of_reach_of_children"),
    "What it is used for": ("indications_and_usage", "purpose"),
    "Possible side effects": ("adverse_reactions",),
    "Interactions": ("drug_interactions",),
    "Directions on the label": ("dosage_and_administration",),
}


def fetch_label(code):
    if not PRODUCT_CODE.fullmatch(code):
        raise ValueError("Use a valid product NDC.")
    records, _ = _records("label", f'openfda.product_ndc:"{code}"', 1, sort="effective_time:desc")
    if not records or code not in records[0].get("openfda", {}).get("product_ndc", []):
        return None
    record = records[0]
    sections = {}
    for title, fields in SECTIONS.items():
        paragraphs = []
        for field in fields:
            for value in record.get(field, []):
                if isinstance(value, str) and value.strip() and value.strip() not in paragraphs:
                    paragraphs.append(value.strip())
        if paragraphs:
            sections[title] = paragraphs
    try:
        source = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=" + str(UUID(record["set_id"]))
    except (ValueError, KeyError, TypeError, AttributeError):
        source = requests.Request("GET", f"{BASE}/label.json",
                                  params={"search": f'openfda.product_ndc:"{code}"', "sort": "effective_time:desc", "limit": 1}).prepare().url
    return {"sections": sections, "source": source, "date": record.get("effective_time", "")}
