"""Synthetic tests for tag revision comparison."""
from copy import deepcopy

from core.diff import diff_summary, diff_tags


def test_identical_lists_have_no_changes():
    tags = [{"tag": "PT-1001", "io_type": "AI", "variable": "Pressure"}]
    result = diff_tags(tags, tags)
    assert result.added == []
    assert result.removed == []
    assert result.modified == []


def test_one_added_tag():
    result = diff_tags([], [{"tag": "FT-2002"}])
    assert len(result.added) == 1
    assert result.removed == []
    assert result.modified == []


def test_one_removed_tag():
    result = diff_tags([{"tag": "FT-2002"}], [])
    assert result.added == []
    assert len(result.removed) == 1
    assert result.modified == []


def test_changed_io_type_is_modified():
    result = diff_tags(
        [{"tag": "PT-1001", "io_type": "AI"}],
        [{"tag": "PT-1001", "io_type": "AO"}],
    )
    assert result.added == []
    assert result.removed == []
    assert result.modified == [
        {"tag": "PT-1001", "changes": {"io_type": ["AI", "AO"]}}
    ]


def test_input_order_does_not_change_result():
    old = [{"tag": "PT-1", "io_type": "AI"}, {"tag": "FT-2"}]
    new = [{"tag": "LT-3"}, {"tag": "PT-1", "io_type": "AO"}]
    assert diff_tags(old, new) == diff_tags(list(reversed(old)), list(reversed(new)))


def test_summary_counts_all_change_categories():
    result = diff_tags(
        [{"tag": "PT-1", "io_type": "AI"}, {"tag": "FT-2"}],
        [{"tag": "PT-1", "io_type": "AO"}, {"tag": "LT-3"}],
    )
    assert diff_summary(result) == {
        "added": 1, "removed": 1, "modified": 1, "total_changes": 3
    }


def test_inputs_are_not_mutated():
    old = [{"tag": "PT-1", "io_type": "AI"}, {"text": "FT-2", "unit": "10"}]
    new = [{"tag": "PT-1", "io_type": "AO"}, {"tag": "LT-3"}]
    old_before, new_before = deepcopy(old), deepcopy(new)
    diff_tags(old, new)
    assert old == old_before
    assert new == new_before
