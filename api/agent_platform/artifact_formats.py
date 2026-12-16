"""Structured, bounded document generation; never evaluate user code."""
from io import BytesIO
import json
import zipfile
import re
import math
from pathlib import Path
from threading import Lock


MIME = {
    "pdf":"application/pdf",
    "docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx":"application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


class PdfGlyphUnsupported(ValueError):
    """Installed font cannot render the requested text faithfully."""


_FONT_LOCK = Lock()
_PDF_FONT = "DZDocumentSans"


def _pdf_font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import reportlab
    with _FONT_LOCK:
        if _PDF_FONT not in pdfmetrics.getRegisteredFontNames():
            font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
            if not font_path.is_file():
                font_path = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"
            pdfmetrics.registerFont(TTFont(_PDF_FONT, str(font_path)))
        return pdfmetrics.getFont(_PDF_FONT)


def _check_pdf_glyphs(font, values):
    supported = font.face.charToGlyph
    for value in values:
        if any(ord(ch) not in supported or supported[ord(ch)] == 0
               for ch in value if ch not in "\n\r\t"):
            raise PdfGlyphUnsupported("Installed PDF font does not cover the requested text")


def _cell_readback_matches(actual, expected):
    # Excel serializes numeric values to finite decimal precision. Treat
    # equivalent rounded finite floats and blank cells as such; preserve exact
    # comparison for text, booleans and integers.
    if type(expected) is float:
        return type(actual) in (float,int) and math.isfinite(expected) and math.isfinite(actual) and math.isclose(actual,expected,rel_tol=1e-14,abs_tol=0.0)
    if expected is None or (type(expected) is str and expected==""):
        return actual is None or actual==""
    return type(actual) is type(expected) and actual==expected


def _text_blocks(value, limit=100, max_chars=30000):
    if not isinstance(value,list) or len(value)>limit or any(not isinstance(x,str) or len(x)>max_chars for x in value):
        raise ValueError("Invalid text blocks")
    return value


def _report_sections(spec):
    """Validate structured authoring elements; no arbitrary markup or code."""
    sections=spec.get("sections",[])
    if not isinstance(sections,list) or len(sections)>30:
        raise ValueError("Invalid document sections")
    for section in sections:
        if not isinstance(section,dict) or set(section)-{"heading","paragraphs","table","level","list_items","list_style","page_break_before"}:
            raise ValueError("Invalid document sections")
        heading=section.get("heading","")
        if not isinstance(heading,str) or len(heading)>160:
            raise ValueError("Invalid document sections")
        _text_blocks(section.get("paragraphs",[]),30)
        if type(section.get("level",1)) is not int or section.get("level",1) not in (1,2,3):
            raise ValueError("Invalid document heading level")
        if type(section.get("page_break_before",False)) is not bool:
            raise ValueError("Invalid document page break")
        items=_text_blocks(section.get("list_items",[]),30,600)
        if any(not item.strip() or "\n" in item or "\t" in item for item in items):
            raise ValueError("List items must be nonempty single-line text")
        if section.get("list_style","bullet") not in ("bullet","numbered") or ("list_style" in section and not items):
            raise ValueError("Invalid document list style")
        if "table" in section:
            rows=section["table"]
            if not isinstance(rows,list) or not 2<=len(rows)<=100 or not isinstance(rows[0],list) or not 1<=len(rows[0])<=8:
                raise ValueError("Invalid document table")
            if any(not isinstance(r,list) or len(r)!=len(rows[0]) or any(not isinstance(v,str) or len(v)>200 for v in r) for r in rows):
                raise ValueError("Invalid document table")
    return sections


def _chart_data(spec):
    if not isinstance(spec,dict) or set(spec)-{"categories","series","title"}:
        raise ValueError("Invalid chart specification")
    categories=spec.get("categories")
    series=spec.get("series")
    title=spec.get("title","")
    if not isinstance(title,str) or len(title)>100 or not isinstance(categories,list) or not 1<=len(categories)<=12 or any(not isinstance(x,str) or len(x)>40 for x in categories):
        raise ValueError("Invalid chart specification")
    if not isinstance(series,list) or not 1<=len(series)<=3:
        raise ValueError("Invalid chart specification")
    for s in series:
        if not isinstance(s,dict) or set(s)!={"name","values"} or not isinstance(s["name"],str) or not 1<=len(s["name"])<=50 or not isinstance(s["values"],list) or len(s["values"])!=len(categories) or any(type(v) not in (int,float) or not math.isfinite(v) for v in s["values"]):
            raise ValueError("Invalid chart specification")
    return categories,series,title


def _workbook_sheets(spec):
    extra=spec.get("sheets",[])
    if not isinstance(extra,list) or len(extra)>7:
        raise ValueError("Invalid workbook sheet list")
    primary=spec.get("sheet_name","Data")
    if (not isinstance(primary,str) or not 1<=len(primary)<=31 or primary!=primary.strip()
            or re.search(r"[\[\]:*?/\\\x00-\x1f]",primary) or primary.startswith("'") or primary.endswith("'")):
        raise ValueError("Invalid primary worksheet name")
    result=[(primary,spec)]
    seen={primary.casefold()}
    for item in extra:
        if not isinstance(item,dict) or set(item)-{"name","rows","formulas","number_formats","expected_values","charts"}:
            raise ValueError("Invalid workbook sheet")
        name=item.get("name")
        if (not isinstance(name,str) or not 1<=len(name)<=31 or name!=name.strip()
                or re.search(r"[\[\]:*?/\\\x00-\x1f]",name) or name.startswith("'") or name.endswith("'")
                or name.casefold() in seen):
            raise ValueError("Invalid workbook sheet name")
        seen.add(name.casefold())
        result.append((name,item))
    return result


def _add_workbook_charts(ws, charts):
    from openpyxl.chart import BarChart,LineChart,Reference
    from openpyxl.utils import get_column_letter
    if not isinstance(charts,list) or len(charts)>4:
        raise ValueError("Invalid workbook charts")
    for index,entry in enumerate(charts):
        if not isinstance(entry,dict) or set(entry)!={"type","title","category_column","value_columns","end_row"}:
            raise ValueError("Invalid workbook chart")
        kind,title,category,values,end=(entry[k] for k in ("type","title","category_column","value_columns","end_row"))
        if (kind not in ("bar","line") or not isinstance(title,str) or len(title)>100
                or type(category) is not int or not 1<=category<=ws.max_column
                or type(end) is not int or not 2<=end<=ws.max_row
                or not isinstance(values,list) or not 1<=len(values)<=4
                or any(type(c) is not int or not 1<=c<=ws.max_column or c==category for c in values)
                or len(set(values))!=len(values)):
            raise ValueError("Invalid workbook chart")
        chart=BarChart() if kind=="bar" else LineChart()
        chart.title=title
        chart.height=8
        chart.width=15
        for col in values:
            if not any(type(ws.cell(row,col).value) in (int,float) or ws.cell(row,col).data_type=="f" for row in range(2,end+1)):
                raise ValueError("Workbook chart requires numeric data")
            if any(ws.cell(row,col).value is not None and type(ws.cell(row,col).value) not in (int,float)
                   and ws.cell(row,col).data_type!="f" for row in range(2,end+1)):
                raise ValueError("Workbook chart requires numeric data")
            chart.add_data(Reference(ws,min_col=col,min_row=1,max_row=end),titles_from_data=True)
        chart.set_categories(Reference(ws,min_col=category,min_row=2,max_row=end))
        ws.add_chart(chart,get_column_letter(ws.max_column+2)+str(2+index*17))


def _word_rich_content(doc, spec):
    from docx.shared import Pt, RGBColor, Inches
    from PIL import Image
    import base64
    import binascii
    rich=spec.get("rich_paragraphs",[])
    images=spec.get("images",[])
    if not isinstance(rich,list) or len(rich)>30 or not isinstance(images,list) or len(images)>4:
        raise ValueError("Invalid Word rich content")
    expected=[]
    for entry in rich:
        if not isinstance(entry,dict) or set(entry)!={"runs","alignment"} or entry["alignment"] not in ("left","center","right","justify"):
            raise ValueError("Invalid Word paragraph")
        runs=entry["runs"]
        if not isinstance(runs,list) or not 1<=len(runs)<=20:
            raise ValueError("Invalid Word runs")
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        alignment={"left":WD_ALIGN_PARAGRAPH.LEFT,"center":WD_ALIGN_PARAGRAPH.CENTER,"right":WD_ALIGN_PARAGRAPH.RIGHT,"justify":WD_ALIGN_PARAGRAPH.JUSTIFY}[entry["alignment"]]
        paragraph=doc.add_paragraph()
        paragraph.alignment=alignment
        for item in runs:
            if (not isinstance(item,dict) or set(item)!={"text","bold","italic","underline","size","color"}
                    or not isinstance(item["text"],str) or len(item["text"])>3000
                    or any(type(item[k]) is not bool for k in ("bold","italic","underline"))
                    or type(item["size"]) is not int or not 8<=item["size"]<=48
                    or not isinstance(item["color"],str) or not re.fullmatch(r"#[a-fA-F0-9]{6}",item["color"])):
                raise ValueError("Invalid Word run")
            run=paragraph.add_run(item["text"])
            run.bold=item["bold"]
            run.italic=item["italic"]
            run.underline=item["underline"]
            run.font.size=Pt(item["size"])
            run.font.color.rgb=RGBColor.from_string(item["color"][1:].upper())
        expected.append((len(doc.paragraphs)-1,entry))
    image_bytes=[]
    for entry in images:
        if (not isinstance(entry,dict) or set(entry)!={"data_base64","format","alt","width"}
                or not isinstance(entry["data_base64"],str) or len(entry["data_base64"])>65536
                or entry["format"] not in ("PNG","JPEG")
                or not isinstance(entry["alt"],str) or len(entry["alt"])>200
                or type(entry["width"]) not in (int,float) or not math.isfinite(entry["width"]) or not 1<=entry["width"]<=6):
            raise ValueError("Invalid Word image")
        try:
            raw=base64.b64decode(entry["data_base64"],validate=True)
            if not 1<=len(raw)<=49152:
                raise ValueError("Invalid Word image")
            with Image.open(BytesIO(raw)) as im:
                w,h=im.size
                if im.format!=entry["format"] or not 1<=w<=2048 or not 1<=h<=2048 or getattr(im,"n_frames",1)!=1:
                    raise ValueError("Invalid Word image")
                im.verify()
        except (ValueError,OSError,binascii.Error,Image.DecompressionBombError):
            raise ValueError("Invalid Word image") from None
        picture=doc.add_picture(BytesIO(raw),width=Inches(min(entry["width"],7.5*w/h)))
        picture._inline.docPr.set("descr",entry["alt"])
        image_bytes.append(raw)
    return expected,image_bytes


def _verify_word_rich_content(doc,data,expected,images):
    if len(doc.inline_shapes)!=len(images):
        raise ValueError("Word image readback failed")
    for index,entry in expected:
        paragraph=doc.paragraphs[index]
        if len(paragraph.runs)!=len(entry["runs"]):
            raise ValueError("Word formatting readback failed")
        for run,item in zip(paragraph.runs,entry["runs"]):
            if (run.text!=item["text"] or run.bold!=item["bold"] or run.italic!=item["italic"]
                    or run.underline!=item["underline"] or run.font.size.pt!=item["size"]
                    or str(run.font.color.rgb)!=item["color"][1:].upper()):
                raise ValueError("Word formatting readback failed")
    with zipfile.ZipFile(BytesIO(data)) as archive:
        media=[archive.read(name) for name in archive.namelist() if name.startswith("word/media/")]
        if any(raw not in media for raw in images):
            raise ValueError("Word image readback failed")


def _slide_elements(slide, elements, slide_width, slide_height, *, compact=False, region=None):
    from pptx.util import Inches,Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    if not isinstance(elements,list) or len(elements)>20:
        raise ValueError("Invalid slide elements")
    expected=[]
    for i,entry in enumerate(elements):
        if not isinstance(entry,dict) or set(entry)!={"type","text","x","y","w","h","fill","color","size","bold"}:
            raise ValueError("Invalid slide element")
        kind=entry["type"]
        if (kind not in ("textbox","rectangle","ellipse") or not isinstance(entry["text"],str)
                or len(entry["text"])>500 or type(entry["size"]) is not int or not 8<=entry["size"]<=60
                or type(entry["bold"]) is not bool or not isinstance(entry["color"],str)
                or not re.fullmatch(r"#[0-9a-fA-F]{6}",entry["color"])
                or (entry["fill"] is not None and (not isinstance(entry["fill"],str)
                    or not re.fullmatch(r"#[0-9a-fA-F]{6}",entry["fill"])))):
            raise ValueError("Invalid slide element")
        if any(type(entry[k]) not in (int,float) or abs(entry[k])>14 or not math.isfinite(entry[k]) for k in ("x","y","w","h")):
            raise ValueError("Invalid slide element position")
        if region is not None:
            if i==0:
                from .workspace_authoring import readable_grid
                # All entries are validated again before they are rendered.
                if any(not isinstance(e,dict) or not isinstance(e.get("text"),str) or type(e.get("size")) is not int for e in elements):
                    raise ValueError("Invalid slide element")
                rx,ry,rw,rh=region
                grid=readable_grid([e["text"] for e in elements],[max(12,e["size"]) for e in elements],
                    x=rx*72,y=ry*72,width=rw*72,height=rh*72)
            gx,gy,gw,gh,gs=grid[i]
            entry={**entry,"x":gx/72,"y":gy/72,"w":gw/72,"h":gh/72,"size":int(gs)}
            bg=entry["fill"] or "#FFFFFF"
            def lum(hex_color):
                channels=[int(hex_color[j:j+2],16)/255 for j in (1,3,5)]
                linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
                return sum(v*w for v,w in zip(linear,(.2126,.7152,.0722)))
            l=lum(bg)
            fg=lum(entry["color"])
            if (max(l,fg)+.05)/(min(l,fg)+.05)<4.5:
                entry["color"]="#000000" if (l+.05)/.05>=1.05/(l+.05) else "#FFFFFF"
        x,y,w,h=[Inches(entry[k]) for k in ("x","y","w","h")]
        if min(x,y)<0 or min(w,h)<Inches(.25) or x+w>slide_width or y+h>slide_height:
            raise ValueError("Invalid slide element position")
        shape=(slide.shapes.add_textbox(x,y,w,h) if kind=="textbox"
               else slide.shapes.add_shape(MSO_SHAPE.RECTANGLE if kind=="rectangle" else MSO_SHAPE.OVAL,x,y,w,h))
        name="DZ authored element "+str(i+1)
        shape.name=name
        if entry["fill"] is None:
            shape.fill.background()
        else:
            shape.fill.solid()
            shape.fill.fore_color.rgb=RGBColor.from_string(entry["fill"][1:].upper())
        shape.line.fill.background()
        tf=shape.text_frame
        tf.word_wrap=True
        tf.text=entry["text"]
        from .workspace_authoring import fit_slide_text
        requested=max(min(12,entry["size"]),entry["size"]-2) if compact else entry["size"]
        size=fit_slide_text(entry["text"],entry["w"]*72,entry["h"]*72,
                            requested,minimum=min(12,requested)) if entry["text"] else requested
        for paragraph in tf.paragraphs:
            paragraph.font.size=Pt(size)
            paragraph.font.bold=entry["bold"]
            paragraph.font.color.rgb=RGBColor.from_string(entry["color"][1:].upper())
        expected.append((name,(x,y,w,h),entry["text"]))
    return expected


def _verify_slide_elements(slide,expected):
    actual={shape.name:shape for shape in slide.shapes if shape.name.startswith("DZ authored element ")}
    if len(actual)!=len(expected):
        raise ValueError("Slide element readback failed")
    for name,bounds,text in expected:
        shape=actual.get(name)
        if shape is None or (shape.left,shape.top,shape.width,shape.height)!=bounds or shape.text!=text:
            raise ValueError("Slide element readback failed")


def render_document(kind: str, spec: dict) -> bytes:
    return render_document_with_repair(kind,spec)[0]


def render_document_with_repair(kind,spec):
    """One bounded content-preserving renderer repair, before publication.

    No formula, requested content, evidence threshold, or unsupported glyph
    is rewritten. Retain the original specification identity so that a
    deterministic renderer policy also applies during editing/reconciliation.
    """
    try:
        data=_render_document_once(kind,spec)
    except ValueError as error:
        if (kind!="pptx" or not isinstance(spec,dict) or spec.get("layout_repair") is not None
                or str(error)!="Slide text exceeds readable layout capacity; split or enlarge the element"):
            raise
        profile="reflow" if any(isinstance(slide,dict) and slide.get("elements") for slide in spec.get("slides",[])) else "compact"
        data=_render_document_once(kind,{**spec,"layout_repair":profile})
        return data,profile
    return data,None


def _render_document_once(kind: str, spec: dict) -> bytes:
    if kind not in MIME or not isinstance(spec,dict):
        raise ValueError("Unsupported document type or invalid specification")
    if len(json.dumps(spec,ensure_ascii=False).encode())>100_000:
        raise ValueError("Document specification exceeds 100 KB")
    from .document_templates import profile
    design=profile(kind,spec.get("template_id"))
    repair=spec.get("layout_repair")
    if repair not in (None,"compact") and not (repair=="wide" and kind in ("pdf","docx","xlsx")) and not (repair=="reflow" and kind=="pptx"):
        raise ValueError("Invalid renderer layout repair")
    compact=repair=="compact"
    wide=repair=="wide"
    reflow=repair=="reflow"
    ink_hex=design["ink"] if design else "17354A"
    accent_hex=design["accent"] if design else "166B72"
    paper_hex=design["paper"] if design else "EFF4F6"
    out=BytesIO()
    title=spec.get("title","Untitled")
    if not isinstance(title,str) or len(title)>200:
        raise ValueError("Invalid title")

    def strings(value,limit,max_chars=3000):
        if not isinstance(value,list) or len(value)>limit or any(not isinstance(x,str) or len(x)>max_chars for x in value):
            raise ValueError("Invalid text blocks")
        return value

    if kind=="pdf":
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.pagesizes import letter, landscape
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, ListFlowable, ListItem
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_LEFT
        from xml.sax.saxutils import escape
        from pypdf import PdfReader
        page_size=landscape(letter) if wide else letter
        style=getSampleStyleSheet()
        paragraphs=strings(spec.get("paragraphs",[]),100,30_000)
        sections=_report_sections(spec)
        font = _pdf_font()
        values=[title,*paragraphs]
        for section in sections:
            values.extend([section.get("heading",""),*section.get("paragraphs",[]),*section.get("list_items",[])])
            values.extend(v for row in section.get("table",[]) for v in row)
        _check_pdf_glyphs(font, values)
        navy=colors.HexColor("#"+ink_hex)
        teal=colors.HexColor("#"+accent_hex)
        for name in ("Title","BodyText","Heading1","Heading2","Heading3"):
            style[name].fontName=_PDF_FONT
            style[name].textColor=navy
        style["Title"].fontSize=design["title"] if design else 26
        style["Title"].leading=style["Title"].fontSize+6
        style["Title"].alignment=TA_LEFT
        style["Title"].spaceAfter=18
        style["BodyText"].fontSize=design["body"] if design else 10
        style["BodyText"].leading=style["BodyText"].fontSize+(3 if compact else 5)
        style["Heading2"].fontSize=design["heading"] if design else 15
        style["Heading2"].leading=style["Heading2"].fontSize+5
        style["Heading2"].spaceBefore=12
        base_heading_size=style["Heading2"].fontSize
        for level,delta in ((1,0),(2,-2),(3,-4)):
            heading_style=style["Heading"+str(level)]
            heading_style.fontSize=max(10,base_heading_size+delta)
            heading_style.leading=heading_style.fontSize+5
            heading_style.spaceBefore=12
        cell_style=ParagraphStyle("Cell",fontName=_PDF_FONT,fontSize=9,leading=11 if compact else 12,textColor=navy)
        header_style=ParagraphStyle("Header",parent=cell_style,textColor=colors.white)
        def para(value,style_):
            return Paragraph(escape(value).replace("\n","<br/>"),style_)
        margin=72*design["margin"] if design else 64
        if compact:margin=max(40,margin-12)
        story=[para(title,style["Title"])]
        if design and design["cover"]:
            story=[Spacer(1,100),para(title,style["Title"]),Spacer(1,12),
                   para(design["label"],style["Heading2"]),PageBreak()]
        def body(items):
            for paragraph in items:
                story.extend([para(paragraph,style["BodyText"]),Spacer(1,5)])
        body(paragraphs)
        for section in sections:
            if section.get("page_break_before"):
                story.append(PageBreak())
            if section.get("heading"):
                # Preserve the original default visual size for level one.
                heading_style=style["Heading"+str(section.get("level",1))]
                story.append(para(section["heading"],heading_style))
            body(section.get("paragraphs",[]))
            if section.get("list_items"):
                numbered=section.get("list_style")=="numbered"
                story.append(ListFlowable([ListItem(para(item,style["BodyText"])) for item in section["list_items"]],
                    bulletType="1" if numbered else "bullet",start="1" if numbered else "bullet",
                    bulletFontName=_PDF_FONT,bulletFontSize=style["BodyText"].fontSize,leftIndent=22))
            if "table" in section:
                rows=section["table"]
                table=Table([[para(v,header_style if i==0 else cell_style) for v in row] for i,row in enumerate(rows)],
                    colWidths=[(page_size[0]-2*margin-12 if design or compact or wide else 468)/len(rows[0])]*len(rows[0]),repeatRows=1,hAlign="LEFT")
                table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),navy),
                    ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#"+paper_hex),colors.white]),
                    ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),4 if compact else 6),
                    ("BOTTOMPADDING",(0,0),(-1,-1),4 if compact else 6),("LINEBELOW",(0,-1),(-1,-1),.5,teal)]))
                story.extend([table,Spacer(1,10)])
        def footer(canvas,doc):
            w,h=doc.pagesize
            canvas.setStrokeColor(teal)
            canvas.line(doc.leftMargin,h-39,w-doc.rightMargin,h-39)
            canvas.setFont(_PDF_FONT,8)
            canvas.setFillColor(navy)
            canvas.drawRightString(w-doc.rightMargin,30,str(doc.page))
        SimpleDocTemplate(out,title=title,pagesize=page_size,leftMargin=margin,rightMargin=margin,topMargin=58,bottomMargin=52).build(story,onFirstPage=footer,onLaterPages=footer)
        if not len(PdfReader(BytesIO(out.getvalue())).pages):
            raise ValueError("PDF readback failed")
    elif kind=="docx":
        from docx import Document
        from docx.shared import Inches, Pt, RGBColor
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        doc=Document()
        sections=_report_sections(spec)
        for page in doc.sections:
            if wide:
                from docx.enum.section import WD_ORIENT
                page.orientation=WD_ORIENT.LANDSCAPE
                page.page_width,page.page_height=Inches(11),Inches(8.5)
            page.top_margin=page.bottom_margin=Inches(.75)
            margin=design["margin"] if design else .85
            page.left_margin=page.right_margin=Inches(max(.55,margin-.15) if compact else margin)
        heading_size=design["heading"] if design else 16
        for name,size in (("Normal",design["body"] if design else 11),("Title",design["title"] if design else 28),
                          ("Heading 1",heading_size),("Heading 2",max(12,heading_size-2)),
                          ("Heading 3",max(10,heading_size-4))):
            font=doc.styles[name].font
            font.name=design["font"] if design else "Calibri"
            font.size=Pt(size)
            font.color.rgb=RGBColor.from_string(accent_hex if design and name.startswith("Heading ") else ink_hex)
        normal=doc.styles["Normal"].paragraph_format
        normal.space_after=Pt(4 if compact else 8 if design else 6)
        if design:
            normal.line_spacing=1.08 if compact else 1.16
            doc.styles["Heading 1"].paragraph_format.keep_with_next=True
            doc.core_properties.title=title
            doc.core_properties.subject=design["label"]
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            page=doc.sections[0]
            page.different_first_page_header_footer=design["cover"]
            h=page.header.paragraphs[0]
            h.text=design["label"].upper()
            h.runs[0].font.size=Pt(9)
            h.runs[0].font.color.rgb=RGBColor.from_string(accent_hex)
            footer=page.footer.paragraphs[0]
            footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
            footer.add_run("Page ").font.size=Pt(9)
            field=OxmlElement("w:fldSimple")
            field.set(qn("w:instr"),"PAGE")
            footer._p.append(field)
        heading=doc.add_heading(title,0)
        if design and design["cover"]:
            heading.paragraph_format.space_before=Pt(110)
            p=doc.add_paragraph(design["label"])
            p.runs[0].font.color.rgb=RGBColor.from_string(accent_hex)
            p.runs[0].font.size=Pt(16)
            doc.add_page_break()
        for paragraph in strings(spec.get("paragraphs",[]),100,30_000):
            doc.add_paragraph(paragraph)
        expected_structure=[]
        for section in sections:
            if section.get("heading"):
                level=section.get("level",1)
                heading=doc.add_heading(section["heading"],level)
                if section.get("page_break_before"):
                    heading.paragraph_format.page_break_before=True
                expected_structure.append((len(doc.paragraphs)-1,section["heading"],"Heading "+str(level),section.get("page_break_before",False)))
            elif section.get("page_break_before"):
                doc.add_page_break()
            for paragraph in section.get("paragraphs",[]):
                doc.add_paragraph(paragraph)
            for item in section.get("list_items",[]):
                style_name="List Number" if section.get("list_style")=="numbered" else "List Bullet"
                doc.add_paragraph(item,style=style_name)
                expected_structure.append((len(doc.paragraphs)-1,item,style_name,False))
            if "table" in section:
                rows=section["table"]
                table=doc.add_table(rows=len(rows),cols=len(rows[0]))
                table.style="Table Grid"
                for i,row in enumerate(rows):
                    for j,value in enumerate(row):
                        cell=table.cell(i,j)
                        run=cell.paragraphs[0].add_run(value)
                        run.font.size=Pt(10)
                        if i==0:
                            run.bold=True
                            run.font.color.rgb=RGBColor.from_string("FFFFFF")
                            shade=OxmlElement("w:shd")
                            shade.set(qn("w:fill"),ink_hex)
                            cell._tc.get_or_add_tcPr().append(shade)
                        elif design and i%2:
                            shade=OxmlElement("w:shd")
                            shade.set(qn("w:fill"),paper_hex)
                            cell._tc.get_or_add_tcPr().append(shade)
                repeat=OxmlElement("w:tblHeader")
                table.rows[0]._tr.get_or_add_trPr().append(repeat)
        expected_rich,expected_images=_word_rich_content(doc,spec)
        doc.save(out)
        verified=Document(BytesIO(out.getvalue()))
        _verify_word_rich_content(verified,out.getvalue(),expected_rich,expected_images)
        for index,text,style_name,page_break in expected_structure:
            p=verified.paragraphs[index]
            if p.text!=text or p.style.name!=style_name or (page_break and p.paragraph_format.page_break_before is not True):
                raise ValueError("DOCX section or list readback failed")
        if not verified.paragraphs or len(verified.tables)!=sum("table" in s for s in sections):
            raise ValueError("DOCX readback failed")
    elif kind=="xlsx":
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        sheets=_workbook_sheets(spec)
        from .workspace_local_formula import compile_workbook,evaluate_workbook,MAX_FORMULAS_PER_SHEET
        compile_workbook({name:sheet_spec.get("formulas",{}) for name,sheet_spec in sheets})
        book=Workbook()
        for index,(name,sheet_spec) in enumerate(sheets):
            ws=book.active if index==0 else book.create_sheet()
            ws.title=name
            rows=sheet_spec.get("rows",[])
            if not isinstance(rows,list) or not rows or len(rows)>500:
                raise ValueError("Expected 1-500 spreadsheet rows")
            formulas=sheet_spec.get("formulas",{})
            if not isinstance(formulas,dict) or len(formulas)>MAX_FORMULAS_PER_SHEET:
                raise ValueError("Invalid explicit formulas")
            for i,row in enumerate(rows,1):
                if not isinstance(row,list) or len(row)>40:
                    raise ValueError("Invalid spreadsheet row")
                for j,value in enumerate(row,1):
                    if value is not None and type(value) not in (str,int,float,bool):
                        raise ValueError("Invalid spreadsheet value")
                    if type(value) is float and not math.isfinite(value):
                        raise ValueError("Invalid spreadsheet value")
                    if isinstance(value,str) and len(value)>3000:
                        raise ValueError("Cell exceeds length limit")
                    cell=ws.cell(i,j,value)
                    # Treat all strings as literal data, not spreadsheet formulas.
                    if isinstance(value,str):
                        cell.data_type="s"
                    if i==1:
                        cell.font=Font(bold=True,color="FFFFFF")
                        cell.fill=PatternFill("solid",fgColor=ink_hex if design else "263746")
            # The workbook-wide compiler checked syntax and dependency cycles.
            # Original formula text is preserved; ordinary strings stay literal.
            for address,formula in formulas.items():
                ws[address]=formula
            formats=sheet_spec.get("number_formats",{})
            allowed_formats={"currency":'"$"#,##0.00;[Red]("$"#,##0.00)',"percent":"0.00%","number":"#,##0.00","integer":"#,##0"}
            if not isinstance(formats,dict) or len(formats)>40:
                raise ValueError("Invalid spreadsheet number formats")
            for col,fmt in formats.items():
                if not isinstance(col,str) or not re.fullmatch(r"[A-Z]{1,2}",col) or not isinstance(fmt,str) or fmt not in allowed_formats or ws[col+"1"].column>40:
                    raise ValueError("Invalid spreadsheet number formats")
                for row in range(2,ws.max_row+1):
                    ws[col+str(row)].number_format=allowed_formats[fmt]
            for j in range(1,ws.max_column+1):
                width=max((len(str(ws.cell(i,j).value or "")) for i in range(1,ws.max_row+1)),default=0)
                ws.column_dimensions[get_column_letter(j)].width=min(44,max(12,width+3))
            for i,row in enumerate(ws.iter_rows(),1):
                for cell in row:
                    cell.alignment=Alignment(vertical="center",wrap_text=True)
                    if i>1 and i%2==0:
                        cell.fill=PatternFill("solid",fgColor=paper_hex)
            if compact or wide:
                # Preserve values/formulas. Improve wrapping and page fit for
                # ordinary-width tables; do not squeeze wide workbooks.
                for i,row in enumerate(ws.iter_rows(),1):
                    lines=1
                    for cell in row:
                        if isinstance(cell.value,str) and cell.data_type!="f":
                            width=ws.column_dimensions[get_column_letter(cell.column)].width
                            lines=max(lines,sum(max(1,math.ceil(len(line)/max(1,width-3))) for line in cell.value.split("\n")))
                    ws.row_dimensions[i].height=min(360,max(24 if i==1 else 15,15*lines+5))
                if ws.max_column<=8 or wide:
                    ws.sheet_properties.pageSetUpPr.fitToPage=True
                    ws.page_setup.orientation="landscape"
                    ws.page_setup.fitToWidth=max(1,math.ceil(ws.max_column/8)) if wide else 1
                    ws.page_setup.fitToHeight=0
                    ws.print_title_rows="1:1"
            ws.freeze_panes="A2"
            if not (compact or wide):ws.row_dimensions[1].height=24
            ws.sheet_view.showGridLines=False
            _add_workbook_charts(ws,sheet_spec.get("charts",[]))
        book.save(out)
        readback=load_workbook(BytesIO(out.getvalue()),read_only=False,keep_links=False)
        try:
            if readback.sheetnames!=[name for name,_ in sheets]:
                raise ValueError("XLSX readback failed")
            for name,sheet_spec in sheets:
                rows=sheet_spec["rows"]
                formulas=sheet_spec.get("formulas",{})
                from openpyxl.utils import get_column_letter
                actual = {(get_column_letter(j)+str(i)):cell for i,row in enumerate(readback[name].iter_rows(),1) for j,cell in enumerate(row,1)}
                for i,row in enumerate(rows,1):
                    for j,expected in enumerate(row,1):
                        address=get_column_letter(j)+str(i)
                        cell=actual.get(address)
                        if address not in formulas and not _cell_readback_matches(cell.value if cell else None, expected):
                            raise ValueError("XLSX cell readback mismatch")
                for address,formula in formulas.items():
                    cell=actual.get(address)
                    if cell is None or cell.value != formula or cell.data_type!="f":
                        raise ValueError("XLSX formula readback mismatch")
                if len(readback[name]._charts)!=len(sheet_spec.get("charts",[])):
                    raise ValueError("XLSX chart readback failed")
            evaluate_workbook(readback,{name:sheet_spec.get("expected_values",{}) for name,sheet_spec in sheets})
        finally:
            readback.close()
    else:
        from pptx import Presentation
        from pptx.util import Pt, Inches
        from pptx.dml.color import RGBColor
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
        from pptx.chart.data import CategoryChartData
        slides=spec.get("slides",[])
        if not isinstance(slides,list) or not 1<=len(slides)<=30:
            raise ValueError("Expected 1-30 slides")
        deck=Presentation()
        deck.slide_width=Inches(13.3333)
        deck.slide_height=Inches(7.5)
        deck.core_properties.title=title
        expected_elements=[]
        for entry in slides:
            if not isinstance(entry,dict) or not isinstance(entry.get("title"),str) or len(entry["title"])>100:
                raise ValueError("Invalid slide title")
            bullets=strings(entry.get("bullets",[]),6)
            if any(len(b)>180 for b in bullets):
                raise ValueError("Slide bullet too long")
            layout=entry.get("layout","standard")
            if layout not in ("standard","blank") or layout=="blank" and (bullets or "chart" in entry):
                raise ValueError("Invalid slide layout")
            if layout=="blank":
                slide=deck.slides.add_slide(deck.slide_layouts[6])
                expected_elements.append(_slide_elements(slide,entry.get("elements",[]),deck.slide_width,deck.slide_height,compact=compact,region=(.65,.65,12,6.1) if reflow else None))
                continue
            slide=deck.slides.add_slide(deck.slide_layouts[1])
            heading=slide.shapes.title
            heading.left,heading.top,heading.width,heading.height=Inches(.65),Inches(.55),Inches(12),Inches(1.0)
            heading.text=entry["title"]
            from .workspace_authoring import fit_slide_text
            title_size=design["title"] if design else 30
            if compact:title_size=max(20,title_size-3)
            title_size=fit_slide_text(entry["title"],12*72,72,title_size,minimum=20)
            for p in heading.text_frame.paragraphs:
                p.font.size=Pt(title_size)
                p.font.bold=True
                p.font.color.rgb=RGBColor.from_string(ink_hex)
                if design:p.font.name=design["font"]
            accent=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,deck.slide_width,Inches(.12))
            accent.fill.solid()
            accent.fill.fore_color.rgb=RGBColor.from_string(accent_hex)
            accent.line.fill.background()
            body=slide.placeholders[1]
            body_height=2.0 if reflow and entry.get("elements") else 4.85
            body.left,body.top,body.width,body.height=Inches(.72),Inches(1.8),Inches(11.7 if "chart" not in entry else 5.1),Inches(body_height)
            tf=body.text_frame
            tf.clear()
            tf.word_wrap=True
            if "chart" in entry and (len(bullets)>4 or any(len(b)>110 for b in bullets)):
                raise ValueError("Slide chart layout requires concise bullets")
            bullet_size=20 if len(bullets)>4 or "chart" in entry else 23
            bullet_spacing=6 if compact else 12
            if compact:bullet_size=max(14,bullet_size-2)
            if bullets:
                bullet_size=fit_slide_text("\n".join(bullets),(5.1 if "chart" in entry else 11.7)*72-24,
                    body_height*72-len(bullets)*bullet_spacing,bullet_size,minimum=14)
            for i,bullet in enumerate(bullets):
                p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
                p.text=bullet
                p.font.size=Pt(bullet_size)
                p.font.color.rgb=RGBColor.from_string(ink_hex if design else "253B4A")
                if design:p.font.name=design["font"]
                p.space_after=Pt(bullet_spacing)
            if "chart" in entry:
                categories,series,chart_title=_chart_data(entry["chart"])
                data=CategoryChartData()
                data.categories=categories
                for s in series:
                    data.add_series(s["name"],s["values"])
                chart=slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(6.0),Inches(1.8),Inches(6.6),Inches(4.85),data).chart
                chart.has_legend=len(series)>1
                if chart.has_legend:
                    chart.legend.position=XL_LEGEND_POSITION.BOTTOM
                    chart.legend.font.size=Pt(11)
                chart.has_title=bool(chart_title)
                if chart_title:
                    chart.chart_title.text_frame.text=chart_title
                for i,series_ in enumerate(chart.series):
                    series_.format.fill.solid()
                    series_.format.fill.fore_color.rgb=RGBColor.from_string(("166B72","17354A","CB823B")[i])
            footer=slide.shapes.add_textbox(Inches(.75),Inches(7.0),Inches(11.8),Inches(.3))
            p=footer.text_frame.paragraphs[0]
            p.text=str(len(deck.slides))
            p.font.size=Pt(10)
            p.font.color.rgb=RGBColor.from_string("64748B")
            expected_elements.append(_slide_elements(slide,entry.get("elements",[]),deck.slide_width,deck.slide_height,compact=compact,region=(.72,4.0 if bullets else 1.8,5.1 if "chart" in entry else 11.7,2.65 if bullets else 4.85) if reflow else None))
        deck.save(out)
        checked=Presentation(BytesIO(out.getvalue()))
        if len(checked.slides)!=len(slides) or sum(s.has_chart for sl in checked.slides for s in sl.shapes)!=sum("chart" in s for s in slides):
            raise ValueError("PPTX readback failed")
        for slide,expected in zip(checked.slides,expected_elements):
            _verify_slide_elements(slide,expected)
    data=out.getvalue()
    if len(data)>10*1024*1024:
        raise ValueError("Generated artifact exceeds limit")
    if kind!="pdf":
        with zipfile.ZipFile(BytesIO(data)) as archive:
            if archive.testzip() is not None:
                raise ValueError("Corrupt document container")
    return data


