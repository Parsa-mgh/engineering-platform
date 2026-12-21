import pytest
from core.config import TAXONOMY
from core.doc_taxonomy import classify, classify_many, classify_preparable, families, normalise_title, precedence_layer, summarise


@pytest.mark.parametrize(
    "title,discipline,preparable,layer,unit",
    [
        ("Telecommunication Cable Drum Allocation Schedule for PIB-2", "TEL", "Cable Drum Allocation", "L5 Procurement", "PIB-2"),
        ("Fire Alarm and Firefighting System Cause and Effect Diagram for SUB-21", "FG", "Cause & Effect", "L2 Functional", "SUB-21"),
        ("Distributed Control System IO List for PIB-2", "INS", "IO List", "L3 Detailed Design", "PIB-2"),
        ("MTO for Telecommunication Cable of PIB-4", "TEL", "MTO", "L5 Procurement", "PIB-4"),
        ("Site Survey Report for Civil of CCB-1", "CIV", "", "L1 Input / Manual", "CCB-1"),
        ("P&ID - Condensate Oil Filters", "PID", "", "L1 Input / Manual", ""),
        ("Furniture, False Floor & Suspended Ceiling Plan for PIB-2", "CIV", "", "L1 Input / Manual", "PIB-2"),
        ("Unclassified archival note", "GEN", "", "L1 Input / Manual", ""),
    ],
)
def test_synthetic_title_classification(title, discipline, preparable, layer, unit):
    row = classify(title)
    assert (row["discipline"], row["preparable_class"], row["layer"], row["unit"]) == (discipline, preparable, layer, unit)


def test_normalise_title_strips_scope_tokens():
    assert "pib-2" not in normalise_title("Telecom Cable Schedule for PIB-2")
    assert "sub-21" not in normalise_title("Loop Sketch for SUB-21")
    assert "ccb-1" not in normalise_title("Civil Plan CCB-1")


def test_telecom_is_an_independent_first_section():
    sections = TAXONOMY["SECTIONS"]
    assert sections[0]["code"] == "TEL" and sections[0]["order"] == 1
    assert next(section for section in sections if section["code"] == "ELE")["order"] == 2


def test_precedence_manual_fallback():
    assert precedence_layer("") == "L1 Input / Manual"
    assert classify_preparable("some unrecognised title") == ""


def test_summarise_totals_equal_input_length():
    rows = classify_many([
        "Telecommunication Cable Drum Allocation Schedule for PIB-2",
        "Fire Alarm and Firefighting System Cause and Effect Diagram for SUB-21",
        "Distributed Control System IO List for PIB-2",
        "MTO for Telecommunication Cable of PIB-4",
        "Site Survey Report for Civil of CCB-1",
        "P&ID - Condensate Oil Filters",
        "Furniture, False Floor & Suspended Ceiling Plan for PIB-2",
        "Unclassified archival note",
    ])
    summary = summarise(rows)
    assert len(summary) == 9
    assert sum(section["rows"] for section in summary) == len(rows)
    assert sum(section["preparable"] + section["manual"] for section in summary) == len(rows)
    assert [section["code"] for section in summary] == [section["code"] for section in TAXONOMY["SECTIONS"]]


def test_families_counts_and_sort_order():
    rows = classify_many(["Cable Schedule for PIB-2", "Cable Schedule for PIB-3", "Loop Sketch for PIB-2"])
    found = families(rows, "INS")
    assert found[0][1] == 2 and found[0][2] == "Cable Schedule"
