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
    "slides": {"slides", "visual_slides"},
}
MASKS = {
    "docs": "documentId,body(content(paragraph(elements(textRun(content),inlineObjectElement),paragraphStyle(namedStyleType)),table,tableOfContents)),inlineObjects,tabs",
    "sheets": "spreadsheetId,sheets(properties(sheetId,title),charts(chartId),conditionalFormats,data(startRow,startColumn,rowData(values(userEnteredValue,effectiveValue))))",
    "slides": "presentationId,slides(objectId,pageElements(objectId,shape(shapeType,text(textElements(textRun(content))),shapeProperties),image,table,line,elementGroup,video,sheetsChart))",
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


def read_arguments(kind, ident, schema):
    """Use only optional properties actually advertised by the read schema."""
    result = {IDS[kind]: ident}
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    if kind == "sheets" and props.get("includeGridData", {}).get("type") == "boolean":
        result["includeGridData"] = True
    if props.get("fields", {}).get("type") == "string":
        result["fields"] = MASKS[kind]
    return result


def inspect(kind, ident, data, minima, *, truncated=False):
    """Return compact findings; never echo provider content or formula values."""
    issues = []
    counts = {}
    def issue(code, **detail):
        if len(issues) < 50:
            issues.append({"code": code, **detail})
    if truncated or not isinstance(data, dict):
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
        counts.update(slides=len(slides), visual_slides=0, blank_slides=0)
        if not slides:
            issue("empty_presentation")
        def elements(rows, depth=0):
            if depth > 8: return False, False
            content = visual = False
            for item in objects(rows):
                if any(k in item for k in ("image", "table", "video", "sheetsChart")):
                    content = visual = True
                shape = item.get("shape", {})
                if isinstance(shape, dict):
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
