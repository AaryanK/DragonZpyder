"""Versioned built-in design profiles, not executable template files.

Profiles are server-owned data; there is no path, URL, arbitrary markup or
template language expansion. The caller supplies the substantive content.
"""
from copy import deepcopy

VERSION=1
_PROFILES={
    "executive_report":{"formats":["docx","pdf","docs"],"label":"Executive report","ink":"17354A","accent":"166B72","paper":"EFF4F6","title":30,"body":11,"heading":17,"margin":.85,"cover":True,"font":"Calibri","sections":["Executive summary","Findings","Implications","Next steps"]},
    "technical_whitepaper":{"formats":["docx","pdf","docs"],"label":"Technical whitepaper","ink":"18243B","accent":"315E99","paper":"EAF0F8","title":32,"body":11,"heading":16,"margin":.9,"cover":True,"font":"Cambria","sections":["Abstract","Architecture","Methods","Results","Limitations","References"]},
    "business_proposal":{"formats":["docx","pdf","docs"],"label":"Business proposal","ink":"233B32","accent":"28735A","paper":"EAF4EF","title":30,"body":11,"heading":17,"margin":.85,"cover":True,"font":"Calibri","sections":["Objective","Scope","Deliverables","Commercial terms","Next steps"]},
    "professional_memo":{"formats":["docx","pdf","docs"],"label":"Professional memo","ink":"27303D","accent":"42607B","paper":"EFF2F5","title":23,"body":11,"heading":14,"margin":.9,"cover":False,"font":"Calibri","sections":["Purpose","Background","Recommendation"]},
    "business_letter":{"formats":["docx","pdf","docs"],"label":"Business letter","ink":"24364B","accent":"42607B","paper":"F1F4F7","title":22,"body":11,"heading":14,"margin":1.0,"cover":False,"font":"Calibri","sections":["Recipient","Message","Closing"]},
    "board_brief":{"formats":["pptx","slides"],"label":"Board presentation","ink":"17354A","accent":"166B72","paper":"EFF4F6","title":31,"body":20,"heading":17,"margin":.7,"cover":False,"font":"Calibri","sections":["Decision","Evidence","Risks","Actions"]},
    "technical_deck":{"formats":["pptx","slides"],"label":"Technical presentation","ink":"18243B","accent":"315E99","paper":"EAF0F8","title":29,"body":19,"heading":16,"margin":.7,"cover":False,"font":"Arial","sections":["Problem","Architecture","Mechanism","Results"]},
    "financial_model":{"formats":["xlsx","sheets"],"label":"Financial model","ink":"17354A","accent":"166B72","paper":"EFF4F6","title":24,"body":11,"heading":15,"margin":.75,"cover":False,"font":"Calibri","sections":["Assumptions","Calculations","Dashboard"]},
    "operations_tracker":{"formats":["xlsx","sheets"],"label":"Operations tracker","ink":"27303D","accent":"42607B","paper":"EFF2F5","title":24,"body":11,"heading":15,"margin":.75,"cover":False,"font":"Calibri","sections":["Inputs","Status","Metrics"]},
}

def profile(kind,template_id):
    if template_id is None:return None
    if not isinstance(template_id,str) or template_id not in _PROFILES or kind not in _PROFILES[template_id]["formats"]:
        raise ValueError("Unknown or incompatible document template")
    return deepcopy(_PROFILES[template_id])

def catalog(kind=None):
    return [{"id":name,"version":VERSION,**deepcopy(p)} for name,p in _PROFILES.items()
            if kind is None or kind in p["formats"]]

def describe(skill):
    kinds={"document":"docx","presentation":"pptx","spreadsheet":"xlsx"}
    if skill not in kinds:return ""
    return " Built-in templates (optional template_id in specification; content still required): "+ "; ".join(
        t["id"]+" — "+t["label"]+"; suggested sections: "+", ".join(t["sections"])
        for t in catalog(kinds[skill]))+". Use the approved isolated render path and inspect actual pages before asserting visual quality."

def rgb(value):
    return {key:int(value[i:i+2],16)/255 for key,i in (("red",0),("green",2),("blue",4))}
