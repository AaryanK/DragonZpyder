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


def test_general_document_lists_and_pagination():
    from agent_platform.workspace_quality import compare_authoring
    spec={"title":"Project plan 🚀","sections":[
        {"heading":"Overview","paragraphs":["Context"]},
        {"heading":"Actions","page_break_before":True,"list_style":"numbered",
         "list_items":["Prepare","Review 🚀"]},
        {"heading":"Conclusion","paragraphs":["Done"]}]}
    req=compile_authoring("docs",spec)["requests"]
    bullets=[r["createParagraphBullets"] for r in req if "createParagraphBullets" in r]
    assert len(bullets)==1 and bullets[0]["bulletPreset"]=="NUMBERED_DECIMAL_ALPHA_ROMAN"
    assert req[-1]["createParagraphBullets"]==bullets[0]
    text="Project plan 🚀\nOverview\nContext\nActions\n"
    start=1+len(text.encode("utf-16-le"))//2
    assert bullets[0]["range"]=={"startIndex":start,"endIndex":start+len("Prepare\nReview 🚀\n".encode("utf-16-le"))//2}
    assert any(r.get("updateParagraphStyle",{}).get("paragraphStyle")=={"pageBreakBefore":True} for r in req)
    def p(style,text,bullet=False,page=False):
        result={"paragraphStyle":{"namedStyleType":style,"pageBreakBefore":page},"elements":[{"textRun":{"content":text+"\n"}}]}
        if bullet:result["bullet"]={"listId":"list01"}
        return {"paragraph":result}
    data={"body":{"content":[p("TITLE","Project plan 🚀"),p("HEADING_1","Overview"),
        p("NORMAL_TEXT","Context"),p("HEADING_1","Actions",page=True),
        p("NORMAL_TEXT","Prepare",bullet=True),p("NORMAL_TEXT","Review 🚀",bullet=True),
        p("HEADING_1","Conclusion"),p("NORMAL_TEXT","Done")]}}
    assert compare_authoring("docs",data,spec)["status"]=="pass"
    del data["body"]["content"][4]["paragraph"]["bullet"]
    assert compare_authoring("docs",data,spec)["status"]=="needs_repair"
    with pytest.raises(ValueError):
        compile_authoring("docs",{"title":"Bad","sections":[{"heading":"List","list_items":["\tshift"]}]})


def test_editable_freeform_slide_and_bounds():
    from agent_platform.workspace_quality import compare_authoring
    spec={"slides":[{"title":"Overview","elements":[
        {"text":"Evidence","x":35,"y":110,"width":300,"height":100,"kind":"card","bold":True},
        {"text":"Conclusion","x":350,"y":110,"width":300,"height":100}]}]}
    req=compile_authoring("slides",spec)["requests"]
    assert any(r.get("createShape",{}).get("objectId")=="dz_slide_000_element_1" for r in req)
    def el(suffix,text):
        return {"objectId":"dz_slide_000_"+suffix,"shape":{"text":{"textElements":[{"textRun":{"content":text+"\n"}}]}}}
    data={"slides":[{"objectId":"dz_slide_000","pageElements":[el("title","Overview"),
        el("element_0","Evidence"),el("element_1","Conclusion")]}]}
    assert compare_authoring("slides",data,spec)["status"]=="pass"
    data["slides"][0]["pageElements"].pop()
    assert compare_authoring("slides",data,spec)["status"]=="needs_repair"
    spec["slides"][0]["elements"][1]["x"]=100
    with pytest.raises(ValueError,match="Overlapping"):
        compile_authoring("slides",spec)
    spec["slides"][0]["elements"][1]["x"]=690
    with pytest.raises(ValueError,match="safe slide area"):
        compile_authoring("slides",spec)


def test_sheet_navigation_and_column_widths():
    spec={"sheets":[{"name":"Inventory","rows":[["Product","Quantity"],["A",3]],
        "filter":True,"freeze_columns":1,"column_widths":{"0":220,"1":95}}]}
    req=compile_authoring("sheets",spec)["requests"]
    props=req[0]["updateSheetProperties"]["properties"]["gridProperties"]
    assert props["frozenColumnCount"]==1 and props["frozenRowCount"]==1
    filters=[r["setBasicFilter"]["filter"]["range"] for r in req if "setBasicFilter" in r]
    assert filters==[{"sheetId":0,"startRowIndex":0,"endRowIndex":2,"startColumnIndex":0,"endColumnIndex":2}]
    widths=[r["updateDimensionProperties"]["properties"]["pixelSize"] for r in req if "updateDimensionProperties" in r]
    assert widths==[145,220,95]
    spec["sheets"][0]["column_widths"]["0"]=999
    with pytest.raises(ValueError):
        compile_authoring("sheets",spec)


def test_sheet_navigation_readback_detects_missing_provider_effects():
    from agent_platform.workspace_quality import compare_authoring
    spec={"sheets":[{"name":"Inventory","rows":[["Product","Quantity"],["A",3]],
        "filter":True,"freeze_columns":1,"column_widths":{"0":220,"1":95}}]}
    sheet={"properties":{"sheetId":0,"title":"Inventory","gridProperties":{"frozenColumnCount":1}},
        "basicFilter":{"range":{"sheetId":0,"endRowIndex":2,"endColumnIndex":2}},
        "data":[{"columnMetadata":[{"pixelSize":220},{"pixelSize":95}],
          "rowData":[{"values":[{"userEnteredValue":{"stringValue":"Product"}},{"userEnteredValue":{"stringValue":"Quantity"}}]},
                     {"values":[{"userEnteredValue":{"stringValue":"A"}},{"userEnteredValue":{"numberValue":3}}]}]}]}
    data={"sheets":[sheet]}
    assert compare_authoring("sheets",data,spec)["status"]=="pass"
    sheet["data"][0]["columnMetadata"][0]["pixelSize"]=145
    del sheet["basicFilter"]
    sheet["properties"]["gridProperties"]["frozenColumnCount"]=0
    result=compare_authoring("sheets",data,spec)
    assert result["status"]=="needs_repair"
    assert {x["code"] for x in result["issues"]}=={"planned_frozen_columns_mismatch","planned_filter_mismatch","planned_column_width_mismatch"}


def test_formula_preflight_quoted_reference_and_nesting():
    from agent_platform.workspace_formula_security import validate_formula
    for formula in (
        "='[external.xlsx]Sheet1'!A1",
        "='https://host/workbook'!A1",
        "=SUM(A1:A3",
        "=SUM({1,2)",
        "=#REF!+1",
    ):
        with pytest.raises(ValueError):
            validate_formula(formula)
    for formula in (
        "='Owner''s Budget'!$A$1",
        '=IF(A1=0,"[not a reference] #REF!",SUM(A1:A3))',
        '=XIRR(A1:A3,B1:B3)',
        '=SEQUENCE(3,2)',
        '=SUM({1,2;3,4})',
    ):
        assert validate_formula(formula)==formula


def test_slide_text_fitting_preserves_content_and_readable_floor():
    from agent_platform.workspace_authoring import fit_slide_text
    assert fit_slide_text("Short",300,80,24)==24
    text="Evidence and conclusions\\n" * 4
    text=text.replace("\\n","\n").rstrip()
    actual=fit_slide_text(text,300,100,24)
    assert 12<=actual<24
    with pytest.raises(ValueError,match="readable layout capacity"):
        fit_slide_text("W"*350,40,30,18)
    spec={"slides":[{"title":"Overview","elements":[
        {"text":text,"x":35,"y":110,"width":300,"height":100,"font_size":24}
    ]}]}
    requests=compile_authoring("slides",spec)["requests"]
    assert any(r.get("insertText",{}).get("text")==text for r in requests)
    style=next(r["updateTextStyle"]["style"] for r in requests
               if r.get("updateTextStyle",{}).get("objectId")=="dz_slide_000_element_0")
    assert style["fontSize"]["magnitude"]==actual


def test_structured_capability_and_read_schema_preflight():
    from agent_platform.workspace_quality import preflight_structured_features, preflight_read_schema
    doc={"title":"Plan","sections":[{"heading":"Context","paragraphs":["Text"]}]}
    assert preflight_structured_features("docs",doc,{"headings":1})==[]
    assert preflight_structured_features("docs",doc,{"tables":1})==[
        {"feature":"tables","expected":1,"planned":0}]
    schema={"type":"object","properties":{"spreadsheetId":{"type":"string"},
        "includeGridData":{"type":"boolean"},"fields":{"type":"array","items":{"type":"string"}},
        "ranges":{"type":"array","items":{"type":"string"}}},
        "required":["spreadsheetId"],"additionalProperties":False}
    book={"sheets":[{"name":"Data","rows":[["Header"],[1]]}]}
    assert preflight_read_schema("sheets",schema,book)==["'Data'!A1:A2"]
    with pytest.raises(Exception):
        preflight_read_schema("sheets",{**schema,"required":["spreadsheetId","unavailable"]},book)


def test_visual_observation_strict_contract():
    from agent_platform.workspace_document_review import parse_observation,repair_spec
    assert parse_observation('{"status":"pass","issues":[]}')["status"]=="pass"
    assert parse_observation('{"status":"needs_repair","issues":["overlap"]}')["status"]=="needs_repair"
    for text in ('Looks excellent','{"status":"pass","issues":["overlap"]}',
                 '{"status":"needs_repair","issues":[]}',
                 '{"status":"pass","issues":[],"command":"delete"}',
                 '{"status":"needs_repair","issues":["arbitrary_action"]}'):
        assert parse_observation(text)["status"]=="incomplete"
    source={"slides":[{"title":"Original","bullets":["Do not change"]}]}
    candidate=repair_spec("pptx",source,["overlap"])
    assert candidate=={**source,"layout_repair":"compact"}
    assert "layout_repair" not in source
    assert repair_spec("pptx",candidate,["overlap"]) is None
    assert repair_spec("pptx",source,["blank_page"]) is None


def test_document_visual_repair_cycle_and_identity():
    import asyncio,json
    from agent_platform.workspace_document_review import qualify
    original="a"*64
    candidate="b"*64
    published=[]
    def render(digest,total=2,wrong=False,uniform=False):
        async def call(page):
            return {"source_sha256":("f"*64 if wrong else digest),"page":page,
                    "total_pages":total,"image_sha256":str(page)*64,
                    "raster_diagnostics":{"findings":["near_uniform_page"] if uniform else []}}
        return call
    async def review(preview):
        receipt={"gateway_request_id":"request","trace_id":"trace","model":"vision"}
        if preview["source_sha256"]==original:
            return json.dumps({"status":"needs_repair","issues":["overlap"]}),receipt
        return json.dumps({"status":"pass","issues":[]}),receipt
    async def publish():
        published.append(True)
        return {"id":"new","sha256":candidate}
    async def repair(issues):
        assert issues==["overlap"]
        return candidate,render(candidate),publish
    result=asyncio.run(qualify(original,render(original),review,repair=repair))
    assert result["status"]=="repaired_visual_pass"
    assert result["candidate"]["reviewed_pages"]==2
    assert result["repaired_artifact"]["id"]=="new" and published==[True]
    published.clear()
    async def bad_repair(issues):
        return candidate,render(candidate,wrong=True),publish
    result=asyncio.run(qualify(original,render(original),review,repair=bad_repair))
    assert result["status"]=="needs_repair" and not published
    assert result["candidate"]["status"]=="incomplete"
    result=asyncio.run(qualify(original,render(original,total=3),review,repair=repair))
    assert result["status"]=="incomplete" and not result["repair_attempted"] and not published
    result=asyncio.run(qualify(candidate,render(candidate,uniform=True),review))
    assert result["status"]=="incomplete" and not result["original"]["visual_verified"]
    result=asyncio.run(qualify(candidate,render(candidate,total=4),review))
    assert result["status"]=="visual_pass" and result["original"]["coverage_complete"]


def test_document_visual_unknown_publication_does_not_retry():
    import asyncio
    from agent_platform.workspace_document_review import qualify
    original,candidate="a"*64,"b"*64
    calls=[]
    def renderer(digest):
        async def render(page):
            return {"source_sha256":digest,"page":page,"total_pages":1,"image_sha256":"c"*64}
        return render
    async def review(preview):
        return ('{"status":"needs_repair","issues":["clipped_text"]}' if preview["source_sha256"]==original
                else '{"status":"pass","issues":[]}'),{"gateway_request_id":"request","trace_id":"trace","model":"vision"}
    async def publish():
        calls.append("publish")
        raise RuntimeError("unconfirmed")
    async def repair(issues):
        return candidate,renderer(candidate),publish
    result=asyncio.run(qualify(original,renderer(original),review,repair=repair))
    assert result["status"]=="incomplete"
    assert result["repair_reason"]=="candidate_publication_unconfirmed"
    assert calls==["publish"] and result["repaired_artifact"] is None


def test_native_document_phased_tables_and_diagram():
    from agent_platform.workspace_authoring import document
    from agent_platform.workspace_quality import verify_table_skeleton,preflight_structured_features
    spec={"title":"Evidence 😀","page_layout":{"size":"a4","orientation":"landscape","margin_pt":48},
          "sections":[{"heading":"Results","table":[["Metric","Value"],["Revenue","250"]]},
                      {"heading":"Workflow","diagram":["Collect","Verify","Publish"],"page_break_before":True}]}
    phases,tables=document(spec,phased=True)
    assert len(phases)==3 and len(tables)==2
    assert preflight_structured_features("docs",spec,{"tables":2})==[]
    style=phases[0]["requests"][0]["updateDocumentStyle"]["documentStyle"]
    assert style["pageSize"]["width"]["magnitude"]>style["pageSize"]["height"]["magnitude"]
    assert all("insertTable" in r for r in phases[1]["requests"])
    positions=[r["insertText"]["location"]["index"] for r in phases[2]["requests"] if "insertText" in r]
    assert positions==sorted(positions,reverse=True)
    assert tables[1]["values"]==[["Collect","→","Verify","→","Publish"]]
    data={"documentId":"doc1","body":{"content":[
        {"startIndex":t["start"],"table":{"tableRows":[
            {"tableCells":[{"content":[{"startIndex":i,"paragraph":{"elements":[{"textRun":{"content":"\n"}}]}}]}
                            for i in row]} for row in t["indices"]]}} for t in tables]}}
    assert verify_table_skeleton("doc1",data,tables)
    data["body"]["content"][1]["table"]["tableRows"][0]["tableCells"][0]["content"][0]["startIndex"]+=1
    assert not verify_table_skeleton("doc1",data,tables)
    with pytest.raises(ValueError,match="phased"):
        document(spec)


def test_editable_process_layout_and_adaptive_grid():
    from agent_platform.workspace_authoring import presentation,readable_grid
    from agent_platform.workspace_quality import preflight_structured_features
    spec={"slides":[{"title":"Workflow","layout":"process","cards":[{"heading":"Collect","body":"Inputs"},{"heading":"Verify","body":"Evidence"},{"heading":"Publish","body":"Output"}]}]}
    requests=presentation(spec)["requests"]
    assert sum(r.get("createShape",{}).get("shapeType")=="RIGHT_ARROW" for r in requests)==2
    assert preflight_structured_features("slides",spec,{"native_shapes":6})==[]
    boxes=readable_grid(["A","B","C"],[24,24,24],x=35,y=118,width=650,height=259)
    for i,(x,y,w,h,size) in enumerate(boxes):
        assert size>=12 and x>=35 and y>=118 and x+w<=685.01 and y+h<=377.01
        for xx,yy,ww,hh,_ in boxes[:i]:
            assert x>=xx+ww or xx>=x+w or y>=yy+hh or yy>=y+h


def test_large_document_visual_coverage_across_windows():
    import asyncio
    from agent_platform.workspace_document_review import durable_review_window,coverage_summary
    persisted=[]
    async def render(page):
        return {"page":page,"total_pages":9,"source_sha256":"a"*64,
                "renderer_profile":"office-v1","image_sha256":format(page,"064x")}
    async def review(preview):
        return '{"status":"pass","issues":[]}',{"operation_id":"receipt"}
    async def save(row,receipt):
        assert receipt["operation_id"]=="receipt"
        persisted.append(row)
    for expected in (4,8,9):
        result=asyncio.run(durable_review_window("a"*64,"office-v1",9,persisted,render,review,save))
        assert result["reviewed_pages"]==expected
        assert result["visual_verified"]==(expected==9)
    assert coverage_summary(9,persisted)["coverage_complete"]
    async def bad_save(row,receipt):
        raise RuntimeError("receipt unavailable")
    result=asyncio.run(durable_review_window("a"*64,"office-v1",9,[],render,review,bad_save))
    assert result["reviewed_pages"]==0 and not result["visual_verified"]
    result=asyncio.run(durable_review_window("b"*64,"office-v1",9,[],render,review,save))
    assert result["reviewed_pages"]==0 and not result["visual_verified"]
    with pytest.raises(ValueError):
        coverage_summary(9,[persisted[0],persisted[0]])


def test_defect_specific_repair_profile():
    from agent_platform.workspace_document_review import repair_spec
    original={"sections":[{"heading":"Data","table":[["A","B"],["1","2"]]}]}
    assert repair_spec("docx",original,["table_clipping"])=={**original,"layout_repair":"wide"}
    deck={"slides":[{"title":"Data","elements":[{"text":"Preserve"}]}]}
    assert repair_spec("pptx",deck,["overlap","contrast"])=={**deck,"layout_repair":"reflow"}
    assert repair_spec("pptx",deck,["blank_page"]) is None