def validate_generated_format(name, mime, data):
    """Bound container validation; never execute or extract archive members."""
    suffix = name.rsplit(".",1)[-1].lower()
    kind = next((k for k,v in MIME.items() if mime==v), None)
    if suffix in MIME or kind:
        if suffix != kind:
            raise ValueError("Document filename and MIME mismatch")
        if kind=="pdf":
            if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
                raise ValueError("Invalid PDF header or trailer")
            return
        required={"xlsx":"xl/workbook.xml","docx":"word/document.xml","pptx":"ppt/presentation.xml"}[kind]
        with zipfile.ZipFile(BytesIO(data)) as archive:
            members=archive.infolist()
            names={m.filename for m in members}
            if len(members)>5000 or len(names)!=len(members) or sum(m.file_size for m in members)>64*1024*1024:
                raise ValueError("Document container exceeds bounds")
            if not {"[Content_Types].xml",required} <= names or archive.testzip() is not None:
                raise ValueError("Invalid document container")


def verify_workbook_fixture(data, first_value):
    """Read only bounded generated workbook fixtures; no formula evaluation."""
    validate_generated_format("fixture.xlsx", MIME["xlsx"], data)
    with zipfile.ZipFile(BytesIO(data)) as archive:
        members=archive.infolist()
        if len(members)>128 or sum(m.file_size for m in members)>2*1024*1024:
            raise ValueError("Workbook fixture exceeds parser bounds")
        for member in members:
            if member.filename.startswith("xl/externalLinks/") or "vbaProject" in member.filename:
                raise ValueError("External or macro workbook not allowed")
            if member.filename.endswith((".xml",".rels")):
                raw=archive.read(member)
                if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                    raise ValueError("XML declarations not allowed")
    from openpyxl import load_workbook
    book=load_workbook(BytesIO(data),read_only=True,data_only=False,keep_links=False)
    try:
        if "Data" not in book.sheetnames:
            return False
        ws=book["Data"]
        cells=[r[0] for r in ws.iter_rows(min_row=1,max_row=3,min_col=1,max_col=1)]
        return (len(cells)==3 and type(cells[0].value) is int and cells[0].value==first_value
                and type(cells[1].value) is int and cells[1].value==first_value+1
                and cells[2].data_type=="f" and cells[2].value=="=SUM(A1:A2)")
    finally:
        book.close()


