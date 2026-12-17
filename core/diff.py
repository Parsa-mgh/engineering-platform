"""Order-independent comparison helpers for extracted instrument tags."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class TagDiff:
    """Tags added, removed, or modified between two drawing revisions."""

    added: list[dict]
    removed: list[dict]
    modified: list[dict]


_COMPARE_FIELDS = ("variable", "io_type", "unit", "loop", "suffix", "page", "bbox")


def _tag_key(record: dict) -> str:
    value = record.get("tag", record.get("text", ""))
    return str(value)


def _index_tags(tags: list[dict]) -> dict[str, dict]:
    """Build a stable tag index without changing the caller's records."""
    indexed: dict[str, dict] = {}
    def stable_record_key(record: dict) -> tuple[str, str]:
        canonical = sorted((str(key), repr(value)) for key, value in record.items())
        return _tag_key(record), repr(canonical)

    for record in sorted(tags, key=stable_record_key):
        indexed[_tag_key(record)] = record
    return indexed


def diff_tags(old_tags: list[dict], new_tags: list[dict]) -> TagDiff:
    """Compare tag records by tag identity, independent of input ordering."""
    old_by_tag = _index_tags(old_tags)
    new_by_tag = _index_tags(new_tags)

    old_keys = set(old_by_tag)
    new_keys = set(new_by_tag)

    added = [new_by_tag[tag] for tag in sorted(new_keys - old_keys)]
    removed = [old_by_tag[tag] for tag in sorted(old_keys - new_keys)]
    modified = []

    for tag in sorted(old_keys & new_keys):
        old_record = old_by_tag[tag]
        new_record = new_by_tag[tag]
        changes = {
            field: [old_record[field], new_record[field]]
            for field in _COMPARE_FIELDS
            if field in old_record
            and field in new_record
            and old_record[field] != new_record[field]
        }
        if changes:
            modified.append({"tag": tag, "changes": changes})

    return TagDiff(added=added, removed=removed, modified=modified)


def diff_summary(d: TagDiff) -> dict:
    """Return compact counts for a tag diff."""
    added = len(d.added)
    removed = len(d.removed)
    modified = len(d.modified)
    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "total_changes": added + removed + modified,
    }
