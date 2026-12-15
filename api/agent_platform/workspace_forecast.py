"""Auditable SaaS forecast template with independent scenario calculation.

The workbook formulas are generated from coordinates; the oracle uses only
numeric inputs and a separate month-by-month recurrence. No remote formula
execution, mutation for testing, or claims about real company performance.
"""
import math

DEFAULTS={"starting_customers":120,"arpa":250,"monthly_acquisition":25,
          "acquisition_growth":0.03,"churn":0.02,"arpa_growth":0.005,
          "starting_cash":1200000,"payroll":65000,"marketing":18000,
          "hosting_rate":0.08,"other_opex":12000}
SCENARIOS=(("Conservative",.8,1.25,.75),("Base",1,1,1),("Optimistic",1.25,.8,1.25))
INPUT_KEYS=tuple(DEFAULTS)


def assumptions(values):
    if not isinstance(values,dict) or set(values)-set(DEFAULTS):raise ValueError("Invalid forecast assumptions")
    a={**DEFAULTS,**values}
    for k,v in a.items():
        if type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1e12:
            raise ValueError("Invalid forecast assumption")
        if k in ("acquisition_growth","arpa_growth"):
            if not -.5<=v<=1:raise ValueError("Invalid growth assumption")
        elif k in ("churn","hosting_rate"):
            if not 0<=v<=.8:raise ValueError("Invalid rate assumption")
        elif v<0:raise ValueError("Invalid negative forecast assumption")
    if a["churn"]*1.25>1:raise ValueError("Scenario churn exceeds 100 percent")
    return a


def calculate(a,scenario):
    """Independent numerical reference for a 12-month operating model."""
    _,acq,churn,price=scenario
    opening=a["starting_customers"]
    cash=a["starting_cash"]
    result=[]
    for i in range(12):
        acquired=a["monthly_acquisition"]*acq*(1+a["acquisition_growth"])**i
        lost=opening*a["churn"]*churn
        closing=opening+acquired-lost
        arpa=a["arpa"]*(1+a["arpa_growth"]*price)**i
        revenue=(opening+closing)/2*arpa
        mrr=closing*arpa
        expenses=a["payroll"]+a["marketing"]+a["other_opex"]+revenue*a["hosting_rate"]
        flow=revenue-expenses
        cash+=flow
        runway=max(cash,0)/(-flow) if flow<0 else None
        row=[i+1,opening,acquired,lost,closing,arpa,mrr,mrr*12,revenue,expenses,flow,cash,runway]
        if any(v is not None and not math.isfinite(v) for v in row):raise ValueError("Forecast overflow")
        result.append(row)
        opening=closing
    return result


def build(spec):
    if not isinstance(spec,dict) or set(spec)-{"template","assumptions"} or spec.get("template")!="saas_forecast":
        raise ValueError("Invalid forecast template")
    a=assumptions(spec.get("assumptions",{}))
    rows=[["Assumption","Value"]]+[[k.replace("_"," ").title(),a[k]] for k in INPUT_KEYS]
    sheets=[{"name":"Assumptions","rows":rows,"inputs":[[i,1] for i in range(1,len(rows))]}]
    checks=[]
    f=lambda formula:{"formula":formula}
    def ref(key):
        return "Assumptions!$B$"+str(INPUT_KEYS.index(key)+2)
    # Distinct native scenario worksheets provide live recalculation from
    # the same input cells and avoid mutating the user's workbook to test.
    headers=["Month","Opening customers","Acquired","Churned","Ending customers","ARPA",
             "Ending MRR","Ending ARR","Revenue","Expenses","Net cash flow","Ending cash","Runway months"]
    summary=[["Scenario","Ending MRR","Ending ARR","Year 1 revenue","Ending cash"]]
    for scenario in SCENARIOS:
        name,acq,churn,price=scenario
        expected=calculate(a,scenario)
        grid=[headers]
        for index in range(12):
            row=index+2
            prev=row-1
            grid.append([index+1,
                f("="+ref("starting_customers") if index==0 else f"=E{prev}"),
                f("="+ref("monthly_acquisition")+"*"+str(acq)+"*(1+"+ref("acquisition_growth")+")^"+str(index)),
                f(f"=B{row}*"+ref("churn")+"*"+str(churn)),
                f(f"=B{row}+C{row}-D{row}"),
                f("="+ref("arpa")+"*(1+"+ref("arpa_growth")+"*"+str(price)+")^"+str(index)),
                f(f"=E{row}*F{row}"),
                f(f"=G{row}*12"),
                f(f"=(B{row}+E{row})/2*F{row}"),
                f("="+ref("payroll")+"+"+ref("marketing")+"+"+ref("other_opex")+f"+I{row}*"+ref("hosting_rate")),
                f(f"=I{row}-J{row}"),
                f("="+ref("starting_cash")+f"+K{row}" if index==0 else f"=L{prev}+K{row}"),
                f(f'=IF(K{row}<0,MAX(L{row},0)/ABS(K{row}),"N/A")')])
            # Check all customers and closing cash, plus final KPI values.
            for col in ([4,11,6,7,8,9,10] if index==11 else [4,11]):
                checks.append({"sheet":name,"cell":chr(65+col)+str(row),
                    "expected":expected[index][col],"formula":grid[-1][col]["formula"],
                    "tolerance":1e-5})
        sheets.append({"name":name,"rows":grid,
            "formats":{str(i):"CURRENCY" for i in range(5,12)},
            "charts":[{"title":"Revenue and expenses","kind":"LINE","category":0,"values":[8,9]},
                      {"title":"Cash balance","kind":"LINE","category":0,"values":[11]}],
            "conditional_formats":[{"column":11,"operator":"NUMBER_LESS","threshold":0}]})
        summary.append([name,f(f"={name}!G13"),f(f"={name}!H13"),f(f"=SUM({name}!I2:I13)"),f(f"={name}!L13")])
        for col,value in enumerate((expected[-1][6],expected[-1][7],sum(r[8] for r in expected),expected[-1][11]),1):
            checks.append({"sheet":"Dashboard","cell":chr(65+col)+str(len(summary)),
                           "expected":value,"formula":summary[-1][col]["formula"],"tolerance":1e-5})
    sheets.append({"name":"Dashboard","rows":summary,"formats":{str(i):"CURRENCY" for i in range(1,5)},
                   "charts":[{"title":"Scenario revenue comparison","kind":"COLUMN","category":0,"values":[3]}]})
    # Put dashboard first, so the workbook opens on the executive summary.
    sheets=[sheets[-1],*sheets[:-1]]
    return {"sheets":sheets,"template_id":"financial_model"},checks
