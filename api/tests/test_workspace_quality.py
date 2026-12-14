"""Regression fixtures for native Workspace verification."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.workspace_quality import inspect, requirements, read_arguments


def test_sheet_errors_and_missing_charts():
    data={"spreadsheetId":"book","sheets":[{"properties":{"sheetId":3},"data":[{"rowData":[{"values":[
        {"userEnteredValue":{"formulaValue":"=1+"},"effectiveValue":{"errorValue":{"type":"ERROR"}}},
        {"userEnteredValue":{"formulaValue":"=2+2"},"effectiveValue":{"numberValue":4}},
    ]}]}]}]}
    result=inspect("sheets","book",data,{"charts":1,"formulas":2})
    assert result["status"]=="needs_repair"
    assert result["counts"]["formula_errors"]==1
    assert result["counts"]["formulas"]==2
    assert {i["code"] for i in result["issues"]}=={"cell_calculation_error","missing_requested_feature"}


def test_missing_grid_values_are_not_verified():
    assert inspect("sheets","book",{"spreadsheetId":"book","sheets":[{}]}, {})["status"]=="incomplete"
    assert inspect("sheets","book",{"spreadsheetId":"book","sheets":[{"data":[{"rowData":[{"values":[
        {"userEnteredValue":{"formulaValue":"=2+2"}}
    ]}]}]}]}, {})["status"]=="incomplete"


def test_read_identity_and_truncation():
    assert inspect("docs","expected",{"documentId":"other"}, {})["status"]=="incomplete"
    assert inspect("slides","deck",{}, {}, truncated=True)["status"]=="incomplete"


def test_docs_heading_and_native_table():
    data={"documentId":"doc","body":{"content":[{"paragraph":{"paragraphStyle":{"namedStyleType":"NORMAL_TEXT"},
        "elements":[{"textRun":{"content":"Whitepaper"}}]}}]}}
    assert inspect("docs","doc",data,{"headings":1,"tables":1})["status"]=="needs_repair"
    assert inspect("docs","doc",data,{})["status"]=="structural_pass"


def test_blank_slide_and_native_visual():
    data={"presentationId":"deck","slides":[{"pageElements":[]},{"pageElements":[{"image":{}}]}]}
    result=inspect("slides","deck",data,{"visual_slides":1})
    assert result["status"]=="needs_repair"
    assert result["counts"]["blank_slides"]==1
    assert result["counts"]["visual_slides"]==1


def test_requirements_and_schema_aware_read():
    planned={"requests":[{"addChart":{}},{"repeatCell":{"cell":{"userEnteredValue":{"formulaValue":"=A1"}}}}]}
    assert requirements("sheets",{"charts":2},planned)=={"charts":2,"formulas":1}
    assert read_arguments("sheets","book",{})=={"spreadsheetId":"book"}
    assert read_arguments("sheets","book",{"properties":{"includeGridData":{"type":"boolean"}}})=={
        "spreadsheetId":"book","includeGridData":True}


from agent_platform.workspace_authoring import partition, plan_digest, compile_authoring
from agent_platform.workspace_cell_checks import validate_checks, compare_checks
import pytest


def test_batch_order_and_plan_binding():
    requests=[{"insertText":{"text":"x"*8000,"location":{"index":i+1}}} for i in range(3)]
    with pytest.raises(ValueError):
        partition({"requests":requests},"documentId")
    batches=partition({"requests":requests},"documentId",allow_multiple=True)
    assert [r for b in batches for r in b["requests"]]==requests
    assert len(batches)==3
    a=plan_digest("docs","a","b",{},batches,{},[])
    assert a!=plan_digest("docs","a","b",{},list(reversed(batches)),{},[])


def test_doc_utf16_and_named_heading():
    u=compile_authoring("docs",{"title":"A🚀","sections":[{"heading":"Heading","paragraphs":["Body"]}]})
    assert u["requests"][1]["updateParagraphStyle"]["range"]["endIndex"]==5
    assert u["requests"][3]["updateParagraphStyle"]["paragraphStyle"]["namedStyleType"]=="HEADING_1"


def test_native_deck_shapes_and_workbook_chart():
    slides=compile_authoring("slides",{"slides":[{"title":"Architecture","cards":[{"heading":"API","body":"Routes requests"}]}]})
    assert any("createShape" in r for r in slides["requests"])
    grid=compile_authoring("sheets",{"sheets":[{"name":"Forecast","rows":[["Month","MRR"],["Jan",{"formula":"=2+2"}]],"charts":[{"title":"MRR","kind":"LINE","category":0,"values":[1]}]}]})
    assert any("addChart" in r for r in grid["requests"])


def test_numeric_checks_detect_wrong_but_valid_formula():
    checks=validate_checks([{"sheet":"Forecast","cell":"C6","expected":165.498,"formula":"=C3+C4-C5"}])
    data={"sheets":[{"properties":{"title":"Forecast"},"data":[{"startRow":5,"startColumn":2,"rowData":[{"values":[{"userEnteredValue":{"formulaValue":"=B3+B4-B5"},"effectiveValue":{"numberValue":142.6}}]}]}]}]}
    assert compare_checks(data,checks)["status"]=="needs_repair"
    assert compare_checks({"sheets":[]},checks)["status"]=="incomplete"


def test_unicode_batch_bound_matches_action_encoder():
    requests=[{"insertText":{"text":"🚀"*900}} for _ in range(2)]
    batches=partition({"requests":requests},"documentId",allow_multiple=True)
    assert len(batches)==2


def test_native_input_and_conditional_format_and_chart_grid():
    result=compile_authoring("sheets",{"sheets":[{"name":"Plan","rows":[["Month","Revenue"],["Jan",10]],
        "inputs":[[1,1]],"conditional_formats":[{"column":1,"operator":"NUMBER_LESS","threshold":0}],
        "charts":[{"title":"Revenue","kind":"LINE","category":0,"values":[1]}]}]})
    assert any("addConditionalFormatRule" in r for r in result["requests"])
    rows=result["requests"][0]["updateSheetProperties"]["properties"]["gridProperties"]["rowCount"]
    assert rows>=25


def test_bounded_workbook_readback_merge():
    from agent_platform.workspace_quality import merge_sheet_readbacks, authoring_ranges
    inventory={"spreadsheetId":"book","sheets":[{"properties":{"sheetId":0,"title":"Plan"},"charts":[{"chartId":1}]}]}
    part={"spreadsheetId":"book","sheets":[{"properties":{"sheetId":0},"data":[{"rowData":[{"values":[{"userEnteredValue":{"numberValue":1}}]}]}]}]}
    out=merge_sheet_readbacks("book",inventory,[part])
    assert inspect("sheets","book",out,{"charts":1})["status"]=="structural_pass"
    assert authoring_ranges({"sheets":[{"name":"A'B","rows":[[1,2],[3,4]]}]})==["'A''B'!A1:B2"]
    with pytest.raises(ValueError):
        merge_sheet_readbacks("book",inventory,[{"spreadsheetId":"wrong"}])


def test_exact_planned_formula_and_input_readback():
    from agent_platform.workspace_quality import compare_authoring
    spec={"sheets":[{"name":"Plan","rows":[["MRR"],[{"formula":"=A1*2"}]]}]}
    data={"sheets":[{"properties":{"title":"Plan"},"data":[{"rowData":[
        {"values":[{"userEnteredValue":{"stringValue":"MRR"}}]},
        {"values":[{"userEnteredValue":{"formulaValue":"=A1*3"}}]}]}]}]}
    assert compare_authoring("sheets",data,spec)["status"]=="needs_repair"
    data["sheets"][0]["data"][0]["rowData"][1]["values"][0]["userEnteredValue"]["formulaValue"]="=A1*2"
    assert compare_authoring("sheets",data,spec)["status"]=="pass"


def test_off_canvas_affine_geometry():
    from agent_platform.workspace_quality import off_canvas
    def pt(n):return {"magnitude":n,"unit":"PT"}
    page={"width":pt(720),"height":pt(405)}
    element={"size":{"width":pt(200),"height":pt(80)},"transform":{"unit":"PT","translateX":600,"translateY":10}}
    assert off_canvas(element,page)
    element["transform"]["translateX"]=500
    assert not off_canvas(element,page)


def test_documented_google_mcp_array_masks_and_content_wrapper():
    from agent_platform.workspace_quality import field_argument, resource
    schema={"properties":{"fields":{"type":"array","items":{"type":"string"}},
                          "includeGridData":{"type":"boolean"}}}
    args=read_arguments("sheets","book",schema)
    assert isinstance(args["fields"],list) and args["fields"][0]=="spreadsheetId"
    assert args["includeGridData"] is True
    assert field_argument(schema,"a,b(c,d(e,f)),g")==["a","b(c,d(e,f))","g"]
    assert resource("sheets",{"structuredContent":{"content":{"spreadsheetId":"book","sheets":[]}}})["spreadsheetId"]=="book"
    assert resource("docs",{"structuredContent":{"content":{"documentId":"doc","body":{}}}})["documentId"]=="doc"
    assert resource("slides",{"isError":True,"structuredContent":{"content":{"presentationId":"deck"}}}) is None
    assert resource("slides",{"structuredContent":{"unrelated":{"presentationId":"deck"}}}) is None


def test_forecast_template_monthly_references_and_independent_scenarios():
    from agent_platform.workspace_forecast import build, calculate, assumptions, SCENARIOS
    spec,checks=build({"template":"saas_forecast"})
    assert spec["sheets"][0]["name"]=="Dashboard"
    base=next(s for s in spec["sheets"] if s["name"]=="Base")
    assert base["rows"][2][4]["formula"]=="=B3+C3-D3"
    assert base["rows"][12][4]["formula"]=="=B13+C13-D13"
    a=assumptions({})
    results=[calculate(a,s) for s in SCENARIOS]
    assert results[0][-1][6]<results[1][-1][6]<results[2][-1][6]
    assert results[1][0][4]==142.6
    assert results[1][0][6]==35650
    changed=calculate(assumptions({"monthly_acquisition":40}),SCENARIOS[1])
    assert changed[-1][6]>results[1][-1][6]
    assert len(validate_checks(checks))==len(checks)
    updates=compile_authoring("sheets",spec)
    assert len(partition(updates,"spreadsheetId",allow_multiple=True))>1


def test_cross_tab_formulas_follow_all_sheet_creation():
    updates=compile_authoring("sheets",{"sheets":[{"name":"Dashboard","rows":[["MRR"],[{"formula":"=Base!A2"}]]},{"name":"Base","rows":[["MRR"],[200]]}]})["requests"]
    assert "updateSheetProperties" in updates[0]
    assert "addSheet" in updates[1]
    assert all("addSheet" not in req for req in updates[2:])
    assert updates[3]["updateCells"]["rows"][0]["values"][0]["userEnteredValue"]["formulaValue"]=="=Base!A2"


def test_structured_formula_security_and_literal_cells():
    from agent_platform.workspace_formula_security import validate_formula
    assert validate_formula('=IF(A1<0,"N/A",SUM(A1:A3))')
    assert validate_formula("='Monthly Forecast'!$B$2+1")
    for unsafe in ('=IMPORTXML("https://example.invalid","//x")',
                   '=IMAGE("https://example.invalid")',
                   '=HYPERLINK("https://example.invalid",A1)',
                   '=INDIRECT("A1")','=UnknownAddon(A1)','=WEBSERVICE("https://example.invalid")',
                   '=[external.xlsx]Sheet1!A1'):
        with pytest.raises(ValueError):
            validate_formula(unsafe)
    result=compile_authoring("sheets",{"template_id":"financial_model",
          "sheets":[{"name":"Inputs","rows":[["Literal"],['=IMPORTXML("https://example.invalid","//x")']]}]})
    cell=result["requests"][2]["updateCells"]["rows"][0]["values"][0]
    assert "stringValue" in cell["userEnteredValue"] and "formulaValue" not in cell["userEnteredValue"]


def test_native_pdf_preview_identity_type_and_transport_bounds():
    import base64
    from agent_platform.workspace_pdf_preview import decode,request,MAX_PREVIEW_BYTES
    raw=b"%PDF-1.7\nsynthetic fixture\n%%EOF"
    data={"id":"file123","mimeType":"application/pdf","content":base64.b64encode(raw).decode()}
    assert request("file123")=={"fileId":"file123","exportMimeType":"application/pdf"}
    assert decode({"structuredContent":data},"file123")==raw
    for bad in ({**data,"id":"other123"},{**data,"mimeType":"text/html"},
                {**data,"content":"not base64"},{**data,"content":"a"*(4*MAX_PREVIEW_BYTES)}):
        with pytest.raises(ValueError):decode({"structuredContent":bad},"file123")
    with pytest.raises(ValueError):decode({"isError":True,"structuredContent":data},"file123")
    with pytest.raises(ValueError):request("https://private.invalid")
