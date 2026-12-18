import json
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