def monthly_workbook_evidence(book):
    """Conservative evidence for consecutive populated month axes, not model accuracy."""
    from datetime import date
    def period(cell, numeric):
        v=cell.value
        if isinstance(v,date):
            return ("calendar",v.year*12+v.month)
        if isinstance(v,str):
            m=re.fullmatch(r"(?:month\s*|m\s*)(\d{1,3})",v.strip(),re.I)
            if m: return ("ordinal",int(m.group(1)))
            m=re.fullmatch(r"(\d{4})[-/](0?[1-9]|1[0-2])",v.strip())
            if m: return ("calendar",int(m.group(1))*12+int(m.group(2)))
        if numeric and type(v) is int and 1<=v<=500:
            return ("ordinal",v)
        return None
    populated=formula_periods=0
    for ws in book.worksheets:
        if ws.max_row>500 or ws.max_column>500:
            raise ValueError("Workbook evidence exceeds bounded dimensions")
        grid=list(ws.iter_rows())
        for axis in (grid,list(zip(*grid))):
            if not axis: continue
            for j in range(min(8,len(axis[0]))):
                last=None; run=frun=0; numeric=False
                for line in axis:
                    cell=line[j]
                    if isinstance(cell.value,str) and cell.value.strip().lower() in ("month","months","period","month number"):
                        numeric=True
                    p=period(cell,numeric)
                    values=[c for k,c in enumerate(line) if k!=j]
                    filled=any(c.data_type=="f" or type(c.value) in (int,float) for c in values)
                    formula=any(c.data_type=="f" for c in values)
                    if p is None or not filled:
                        last=None; run=frun=0; continue
                    contiguous=last is not None and p[0]==last[0] and p[1]==last[1]+1
                    run=run+1 if contiguous else 1
                    frun=(frun+1 if contiguous else 1) if formula else 0
                    populated=max(populated,run); formula_periods=max(formula_periods,frun)
                    last=p
    return {"populated_months":populated,"monthly_formula_periods":formula_periods}


