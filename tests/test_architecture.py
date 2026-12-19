import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_engineering_rules_do_not_import_rendering_or_ocr_dependencies():
    forbidden = ("pdf", "openpyxl", "ezdxf", "PIL")
    package = ROOT / "core" / "engineering_rules"
    for path in package.rglob("*.py"):
        imports = _imports(path)
        assert not any(any(term.lower() in name.lower() for term in forbidden) for name in imports), path
    for filename in ("cable_calculator.py", "hookup_selector.py", "cause_effect_engine.py"):
        path = package / filename
        imports = _imports(path)
        assert not any(any(term.lower() in name.lower() for term in forbidden) for name in imports), path


def test_templates_engine_does_not_import_engineering_rule_internals():
    package = ROOT / "core" / "templates_engine"
    if not package.exists():
        return
    for path in package.rglob("*.py"):
        assert not any(name.startswith("core.engineering_rules") for name in _imports(path)), path
    for filename in ("excel_renderer.py", "dxf_renderer.py"):
        renderer = package / filename
        if renderer.exists():
            assert not any(name.startswith("core.engineering_rules") for name in _imports(renderer)), renderer
