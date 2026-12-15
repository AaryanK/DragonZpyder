"""Independent expected-value assertions on provider-calculated spreadsheet cells."""
import math
import re


def validate_checks(checks):
    if checks is None:return []
    if not isinstance(checks,list) or len(checks)>200:
        raise ValueError("Invalid expected cell checks")
    seen=set()
    for c in checks:
        if not isinstance(c,dict) or set(c)-{"sheet","cell","expected","formula","tolerance"} or not {"sheet","cell","expected"}<=set(c):
            raise ValueError("Invalid expected cell check")
        sheet,cell,v=c["sheet"],c["cell"],c["expected"]
        if not isinstance(sheet,str) or not sheet or len(sheet)>100 or not isinstance(cell,str) or not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,5}",cell):
            raise ValueError("Invalid expected cell address")
        if (sheet,cell) in seen:raise ValueError("Duplicate expected cell check")
        seen.add((sheet,cell))
        if type(v) not in (int,float) or not math.isfinite(v):raise ValueError("Invalid expected value")
        tol=c.get("tolerance",1e-7)
        if type(tol) not in (int,float) or not math.isfinite(tol) or not 0<=tol<=1:
            raise ValueError("Invalid tolerance")
        if "formula" in c and (not isinstance(c["formula"],str) or not c["formula"].startswith("=") or len(c["formula"])>500):
            raise ValueError("Invalid expected formula")
    return checks


def compare_checks(data,checks):
    if not checks:return {"status":"not_requested","checked":0,"issues":[]}
    if not isinstance(data,dict):return {"status":"incomplete","checked":0,"issues":[]}
    wanted={}
    for c in checks:
        col=0
        for ch in re.match(r"[A-Z]+",c["cell"]).group():
            col=col*26+ord(ch)-64
        row=int(re.search(r"[0-9]+",c["cell"]).group())
        wanted[(c["sheet"],row-1,col-1)]=c
    issues=[]
    checked=0
    for s in data.get("sheets",[]):
        name=s.get("properties",{}).get("title")
        for g in s.get("data",[]):
            for i,row in enumerate(g.get("rowData",[])):
                for j,value in enumerate(row.get("values",[])):
                    c=wanted.pop((name,g.get("startRow",0)+i,g.get("startColumn",0)+j),None)
                    if c is None:continue
                    actual=value.get("effectiveValue",{}).get("numberValue")
                    formula=value.get("userEnteredValue",{}).get("formulaValue")
                    checked+=1
                    if (type(actual) not in (int,float) or not math.isfinite(actual)
                        or not math.isclose(actual,c["expected"],rel_tol=1e-9,abs_tol=c.get("tolerance",1e-7))
                        or ("formula" in c and formula!=c["formula"])):
                        issues.append({"code":"expected_cell_mismatch","sheet":name,"cell":c["cell"]})
    for c in wanted.values():
        issues.append({"code":"expected_cell_unavailable","sheet":c["sheet"],"cell":c["cell"]})
    return {"status":"needs_repair" if any(i["code"]=="expected_cell_mismatch" for i in issues) else "incomplete" if wanted else "pass",
            "checked":checked,"issues":issues}