def assumption_sensitivity_evidence(book,baseline=None):
    """Recalculate a bounded perturbation of identifiable editable model inputs.

    The evidence describes observed dependency behavior, not economic validity.
    Inputs and formula values are never included in the public quality receipt.
    """
    from .workspace_local_formula import evaluate_workbook
    if len(book.worksheets)>20 or sum(w.max_row*w.max_column for w in book.worksheets)>100000:
        return {"assumptions_tested":0,"assumptions_affecting_formulas":0,"assumption_sensitivity_verified":False}
    tested=responsive=0
    try:
        baseline=baseline if baseline is not None else evaluate_workbook(book,{},return_values=True)
    except (ValueError,ArithmeticError,RecursionError):
        return {"assumptions_tested":0,"assumptions_affecting_formulas":0,"assumption_sensitivity_verified":False}
    candidates=[]
    for ws in book.worksheets:
        if len(candidates)>=4: break
        # Explicit assumptions/inputs/drivers sheets. Don't perturb month axes,
        # formula outputs, unrelated historical data or strings.
        if not re.search(r"\b(?:assumptions?|inputs?|drivers?|parameters?)\b",ws.title.replace("_"," "),re.I):
            continue
        for row in ws.iter_rows(max_row=min(ws.max_row,60),max_col=min(ws.max_column,12)):
            for j,cell in enumerate(row):
                if len(candidates)>=4: break
                if j==0 or cell.data_type=="f" or type(cell.value) not in (float,int) or not math.isfinite(cell.value):
                    continue
                label=row[j-1].value
                if isinstance(label,str) and label.strip() and not re.fullmatch(r"(?:month|period|year|m)\s*\d*",label.strip(),re.I):
                    candidates.append((ws,cell))
            if len(candidates)>=4: break
    for ws,cell in candidates:
        old=cell.value
        delta=(max(abs(old)*0.05,0.01) if "%" in cell.number_format else max(abs(old)*0.05,1))
        if not math.isfinite(old+delta):
            continue
        tested+=1
        try:
            cell.value=old+delta
            changed=evaluate_workbook(book,{},return_values=True)
            # At least one calculated output beyond the assumption sheet must
            # respond. A disconnected assumption or =0*input cannot pass.
            if any(key[0]!=ws.title and type(value) in (int,float)
                   and type(changed.get(key)) in (int,float)
                   and not math.isclose(value,changed[key],rel_tol=1e-10,abs_tol=1e-10)
                   for key,value in baseline.items()):
                responsive+=1
        except (ValueError,ArithmeticError,RecursionError):
            pass
        finally:
            cell.value=old
    return {"assumptions_tested":tested,"assumptions_affecting_formulas":responsive,
            "assumption_sensitivity_verified":responsive>0}


