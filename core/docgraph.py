"""Pure-Python document dependency graph operations."""
from __future__ import annotations
import json
import os
import tempfile
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from core.config import RULES

GRAPH_PATH = Path(__file__).resolve().parent / "data" / "doc_graph.json"
REL_SEVERITY = {"derives": "regenerate", "references": "review", "constrains": "validate", "verifies": "retest"}
REQUIRED_TOP = {"version", "schema", "updated_at", "nodes", "edges"}
NODE_FIELDS = {"id", "code", "title", "discipline", "phase", "format", "owner", "status"}
EDGE_FIELDS = {"from", "to", "rel"}


def _schema_errors(graph: Any) -> list[str]:
    errors = []
    if not isinstance(graph, dict): return ["graph must be an object"]
    missing = REQUIRED_TOP - graph.keys()
    if missing: errors.append("missing top-level keys: " + ", ".join(sorted(missing)))
    if graph.get("version") != 1 or graph.get("schema") != "docgraph/v1": errors.append("unsupported graph version/schema")
    if not isinstance(graph.get("nodes"), list): errors.append("nodes must be a list")
    if not isinstance(graph.get("edges"), list): errors.append("edges must be a list")
    for i, node in enumerate(graph.get("nodes", []) if isinstance(graph.get("nodes"), list) else []):
        if not isinstance(node, dict) or not NODE_FIELDS.issubset(node): errors.append(f"node[{i}] missing required fields")
    for i, edge in enumerate(graph.get("edges", []) if isinstance(graph.get("edges"), list) else []):
        if not isinstance(edge, dict) or not EDGE_FIELDS.issubset(edge): errors.append(f"edge[{i}] missing required fields")
        elif edge.get("rel") not in REL_SEVERITY: errors.append(f"edge[{i}] has invalid relation")
    return errors


def load_graph(path: str | Path | None = None) -> dict:
    target = Path(path) if path else GRAPH_PATH
    with target.open(encoding="utf-8") as source: graph = json.load(source)
    errors = _schema_errors(graph)
    if errors: raise ValueError("; ".join(errors))
    return graph


