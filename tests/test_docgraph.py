from core import docgraph
def test_cycle_detection():
 g={"version":1,"schema":"docgraph/v1","nodes":[{"id":"A"},{"id":"B"}],"edges":[{"from":"A","to":"B","rel":"derives"},{"from":"B","to":"A","rel":"references"}]}
 assert docgraph.validate(g)["cycles"]
def test_downstream_severity_and_depth():
 g={"version":1,"schema":"docgraph/v1","nodes":[{"id":x} for x in "ABCD"],"edges":[{"from":"A","to":"B","rel":"derives"},{"from":"B","to":"C","rel":"references"},{"from":"C","to":"D","rel":"verifies"}]}
 r=docgraph.downstream("A",2,g);assert [x["id"] for x in r]==["B","C"];assert r[1]["severity"]=="regenerate"
def test_add_remove(tmp_path):
 p=tmp_path/"g.json";g={"version":1,"schema":"docgraph/v1","nodes":[{"id":"A"}],"edges":[]};docgraph.save_graph(g,p);docgraph.add_node({"id":"B"},g,p);docgraph.add_edge({"from":"A","to":"B","rel":"derives"},g,p);docgraph.remove_edge("A","B",g,p);docgraph.remove_node("B",g,p);assert len(docgraph.load_graph(p)["nodes"])==1
def test_impact_fake_diff():
 g={"version":1,"schema":"docgraph/v1","nodes":[{"id":x} for x in ["INST_INDEX","IO_LIST"]],"edges":[{"from":"INST_INDEX","to":"IO_LIST","rel":"derives"}]}
 r=docgraph.impact_from_revision("r",g,[{"tag":"PT-1","change_type":"modified"}]);assert r["changed_tags"]==["PT-1"] and len(r["affected_documents"])==2