def financial_label_evidence(book):
    """Find formula-backed cash-flow series and explicit break-even calculations.

    Recognize common labels across horizontal and vertical layouts. No label
    alone is credited: the associated cells must contain actual formulas.
    """
    cash=0; breakeven=False
    for ws in book.worksheets:
        if ws.max_row>500 or ws.max_column>500:
            continue
        grid=list(ws.iter_rows())
        for axis in (grid,list(zip(*grid))):
            if not axis: continue
            for line in axis[:min(len(axis),500)]:
                for j,cell in enumerate(line):
                    if not isinstance(cell.value,str) or cell.data_type=="f": continue
                    label=" ".join(re.sub(r"[^a-z0-9]+"," ",cell.value.casefold()).split())
                    if re.search(r"\b(?:cash flow|cashflow|ending cash|closing cash|cash balance|net cash)\b",label):
                        # Support series to the right or below the metric heading.
                        tail=line[j+1:]
                        contiguous=longest=0
                        for value in tail:
                            contiguous=contiguous+1 if value.data_type=="f" else 0
                            longest=max(longest,contiguous)
                        cash=max(cash,longest)
                    if re.search(r"\bbreak even\b|\bbreakeven\b",label):
                        if any(value.data_type=="f" for value in line[j+1:j+5]):
                            breakeven=True
    return {"cash_flow_formula_periods":cash,"break_even_formula_present":breakeven}


