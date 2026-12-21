"""Report-only vector PDF tag decoder."""
import argparse,json,re
from pathlib import Path
from openpyxl import load_workbook
from core.vector_tags import extract_tags
from core.templates_engine.excel_renderer import render_workbook
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("pdf");p.add_argument("--page",type=int,default=0);p.add_argument("--out",default="out/");a=p.parse_args();root=Path(__file__).resolve().parents[1]/"out";out=Path(a.out).resolve()
 if out!=root and root not in out.parents:raise ValueError("--out must resolve inside the repository out/ directory")
 out.mkdir(parents=True,exist_ok=True);data=extract_tags(a.pdf,a.page)
 (out/"vector_tags.json").write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8")
 model={"instruments":[{"tag":z["tag"],"instrument_type":z["prefix"],"variable":"","service":"","subsystem":""} for z in data["tags"]],"signals":[{"tag":z["tag"],"kind":"","protocol":"","subsystem":"","channels":""} for z in data["tags"]]}
 x=out/"vector_tags.xlsx";render_workbook(model,str(x),sheets=["Instrument Index","IO List"]);wb=load_workbook(x)
 try:
  ws=wb["Instrument Index"];ws.delete_rows(1,ws.max_row);ws.append(["Tag","Prefix","Loop","Bubble index","Confidence"])
  for z in data["tags"]:
   m=re.fullmatch(r"(?:(\d{1,3})-)?([A-Z]{2,5})[-_ ]?(\d{2,5})([A-Z])?",z["tag"]);ws.append([z["tag"],z["prefix"],m.group(3) if m else "",z["bubble_index"],z["confidence"]])
  ws=wb["IO List"];ws.delete_rows(1,ws.max_row);ws.append(["Tag","Signal kind placeholder","IO type placeholder"])
  for z in data["tags"]:ws.append([z["tag"],"NEEDS REVIEW","NEEDS REVIEW"])
  wb.save(x)
 finally:wb.close()
 s=data["stats"];print(f"bubbles={s['bubbles_found']} bubbles_with_glyphs={s['bubbles_with_glyphs']} tags={s['tags_decoded']} needs_review={s['needs_review']}");print("first_30_tags="+", ".join(z["tag"] for z in data["tags"][:30]));return 0
if __name__=="__main__":raise SystemExit(main())
