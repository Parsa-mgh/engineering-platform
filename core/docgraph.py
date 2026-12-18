"""Pure Python document dependency graph."""
import json, os, tempfile
from pathlib import Path
from collections import deque
DATA_PATH=Path(__file__).parent/"data"/"doc_graph.json"
RELATIONS={"derives","references","constrains","verifies"}
SEVERITY={"derives":"regenerate","references":"review","constrains":"validate","verifies":"retest"}
def _errors(g):
 e=[]
 if not isinstance(g,dict) or g.get("version")!=1 or g.get("schema")!="docgraph/v1": return ["invalid graph header"]
 if not isinstance(g.get("nodes"),list) or not isinstance(g.get("edges"),list): return ["nodes and edges must be arrays"]
 ids=[n.get("id") for n in g["nodes"] if isinstance(n,dict)]
 if len(ids)!=len(g["nodes"]) or any(not isinstance(x,str) or not x for x in ids): e.append("invalid node id")
 if len(ids)!=len(set(ids)): e.append("duplicate node ids")
 known=set(ids)
 for x in g["edges"]:
  if not isinstance(x,dict): e.append("invalid edge"); continue
  if x.get("from") not in known:e.append("unknown edge source: "+str(x.get("from")))
  if x.get("to") not in known:e.append("unknown edge target: "+str(x.get("to")))
  if x.get("rel") not in RELATIONS:e.append("invalid edge relation: "+str(x.get("rel")))
 return e
def load_graph(path=None):
 with (Path(path) if path else DATA_PATH).open(encoding="utf-8") as f:return json.load(f)
def save_graph(graph,path=None):
 errors=_errors(graph)
 if errors:raise ValueError("; ".join(errors))
 p=Path(path) if path else DATA_PATH;p.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=p.name+".")
 try:
  with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(graph,f,ensure_ascii=False,indent=2);f.write("\\n");f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def validate(graph=None):
 g=graph if graph is not None else load_graph();errors=_errors(g)
 if errors:return {"valid":False,"errors":errors,"cycles":[]}
 adj={n["id"]:[] for n in g["nodes"]}
 for e in g["edges"]:adj[e["from"]].append(e["to"])
 state={};stack=[];cycles=[]
 def visit(n):
  state[n]=1;stack.append(n)
  for v in adj[n]:
   if state.get(v)==1:
    c=stack[stack.index(v):]+[v]
    if c not in cycles:cycles.append(c)
   elif state.get(v,0)==0:visit(v)
  stack.pop();state[n]=2
 for n in adj:
  if not state.get(n):visit(n)
 return {"valid":not cycles,"errors":[],"cycles":cycles}
def _walk(doc_id,depth,reverse,g):
 if depth<0:raise ValueError("depth must be >= 0")
 ids={n["id"] for n in g["nodes"]}
 if doc_id not in ids:raise KeyError(doc_id)
 adj={x:[] for x in ids}
 for e in g["edges"]:
  a,b=(e["to"],e["from"]) if reverse else (e["from"],e["to"]);adj[a].append((b,e))
 q=deque([(doc_id,[doc_id],None)]);seen={};out=[]
 while q:
  n,path,first=q.popleft()
  if len(path)-1>=depth:continue
  for v,e in adj[n]:
   if v in path:continue
   p=path+[v]
   if v not in seen or len(p)<len(seen[v]):
    seen[v]=p;f=first or e;out.append({"id":v,"path":p,"severity":SEVERITY[f["rel"]],"reason":f["rel"]});q.append((v,p,f))
 return out
def downstream(doc_id,depth=4,graph=None):return _walk(doc_id,depth,False,graph or load_graph())
def upstream(doc_id,depth=4,graph=None):return _walk(doc_id,depth,True,graph or load_graph())
def impact_from_revision(revision_id,graph=None,changes=None):
 if changes is None:
  from core import store
  changes=store.get_changes(revision_id)
 tags=sorted({str(x.get("tag","")).strip() for x in changes if x.get("tag")})
 affected={}
 if any(x.get("change_type") in {"added","removed","modified","changed"} for x in changes):
  affected["INST_INDEX"]={"id":"INST_INDEX","path":["INST_INDEX"],"severity":"regenerate","reason":"changed instrument tags"}
  for x in downstream("INST_INDEX",len((graph or load_graph())["nodes"]),graph):affected[x["id"]]=x
 return {"revision_id":revision_id,"changed_tags":tags,"affected_documents":list(affected.values())}
def add_node(node,graph=None,path=None):
 g=graph if graph is not None else load_graph();g["nodes"].append(dict(node));err=_errors(g)
 if err:g["nodes"].pop();raise ValueError("; ".join(err))
 if graph is None or path is not None:save_graph(g,path)
 return g
def remove_node(doc_id,graph=None,path=None):
 g=graph if graph is not None else load_graph()
 if not any(n["id"]==doc_id for n in g["nodes"]):raise KeyError(doc_id)
 g["nodes"]=[n for n in g["nodes"] if n["id"]!=doc_id];g["edges"]=[e for e in g["edges"] if e["from"]!=doc_id and e["to"]!=doc_id]
 if graph is None or path is not None:save_graph(g,path)
 return g
def add_edge(edge,graph=None,path=None):
 g=graph if graph is not None else load_graph();g["edges"].append(dict(edge));err=_errors(g)
 if err:g["edges"].pop();raise ValueError("; ".join(err))
 if graph is None or path is not None:save_graph(g,path)
 return g
def remove_edge(source,target,graph=None,path=None):
 g=graph if graph is not None else load_graph();n=len(g["edges"]);g["edges"]=[e for e in g["edges"] if (e["from"],e["to"])!=(source,target)]
 if len(g["edges"])==n:raise KeyError((source,target))
 if graph is None or path is not None:save_graph(g,path)
 return g