def computer_workbook_evidence(data):
    """Bounded readback of generated workbooks; do not execute Office code."""
    with zipfile.ZipFile(BytesIO(data)) as archive:
        members=archive.infolist()
        if len(members)>256 or sum(m.file_size for m in members)>8*1024*1024:
            raise ValueError("Workbook inspection bounds exceeded")
        if len({m.filename for m in members})!=len(members):
            raise ValueError("Duplicate workbook members")
        for member in members:
            name=member.filename.lower()
            if any(x in name for x in ("externallinks","vbaproject","activex","embeddings","connections.xml")):
                raise ValueError("Active workbook content")
            if name.endswith((".xml",".rels")):
                raw=archive.read(member).upper()
                if b"\x00" in raw or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw or re.search(rb'TARGETMODE\s*=\s*["\x27]EXTERNAL',raw):
                    raise ValueError("Unsafe workbook XML")
    validate_generated_format("generated.xlsx",MIME["xlsx"],data)
    from openpyxl import load_workbook
    from .workspace_local_formula import evaluate_workbook
    book=load_workbook(BytesIO(data),read_only=False,keep_links=False)
    try:
        if len(book.worksheets)>20 or any(w.max_row>500 or w.max_column>500 for w in book.worksheets) or sum(w.max_row*w.max_column for w in book.worksheets)>100000:
            raise ValueError("Workbook inspection dimensions exceeded")
        count=sum(c.data_type=="f" for w in book.worksheets for row in w.iter_rows() for c in row)
        try:
            calculated=sum(evaluate_workbook(book,{}).values())
        except (ValueError,ArithmeticError,RecursionError):
            calculated=0
        return {"format":"xlsx","structural_readback":True,"semantic_verified":False,"visual_reviewed":False,
                "formulas":count,"formula_results_calculated":calculated,
                "all_formula_results_calculated":bool(count) and count==calculated,**monthly_workbook_evidence(book),
                **(assumption_sensitivity_evidence(book) if count==calculated and count else {}),**financial_label_evidence(book)}
    finally:
        book.close()


