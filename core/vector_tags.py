"""Vector-PDF tag extraction using path geometry only."""
from __future__ import annotations
import re
from statistics import median
import fitz
from core.config import EXTRACTION, VECTOR
TAG_RE=re.compile(EXTRACTION["TAG_PATTERN"])
def _segs(d):
 out=[]
 for i in d.get("items",[]):
  if i[0]=="l":out.append(((float(i[1].x),float(i[1].y)),(float(i[2].x),float(i[2].y))))
  elif i[0]=="re":
   r=i[1];p=[(r.x0,r.y0),(r.x1,r.y0),(r.x1,r.y1),(r.x0,r.y1)];out.extend((p[k],p[(k+1)%4]) for k in range(4))
 return out
def detect_bubbles(page,settings=None)->list[dict]:
 cfg=VECTOR if settings is None else settings
 a=[]
 for d in page.get_drawings():
  r=d.get("rect")
  if r is None or d.get("fill") is not None:continue
  w,h=float(r.width),float(r.height)
  if cfg["bubble_min_pt"]<=w<=cfg["bubble_max_pt"] and cfg["bubble_min_pt"]<=h<=cfg["bubble_max_pt"] and abs(w-h)<cfg["bubble_square_delta_pt"] and _segs(d):
   a.append(dict(x0=float(r.x0),y0=float(r.y0),x1=float(r.x1),y1=float(r.y1),w=w,h=h,nseg=len(_segs(d))))
 a.sort(key=lambda x:(x["y0"],x["x0"]));out=[]
 for b in a:
  if not any(all(abs(z[k]-b[k])<cfg["merge_tolerance_pt"] for k in ("x0","y0","x1","y1")) for z in out):out.append(b)
 return out
def glyphs_in(bubble,drawings,settings=None)->list[dict]:
 cfg=VECTOR if settings is None else settings
 out=[]
 for d in drawings:
  r=d.get("rect")
  if r is None or d.get("fill") is not None:continue
  w,h=float(r.width),float(r.height)
  if not(cfg["glyph_height_min_pt"]<h<cfg["glyph_height_max_pt"] and cfg["glyph_width_min_pt"]<w<cfg["glyph_width_max_pt"]):continue
  cx,cy=(r.x0+r.x1)/2,(r.y0+r.y1)/2
  if bubble["x0"]<=cx<=bubble["x1"] and bubble["y0"]<=cy<=bubble["y1"]:
   s=_segs(d)
   if s:out.append(dict(segs=s,w=w,h=h,x0=float(r.x0),y0=float(r.y0),x1=float(r.x1),y1=float(r.y1)))
 return sorted(out,key=lambda x:(x["y0"],x["x0"]))
def split_rows(glyphs,y_tol=2.5):
 rows=[]
 for g in sorted(glyphs,key=lambda x:(x["y0"],x["x0"])):
  if not rows or abs(g["y0"]-median(x["y0"] for x in rows[-1]))>y_tol:rows.append([g])
  else:rows[-1].append(g)
 return [sorted(r,key=lambda x:x["x0"]) for r in rows]
def _f(g,settings=None):
 cfg=VECTOR if settings is None else settings
 s=g.get("segs",[]);p=[q for z in s for q in z]
 if not p:return None
 x0,x1=min(q[0] for q in p),max(q[0] for q in p);y0,y1=min(q[1] for q in p),max(q[1] for q in p);w,h=max(x1-x0,1e-8),max(y1-y0,1e-8);t=cfg["feature_tolerance"]
 n=[((a[0]-x0)/w,(a[1]-y0)/h,(b[0]-x0)/w,(b[1]-y0)/h) for a,b in s]
 hs=[z for z in n if abs(z[1]-z[3])<=t and abs(z[2]-z[0])>cfg["feature_bar_min"]];vs=[z for z in n if abs(z[0]-z[2])<=t and abs(z[3]-z[1])>cfg["feature_bar_min"]];ds=[z for z in n if abs(z[2]-z[0])>cfg["feature_bar_min"] and abs(z[3]-z[1])>cfg["feature_bar_min"]]
 flat=[q for z in s for q in z];eps=max(w,h)*t
 closed=bool(s) and abs(s[0][0][0]-s[-1][1][0])<=eps and abs(s[0][0][1]-s[-1][1][1])<=eps
 return dict(n=len(s),ar=w/h,hs=hs,vs=vs,ds=ds,closed=closed,top=any(min(z[1],z[3])<2*t for z in hs),mid=any(abs((z[1]+z[3])/2-.5)<2*t for z in hs),bottom=any(max(z[1],z[3])>1-2*t for z in hs),left=any(min(z[0],z[2])<2*t for z in vs),centre=any(abs((z[0]+z[2])/2-.5)<2*t for z in vs))
