"""Regression tests for raw-vs-whitelist OCR diagnostic classification."""
from scripts.diagnose import _whitelist_class


def test_whitelist_class_uses_actual_whitelist_ocr_result():
    assert _whitelist_class("PT-1001", "PT-1001") == "pass"
    assert _whitelist_class("PT-1001", "PT1001") == "pass"
    assert _whitelist_class("PT-1001", "") == "whitelist_only"
    assert _whitelist_class("PT.1001", "PT1001") == "pass"
    assert _whitelist_class("garbage", "garbage") == "regex"
    assert _whitelist_class("", "") == "empty"