def native_quality_evidence(kind, data, spec):
    """Inspect bytes produced by this trusted native renderer, not uploads.

    Structural metrics and explicit numeric/length requirements are separate
    from subjective visual review and factual accuracy.
    """
    evidence={"format":kind,"structural_readback":True,"visual_reviewed":False,
              "semantic_verified":False}
    warnings=[]
    text=[]
    if kind=="pdf":
        from pypdf import PdfReader
        reader=PdfReader(BytesIO(data))
        evidence["pages"]=len(reader.pages)
        text=[p.extract_text() or "" for p in reader.pages]
        evidence["table_sections_requested"]=sum("table" in s for s in spec.get("sections",[]))
        if not any(t.strip() for t in text):
            warnings.append("no_extractable_text")
    elif kind=="docx":
        from docx import Document
        doc=Document(BytesIO(data))
        evidence["tables"]=len(doc.tables)
        evidence["sections"]=sum(p.style.name.startswith("Heading ") for p in doc.paragraphs)
        text=[p.text for p in doc.paragraphs]
        text.extend(cell.text for t in doc.tables for row in t.rows for cell in row.cells)
    elif kind=="pptx":
        from pptx import Presentation
        deck=Presentation(BytesIO(data))
        evidence["slides"]=len(deck.slides)
        evidence["charts"]=sum(shape.has_chart for slide in deck.slides for shape in slide.shapes)
        for slide in deck.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    text.append(shape.text)
                if (shape.left<0 or shape.top<0 or shape.left+shape.width>deck.slide_width+100
                        or shape.top+shape.height>deck.slide_height+100):
                    warnings.append("shape_outside_canvas")
        evidence["widescreen"]=abs(deck.slide_width/deck.slide_height-16/9)<.001
    elif kind=="xlsx":
        from openpyxl import load_workbook
        book=load_workbook(BytesIO(data),read_only=False,keep_links=False)
        try:
            from .workspace_local_formula import evaluate_workbook
            sheets=_workbook_sheets(spec)
            calculated=sum(evaluate_workbook(book,{name:sheet_spec.get("expected_values",{}) for name,sheet_spec in sheets}).values())
            count=confirmed=0
            for name,sheet_spec in sheets:
                ws=book[name]
                formulas={cell.coordinate for row in ws.iter_rows() for cell in row if cell.data_type=="f"}
                checked=set(sheet_spec.get("expected_values",{}))
                count+=len(formulas)
                confirmed+=len(checked & formulas)
            primary=book[_workbook_sheets(spec)[0][0]]
            evidence.update(rows=primary.max_row,columns=primary.max_column,formulas=count,
                expected_values_checked=confirmed,all_formula_values_checked=bool(count) and count==confirmed,
                formula_results_calculated=calculated,all_formula_results_calculated=bool(count) and count==calculated,
                sheets=len(book.sheetnames),charts=sum(len(ws._charts) for ws in book.worksheets))
            evidence.update(monthly_workbook_evidence(book))
            evidence.update(assumption_sensitivity_evidence(book))
            evidence.update(financial_label_evidence(book))
            if count!=confirmed:
                warnings.append("formula_values_not_all_checked")
        finally:
            book.close()
    else:
        raise ValueError("Unsupported quality inspection")
    if text:
        content="\n".join(text)
        evidence["words"]=len(re.findall(r"\b[\w][\w'-]*\b",content))
        if re.search(r"(?m)^\s*\|.+\|.+\|\s*$",content):
            warnings.append("literal_markdown_table")
        title=spec.get("title","")
        if kind in ("pdf","docx") and title and sum(t.strip()==title for t in content.splitlines())>1:
            warnings.append("duplicate_title")
    requested=spec.get("quality_requirements",{})
    metrics={"min_words":"words","min_tables":"tables","min_sections":"sections",
             "min_slides":"slides","min_charts":"charts"}
    if not isinstance(requested,dict) or set(requested)-set(metrics)-{"all_formula_values_checked"}:
        raise ValueError("Invalid quality requirements")
    missing=[]
    for criterion,metric in metrics.items():
        if criterion not in requested:
            continue
        target=requested[criterion]
        if type(target) is not int or not 1<=target<=30000 or metric not in evidence:
            raise ValueError("Invalid quality requirements")
        if evidence[metric]<target:
            missing.append(criterion)
    if "all_formula_values_checked" in requested:
        if type(requested["all_formula_values_checked"]) is not bool or kind!="xlsx":
            raise ValueError("Invalid quality requirements")
        if requested["all_formula_values_checked"] and not evidence["all_formula_values_checked"]:
            missing.append("all_formula_values_checked")
    evidence.update(warnings=sorted(set(warnings)),requirements_missing=missing)
    return evidence


