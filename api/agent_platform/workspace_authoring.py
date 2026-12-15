"""Deterministic authoring and resumable Workspace batch planning.

Compile native requests, not executable code. Preserve the exact request order.
Explicitly opted-in multi-batch plans are not atomic across provider requests.
"""
from __future__ import annotations

import hashlib
import json
import math
import re


def _wire(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode()


def plan_digest(kind, drive, editor, creation, batches, minima, checks):
    return hashlib.sha256(_wire([kind, drive, editor, creation, batches, minima, checks])).hexdigest()


def partition(updates, id_key, *, allow_multiple=False):
    if not isinstance(updates, dict) or id_key in updates:
        raise ValueError("Invalid Workspace update")
    requests = updates.get("requests")
    if not isinstance(requests, list) or not 1 <= len(requests) <= 1000:
        raise ValueError("Invalid Workspace request count")
    if any(type(r) is not dict or len(r) != 1 for r in requests):
        raise ValueError("Invalid Workspace request")
    # Non-request fields (e.g. writeControl) may have one-shot revision
    # semantics; never silently reuse them across independently atomic batches.
    def size(rows):
        return len(_wire({**updates, "requests": rows, id_key: "x"*200}))
    if size(requests) <= 15000:
        return [updates]
    if not allow_multiple or set(updates) != {"requests"}:
        raise ValueError("Plan exceeds one action; explicitly enable ordered batches")
    batches, current = [], []
    for request in requests:
        if size([request]) > 15000:
            raise ValueError("Single Workspace request exceeds action bound")
        if current and size(current+[request]) > 15000:
            batches.append({"requests": current})
            current = []
        current.append(request)
    batches.append({"requests": current})
    if len(batches) > 16:
        raise ValueError("Workspace batch count exceeds bound")
    return batches


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Invalid authoring text")
    if any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ValueError("Invalid control character")
    return value


def _utf16(text):
    return len(text.encode("utf-16-le"))//2


def section_table(section):
    """Native rectangular table or editable linear process diagram."""
    if "table" in section and "diagram" in section:
        raise ValueError("Choose a table or diagram per section")
    if "diagram" in section:
        steps=section["diagram"]
        if not isinstance(steps,list) or not 2<=len(steps)<=4:
            raise ValueError("Diagram requires two to four steps")
        row=[]
        for step in steps:
            if row:row.append("→")
            row.append(_text(step,120))
        rows=[row]
    elif "table" in section:
        rows=section["table"]
        if not isinstance(rows,list) or not 2<=len(rows)<=20:
            raise ValueError("Invalid native table rows")
    else:return None
    if not isinstance(rows[0],list) or not 1<=len(rows[0])<=8:
        raise ValueError("Invalid native table columns")
    if any(not isinstance(row,list) or len(row)!=len(rows[0]) for row in rows):
        raise ValueError("Native table must be rectangular")
    for row in rows:
        for value in row:
            if not isinstance(value,str) or len(value)>400 or any(ord(ch)<32 for ch in value):
                raise ValueError("Native table cells must be single-line text")
    return rows


def document(spec, *, phased=False):
    """Compile native document text; tables require ordered provider phases."""

    if not isinstance(spec, dict) or set(spec)-{"title","subtitle","sections","template_id","page_layout"}:
        raise ValueError("Invalid document authoring specification")
    rows = [("TITLE", _text(spec.get("title"), 180))]
    list_groups, page_breaks, table_rows = [], set(), []
    if "\n" in rows[0][1]:raise ValueError("Title must occupy one paragraph")
    if spec.get("subtitle"):
        subtitle=_text(spec["subtitle"],250)
        if "\n" in subtitle:raise ValueError("Subtitle must occupy one paragraph")
        rows.append(("SUBTITLE",subtitle))
    sections = spec.get("sections")
    if not isinstance(sections,list) or not 1 <= len(sections) <= 40:
        raise ValueError("Invalid document sections")
    for section in sections:
        if not isinstance(section,dict) or set(section)-{"heading","paragraphs","level","list_items","list_style","page_break_before","table","diagram"}:
            raise ValueError("Invalid document section")
        level=section.get("level",1)
        if type(level) is not int or level not in (1,2,3):
            raise ValueError("Invalid heading level")
        heading=_text(section.get("heading"),180)
        if "\n" in heading:raise ValueError("Heading must occupy one paragraph")
        if type(section.get("page_break_before",False)) is not bool:
            raise ValueError("Invalid page break setting")
        if section.get("page_break_before"):
            page_breaks.add(len(rows))
        rows.append(("HEADING_"+str(level),heading))
        paragraphs=section.get("paragraphs",[])
        items=section.get("list_items",[])
        if not isinstance(paragraphs,list) or len(paragraphs)>30:
            raise ValueError("Invalid document paragraphs")
        table=section_table(section)
        if not isinstance(items,list) or len(items)>30 or not (paragraphs or items or table):
            raise ValueError("Invalid document list or empty section")
        for paragraph in paragraphs:
            rows.append(("NORMAL_TEXT",_text(paragraph,4000)))
        if "list_style" in section and not items:
            raise ValueError("List style requires list items")
        if items:
            preset={"bullet":"BULLET_DISC_CIRCLE_SQUARE","numbered":"NUMBERED_DECIMAL_ALPHA_ROMAN"}.get(section.get("list_style","bullet")) if isinstance(section.get("list_style","bullet"),str) else None
            if preset is None:
                raise ValueError("Invalid list style")
            start=len(rows)
            for item in items:
                item=_text(item,600)
                # Leading tabs are removed by createParagraphBullets, shifting
                # indices. Flat lists deliberately forbid tabs and newlines.
                if "\n" in item or "\t" in item:
                    raise ValueError("List items must be single flat paragraphs")
                rows.append(("NORMAL_TEXT",item))
            list_groups.append((start,len(rows)-1,preset))
        if table is not None:
            table_rows.append((len(rows)-1,table))
    if len(table_rows)>4:raise ValueError("Native table count exceeds bound")
    # Insert individual blocks so a long document can be partitioned safely.
    from .document_templates import profile,rgb
    design=profile("docs",spec.get("template_id"))
    requests, index = [], 1
    layout=spec.get("page_layout")
    if layout is not None:
        if not isinstance(layout,dict) or set(layout)-{"size","orientation","margin_pt"}:
            raise ValueError("Invalid document page layout")
        size=layout.get("size","letter")
        orientation=layout.get("orientation","portrait")
        margin=layout.get("margin_pt",72*design["margin"] if design else 72)
        if size not in ("letter","a4") or orientation not in ("portrait","landscape") or type(margin) not in (int,float) or not math.isfinite(margin) or not 36<=margin<=108:
            raise ValueError("Invalid document page layout")
        w,h=(612,792) if size=="letter" else (595.28,841.89)
        if orientation=="landscape":w,h=h,w
        dim=lambda n:{"magnitude":n,"unit":"PT"}
        style={k:dim(margin) for k in ("marginTop","marginBottom","marginLeft","marginRight")}
        style["pageSize"]={"width":dim(w),"height":dim(h)}
        requests.append({"updateDocumentStyle":{"documentStyle":style,"fields":",".join(style)}})
    elif design:
        margin={"magnitude":72*design["margin"],"unit":"PT"}
        requests.append({"updateDocumentStyle":{"documentStyle":{"marginTop":margin,"marginBottom":margin,
            "marginLeft":margin,"marginRight":margin},"fields":"marginTop,marginBottom,marginLeft,marginRight"}})
    ranges=[]
    for row_number,(style,text) in enumerate(rows):
        value=text+"\n"
        end=index+_utf16(value)
        requests.extend([
            {"insertText":{"location":{"index":index},"text":value}},
            {"updateParagraphStyle":{"range":{"startIndex":index,"endIndex":end},
             "paragraphStyle":{"namedStyleType":style},"fields":"namedStyleType"}},
        ])
        if design:
            size=design["title"] if style=="TITLE" else design["heading"] if style.startswith("HEADING_") else design["body"]
            color=design["accent"] if style.startswith("HEADING_") or style=="SUBTITLE" else design["ink"]
            requests.append({"updateTextStyle":{"range":{"startIndex":index,"endIndex":end-1},
                "textStyle":{"weightedFontFamily":{"fontFamily":design["font"]},"fontSize":{"magnitude":size,"unit":"PT"},
                "foregroundColor":{"color":{"rgbColor":rgb(color)}}},"fields":"weightedFontFamily,fontSize,foregroundColor"}})
            if style=="NORMAL_TEXT":
                requests.append({"updateParagraphStyle":{"range":{"startIndex":index,"endIndex":end},
                    "paragraphStyle":{"lineSpacing":116,"spaceAbove":{"magnitude":0,"unit":"PT"},"spaceBelow":{"magnitude":8,"unit":"PT"}},
                    "fields":"lineSpacing,spaceAbove,spaceBelow"}})
        ranges.append((index,end))
        if row_number in page_breaks:
            requests.append({"updateParagraphStyle":{"range":{"startIndex":index,"endIndex":end},
                "paragraphStyle":{"pageBreakBefore":True},"fields":"pageBreakBefore"}})
        index=end
    # Apply lists after writing every paragraph so following text cannot
    # inherit the previous bullet and all planned UTF-16 ranges stay stable.
    for start,stop,preset in list_groups:
        requests.append({"createParagraphBullets":{"range":{"startIndex":ranges[start][0],
            "endIndex":ranges[stop][1]},"bulletPreset":preset}})
    if not table_rows:
        return ([{"requests":requests}],None) if phased else {"requests":requests}
    if not phased:
        raise ValueError("Native tables require a phased document plan")
    # Docs requires a separate batch for insertion and cell content.
    # Insert tables from highest to lowest index so earlier coordinates do not
    # move until the entire skeleton is installed. Verify the final provider
    # cell indexes before the separate population batch.
    skeleton=[]
    cells=[]
    expected=[]
    shift=0
    for row_number,table in table_rows:
        location=ranges[row_number][1]
        start=location+shift+1
        cols=len(table[0])
        indices=[]
        for ri,row in enumerate(table):
            offsets=[]
            for ci,value in enumerate(row):
                index=start+3+ri*(1+2*cols)+2*ci
                offsets.append(index)
                if value:
                    cells.append((index,value,ri==0))
            indices.append(offsets)
        expected.append({"start":start,"indices":indices,"values":table})
        shift+=3+len(table)*(1+2*cols)
    for row_number,table in reversed(table_rows):
        location=ranges[row_number][1]
        skeleton.append({"insertTable":{"rows":len(table),"columns":len(table[0]),"location":{"index":location}}})
    fill=[]
    for table in expected:
        fill.append({"updateTableCellStyle":{"tableRange":{"tableCellLocation":{"tableStartLocation":{"index":table["start"]},"rowIndex":0,"columnIndex":0},"rowSpan":1,"columnSpan":len(table["values"][0])},
            "tableCellStyle":{"backgroundColor":{"color":{"rgbColor":rgb(design["paper"]) if design else {"red":.90,"green":.94,"blue":.97}}}},
            "fields":"backgroundColor"}})
    for index,value,header in sorted(cells,reverse=True):
        fill.append({"insertText":{"location":{"index":index},"text":value}})
        if header:
            fill.append({"updateTextStyle":{"range":{"startIndex":index,"endIndex":index+_utf16(value)},"textStyle":{"bold":True},"fields":"bold"}})
    return ([{"requests":requests},{"requests":skeleton},{"requests":fill}],expected)


def _rgb(r,g,b):
    return {"red":r,"green":g,"blue":b}


def fit_slide_text(text, width, height, requested_size, *, minimum=12):
    """Conservative preflight estimate; preserve text and readable font floor.

    Not a font renderer. The actual provider/export still needs pixel review.
    Explicit line breaks are preserved; wrapping is estimated using glyph classes.
    """
    import unicodedata

    def glyph_units(ch):
        if unicodedata.combining(ch):
            return 0
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            return 1.05
        if ch in "ilI.,:;!| '":
            return .36
        if ch in "MW@%":
            return .92
        return .65

    def fits(size):
        available = width-12
        lines = 0
        for paragraph in text.split("\n"):
            lines += 1
            used = 0
            for ch in paragraph:
                advance = glyph_units(ch)*size
                if advance > available:
                    return False
                if used+advance > available:
                    lines += 1
                    used = 0
                used += advance
        # Allow a line-height reserve and native shape text insets.
        return lines*size*1.25 <= height-12

    size = requested_size
    while size >= minimum:
        if fits(size):
            return size
        size -= 1
    if fits(minimum):
        return minimum
    raise ValueError("Slide text exceeds readable layout capacity; split or enlarge the element")


def readable_grid(texts,sizes,*,x,y,width,height,gap=12,max_columns=4,minimum=12):
    """Choose non-overlapping point geometry while preserving text and font floor."""
    if not texts or len(texts)!=len(sizes):raise ValueError("Invalid slide grid")
    candidates=[]
    n=len(texts)
    for columns in range(1,min(n,max_columns)+1):
        rows=math.ceil(n/columns)
        w=(width-gap*(columns-1))/columns
        h=(height-gap*(rows-1))/rows
        if w<40 or h<30:continue
        try:
            fitted=[fit_slide_text(t,w,h,s,minimum=minimum) for t,s in zip(texts,sizes)]
        except ValueError:
            continue
        boxes=[(x+(i%columns)*(w+gap),y+(i//columns)*(h+gap),w,h,fitted[i]) for i in range(n)]
        # Prefer readability, then fewer unused cells and balanced geometry.
        candidates.append(((min(fitted),sum(fitted),-(columns*rows-n),-abs(columns-rows)),boxes))
    if not candidates:raise ValueError("Slide text exceeds readable layout capacity; split or enlarge the element")
    return max(candidates,key=lambda item:item[0])[1]


def presentation(spec):
    """Native 16:9 text and diagram-card layouts with distinct hierarchy."""
    if not isinstance(spec,dict) or set(spec)-{"slides","template_id"} or "slides" not in spec:
        raise ValueError("Invalid presentation specification")
    slides=spec["slides"]
    if not isinstance(slides,list) or not 1 <= len(slides) <= 30:
        raise ValueError("Invalid slide count")
    req=[]
    navy=_rgb(.05,.10,.18)
    ink=_rgb(.94,.96,.99)
    teal=_rgb(.20,.83,.75)
    from .document_templates import profile,rgb
    design=profile("slides",spec.get("template_id"))
    card_bg=_rgb(.12,.20,.31)
    if design:
        navy=_rgb(.97,.98,.99)
        ink=rgb(design["ink"])
        teal=rgb(design["accent"])
        card_bg=rgb(design["paper"])
    def box(page, obj, text, x,y,w,h, size,color, bold=False, filled=False):
        size=fit_slide_text(text,w,h,size,minimum=20 if obj.endswith("_title") else 12)
        req.append({"createShape":{"objectId":obj,"shapeType":"RECTANGLE" if filled else "TEXT_BOX",
                    "elementProperties":{"pageObjectId":page,"size":{"width":{"magnitude":w,"unit":"PT"},
                    "height":{"magnitude":h,"unit":"PT"}},"transform":{"scaleX":1,"scaleY":1,
                    "translateX":x,"translateY":y,"unit":"PT"}}}})
        if filled:
            req.append({"updateShapeProperties":{"objectId":obj,"shapeProperties":{
                "shapeBackgroundFill":{"solidFill":{"color":{"rgbColor":card_bg}}},
                "outline":{"propertyState":"NOT_RENDERED"},"contentAlignment":"MIDDLE"},
                "fields":"shapeBackgroundFill,outline,contentAlignment"}})
        req.extend([{"insertText":{"objectId":obj,"text":text}},
                    {"updateTextStyle":{"objectId":obj,"textRange":{"type":"ALL"},
                     "style":{"fontFamily":"Arial","fontSize":{"magnitude":size,"unit":"PT"},
                     "foregroundColor":{"opaqueColor":{"rgbColor":color}},"bold":bold},
                     "fields":"fontFamily,fontSize,foregroundColor,bold"}}])
    for i,slide in enumerate(slides):
        if not isinstance(slide,dict) or set(slide)-{"title","subtitle","cards","layout","elements","auto_reflow"}:
            raise ValueError("Invalid slide")
        page=f"dz_slide_{i:03d}"
        title=_text(slide.get("title"),70)
        cards=slide.get("cards",[])
        if not isinstance(cards,list) or len(cards)>4:
            raise ValueError("Invalid slide cards")
        req.extend([{"createSlide":{"objectId":page,"slideLayoutReference":{"predefinedLayout":"BLANK"}}},
                    {"updatePageProperties":{"objectId":page,"pageProperties":{"pageBackgroundFill":{
                     "solidFill":{"color":{"rgbColor":navy}}}},"fields":"pageBackgroundFill"}}])
        box(page,page+"_title",title,35,24,650,78,29,ink,True)
        if slide.get("subtitle"):
            box(page,page+"_sub",_text(slide["subtitle"],130),35,108,650,58,16,teal)
        n=len(cards)
        elements=slide.get("elements",[])
        if not isinstance(elements,list) or len(elements)>8 or (n and elements):
            raise ValueError("Invalid freeform slide elements")
        layout=slide.get("layout","freeform" if elements else "cards")
        if layout not in ("cards","comparison","stack","title","freeform","auto","process"):
            raise ValueError("Invalid slide layout")
        if layout=="title" and (n or elements):raise ValueError("Title layout cannot contain body objects")
        if (layout=="freeform") != bool(elements):raise ValueError("Freeform layout requires elements")
        reflow=slide.get("auto_reflow",False)
        if type(reflow) is not bool or (reflow and not elements):raise ValueError("Invalid slide reflow setting")
        occupied=[]
        prepared=[]
        for j,element in enumerate(elements):
            if not isinstance(element,dict) or set(element)-{"text","x","y","width","height","font_size","bold","kind"}:
                raise ValueError("Invalid freeform element")
            x,y,w,h=(element.get(k) for k in ("x","y","width","height"))
            size=element.get("font_size",18)
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in (x,y,w,h,size)):
                raise ValueError("Invalid freeform geometry")
            top=177 if slide.get("subtitle") else 108
            if not 12<=size<=36 or (not reflow and (x<20 or y<top or w<40 or h<30 or x+w>700 or y+h>385)):
                raise ValueError("Freeform element exceeds safe slide area")
            if not reflow and any(x<ox+ow and ox<x+w and y<oy+oh and oy<y+h for ox,oy,ow,oh in occupied):
                raise ValueError("Overlapping freeform elements")
            occupied.append((x,y,w,h))
            kind=element.get("kind","text")
            bold=element.get("bold",False)
            if kind not in ("text","card") or type(bold) is not bool:
                raise ValueError("Invalid freeform element style")
            prepared.append((_text(element.get("text"),350),x,y,w,h,size,bold,kind))
        if reflow:
            geometry=readable_grid([e[0] for e in prepared],[e[5] for e in prepared],
                x=35,y=top,width=650,height=377-top)
        else:
            geometry=[e[1:6] for e in prepared]
        for j,(e,g) in enumerate(zip(prepared,geometry)):
            x,y,w,h,size=g
            box(page,page+f"_element_{j}",e[0],x,y,w,h,size,ink,e[6],e[7]=="card")
        if layout=="comparison" and n!=2:raise ValueError("Comparison requires two cards")
        card_texts=[]
        for card in cards:
            if not isinstance(card,dict) or set(card)!={"heading","body"}:
                raise ValueError("Invalid slide card")
            card_texts.append(_text(card["heading"],60 if layout=="auto" else 30)+"\n"+_text(card["body"],240 if layout=="auto" else 75))
        if layout in ("auto","process") and not n:raise ValueError("Layout requires cards")
        if layout=="auto":
            top=177 if slide.get("subtitle") else 118
            auto=readable_grid(card_texts,[20]*n,x=35,y=top,width=650,height=377-top,max_columns=3)
        if layout=="process" and n<2:raise ValueError("Process layout requires at least two cards")
        for j,text in enumerate(card_texts):
            if layout=="auto":
                x,y,w,h,size=auto[j]
                box(page,page+f"_card_{j}",text,x,y,w,h,size,ink,filled=True)
            elif layout=="process":
                top=177 if slide.get("subtitle") else 118
                gap=28;w=(650-gap*(n-1))/n;h=377-top
                x=35+j*(w+gap)
                box(page,page+f"_card_{j}",text,x,top,w,h,17,ink,filled=True)
                if j<n-1:
                    arrow=page+f"_arrow_{j}"
                    req.extend([{"createShape":{"objectId":arrow,"shapeType":"RIGHT_ARROW","elementProperties":{"pageObjectId":page,
                        "size":{"width":{"magnitude":20,"unit":"PT"},"height":{"magnitude":18,"unit":"PT"}},
                        "transform":{"scaleX":1,"scaleY":1,"translateX":x+w+4,"translateY":top+(h-18)/2,"unit":"PT"}}}},
                        {"updateShapeProperties":{"objectId":arrow,"shapeProperties":{"shapeBackgroundFill":{"solidFill":{"color":{"rgbColor":teal}}},"outline":{"propertyState":"NOT_RENDERED"}},"fields":"shapeBackgroundFill,outline"}}])
            elif layout=="stack":
                h=(178-8*(n-1))/n
                box(page,page+f"_card_{j}",text,35,177+j*(h+8),650,h,15,ink,filled=True)
            else:
                # Two-by-two grid for three/four cards rather than narrow columns.
                columns=min(n,2) if n>=3 else n
                lines=(n+columns-1)//columns
                w=(650-14*(columns-1))/columns
                h=(178-10*(lines-1))/lines
                box(page,page+f"_card_{j}",text,35+(j%columns)*(w+14),177+(j//columns)*(h+10),w,h,15,ink,filled=True)
        if not n and not elements and not slide.get("subtitle"):
            raise ValueError("Slide requires supporting content")
    return {"requests":req}


def spreadsheet(spec):
    """Native workbook grids, actual formulas, input formatting and line/bar charts."""
    if not isinstance(spec,dict) or set(spec)-{"sheets","template_id"} or "sheets" not in spec:
        raise ValueError("Invalid spreadsheet specification")
    sheets=spec["sheets"]
    if not isinstance(sheets,list) or not 1 <= len(sheets) <= 8:
        raise ValueError("Invalid sheet count")
    from .document_templates import profile,rgb
    design=profile("sheets",spec.get("template_id"))
    header_color=rgb(design["ink"]) if design else _rgb(.05,.16,.27)
    setup,req,names=[],[],set()
    for i,sheet in enumerate(sheets):
        if not isinstance(sheet,dict) or set(sheet)-{"name","rows","formats","charts","inputs","conditional_formats","column_widths","freeze_columns","filter"}:
            raise ValueError("Invalid sheet specification")
        name=_text(sheet.get("name"),80)
        if name.casefold() in names: raise ValueError("Duplicate sheet name")
        names.add(name.casefold())
        rows=sheet.get("rows")
        if not isinstance(rows,list) or not 2 <= len(rows) <= 300 or any(not isinstance(r,list) or not 1 <= len(r) <= 30 for r in rows):
            raise ValueError("Invalid grid")
        cols=max(map(len,rows))
        # The native blank workbook normally contains sheetId=0; the first
        # sheet is renamed rather than adding an unused default tab.
        sid=0 if i==0 else 1000+i
        charts=sheet.get("charts",[])
        if not isinstance(charts,list) or len(charts)>4: raise ValueError("Invalid charts")
        frozen=sheet.get("freeze_columns",0)
        filtered=sheet.get("filter",False)
        widths=sheet.get("column_widths",{})
        if type(frozen) is not int or not 0<=frozen<=cols or type(filtered) is not bool:
            raise ValueError("Invalid sheet navigation options")
        if not isinstance(widths,dict) or any(not isinstance(k,str) or not k.isascii() or not k.isdigit() or not 0<=int(k)<cols or type(v) is not int or not 50<=v<=600 for k,v in widths.items()):
            raise ValueError("Invalid column widths")
        props={"sheetId":sid,"title":name,"gridProperties":{"rowCount":max(len(rows)+5+len(charts)*18,20),
              "columnCount":max(cols,5),"frozenRowCount":1,"frozenColumnCount":frozen}}
        if i==0:
            setup.append({"updateSheetProperties":{"properties":props,"fields":"title,gridProperties"}})
        else:
            setup.append({"addSheet":{"properties":props}})
        formats=sheet.get("formats",{})
        if not isinstance(formats,dict) or any(not isinstance(k,str) or not k.isdigit() or not 0<=int(k)<cols or v not in ("NUMBER","CURRENCY","PERCENT","DATE") for k,v in formats.items()):
            raise ValueError("Invalid number formats")
        inputs=sheet.get("inputs",[])
        if not isinstance(inputs,list) or any(not isinstance(c,list) or len(c)!=2 or any(type(v) is not int for v in c)
                                               or not 1<=c[0]<len(rows) or not 0<=c[1]<len(rows[c[0]]) for c in inputs):
            raise ValueError("Invalid input cells")
        editable={tuple(c) for c in inputs}
        for ri,row in enumerate(rows):
            values=[]
            for ci,value in enumerate(row):
                if isinstance(value,dict) and set(value)=={"formula"}:
                    from .workspace_formula_security import validate_formula
                    formula=validate_formula(value["formula"])
                    entered={"formulaValue":formula}
                elif type(value) is bool: entered={"boolValue":value}
                elif type(value) in (int,float) and math.isfinite(value): entered={"numberValue":value}
                elif isinstance(value,str) and len(value)<=1000: entered={"stringValue":value}
                elif value is None: entered={}
                else: raise ValueError("Invalid cell value")
                cell={"userEnteredValue":entered}
                if ri==0:
                    cell["userEnteredFormat"]={"backgroundColor":header_color,
                        "textFormat":{"bold":True,"foregroundColor":_rgb(1,1,1)},"wrapStrategy":"WRAP"}
                elif str(ci) in formats:
                    cell["userEnteredFormat"]={"numberFormat":{"type":formats[str(ci)]}}
                if (ri,ci) in editable:
                    if "formulaValue" in entered:raise ValueError("Formula cannot be an input cell")
                    cell.setdefault("userEnteredFormat",{}).update({"backgroundColor":_rgb(.90,.95,1),
                         "textFormat":{"foregroundColor":_rgb(.04,.26,.60)}})
                values.append(cell)
            req.append({"updateCells":{"start":{"sheetId":sid,"rowIndex":ri,"columnIndex":0},
                        "rows":[{"values":values}],"fields":"userEnteredValue,userEnteredFormat"}})
        req.append({"updateDimensionProperties":{"range":{"sheetId":sid,"dimension":"COLUMNS","startIndex":0,"endIndex":cols},
                    "properties":{"pixelSize":145},"fields":"pixelSize"}})
        for col,width in sorted(widths.items(),key=lambda pair:int(pair[0])):
            col=int(col)
            req.append({"updateDimensionProperties":{"range":{"sheetId":sid,"dimension":"COLUMNS","startIndex":col,"endIndex":col+1},
                        "properties":{"pixelSize":width},"fields":"pixelSize"}})
        if filtered:
            req.append({"setBasicFilter":{"filter":{"range":{"sheetId":sid,"startRowIndex":0,"endRowIndex":len(rows),
                        "startColumnIndex":0,"endColumnIndex":cols}}}})
        conditional=sheet.get("conditional_formats",[])
        if not isinstance(conditional,list) or len(conditional)>12:raise ValueError("Invalid conditional formats")
        for j,rule in enumerate(conditional):
            if not isinstance(rule,dict) or set(rule)!={"column","operator","threshold"} or rule["operator"] not in ("NUMBER_LESS","NUMBER_GREATER") or type(rule["column"]) is not int or not 0<=rule["column"]<cols or type(rule["threshold"]) not in (int,float) or not math.isfinite(rule["threshold"]):
                raise ValueError("Invalid conditional format rule")
            col=rule["column"]
            req.append({"addConditionalFormatRule":{"index":j,"rule":{"ranges":[{"sheetId":sid,
                "startRowIndex":1,"endRowIndex":len(rows),"startColumnIndex":col,"endColumnIndex":col+1}],
                "booleanRule":{"condition":{"type":rule["operator"],"values":[{"userEnteredValue":str(rule["threshold"])}]},
                "format":{"backgroundColor":_rgb(1,.87,.87),"textFormat":{"foregroundColor":_rgb(.55,.08,.12)}}}}}})
        for j,chart in enumerate(charts):
            if not isinstance(chart,dict) or set(chart)!={"title","kind","category","values"} or chart["kind"] not in ("LINE","COLUMN"):
                raise ValueError("Invalid chart")
            category=chart["category"]
            values=chart["values"]
            if type(category) is not int or not 0<=category<cols or not isinstance(values,list) or not 1<=len(values)<=4 or any(type(v) is not int or not 0<=v<cols or v==category for v in values):
                raise ValueError("Invalid chart ranges")
            def source(col):
                return {"sourceRange":{"sources":[{"sheetId":sid,"startRowIndex":0,"endRowIndex":len(rows),
                         "startColumnIndex":col,"endColumnIndex":col+1}]}}
            req.append({"addChart":{"chart":{"spec":{"title":_text(chart["title"],100),
                "basicChart":{"chartType":chart["kind"],"headerCount":1,"domains":[{"domain":source(category)}],
                "series":[{"series":source(v),"targetAxis":"LEFT_AXIS"} for v in values]}},
                "position":{"overlayPosition":{"anchorCell":{"sheetId":sid,"rowIndex":len(rows)+1+j*18,"columnIndex":0},
                "widthPixels":640,"heightPixels":320}}}}})
    return {"requests":setup+req}


def compile_authoring(kind, spec):
    return {"docs":document,"slides":presentation,"sheets":spreadsheet}[kind](spec)
