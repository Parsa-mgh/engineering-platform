import math,fitz
from core.vector_tags import classify_glyph,decode_bubble,extract_tags,split_rows
def test_three_segment_one():assert classify_glyph({"segs":[((0,0),(0,8)),((0,0),(2,0)),((0,8),(2,8))]},1)=="1"
def test_sixteen_segment_zero():
 s=[]
 for i in range(16):
  a,b=2*math.pi*i/16,2*math.pi*(i+1)/16;s.append(((5+4*math.cos(a),5+4*math.sin(a)),(5+4*math.cos(b),5+4*math.sin(b))))
 assert classify_glyph({"segs":s},1)=="0"
def test_v():assert classify_glyph({"segs":[((0,0),(3,8)),((3,8),(6,0))]},0)=="V"
def test_x():assert classify_glyph({"segs":[((0,0),(6,8)),((0,8),(6,0))]},0)=="X"
def test_rows():
 g=[{"x0":8,"y0":10},{"x0":2,"y0":10.8},{"x0":7,"y0":20},{"x0":1,"y0":20.5}]
 assert [[x["x0"] for x in r] for r in split_rows(g,2.5)]==[[2,8],[1,7]]
def test_single_row():assert decode_bubble([[{"segs":[]} ]]) is None
def test_0b_rewrite(monkeypatch):
 from core import vector_tags
 monkeypatch.setattr(vector_tags,"classify_glyph",lambda g,row:("0B0101"[g] if row else "P"))
 assert decode_bubble([[0],[0,1,2,3,4,5]])["body"]=="PB0101"
def test_unknown_review(tmp_path,monkeypatch):
 from core import vector_tags
 monkeypatch.setattr(vector_tags,"detect_bubbles",lambda p:[{"x0":0,"y0":0,"x1":40,"y1":40,"w":40,"h":40,"nseg":1}]);monkeypatch.setattr(vector_tags,"glyphs_in",lambda b,d:[{}]*4);monkeypatch.setattr(vector_tags,"split_rows",lambda g,y_tol:[[{}],[{}]]);monkeypatch.setattr(vector_tags,"decode_bubble",lambda r:{"prefix":"?T","body":"0101","tag":"?T-0101","confidence":.8})
 p=tmp_path/"a.pdf";d=fitz.open();d.new_page();d.save(p);d.close();x=extract_tags(p);assert x["needs_review"] and not x["tags"]
def test_dedup(tmp_path,monkeypatch):
 from core import vector_tags
 b={"x0":0,"y0":0,"x1":40,"y1":40,"w":40,"h":40,"nseg":1}
 monkeypatch.setattr(vector_tags,"detect_bubbles",lambda p:[b,b]);monkeypatch.setattr(vector_tags,"glyphs_in",lambda b,d:[{}]);monkeypatch.setattr(vector_tags,"split_rows",lambda g,y_tol:[[{}],[{}]]);monkeypatch.setattr(vector_tags,"decode_bubble",lambda r:{"prefix":"PT","body":"PT0101","tag":"PT0101","confidence":1.0})
 p=tmp_path/"a.pdf";d=fitz.open();d.new_page();d.save(p);d.close();x=extract_tags(p);assert len(x["tags"])==1 and x["tags"][0]["bubble_index"]==0