def classify_glyph(glyph,row_index,settings=None)->str:
 cfg=VECTOR if settings is None else settings
 f=_f(glyph) if settings is None else _f(glyph,settings)
 if f is None:return "?"
 n,ar,ds=f["n"],f["ar"],f["ds"]
 if n==3 and ar<.35:c="1"
 elif n==2 and f["top"] and (ds or f["left"]):c="7"
 elif n==2 and len(ds)==2:
  a,b=ds
  # A V has a shared lower endpoint; an X crosses through both segment interiors.
  shared_bottom=any(abs(p[0]-q[0])<cfg["feature_tolerance"] and abs(p[1]-1)<cfg["feature_tolerance"] and abs(q[1]-1)<cfg["feature_tolerance"] for p in ((a[0],a[1]),(a[2],a[3])) for q in ((b[0],b[1]),(b[2],b[3])))
  c="V" if shared_bottom else "X"
 elif n==2 and f["left"] and f["bottom"]:c="L"
 elif n==2 and f["top"] and f["centre"]:c="T"
 elif n==3 and len(f["vs"])>=2 and f["mid"]:c="H"
 elif n==10 and .45<=ar<=.75 and f["top"] and f["mid"]:c="P"
 elif n==13 and f["top"] and f["bottom"] and ds:c="2"
 elif n==16 and f["closed"] and not f["hs"]:c="0"
 elif n==16 and f["top"] and f["mid"]:c="B"
 elif n==19 and f["mid"]:c="G"
 elif n==22 and f["closed"] and ar<.8:c="9"
 elif n==28:c="8"
 elif n==12 and not f["closed"]:c="C"
 else:c="?"
 return c if c in (set("APV7LGTXH") if row_index==0 else set("012789BPC")) else "?"
def decode_bubble(rows,settings=None):
 if len(rows)<2:return None
 if settings is None:
  prefix="".join(classify_glyph(g,0) for g in rows[0]);body="".join(classify_glyph(g,1) for g in rows[1])
 else:
  prefix="".join(classify_glyph(g,0,settings) for g in rows[0]);body="".join(classify_glyph(g,1,settings) for g in rows[1])
 if body.startswith("0B"):body="PB"+body[2:]
 tag=f"{body}-{prefix}" if prefix else body;chars=prefix+body
 return dict(prefix=prefix,body=body,tag=tag,confidence=sum(c!="?" for c in chars)/len(chars) if chars else 0.0)
def extract_tags(pdf_path,page_index=0):
 doc=fitz.open(str(pdf_path))
 try:
  if page_index<0 or page_index>=len(doc):raise IndexError(f"PDF page index out of range: {page_index}")
  p=doc[page_index];ds=p.get_drawings();bs=detect_bubbles(p);tags=[];review=[];seen=set();count=0
  for i,b in enumerate(bs):
   gs=glyphs_in(b,ds);count+=bool(gs);d=decode_bubble(split_rows(gs,VECTOR["row_y_tolerance_pt"]))
   if d is None:continue
   if "?" in d["prefix"]+d["body"]:review.append(dict(bubble_index=i,**d,reason="unclassified_glyph"));continue
   if not TAG_RE.fullmatch(d["tag"]):review.append(dict(bubble_index=i,**d,reason="invalid_tag_format"));continue
   if d["tag"] in seen:continue
   seen.add(d["tag"]);tags.append(dict(bubble_index=i,**d))
  return dict(tags=tags,needs_review=review,stats=dict(bubbles_found=len(bs),bubbles_with_glyphs=count,tags_decoded=len(tags),needs_review=len(review)))
 finally:doc.close()
