from __future__ import annotations

import re
from pathlib import Path

import pytest

from core.config import EXTRACTION
from core import isa, vector_tags
from scripts.diagnose_hard import HARD_BASELINE_TAGS


BEFORE_PATTERN = r"^(?:(?P<unit>\d{1,3})-)?(?P<letters>[A-Z]{2,5})[-_ ]?(?P<loop>\d{2,5})(?P<suffix>[A-Z])?$"
AFTER_PATTERN = r"^(?:(?P<unit>\d{1,3})-)?(?P<letters>[A-Z]{2,5})[-_ ]?(?P<loop>\d{2,6})(?P<suffix>[A-Z])?$"


@pytest.fixture
def tag_pattern():
    return re.compile(EXTRACTION["TAG_PATTERN"])


@pytest.mark.parametrize("tag", [
    "FV-050069",
    "PIC 050069",
    "05-FV-050069",
    "FT-2005",
    "LSHH-401",
    "FCV-120",
    "TT-3002",
    "PDT-900",
    "FV-050069A",
])
def test_positive_tag_patterns(tag_pattern, tag):
    assert tag_pattern.fullmatch(tag)


def test_six_digit_loop_number_is_valid_as_loop_field(tag_pattern):
    loop_number = "050069"
    match = tag_pattern.fullmatch(f"FV-{loop_number}")
    assert match
    assert match.group("loop") == loop_number


@pytest.mark.parametrize("tag", [
    "FV-0500690",
    "FV-1",
    "FV-",
    "fv-050069",
    "050069",
    "123456789012",
    "01.01.2025",
    "FV-050 069",
])
def test_negative_tag_patterns(tag_pattern, tag):
    assert tag_pattern.fullmatch(tag) is None


def test_pattern_differs_only_by_loop_quantifier():
    current = EXTRACTION["TAG_PATTERN"]
    assert current == AFTER_PATTERN
    assert current.replace(r"(?P<loop>\d{2,6})", r"(?P<loop>\d{2,5})") == BEFORE_PATTERN


def test_existing_340_dpi_baseline_tags_still_validate(tag_pattern):
    assert HARD_BASELINE_TAGS == (
        "PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"
    )
    assert all(tag_pattern.fullmatch(tag) for tag in HARD_BASELINE_TAGS)



def test_all_tag_validation_paths_use_the_authoritative_pattern():
    authoritative = EXTRACTION["TAG_PATTERN"]
    assert isa.TAG_RE.pattern == authoritative
    assert vector_tags.TAG_RE.pattern == authoritative


@pytest.mark.parametrize("tag", ["FV-050069", "PIC 050069", "05-FV-050069"])
def test_six_digit_tags_validate_identically_in_all_paths(tag):
    patterns = (
        re.compile(EXTRACTION["TAG_PATTERN"]),
        isa.TAG_RE,
        vector_tags.TAG_RE,
    )
    results = [pattern.fullmatch(tag) is not None for pattern in patterns]
    assert results == [True, True, True]


def test_no_additional_literal_tag_pattern_copies_exist_in_repo_source():
    root = Path(__file__).resolve().parents[1]
    authoritative = EXTRACTION["TAG_PATTERN"]
    copies = []
    for path in root.rglob("*.py"):
        relative = path.relative_to(root)
        if "tests" in relative.parts or relative.name == "scan2cad.py":
            continue
        if ".git" in relative.parts or ".venv" in relative.parts or "venv" in relative.parts:
            continue
        if authoritative in path.read_text(encoding="utf-8"):
            copies.append(relative.as_posix())
    assert copies == ["core/config.py"]
