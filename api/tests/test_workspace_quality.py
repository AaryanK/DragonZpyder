"""Regression fixtures for native Workspace verification."""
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
