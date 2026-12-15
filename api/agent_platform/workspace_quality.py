"""Bounded native Workspace readback checks.

These checks are structural and calculation evidence, not visual or semantic
approval. Missing/truncated provider data fails closed as incomplete evidence.
No user formulas or remote content are executed by this module.
"""
from __future__ import annotations

import re

IDS = {"docs": "documentId", "sheets": "spreadsheetId", "slides": "presentationId"}
LIMITS = {
    "docs": {"headings", "tables", "images"},
    "sheets": {"sheets", "formulas", "charts", "conditional_formats"},
    "slides": {"slides", "visual_slides", "native_shapes"},
}
MASKS = {
    "docs": "documentId,documentStyle(pageSize,marginTop,marginBottom,marginLeft,marginRight),body(content(startIndex,endIndex,paragraph(elements(textRun(content),inlineObjectElement),paragraphStyle(namedStyleType,pageBreakBefore),bullet),table,tableOfContents)),inlineObjects,tabs",
    "sheets": "spreadsheetId,sheets(properties(sheetId,title,gridProperties(frozenColumnCount)),basicFilter(range),charts(chartId),conditionalFormats,data(startRow,startColumn,columnMetadata(pixelSize),rowData(values(userEnteredValue,effectiveValue))))",
    "slides": "presentationId,pageSize,slides(objectId,pageElements(objectId,size,transform,shape(shapeType,text(textElements(textRun(content))),shapeProperties),image,table,line,elementGroup,video,sheetsChart))",
}


