"""Pure, configuration-driven document title taxonomy."""
from __future__ import annotations
import re
from collections import Counter
from core.config import TAXONOMY


def normalise_title(title: str) -> str:
    value = str(title or "").casefold()
    for pattern in TAXONOMY["SCOPE_STRIP"]:
        value = re.sub(pattern, " ", value, flags=re.IGNORECASE)
    value = re.sub(TAXONOMY["UNIT_PATTERN"], " ", value, flags=re.IGNORECASE)
    value = re.sub(TAXONOMY["CLEAN_TITLE_PATTERN"], " ", value)
    return re.sub(TAXONOMY["WHITESPACE_PATTERN"], " ", value).strip()


def classify_discipline(title: str) -> str:
    for rule in TAXONOMY["DISCIPLINE_PATTERNS"]:
        if re.search(rule["regex"], str(title or ""), flags=re.IGNORECASE):
            return rule["code"]
    return "GEN"


def classify_preparable(normalised_title: str) -> str:
    for rule in TAXONOMY["PREPARABLE"]:
        if re.search(rule["regex"], str(normalised_title or ""), flags=re.IGNORECASE):
            return rule["class"]
    return ""


def precedence_layer(preparable_class: str) -> str:
    return TAXONOMY["PRECEDENCE"].get(preparable_class, "L1 Input / Manual")


def extract_unit(title: str) -> str:
    match = re.search(TAXONOMY["UNIT_PATTERN"], str(title or ""), flags=re.IGNORECASE)
    return match.group(0).strip() if match else ""


def classify(title: str) -> dict:
    original = str(title or "").strip()
    normalised = normalise_title(original)
    preparable = classify_preparable(normalised)
    return {
        "title": original,
        "discipline": classify_discipline(original),
        "normalised_title": normalised,
        "preparable_class": preparable,
        "layer": precedence_layer(preparable),
        "unit": extract_unit(original),
    }


def classify_many(titles) -> list[dict]:
    return [classify(title) for title in titles]


def families(rows, code: str) -> list[tuple[str, int, str, str]]:
    counts = Counter()
    for row in rows:
        if row.get("discipline") == code:
            key = (
                row.get("normalised_title", ""),
                row.get("preparable_class", ""),
                row.get("layer", "L1 Input / Manual"),
            )
            counts[key] += 1
    return sorted(
        ((family, count, prep, layer) for (family, prep, layer), count in counts.items()),
        key=lambda item: (-item[1], item[0]),
    )


def summarise(rows) -> list[dict]:
    result = []
    for section in TAXONOMY["SECTIONS"]:
        selected = [row for row in rows if row.get("discipline") == section["code"]]
        family_rows = families(rows, section["code"])
        preparable = sum(bool(row.get("preparable_class")) for row in selected)
        result.append({
            **section,
            "rows": len(selected),
            "families": len(family_rows),
            "preparable": preparable,
            "manual": len(selected) - preparable,
        })
    return result