def save_graph(graph: dict, path: str | Path | None = None) -> dict:
    errors = _schema_errors(graph)
    if errors: raise ValueError("; ".join(errors))
    target = Path(path) if path else GRAPH_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(graph, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
    except Exception:
        try: os.unlink(temp_name)
        except OSError: pass
        raise
    return graph


def validate(graph: dict | None = None) -> dict:
    graph = graph if graph is not None else load_graph()
    errors = _schema_errors(graph)
    if errors: return {"valid": False, "errors": errors, "cycles": []}
    ids = [node["id"] for node in graph["nodes"]]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates: errors.append("duplicate node ids: " + ", ".join(duplicates))
    known = set(ids)
    adjacency = defaultdict(list)
    for edge in graph["edges"]:
        if edge["from"] not in known: errors.append(f"unknown edge source: {edge['from']}")
        if edge["to"] not in known: errors.append(f"unknown edge target: {edge['to']}")
        if edge["from"] in known and edge["to"] in known: adjacency[edge["from"]].append(edge["to"])
    color, stack, cycles = {}, [], []
    def visit(node):
        color[node] = 1; stack.append(node)
        for nxt in adjacency[node]:
            if color.get(nxt) == 1:
                cycles.append(stack[stack.index(nxt):] + [nxt])
            elif color.get(nxt, 0) == 0: visit(nxt)
        stack.pop(); color[node] = 2
    for node in known:
        if color.get(node, 0) == 0: visit(node)
    if cycles: errors.append("cycles detected")
    return {"valid": not errors, "errors": errors, "cycles": cycles}


def _walk(doc_id: str, depth: int, graph: dict, reverse: bool = False) -> list[dict]:
    if depth < 0: raise ValueError("depth must be >= 0")
    nodes = {n["id"]: n for n in graph["nodes"]}
    if doc_id not in nodes: raise KeyError(doc_id)
    adjacency = defaultdict(list)
    for edge in graph["edges"]:
        src, dst = (edge["to"], edge["from"]) if reverse else (edge["from"], edge["to"])
        adjacency[src].append((dst, edge))
    queue = deque([(doc_id, [doc_id], 0)])
    best = {}
    while queue:
        current, path, level = queue.popleft()
        if level >= depth: continue
        for nxt, edge in adjacency[current]:
            if nxt in path: continue
            new_path = path + [nxt]
            if nxt not in best or len(new_path) < len(best[nxt]["path"]):
                best[nxt] = {"id": nxt, "path": new_path, "severity": REL_SEVERITY[edge["rel"]], "reason": edge["rel"]}
                queue.append((nxt, new_path, level + 1))
    return sorted(best.values(), key=lambda item: (len(item["path"]), item["id"]))


def downstream(doc_id: str, depth: int = 4, graph: dict | None = None) -> list[dict]:
    return _walk(doc_id, depth, graph or load_graph())


def upstream(doc_id: str, depth: int = 4, graph: dict | None = None) -> list[dict]:
    return _walk(doc_id, depth, graph or load_graph(), True)


def impact_from_revision(revision_id: str, changes: list[dict] | None = None, graph: dict | None = None) -> dict:
    graph = graph or load_graph()
    if changes is None:
        from core import store
        changes = store.get_changes(revision_id)
    tags = sorted({str(row.get("tag", "")).strip() for row in changes if str(row.get("tag", "")).strip()})
    affected = downstream("INST_INDEX", depth=len(graph["nodes"]), graph=graph)
    return {"revision_id": revision_id, "changed_tags": tags,
            "affected_documents": [{"id": "INST_INDEX", "path": ["INST_INDEX"], "severity": "review", "reason": "changed instrument tags"}] + affected}


def _cause_effect_relevant_tags(tags: list[str]) -> list[str]:
    rules = RULES["cause_effect"]
    cause_tags = set(rules["cause_detection"]["cause_tags"])
    safety_tokens = {
        token
        for subsystem in rules["cause_detection"]["safety_subsystems"]
        for token in subsystem.upper().replace("/", "-").split("-")
    }
    relevant = []
    for tag in tags:
        value = str(tag).strip()
        if not value:
            continue
        tokens = set(value.upper().replace("_", "-").replace("/", "-").split("-"))
        if tokens.intersection(cause_tags | safety_tokens):
            relevant.append(value)
    return sorted(set(relevant))


def affected_by_tags(tags: list[str]) -> list[str]:
    """Return CE_MATRIX and its downstream documents for cause/effect tag changes."""
    if not _cause_effect_relevant_tags(tags):
        return []
    graph = load_graph()
    affected = downstream("CE_MATRIX", depth=len(graph["nodes"]), graph=graph)
    return ["CE_MATRIX"] + [item["id"] for item in affected]


def cause_effect_affected_from_revision(changes: list[dict], graph: dict | None = None) -> dict:
    """Mark CE_MATRIX affected when a changed tag can participate in cause/effect logic."""
    tags = [str(row.get("tag", "")).strip() for row in changes if str(row.get("tag", "")).strip()]
    relevant = _cause_effect_relevant_tags(tags)
    if not relevant:
        return {"affected": False, "changed_tags": [], "affected_documents": []}
    graph = graph or load_graph()
    affected = downstream("CE_MATRIX", depth=len(graph["nodes"]), graph=graph)
    return {
        "affected": True,
        "changed_tags": relevant,
        "affected_documents": [
            {"id": "CE_MATRIX", "path": ["CE_MATRIX"], "severity": "review",
             "reason": "cause/effect-relevant instrument tag changed"}
        ] + affected,
    }


def add_node(node: dict, graph: dict | None = None) -> dict:
    graph = graph or load_graph()
    if any(n["id"] == node.get("id") for n in graph["nodes"]): raise ValueError("duplicate node id")
    updated = {**graph, "nodes": graph["nodes"] + [node]}
    errors = _schema_errors(updated)
    if errors: raise ValueError("; ".join(errors))
    return save_graph(updated)


def remove_node(node_id: str, graph: dict | None = None) -> dict:
    graph = graph or load_graph()
    updated = {**graph, "nodes": [n for n in graph["nodes"] if n["id"] != node_id],
               "edges": [e for e in graph["edges"] if e["from"] != node_id and e["to"] != node_id]}
    if len(updated["nodes"]) == len(graph["nodes"]): raise KeyError(node_id)
    return save_graph(updated)


def add_edge(edge: dict, graph: dict | None = None) -> dict:
    graph = graph or load_graph()
    updated = {**graph, "edges": graph["edges"] + [edge]}
    errors = _schema_errors(updated)
    if errors: raise ValueError("; ".join(errors))
    before_cycles = validate(graph).get("cycles", [])
    after = validate(updated)
    new_cycles = [cycle for cycle in after.get("cycles", []) if cycle not in before_cycles]
    structural_errors = [error for error in after.get("errors", []) if error != "cycles detected"]
    if structural_errors:
        raise ValueError("; ".join(structural_errors))
    warnings = []
    if new_cycles and edge["rel"] == "derives":
        raise ValueError("derives edge introduces a cycle")
    if new_cycles:
        warnings.append("non-derives relationship creates a reportable cycle: " +
                        "; ".join(" -> ".join(cycle) for cycle in new_cycles))
    saved = save_graph(updated)
    return {**saved, "warnings": warnings} if warnings else saved


def remove_edge(source: str, target: str, graph: dict | None = None) -> dict:
    graph = graph or load_graph()
    edges = [e for e in graph["edges"] if not (e["from"] == source and e["to"] == target)]
    if len(edges) == len(graph["edges"]): raise KeyError(f"{source}->{target}")
    return save_graph({**graph, "edges": edges})
