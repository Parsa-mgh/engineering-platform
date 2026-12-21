"""Pure accessors for the built-in standard document catalogue."""
from core.config import DOC_CATALOGUE, TAXONOMY

def catalogue():
    return DOC_CATALOGUE

def sections():
    return TAXONOMY["SECTIONS"]

def families_by_section(code):
    if code not in {section["code"] for section in sections()}:
        return None
    return [item for item in DOC_CATALOGUE["FAMILIES"] if item["discipline"] == code]

def family(code):
    return next((item for item in DOC_CATALOGUE["FAMILIES"] if item["code"] == code), None)

def instantiate(selected_sections=None):
    valid = [section["code"] for section in sections()]
    selected = valid if selected_sections is None else list(selected_sections)
    if any(code not in valid for code in selected):
        raise ValueError("Unknown section code")
    selected = set(selected)
    return [{**item, "family_code": item["code"], "status": "Not Started", "notes": ""}
            for item in DOC_CATALOGUE["FAMILIES"] if item["discipline"] in selected]
