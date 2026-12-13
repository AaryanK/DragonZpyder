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
