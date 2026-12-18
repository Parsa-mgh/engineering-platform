import json
import pytest
from core import docgraph


def test_seed_graph_loads_and_reports_documented_cycle():
    graph = docgraph.load_graph()
    assert len(graph["nodes"]) == 24
    report = docgraph.validate(graph)
    # SIL constrains CE_MATRIX while CE_MATRIX references SIL: retain and report this
    # engineering relationship rather than silently deleting an edge.
    assert not report["valid"]
    assert report["cycles"]


def test_cycle_unknown_endpoint_and_duplicate_id_reported():
    graph = {"version":1,"schema":"docgraph/v1","updated_at":"x",
             "nodes":[{"id":"A","code":"","title":"","discipline":"","phase":"","format":"","owner":"","status":""},
                      {"id":"A","code":"","title":"","discipline":"","phase":"","format":"","owner":"","status":""}],
             "edges":[{"from":"A","to":"B","rel":"derives"},{"from":"A","to":"A","rel":"derives"}]}
    report = docgraph.validate(graph)
    assert not report["valid"]
    assert any("duplicate" in error for error in report["errors"])
    assert any("unknown edge target" in error for error in report["errors"])
    assert report["cycles"]


def test_downstream_severity_and_depth():
    graph = {"version":1,"schema":"docgraph/v1","updated_at":"x",
             "nodes":[{"id":x,"code":"","title":"","discipline":"","phase":"","format":"","owner":"","status":""} for x in "ABCD"],
             "edges":[{"from":"A","to":"B","rel":"derives"},{"from":"B","to":"C","rel":"references"},{"from":"C","to":"D","rel":"verifies"}]}
    result = docgraph.downstream("A", depth=2, graph=graph)
    assert [r["id"] for r in result] == ["B","C"]
    assert result[0]["severity"] == "regenerate"
    assert result[1]["severity"] == "review"
    assert docgraph.downstream("A", depth=1, graph=graph)[-1]["id"] == "B"


def test_add_remove_node_and_edge(tmp_path):
    graph={"version":1,"schema":"docgraph/v1","updated_at":"x","nodes":[],"edges":[]}
    path=tmp_path/"graph.json"
    node=lambda id: {"id":id,"code":"","title":"","discipline":"","phase":"","format":"","owner":"","status":""}
    docgraph.save_graph(graph,path)
    original=docgraph.GRAPH_PATH
    docgraph.GRAPH_PATH=path
    try:
        docgraph.add_node(node("A"))
        docgraph.add_node(node("B"))
        docgraph.add_edge({"from":"A","to":"B","rel":"derives"})
        assert len(docgraph.load_graph()["edges"]) == 1
        docgraph.remove_edge("A","B")
        docgraph.remove_node("B")
        assert [n["id"] for n in docgraph.load_graph()["nodes"]] == ["A"]
    finally:
        docgraph.GRAPH_PATH=original


def test_impact_from_fake_diff():
    result=docgraph.impact_from_revision("fake", [{"tag":"PT-101","change_type":"added"},
        {"tag":"FT-201","change_type":"modified"},{"tag":"LSH-3","change_type":"removed"}])
    assert result["changed_tags"] == ["FT-201","LSH-3","PT-101"]
    assert result["affected_documents"][0]["id"] == "INST_INDEX"


def test_ce_matrix_downstream_handles_reference_cycle_without_escalating_source():
    graph = docgraph.load_graph()
    result = docgraph.downstream("CE_MATRIX", depth=len(graph["nodes"]), graph=graph)
    by_id = {item["id"]: item for item in result}
    assert "SIL" in by_id
    assert by_id["SIL"]["severity"] == "review"
    assert "CE_MATRIX" not in by_id


def test_impact_from_real_revision_reads_added_modified_removed_changes(tmp_path, monkeypatch):
    from core import store

    monkeypatch.setattr(store, "_DB_PATH", str(tmp_path / "docgraph-test.db"))
    store.init_db()
    project_id = store.create_project("docgraph integration test")
    revision_id = store.add_revision(
        project_id,
        "R1",
        "test-sha",
        [
            {"tag": "PT-101", "change_type": "added", "field": "range"},
            {"tag": "FT-201", "change_type": "modified", "field": "range"},
            {"tag": "LSH-3", "change_type": "removed", "field": "tag"},
        ],
    )
    stored = store.get_changes(revision_id)
    assert {row["change_type"] for row in stored} == {"added", "modified", "removed"}
    result = docgraph.impact_from_revision(revision_id, graph=docgraph.load_graph())
    assert result["revision_id"] == revision_id
    assert result["changed_tags"] == ["FT-201", "LSH-3", "PT-101"]


def test_add_edge_accepts_non_derives_cycle_with_warning(tmp_path, monkeypatch):
    graph = {"version": 1, "schema": "docgraph/v1", "updated_at": "x",
             "nodes": [{"id": name, "code": "", "title": "", "discipline": "", "phase": "",
                        "format": "", "owner": "", "status": ""} for name in ("A", "B")],
             "edges": [{"from": "A", "to": "B", "rel": "references"}]}
    path = tmp_path / "graph.json"
    monkeypatch.setattr(docgraph, "GRAPH_PATH", path)
    result = docgraph.add_edge({"from": "B", "to": "A", "rel": "constrains"}, graph)
    assert result["warnings"]
    assert len(docgraph.load_graph(path)["edges"]) == 2


def test_add_edge_rejects_new_derives_cycle(tmp_path, monkeypatch):
    graph = {"version": 1, "schema": "docgraph/v1", "updated_at": "x",
             "nodes": [{"id": name, "code": "", "title": "", "discipline": "", "phase": "",
                        "format": "", "owner": "", "status": ""} for name in ("A", "B")],
             "edges": [{"from": "A", "to": "B", "rel": "references"}]}
    path = tmp_path / "graph.json"
    monkeypatch.setattr(docgraph, "GRAPH_PATH", path)
    docgraph.save_graph(graph, path)
    with pytest.raises(ValueError, match="derives edge introduces a cycle"):
        docgraph.add_edge({"from": "B", "to": "A", "rel": "derives"}, graph)
    assert len(docgraph.load_graph(path)["edges"]) == 1


def test_cause_effect_revision_marks_matrix_for_relevant_tags():
    result = docgraph.cause_effect_affected_from_revision([
        {"tag": "PSH-101", "change_type": "modified"},
        {"tag": "PT-102", "change_type": "modified"},
        {"tag": "SIS-ESD-1", "change_type": "added"},
    ])
    assert result["affected"] is True
    assert result["changed_tags"] == ["PSH-101", "SIS-ESD-1"]
    assert result["affected_documents"][0]["id"] == "CE_MATRIX"


def test_cause_effect_revision_ignores_unrelated_tags():
    result = docgraph.cause_effect_affected_from_revision([{"tag": "PT-101"}])
    assert result == {"affected": False, "changed_tags": [], "affected_documents": []}


def test_affected_by_tags_returns_ce_matrix_and_downstream_documents():
    affected = docgraph.affected_by_tags(["PT-101", "PSH-101", "SIS-ESD-1"])
    assert affected[0] == "CE_MATRIX"
    assert "LOGIC_DWG" in affected
    assert len(affected) == len(set(affected))


def test_affected_by_tags_ignores_non_cause_effect_tags():
    assert docgraph.affected_by_tags(["PT-101", "FT-201"]) == []