def office_text_blocks(kind,data):
    """Bounded static extraction of generated Office text; no external resolution."""
    from xml.etree import ElementTree as ET
    if kind=="pdf":
        # Static local text extraction only; no file attachments or actions.
        from pypdf import PdfReader
        if len(data)>10*1024*1024:raise ValueError("PDF text bounds exceeded")
        reader=PdfReader(BytesIO(data))
        if reader.is_encrypted or not 1<=len(reader.pages)<=100:raise ValueError("PDF text bounds exceeded")
        blocks=[]
        total=0
        for page in reader.pages:
            content=page.get_contents()
            if content is not None and len(content.get_data())>2*1024*1024:
                raise ValueError("PDF text bounds exceeded")
            for line in (page.extract_text() or "").splitlines():
                if line.strip():
                    total+=len(line)
                    if total>250000 or len(blocks)>=4000:raise ValueError("PDF text bounds exceeded")
                    blocks.append(line[:4000])
        return blocks
    if kind not in ("docx","pptx"): raise ValueError("Supported document text required")
    validate_generated_format("generated."+kind,MIME[kind],data)
    blocks=[]
    with zipfile.ZipFile(BytesIO(data)) as z:
        names=z.namelist()
        targets=["word/document.xml"] if kind=="docx" else sorted(n for n in names if re.fullmatch(r"ppt/slides/slide[1-9][0-9]*\.xml",n))
        if not 1<=len(targets)<=100: raise ValueError("Office text bounds exceeded")
        total=0
        for name in targets:
            info=z.getinfo(name)
            total+=info.file_size
            if info.file_size>2*1024*1024 or total>8*1024*1024:
                raise ValueError("Office text bounds exceeded")
            raw=z.read(name)
            if b"\x00" in raw or re.search(rb"<!\s*(DOCTYPE|ENTITY)",raw,re.I):
                raise ValueError("Unsafe Office XML")
            root=ET.fromstring(raw.decode("utf-8-sig"))
            for node in root.iter():
                tag=node.tag.rsplit("}",1)[-1]
                if tag not in ("p","tr"): continue
                text=" ".join((child.text or "") for child in node.iter() if child.tag.rsplit("}",1)[-1]=="t")
                if text.strip(): blocks.append(text[:4000])
                if len(blocks)>4000: raise ValueError("Office text blocks exceeded")
    return blocks


def verify_numeric_artifact_claims(workbook_data,targets,checks):
    """Independently calculate workbook cells and compare exact labeled Office claims.

    The model may propose which claims to check; the runtime decides whether the
    stored bytes agree. This is limited numeric evidence, not comprehensive
    factual or semantic validation.
    """
    from openpyxl import load_workbook
    from openpyxl.utils.cell import coordinate_to_tuple
    from .workspace_local_formula import evaluate_workbook
    from .effect_reconciliation import digest
    if not isinstance(checks,list) or not 1<=len(checks)<=24:
        raise ValueError("Invalid claim count")
    quality=computer_workbook_evidence(workbook_data)
    if quality.get("all_formula_results_calculated") is not True:
        raise ValueError("Workbook formula calculation unconfirmed")
    book=load_workbook(BytesIO(workbook_data),read_only=False,keep_links=False)
    results=[]
    try:
        values=evaluate_workbook(book,{},return_values=True)
        target_text={ident:office_text_blocks(kind,raw) for ident,(kind,raw) in targets.items()}
        seen=set()
        for check in checks:
            if not isinstance(check,dict) or set(check)!={"target_file_id","sheet","cell","label","scale"}:
                raise ValueError("Invalid claim fields")
            fid,sheet,address,label,scale=(check[k] for k in ("target_file_id","sheet","cell","label","scale"))
            if (not all(isinstance(v,str) for v in (fid,sheet,address,label,scale))
                or fid not in target_text or sheet not in book.sheetnames
                or not re.fullmatch(r"[A-Z]{1,2}[1-9][0-9]{0,2}",address)
                or not 2<=len(label.strip())<=100 or scale not in ("number","percent","thousands","millions")):
                raise ValueError("Invalid numeric claim")
            key=digest(check)
            if key in seen: raise ValueError("Duplicate numeric claim")
            seen.add(key)
            row,col=coordinate_to_tuple(address)
            formula=(sheet,row,col) in values
            value=values.get((sheet,row,col),book[sheet][address].value)
            if type(value) not in (int,float) or not math.isfinite(value):
                results.append({"claim_id":key,"target_file_id":fid,"status":"source_not_numeric","formula_backed":formula})
                continue
            factor={"number":1,"percent":100,"thousands":0.001,"millions":0.000001}[scale]
            expected=value*factor
            # Deliberately require a numeric value immediately after the exact
            # label, optionally with punctuation/currency; no loose substring
            # matching elsewhere in the file.
            number_pattern=r"(?P<value>\(?[+-]?\s*[$€£]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?)(?![\d,.])"
            pattern=re.compile(r"(?<!\w)"+re.escape(label.strip())+r"(?!\w)\s*(?:[:=–—]\s*)?"+number_pattern+r"\s*(?P<unit>%|[kKmM])?(?!\w)",re.I)
            observed=[]
            for block in target_text[fid]:
                for match in pattern.finditer(block):
                    token=match.group("value")
                    unit=(match.group("unit") or "").lower()
                    if scale=="percent" and unit!="%": continue
                    if scale=="thousands" and unit!="k": continue
                    if scale=="millions" and unit!="m": continue
                    if scale=="number" and unit: continue
                    negative=token.strip().startswith("(")
                    raw=re.sub(r"[^0-9.+-]","",token)
                    try: actual=float(raw)*(-1 if negative else 1)
                    except ValueError: continue
                    if math.isfinite(actual): observed.append(actual)
            tolerance=0.0050000001 if scale in ("number","percent") else 0.0000050000001
            status=("missing" if not observed else "matched" if all(math.isclose(v,expected,rel_tol=1e-10,abs_tol=tolerance) for v in observed) else "mismatch")
            results.append({"claim_id":key,"target_file_id":fid,"status":status,"formula_backed":formula,
                "expected":expected,"observed":list(dict.fromkeys(observed))[:8]})
    finally:
        book.close()
    return results


def computer_document_evidence(kind,data):
    """Read structural evidence from generated Office bytes, not renderer claims."""
    if kind=="xlsx":return computer_workbook_evidence(data)
    if kind not in ("docx","pptx","pdf"):raise ValueError("Unsupported document kind")
    if kind in ("docx","pptx"):
        # Parse only bounded, static Office packages. No execution, extraction
        # to disk or network fetch. Native charts may contain embedded XLSX.
        validate_generated_format("generated."+kind,MIME[kind],data)
        with zipfile.ZipFile(BytesIO(data)) as z:
            members=z.infolist()
            if len(members)>2048 or sum(m.file_size for m in members)>40*1024*1024:
                raise ValueError("Office package bounds exceeded")
            for m in members:
                name=m.filename.lower()
                if any(part in name for part in ("vbaproject","activex","externallinks")):
                    raise ValueError("Active Office content")
                if name.endswith((".xml",".rels")):
                    if m.file_size>4*1024*1024:raise ValueError("Office XML bounds exceeded")
                    xml=z.read(m)
                    if b"\x00" in xml or re.search(rb"<!\s*(DOCTYPE|ENTITY)",xml,re.I):
                        raise ValueError("Unsafe Office XML")
    else:
        # PDF quality extraction is already supported by the native reader.
        # Refuse encrypted or oversized page inventories before text reads.
        from pypdf import PdfReader
        pdf=PdfReader(BytesIO(data))
        if pdf.is_encrypted or not 1<=len(pdf.pages)<=100:
            raise ValueError("PDF inspection bounds exceeded")
    return native_quality_evidence(kind,data,{})