def objects(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def requirements(kind, supplied, updates):
    """Validate requested minima and infer basic features from planned writes."""
    if kind not in LIMITS or (supplied is not None and not isinstance(supplied, dict)):
        raise ValueError("Invalid Workspace quality requirements")
    result = dict(supplied or {})
    if any(k not in LIMITS[kind] or type(v) is not int or not 0 <= v <= 10000
           for k, v in result.items()):
        raise ValueError("Invalid Workspace quality requirements")
    def demand(key):
        result[key] = max(1, result.get(key, 0))
    for request in objects(updates.get("requests")):
        if kind == "docs":
            if "insertTable" in request: demand("tables")
            if "insertInlineImage" in request: demand("images")
            style = request.get("updateParagraphStyle", {})
            if isinstance(style, dict) and str(style.get("paragraphStyle", {}).get("namedStyleType", "")).startswith("HEADING_"):
                demand("headings")
        elif kind == "sheets":
            if "addChart" in request: demand("charts")
            if "addConditionalFormatRule" in request: demand("conditional_formats")
            for op in ("updateCells", "repeatCell", "appendCells"):
                body = request.get(op, {})
                if not isinstance(body, dict): continue
                cells = [body.get("cell", {})]
                for row in objects(body.get("rows")):
                    cells.extend(objects(row.get("values")))
                if any(isinstance(c, dict) and isinstance(c.get("userEnteredValue"), dict)
                       and "formulaValue" in c["userEnteredValue"] for c in cells):
                    demand("formulas")
        elif kind == "slides":
            if "createSlide" in request: demand("slides")
    return result


def preflight_structured_features(kind, spec, minima):
    """Reject a structured plan that cannot supply explicitly requested minima.

    This is compiler capability admission, not provider or visual verification.
    Raw provider updates are not restricted by structured compiler feature limits.
    """
    if kind == "docs":
        planned = {"headings":len(spec["sections"]), "tables":sum("table" in s or "diagram" in s for s in spec["sections"]), "images":0}
    elif kind == "sheets":
        sheets=spec["sheets"]
        planned={"sheets":len(sheets),
                 "formulas":sum(isinstance(c,dict) for s in sheets for row in s["rows"] for c in row),
                 "charts":sum(len(s.get("charts",[])) for s in sheets),
                 "conditional_formats":sum(len(s.get("conditional_formats",[])) for s in sheets)}
    elif kind == "slides":
        slides=spec["slides"]
        planned={"slides":len(slides),
                 "visual_slides":sum(bool(s.get("cards") or any(e.get("kind")=="card" for e in s.get("elements",[]))) for s in slides),
                 "native_shapes":sum(1+bool(s.get("subtitle"))+len(s.get("cards",[]))+len(s.get("elements",[]))+(max(0,len(s.get("cards",[]))-1) if s.get("layout")=="process" else 0) for s in slides)}
    else:
        raise ValueError("Unknown structured authoring kind")
    return [{"feature":feature,"expected":minimum,"planned":planned.get(feature,0)}
            for feature,minimum in minima.items() if planned.get(feature,0)<minimum]


def preflight_read_schema(kind, schema, spec=None):
    """Validate exact read and planned fallback arguments before creating a file."""
    from jsonschema.validators import validator_for
    from referencing import Registry
    if not isinstance(schema,dict):
        raise ValueError("Workspace read schema unavailable")
    validator=validator_for(schema)
    validator.check_schema(schema)
    check=validator(schema,registry=Registry())
    ident="pending_document_id"
    args=read_arguments(kind,ident,schema)
    check.validate(args)
    props=schema.get("properties",{})
    spans=[]
    if kind=="sheets" and spec is not None and props.get("ranges",{}).get("type")=="array" and field_argument(schema,"spreadsheetId") is not None:
        spans=authoring_ranges(spec)
        for span in spans:
            check.validate({**args,"ranges":[span]})
        check.validate({IDS[kind]:ident,"fields":field_argument(schema,
            "spreadsheetId,sheets(properties(sheetId,title,gridProperties(frozenColumnCount)),basicFilter(range),charts(chartId),conditionalFormats)")})
    return spans


def field_argument(schema, mask):
    """Native Google MCP uses repeated string masks; retain older string schemas."""
    props=schema.get("properties",{}) if isinstance(schema,dict) else {}
    fields=props.get("fields",{})
    if fields.get("type")=="string":return mask
    if fields.get("type")=="array" and fields.get("items",{}).get("type")=="string":
        # Split only top-level commas, preserving nested REST field selections.
        parts=[]; start=depth=0
        for index,ch in enumerate(mask):
            if ch=="(":depth+=1
            elif ch==")":depth-=1
            elif ch=="," and depth==0:
                parts.append(mask[start:index]);start=index+1
        parts.append(mask[start:])
        if depth!=0:raise ValueError("Invalid field mask")
        return parts
    return None


def read_arguments(kind, ident, schema):
    """Use only optional properties actually advertised by the read schema."""
    result = {IDS[kind]: ident}
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    if kind == "sheets" and props.get("includeGridData", {}).get("type") == "boolean":
        result["includeGridData"] = True
    mask=field_argument(schema,MASKS[kind])
    if mask is not None:result["fields"]=mask
    return result


def resource(kind, raw):
    """Unwrap only the documented provider content object, never arbitrary nested IDs."""
    from .workspace_results import result_object
    if not isinstance(raw,dict) or raw.get("isError") is True:return None
    data=result_object(raw)
    if not isinstance(data,dict) or data.get("isError") is True or "error" in data:return None
    key=IDS[kind]
    if key in data:return data
    wrapped=data.get("content")
    if isinstance(wrapped,dict) and key in wrapped and "error" not in wrapped:return wrapped
    return None


def inspect(kind, ident, data, minima, *, truncated=False):
    """Return compact findings; never echo provider content or formula values."""
    issues = []
    counts = {}
    def issue(code, **detail):
        if len(issues) < 50:
            issues.append({"code": code, **detail})
    if truncated or not isinstance(data, dict) or data.get("isError") is True or "error" in data:
        return {"status": "incomplete", "counts": counts, "issues": [{"code": "readback_unavailable"}]}
    if data.get(IDS[kind]) != ident:
        return {"status": "incomplete", "counts": counts, "issues": [{"code": "resource_identity_unconfirmed"}]}
    incomplete = False
    if kind == "docs":
        bodies = []
        if isinstance(data.get("body"), dict):
            bodies.append(data["body"])
        def tabs(rows, depth=0):
            if depth > 8: return
            for tab in objects(rows):
                doc = tab.get("documentTab", {})
                if isinstance(doc, dict) and isinstance(doc.get("body"), dict):
                    bodies.append(doc["body"])
                tabs(tab.get("childTabs"), depth+1)
        if not bodies: tabs(data.get("tabs"))
        counts.update(headings=0, tables=0, images=0, text_paragraphs=0)
        if not bodies:
            incomplete = True
            issue("document_body_unavailable")
        for body in bodies:
            if not isinstance(body.get("content"), list):
                incomplete = True
                issue("document_body_unavailable")
            for block in objects(body.get("content")):
                if "table" in block: counts["tables"] += 1
                p = block.get("paragraph", {})
                if not isinstance(p, dict): continue
                if str(p.get("paragraphStyle", {}).get("namedStyleType", "")).startswith("HEADING_"):
                    counts["headings"] += 1
                elements = objects(p.get("elements"))
                counts["images"] += sum("inlineObjectElement" in e for e in elements)
                counts["text_paragraphs"] += bool("".join(str(e.get("textRun", {}).get("content", "")) for e in elements).strip())
        if bodies and not any(counts[k] for k in ("text_paragraphs", "tables", "images")):
            issue("empty_document")
    elif kind == "sheets":
        sheets = objects(data.get("sheets"))
        counts.update(sheets=len(sheets), formulas=0, charts=0, conditional_formats=0,
                      formula_errors=0, missing_formula_values=0, populated_cells=0)
        if not sheets:
            incomplete = True
            issue("sheet_inventory_unavailable")
        for sheet in sheets:
            counts["charts"] += len(objects(sheet.get("charts")))
            counts["conditional_formats"] += len(objects(sheet.get("conditionalFormats")))
            if not isinstance(sheet.get("data"), list) or not sheet["data"]:
                incomplete = True
                issue("grid_data_unavailable", sheet_id=sheet.get("properties", {}).get("sheetId"))
            for grid in objects(sheet.get("data")):
                for ri, row in enumerate(objects(grid.get("rowData"))):
                    for ci, cell in enumerate(objects(row.get("values"))):
                        entered = cell.get("userEnteredValue", {})
                        effective = cell.get("effectiveValue", {})
                        counts["populated_cells"] += bool(entered or effective)
                        formula = isinstance(entered, dict) and "formulaValue" in entered
                        counts["formulas"] += formula
                        error = isinstance(effective, dict) and "errorValue" in effective
                        if error:
                            counts["formula_errors"] += 1
                            issue("cell_calculation_error", sheet_id=sheet.get("properties", {}).get("sheetId"),
                                  row=grid.get("startRow", 0)+ri+1, column=grid.get("startColumn", 0)+ci+1)
                        if formula and not effective:
                            counts["missing_formula_values"] += 1
                            incomplete = True
        if not incomplete and not counts["populated_cells"]:
            issue("empty_workbook")
    else:
        slides = objects(data.get("slides"))
        counts.update(slides=len(slides), visual_slides=0, blank_slides=0, native_shapes=0, off_canvas_elements=0)
        if not slides:
            issue("empty_presentation")
        def elements(rows, depth=0):
            if depth > 8: return False, False
            content = visual = False
            for item in objects(rows):
                if any(k in item for k in ("image", "table", "video", "sheetsChart")):
                    content = visual = True
                shape = item.get("shape", {})
                if isinstance(shape, dict) and "shape" in item:
                    counts["native_shapes"] += 1
                    if shape.get("shapeType") not in (None,"TEXT_BOX") and shape.get("shapeProperties",{}).get("shapeBackgroundFill",{}).get("solidFill"):
                        content = visual = True
                    runs = objects(shape.get("text", {}).get("textElements"))
                    content |= bool("".join(str(r.get("textRun", {}).get("content", "")) for r in runs).strip())
                group = item.get("elementGroup", {})
                if isinstance(group, dict):
                    c, v = elements(group.get("children"), depth+1)
                    content |= c
                    visual |= v
            return content, visual
        for index, slide in enumerate(slides):
            content, visual = elements(slide.get("pageElements"))
            for item in objects(slide.get("pageElements")):
                if off_canvas(item,data.get("pageSize")):
                    counts["off_canvas_elements"]+=1
                    issue("element_outside_page",slide=index+1)
            counts["visual_slides"] += visual
            if not content:
                counts["blank_slides"] += 1
                issue("blank_or_unverified_visual_slide", slide=index+1)
    for feature, minimum in minima.items():
        if counts.get(feature, 0) < minimum:
            issue("missing_requested_feature", feature=feature, expected=minimum, observed=counts.get(feature, 0))
    status = "incomplete" if incomplete else "needs_repair" if issues else "structural_pass"
    return {"status": status, "counts": counts, "issues": issues,
            "visual_verified": False, "semantic_verified": False}

def merge_sheet_readbacks(ident, inventory, parts):
    """Merge disjoint grid readbacks while keeping the authoritative inventory."""
    if not isinstance(inventory,dict) or inventory.get("spreadsheetId")!=ident:
        raise ValueError("Workbook identity unavailable")
    result={"spreadsheetId":ident,"sheets":[]}
    by_id={}
    for sheet in objects(inventory.get("sheets")):
        sid=sheet.get("properties",{}).get("sheetId")
        if type(sid) is not int or sid in by_id:raise ValueError("Invalid workbook inventory")
        row={**sheet,"data":[]}
        by_id[sid]=row
        result["sheets"].append(row)
    for part in parts:
        if not isinstance(part,dict) or part.get("spreadsheetId")!=ident:raise ValueError("Workbook readback identity mismatch")
        for sheet in objects(part.get("sheets")):
            sid=sheet.get("properties",{}).get("sheetId")
            if sid not in by_id:raise ValueError("Workbook inventory changed")
            grids=objects(sheet.get("data"))
            if not grids:raise ValueError("Grid data unavailable")
            by_id[sid]["data"].extend(grids)
    return result


def authoring_ranges(spec):
    """Bounded non-overlapping row stripes for a structured workbook."""
    def column(n):
        out=""
        while n:
            n,r=divmod(n-1,26)
            out=chr(65+r)+out
        return out
    result=[]
    for sheet in spec["sheets"]:
        name="'"+sheet["name"].replace("'","''")+"'!"
        rows=sheet["rows"]
        end=column(max(map(len,rows)))
        # Small stripes to keep formulas and effective values under the
        # existing 32 KB transport cap, not just raw cell counts.
        step=max(1,min(12,120//max(map(len,rows))))
        for i in range(0,len(rows),step):
            result.append(name+"A"+str(i+1)+":"+end+str(min(len(rows),i+step)))
    if len(result)>120:raise ValueError("Workbook requires excessive verification reads")
    return result


def off_canvas(item,page):
    """Check affine geometry for top-level elements; not a pixel-render check."""
    import math
    def points(d):
        if not isinstance(d,dict):return None
        value=d.get("magnitude")
        if type(value) not in (int,float) or not math.isfinite(value):return None
        return value if d.get("unit")=="PT" else value/12700 if d.get("unit")=="EMU" else None
    if not isinstance(page,dict):return False
    width,height=points(page.get("width")),points(page.get("height"))
    size=item.get("size",{})
    w,h=points(size.get("width")),points(size.get("height"))
    t=item.get("transform",{})
    if None in (width,height,w,h) or not isinstance(t,dict):return False
    unit=t.get("unit")
    if unit not in ("PT","EMU"):return False
    scale=1 if unit=="PT" else 1/12700
    x,y=t.get("translateX",0),t.get("translateY",0)
    sx,sy=t.get("scaleX",1),t.get("scaleY",1)
    kx,ky=t.get("shearX",0),t.get("shearY",0)
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (x,y,sx,sy,kx,ky)):return False
    corners=[(scale*x+sx*a+kx*b,scale*y+ky*a+sy*b) for a,b in ((0,0),(w,0),(0,h),(w,h))]
    return any(a<-2 or b<-2 or a>width+2 or b>height+2 for a,b in corners)


def document_tables(data):
    """Read first-tab native tables, including exact cell paragraph positions."""
    if not isinstance(data,dict):raise ValueError("Document readback unavailable")
    body=data.get("body")
    if not isinstance(body,dict) or not isinstance(body.get("content"),list):
        raise ValueError("Document body unavailable")
    result=[]
    for block in objects(body["content"]):
        if "table" not in block:continue
        table=block["table"]
        rows=table.get("tableRows")
        if not isinstance(rows,list) or not rows:raise ValueError("Document table rows unavailable")
        positions=[]; values=[]
        for row in rows:
            cells=row.get("tableCells")
            if not isinstance(cells,list) or not cells:raise ValueError("Document table cells unavailable")
            offsets=[]; texts=[]
            for cell in cells:
                content=cell.get("content")
                if not isinstance(content,list) or not content or any("paragraph" not in item for item in content):
                    raise ValueError("Unsupported table cell structure")
                offsets.append(content[0].get("startIndex"))
                texts.append("".join(str(e.get("textRun",{}).get("content",""))
                    for item in content for e in objects(item["paragraph"].get("elements"))).removesuffix("\n"))
            positions.append(offsets); values.append(texts)
        result.append({"start":block.get("startIndex"),"indices":positions,"values":values})
    return result


def verify_table_skeleton(ident,data,expected):
    """Never write cell coordinates inferred from a mismatched provider state."""
    if not isinstance(data,dict) or data.get("documentId")!=ident:
        return False
    try:actual=document_tables(data)
    except (ValueError,TypeError,KeyError,AttributeError):return False
    return len(actual)==len(expected) and all(
        type(a["start"]) is int and a["start"]==e["start"] and a["indices"]==e["indices"]
        and a["values"]==[["" for _ in row] for row in e["values"]]
        for a,e in zip(actual,expected))


def compare_authoring(kind,data,spec):
    """Compare structured content to the exact plan, independent of receipt state."""
    import math
    if not isinstance(data,dict):return {"status":"incomplete","checked":0,"issues":[]}
    issues=[]; checked=0
    def fail(code,**detail):
        if len(issues)<50:issues.append({"code":code,**detail})
    if kind=="sheets":
        actual={}; metadata={}; widths={}
        for sheet in objects(data.get("sheets")):
            name=sheet.get("properties",{}).get("title")
            metadata[name]=sheet
            for grid in objects(sheet.get("data")):
                for j,col in enumerate(objects(grid.get("columnMetadata"))):
                    widths[(name,grid.get("startColumn",0)+j)]=col.get("pixelSize")
                for i,row in enumerate(objects(grid.get("rowData"))):
                    for j,c in enumerate(objects(row.get("values"))):
                        actual[(name,grid.get("startRow",0)+i,grid.get("startColumn",0)+j)]=c.get("userEnteredValue",{})
        for sheet in spec["sheets"]:
            name=sheet["name"]
            observed=metadata.get(name,{})
            props=observed.get("properties",{})
            if "freeze_columns" in sheet:
                checked+=1
                if not isinstance(props.get("gridProperties"),dict) or props["gridProperties"].get("frozenColumnCount",0)!=sheet["freeze_columns"]:
                    fail("planned_frozen_columns_mismatch",sheet=name)
            if "filter" in sheet:
                checked+=1
                actual_filter=observed.get("basicFilter")
                if sheet["filter"]:
                    bounds=actual_filter.get("range",{}) if isinstance(actual_filter,dict) else {}
                    if (not bounds or bounds.get("sheetId",0)!=props.get("sheetId",0)
                        or bounds.get("startRowIndex",0)!=0 or bounds.get("startColumnIndex",0)!=0
                        or bounds.get("endRowIndex")!=len(sheet["rows"])
                        or bounds.get("endColumnIndex")!=max(map(len,sheet["rows"]))):
                        fail("planned_filter_mismatch",sheet=name)
                elif actual_filter:fail("planned_filter_mismatch",sheet=name)
            for col,width in sheet.get("column_widths",{}).items():
                checked+=1
                if widths.get((name,int(col)))!=width:
                    fail("planned_column_width_mismatch",sheet=name,column=int(col)+1)
            for i,row in enumerate(sheet["rows"]):
                for j,value in enumerate(row):
                    if value is None:continue
                    checked+=1
                    got=actual.get((sheet["name"],i,j),{})
                    if isinstance(value,dict):ok=got.get("formulaValue")==value["formula"]
                    elif type(value) is bool:ok=got.get("boolValue") is value
                    elif type(value) in (int,float):
                        n=got.get("numberValue")
                        ok=type(n) in (int,float) and math.isclose(n,value,rel_tol=1e-12,abs_tol=1e-12)
                    else:ok=got.get("stringValue")==value
                    if not ok:fail("planned_cell_mismatch",sheet=sheet["name"],row=i+1,column=j+1)
    elif kind=="slides":
        actual={s.get("objectId"):s for s in objects(data.get("slides"))}
        for i,slide in enumerate(spec["slides"]):
            page=f"dz_slide_{i:03d}"
            current=actual.get(page,{})
            items={e.get("objectId"):e for e in objects(current.get("pageElements"))}
            wanted={page+"_title":slide["title"]}
            if slide.get("subtitle"):wanted[page+"_sub"]=slide["subtitle"]
            for j,c in enumerate(slide.get("cards",[])):wanted[page+f"_card_{j}"]=c["heading"]+"\n"+c["body"]
            for j,e in enumerate(slide.get("elements",[])):wanted[page+f"_element_{j}"]=e["text"]
            if slide.get("layout")=="process":
                for j in range(len(slide.get("cards",[]))-1):
                    checked+=1
                    if items.get(page+f"_arrow_{j}",{}).get("shape",{}).get("shapeType")!="RIGHT_ARROW":
                        fail("planned_slide_connector_missing",slide=i+1,connector=j+1)
            for key,value in wanted.items():
                checked+=1
                runs=objects(items.get(key,{}).get("shape",{}).get("text",{}).get("textElements"))
                text="".join(str(r.get("textRun",{}).get("content","")) for r in runs).rstrip("\n")
                if text!=value:fail("planned_slide_content_mismatch",slide=i+1,object_id=key)
    else:
        body=data.get("body",{})
        if not isinstance(body,dict) or not isinstance(body.get("content"),list):
            return {"status":"incomplete","checked":0,"issues":[]}
        actual=[]
        for block in objects(body["content"]):
            p=block.get("paragraph",{})
            text="".join(str(e.get("textRun",{}).get("content","")) for e in objects(p.get("elements"))).rstrip("\n")
            if text.strip():actual.append((p.get("paragraphStyle",{}).get("namedStyleType","NORMAL_TEXT"),text,bool(p.get("bullet")),bool(p.get("paragraphStyle",{}).get("pageBreakBefore"))))
        wanted=[("TITLE",spec["title"],False,False)]
        if spec.get("subtitle"):wanted.append(("SUBTITLE",spec["subtitle"],False,False))
        for section in spec["sections"]:
            wanted.append(("HEADING_"+str(section.get("level",1)),section["heading"],False,section.get("page_break_before",False)))
            for text in section.get("paragraphs",[]):
                wanted.extend(("NORMAL_TEXT",p,False,False) for p in text.split("\n") if p.strip())
            wanted.extend(("NORMAL_TEXT",item,True,False) for item in section.get("list_items",[]))
        for i,(style,text,bullet,page_break) in enumerate(wanted):
            checked+=1
            # A default heading style can itself include pageBreakBefore;
            # only assert the explicit page break when it was requested.
            if i>=len(actual) or actual[i][:3]!=(style,text,bullet) or (page_break and not actual[i][3]):
                fail("planned_document_paragraph_mismatch",paragraph=i+1)
        if len(actual)!=len(wanted):fail("planned_document_paragraph_count_mismatch")
        if spec.get("page_layout") is not None:
            from .workspace_authoring import document
            phases,_=document(spec,phased=True)
            style=next(r["updateDocumentStyle"]["documentStyle"] for r in phases[0]["requests"] if "updateDocumentStyle" in r)
            observed=data.get("documentStyle",{})
            def compare_dimension(a,b):
                return isinstance(a,dict) and a.get("unit")==b["unit"] and type(a.get("magnitude")) in (int,float) and math.isclose(a["magnitude"],b["magnitude"],abs_tol=.1)
            for key,dim in style.items():
                if key=="pageSize":
                    checked+=2
                    size=observed.get(key,{})
                    if not isinstance(size,dict) or not all(compare_dimension(size.get(axis),dim[axis]) for axis in ("width","height")):fail("planned_document_page_size_mismatch")
                else:
                    checked+=1
                    if not compare_dimension(observed.get(key),dim):fail("planned_document_margin_mismatch",margin=key)
        from .workspace_authoring import section_table
        expected_tables=[table for s in spec["sections"] if (table:=section_table(s)) is not None]
        try:actual_tables=document_tables(data)
        except (ValueError,TypeError,KeyError,AttributeError):
            return {"status":"incomplete","checked":checked,"issues":[{"code":"document_table_readback_unavailable"}]}
        if len(actual_tables)!=len(expected_tables):fail("planned_document_table_count_mismatch")
        for index,(actual_table,wanted_table) in enumerate(zip(actual_tables,expected_tables)):
            checked+=sum(len(row) for row in wanted_table)
            if actual_table["values"]!=wanted_table:
                fail("planned_document_table_content_mismatch",table=index+1)
    return {"status":"needs_repair" if issues else "pass","checked":checked,"issues":issues}
