"""Pure catalogue access and project-record instantiation."""
from datetime import datetime, timezone
from core.config import DOC_CATALOGUE

def catalogue(): return DOC_CATALOGUE

def families_by_section(code):
    if code not in {s["code"] for s in DOC_CATALOGUE["SECTIONS"]}: raise ValueError("Unknown section code")
    return [f for f in DOC_CATALOGUE["FAMILIES"] if f["discipline"] == code]

def family(code_or_name):
    key=str(code_or_name or "").casefold()
    return next((f for f in DOC_CATALOGUE["FAMILIES"] if f["code"].casefold()==key or f["family_en"].casefold()==key),None)

def instantiate(project_id, selected_sections=None):
    valid=[s["code"] for s in DOC_CATALOGUE["SECTIONS"]]
    selected=valid if selected_sections is None else list(selected_sections)
    if any(code not in valid for code in selected): raise ValueError("Unknown section code")
    stamp=datetime.now(timezone.utc).isoformat(); selected=set(selected)
    return [{"project_id":project_id,"family_code":f["code"],"family_en":f["family_en"],"family_fa":f["family_fa"],
      "discipline":f["discipline"],"preparable_class":f["preparable_class"],"layer":f["layer"],
      "status":"Not Started","notes":None,"created_at":stamp} for f in DOC_CATALOGUE["FAMILIES"] if f["discipline"] in selected]
