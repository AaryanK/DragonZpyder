"""Shared, format-aware file processing procedures and isolated parser program.

Only trusted fixed code is dispatched to the already authorized task VM.
Never deserialize untrusted executable objects, execute attached scripts,
extract archives automatically or parse untrusted binary documents in the API.
"""
from __future__ import annotations

import json
from typing import Literal

# Extension is a routing hint, not proof of format. Parsers must validate bytes.
PROFILES = {
    "pdf": ("document", "page", "Extract page text in order. Inspect page images, figures and equations with actual rendered-page review; scanned pages need OCR or vision. Preserve page citations."),
    "docx": ("document", "block", "Read paragraphs and tables in document order; inspect embedded images, footnotes, headers and tracked changes separately when relevant. Do not execute macros."),
    "xlsx": ("spreadsheet", "sheet", "Read formulas and cached values separately; preserve sheet names and cell coordinates. Recalculate only in an authorized safe engine, never execute macros or external links."),
    "pptx": ("presentation", "slide", "Read native text, table cells and charts; inspect actual rendered slides for visuals, notes and layout. Preserve slide references."),
    "png": ("visualization", "image", "Inspect image pixels via authorized vision and use metadata only for dimensions. OCR is not guaranteed."),
    "jpg": ("visualization", "image", "Inspect image pixels via authorized vision and use metadata only for dimensions. OCR is not guaranteed."),
    "jpeg": ("visualization", "image", "Inspect image pixels via authorized vision and use metadata only for dimensions. OCR is not guaranteed."),
    "webp": ("visualization", "image", "Inspect image pixels via authorized vision and use metadata only for dimensions. OCR is not guaranteed."),
    "stl": ("spatial", "manual", "Inspect supported binary STL as a bounded visualization mesh. Preserve original bytes; units and authoritative CAD geometry are not encoded. Browser preview availability is surface-specific, and engineering measurements require an appropriate verified geometry engine."),
    "zip": ("software", "member", "Inventory without extraction. Reject path traversal, symlinks and excessive expanded size before any requested extraction; never execute archive contents."),
    "parquet": ("spreadsheet", "schema", "Inspect schema and bounded row groups. Preserve types and null values; use actual Python for transformations."),
    "csv": ("spreadsheet", "text", "Read bounded source text, then use CSV parsing with dialect, encoding, header and row validation. Preserve source row numbers."),
    "json": ("software", "text", "Parse data without executing it; validate schema, types, nulls and source paths."),
    "xml": ("software", "text", "Use a parser with external entities and network disabled. Preserve element paths and namespaces."),
    "yaml": ("software", "text", "Use safe_load only, never arbitrary object construction. Preserve keys and types."),
    "yml": ("software", "text", "Use safe_load only, never arbitrary object construction. Preserve keys and types."),
    "html": ("document", "text", "Read markup as inert data. Do not execute scripts or fetch linked resources automatically."),
    "md": ("document", "text", "Preserve section headings, code blocks, links and tables."),
    "txt": ("document", "text", "Read bounded text and preserve original offsets."),
    "py": ("software", "text", "Inspect source as data; execute only when explicitly needed by the objective and authorized."),
    "svg": ("visualization", "text", "Inspect inert XML; do not execute scripts, external references or active SVG content."),
    "odt": ("document", "manual", "Use the available ODF parser in the isolated computer. Preserve text, styles, tables and images."),
    "ods": ("spreadsheet", "manual", "Use the available ODF parser in the isolated computer. Preserve sheets, formulas and data types."),
    "odp": ("presentation", "manual", "Use the available ODF parser in the isolated computer; inspect slides and visuals."),
    "mp3": ("visualization", "media", "Use authorized transcription for speech and FFmpeg for bounded metadata. Report incomplete transcription."),
    "wav": ("visualization", "media", "Use authorized transcription for speech and FFmpeg for bounded metadata. Report incomplete transcription."),
    "mp4": ("visualization", "media", "Use FFmpeg for bounded frame extraction and authorized vision/transcription when needed."),
    "tar": ("software", "manual", "Inventory archive without extraction first. Reject traversal, links and excessive expansion."),
    "gz": ("software", "manual", "Inspect compressed data only inside the isolated computer with expanded-size limits."),
}

ISOLATED_FORMATS = frozenset(k for k,v in PROFILES.items() if v[1] in {"page","block","sheet","slide","image","member","schema"})


def file_profile(filename):
    kind=filename.rsplit(".",1)[-1].casefold() if "." in filename else ""
    skill,unit,guide=PROFILES.get(kind,("software","unknown","Identify the actual format safely in the isolated computer; report unavailable parsers rather than guessing."))
    return {"format_hint":kind,"skill":skill,"unit":unit,"processing_guidance":guide,
            "bounded_inspection":kind in ISOLATED_FORMATS}


def inspection_program(*, path, kind, unit, offset, digest):
    """Construct a fixed parser invocation; arguments are data, not code."""
    if kind not in ISOLATED_FORMATS or type(unit) is not int or not 1<=unit<=1000000 or type(offset) is not int or not 0<=offset<=10000000:
        raise ValueError("Invalid inspection location")
    import re
    if not isinstance(path,str) or not re.fullmatch(r"input-[0-9a-f-]{36}\.[a-z0-9]+",path) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise ValueError("Invalid inspection identity")
    return "ARGS="+repr((path,kind,unit,offset,digest))+"\n"+_PROGRAM


# Fixed code executes only inside the scoped VM with resource ceilings.
# Limit the JSON response below the runner output cap; long units are paginated.
_PROGRAM = r'''
import json, hashlib, os, zipfile
path,kind,unit,offset,digest=ARGS
with open(path,"rb") as f:
    if hashlib.sha256(f.read()).hexdigest()!=digest:
        raise ValueError("Input identity mismatch")
out={"format":kind,"unit":unit,"offset":offset,"limitations":[]}
def finish(text,total,label):
    if unit>total:
        raise ValueError("Unit outside file")
    text=str(text)
    out.update(unit_type=label,total_units=total,text=text[offset:offset+3000],
               next_offset=offset+3000 if offset+3000<len(text) else None)
def bounded_zip():
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>10000 or sum(x.file_size for x in infos)>100*1024*1024:
            raise ValueError("Archive expansion bound exceeded")
if kind=="pdf":
    import fitz
    with fitz.open(path) as doc:
        if not doc.is_pdf or doc.needs_pass:
            raise ValueError("PDF unavailable or encrypted")
        if unit>len(doc):raise ValueError("Page outside PDF")
        page=doc[unit-1]
        text=page.get_text(sort=True)
        out["image_count"]=len(page.get_images())
        out["limitations"].append("Text extraction does not inspect rendered figures, equations or table structure.")
        if not text.strip():
            out["limitations"].append("No extractable text on this page; render and inspect with vision or OCR.")
        finish(text,len(doc),"page")
elif kind=="docx":
    bounded_zip()
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc=Document(path)
    blocks=[x for x in doc.element.body if x.tag.rsplit("}",1)[-1] in ("p","tbl")]
    if unit>len(blocks):raise ValueError("Block outside document")
    b=blocks[unit-1]
    if b.tag.rsplit("}",1)[-1]=="p":
        p=Paragraph(b,doc)
        text=p.text
        out["style"]=p.style.name[:120]
    else:
        t=Table(b,doc)
        text="\n".join("\t".join(c.text for c in row.cells) for row in t.rows)
    out["limitations"].append("Body blocks only; inspect images, notes, headers and tracked changes separately.")
    finish(text,len(blocks),"block")
elif kind=="xlsx":
    bounded_zip()
    from openpyxl import load_workbook
    book=load_workbook(path,read_only=True,data_only=False,keep_links=False)
    cached=load_workbook(path,read_only=True,data_only=True,keep_links=False)
    try:
        if unit>len(book.sheetnames):raise ValueError("Sheet outside workbook")
        ws=book.worksheets[unit-1]; values=cached.worksheets[unit-1]
        # Offset is a cell index within the declared sheet dimensions.
        rows,cols=ws.max_row or 0,ws.max_column or 0
        if rows*cols>2000000 or cols>16384:raise ValueError("Sheet exceeds bounded scan; use targeted sandbox analysis")
        out.update(unit_type="sheet",total_units=len(book.sheetnames),sheet=ws.title[:200],rows=rows,columns=cols,cells=[])
        for idx in range(offset,min(rows*cols,offset+8)):
            r,c=divmod(idx,cols)
            cell=ws.cell(r+1,c+1); value=values.cell(r+1,c+1).value
            def short(v):
                if v is None or type(v) in (int,float,bool):return v
                return str(v)[:180]
            out["cells"].append({"row":r+1,"column":c+1,"value":short(cell.value),"cached_value":short(value) if cell.data_type=="f" else None,"formula":cell.data_type=="f"})
        out["next_offset"]=offset+8 if offset+8<rows*cols else None
        out["limitations"].append("Offset counts cells; long cell strings are clipped. Cached formula values may be missing or stale; no recalculation performed.")
    finally:
        book.close();cached.close()
elif kind=="pptx":
    bounded_zip()
    from pptx import Presentation
    deck=Presentation(path)
    if unit>len(deck.slides):raise ValueError("Slide outside presentation")
    slide=deck.slides[unit-1]
    parts=[]
    for s in slide.shapes:
        if s.has_text_frame:parts.append(s.text)
        if s.has_table:parts.extend("\t".join(c.text for c in row.cells) for row in s.table.rows)
        if s.has_chart:parts.append("[Native chart: inspect chart data separately]")
    out["limitations"].append("Native text and tables only; inspect rendered slide, chart data, grouped shapes and notes separately.")
    finish("\n".join(parts),len(deck.slides),"slide")
elif kind in ("png","jpg","jpeg","webp"):
    from PIL import Image
    with Image.open(path) as im:
        out.update(unit_type="image",total_units=1,width=im.width,height=im.height,image_format=im.format,mode=im.mode,next_offset=None)
    if unit!=1 or offset!=0:raise ValueError("Image metadata has one unit")
    out["limitations"].append("Metadata only; use actual image inspection for visual content.")
elif kind=="zip":
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>10000:raise ValueError("Too many archive members")
        if unit>len(infos):raise ValueError("Member outside archive")
        member=infos[unit-1]
        out.update(unit_type="member",total_units=len(infos),member=member.filename[:500],size=member.file_size,compressed_size=member.compress_size,next_offset=None)
        out["limitations"].append("Inventory only. No member extracted or executed.")
elif kind=="parquet":
    import pyarrow.parquet as pq
    p=pq.ParquetFile(path)
    out.update(row_groups=p.num_row_groups,rows=p.metadata.num_rows)
    out["limitations"].append("Schema only; inspect bounded row groups with separate authorized analysis.")
    finish(str(p.schema),1,"schema")
print(json.dumps(out,ensure_ascii=False,allow_nan=False))
'''


def pdf_page_program(*, path, digest, page, ocr=False, offset=0):
    """Fixed source-bound rendering/OCR program; no model-generated command."""
    import re
    if not isinstance(path,str) or not re.fullmatch(r"input-[0-9a-f-]{36}\.pdf",path) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise ValueError("Invalid PDF identity")
    if type(page) is not int or not 1<=page<=1000000 or type(ocr) is not bool or type(offset) is not int or not 0<=offset<=10000000:
        raise ValueError("Invalid PDF page")
    return "ARGS="+repr((path,digest,page,ocr,offset))+"\n"+_PDF_PAGE_PROGRAM


_PDF_PAGE_PROGRAM=r'''
import hashlib, json, math, os, shutil, subprocess
import fitz
path,digest,page,ocr,offset=ARGS
with open(path,"rb") as f:
    if hashlib.sha256(f.read()).hexdigest()!=digest:
        raise ValueError("Input identity mismatch")
with fitz.open(path) as doc:
    if not doc.is_pdf or doc.needs_pass or page>len(doc):
        raise ValueError("PDF page unavailable")
    p=doc[page-1]
    w,h=p.rect.width,p.rect.height
    if not math.isfinite(w) or not math.isfinite(h) or min(w,h)<=0:
        raise ValueError("Invalid PDF page dimensions")
    scale=min(3.0,2200/max(w,h))
    pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
    if pix.width*pix.height>5_000_000:
        raise ValueError("Rendered page exceeds pixel bound")
    output="preview-"+digest[:24]+"-"+str(page)+".jpg"
    from collections import Counter
    samples=pix.samples
    stride=max(1,(pix.width*pix.height)//50000)
    colors=Counter((samples[i]>>4,samples[i+1]>>4,samples[i+2]>>4) for i in range(0,len(samples),3*stride))
    dominant=max(colors.values())/sum(colors.values())
    raw=pix.tobytes("jpeg",jpg_quality=85)
    if not 16<=len(raw)<=3*1024*1024:
        raise ValueError("Rendered page exceeds image bound")
    with open(output,"wb") as f:f.write(raw)
    out={"page":page,"total_pages":len(doc),"source_sha256":digest,"path":output,
         "image_sha256":hashlib.sha256(raw).hexdigest(),"width":pix.width,"height":pix.height,
         "renderer_profile":hashlib.sha256(("pdf-page-v2:"+fitz.VersionBind).encode()).hexdigest(),
         "raster_diagnostics":{"dominant_color_fraction":round(dominant,6),"findings":["near_uniform_page"] if dominant>=.999 else []},
         "ocr_status":"not_requested","limitations":["Raster rendering does not by itself verify text, equations or table values."]}
if ocr:
    executable=shutil.which("tesseract")
    if not executable:
        out["ocr_status"]="unavailable"
    else:
        result=subprocess.run([executable,output,"stdout","-l","eng"],capture_output=True,timeout=18,check=False)
        if result.returncode!=0:
            out["ocr_status"]="failed"
        else:
            text=result.stdout.decode("utf-8","replace")
            out.update(ocr_status="extracted" if text.strip() else "no_text",
                       text=text[offset:offset+3000],offset=offset,
                       next_offset=offset+3000 if offset+3000<len(text) else None)
    out["limitations"].append("OCR is English-language and may misread equations, tables, handwriting or low-resolution scans. Check against the image.")
print(json.dumps(out,ensure_ascii=False,allow_nan=False))
'''


_FORMAT_PROCEDURES={
    "document":{
        "read":"Determine page/block coverage. Read native text and tables with source locations. For PDF scans or figures, render selected pages and use OCR/vision. Keep uncertain symbols and values explicit.",
        "transform":"Extract a canonical evidence table with source page/block references. Preserve quotes, figures and citations; use isolated libraries for merging, redaction or conversion and inspect the resulting document.",
        "generate":"Plan audience and hierarchy, write a complete structured narrative, use real tables and figures, render actual pages, inspect layout, and compare claims against the source.",
        "verify":"Check source coverage, numerical consistency, requested sections, actual readable pages, tables, typography, and verified file receipt.",
    },
    "spreadsheet":{
        "read":"Inventory sheet names, ranges, cell types, formulas, cached values and units. Use bounded range extraction or a real dataframe for larger inputs; never treat stale caches as calculated results.",
        "transform":"Preserve original inputs, normalize units/types, retain missing-value semantics, and record cleaning assumptions. Use one canonical dataset for all generated outputs.",
        "generate":"Build separate inputs/calculations/outputs where useful; use real formulas, formats, charts and independently calculated targets. Prefer editable worksheets and no external links.",
        "verify":"Check formula references, recomputed values, totals, row counts, missing values and cross-file consistency. Recalculate with an available safe engine or explicitly report that caches are unverified.",
    },
    "presentation":{
        "read":"Read slide text, tables, chart data and notes; inspect visual content on rendered slides and preserve slide numbers.",
        "transform":"Retain evidence and meaning while reorganizing into slide-specific objectives. Preserve editable elements where possible.",
        "generate":"Build a cohesive 16:9 design system, clear titles, readable chart labels, concise evidence and native editable visual objects. Render representative slides before delivery.",
        "verify":"Check slide count, sources, figures, layout bounds, text overflow and actual slide appearance; report unreviewed slides.",
    },
    "visualization":{
        "read":"Inspect image pixels via authorized vision, not merely metadata. For media, use appropriate transcription or frame extraction with explicit coverage.",
        "transform":"Use safe image/data processing, preserve source identity and units, and avoid hidden unsupported alterations.",
        "generate":"Choose chart or visual type by objective; use correct scales, labels, contrast and readable composition. Generate actual image/media bytes.",
        "verify":"Check dimensions, file format, image readability, data mapping, and requested output receipt.",
    },
    "software":{
        "read":"Treat code, structured data and archive members as untrusted content. Inspect safe schemas and archive inventory before execution or extraction.",
        "transform":"Use safe parsers and isolated code for conversion, validation and reproducible transformations. Preserve schema and original provenance.",
        "generate":"Create valid, maintainable outputs with tests, clear interfaces and deterministic execution where appropriate.",
        "verify":"Run actual parsers/tests in the authorized environment, verify expected results and file receipts, and report unavailable formats or execution limits.",
    },
}


def file_skill_tool():
    """Progressive, task-specific format procedures; no new authority."""
    from langchain_core.tools import tool, ToolException
    @tool
    def load_file_skill(format_hint: str, operation: str) -> dict:
        """Load reviewed file-specific read, transform, generate or verify procedures. Pass a file extension such as pdf or xlsx, not a path."""
        if not isinstance(format_hint,str) or not 1<=len(format_hint)<=16 or not format_hint.isascii() or not format_hint.isalnum() or operation not in {"read","transform","generate","verify"}:
            raise ToolException("Unknown file skill or operation")
        profile=file_profile("file."+format_hint)
        return {"processing":profile,"operation":operation,"procedure":_FORMAT_PROCEDURES[profile["skill"]][operation]}
    load_file_skill.handle_tool_error=True
    return load_file_skill


# Reviewed procedural knowledge; selection never adds execution authority.
_AUTHORING_SKILLS = {
    "document": "Plan audience, purpose, sections and evidence. Use native headings and real tables via sections with heading, paragraphs, and rectangular table rows, not Markdown pipes embedded in paragraphs. For structured native Google Docs, each section can use paragraphs, list_items (flat single-line items), list_style (bullet or numbered), and page_break_before. Use the exact raw authorized editor request path or local authoring for richer tables/diagrams; do not misrepresent plain text as a native table. Avoid duplicated titles, invented sources or dates. For complex layout, use installed python-docx/ReportLab or another available authoring library inside the authorized VM; inspect generated pages and revise if needed. Match requested depth and preserve uncertainty.",
    "spreadsheet": "Use one canonical dataset, actual numeric cells, local formulas, explicit number formats, readable columns and a clear header. Pass expected_values for each important formula against independently computed numeric targets and number_formats for column units. In structured native Google Sheets, optional per-sheet filter=true, freeze_columns (integer), and column_widths (zero-based string column keys to pixel widths, 50–600) improve real-world usability. Check totals and formula dependencies. Recalculate in an available isolated spreadsheet engine when possible. Do not confuse stored formula syntax with correct results.",
    "presentation": "Use widescreen unless requested otherwise. Give each slide a distinct purpose, concise evidence, visual hierarchy and charts where useful. Use native slide objects and optional chart with categories and named numeric series; maintain typography, margins and consistency. For structured native Google Slides, use elements instead of cards for editable custom body arrangements; each has text, x, y, width, height in points and optional font_size, bold, kind (text or card). Use the 720×405 page safe bounds, avoid overlap, and leave room for the title and subtitle. Use more capable authorized local/remote tooling for images, charts and complex diagrams. Render every slide in the authorized isolated computer if a renderer is available; inspect for overflow, clipping and unreadable type. For generated or selected PDF/DOCX/XLSX/PPTX, use computer_review_render with file_id and expected source SHA256; repair=true permits one bounded content-preserving repair of native same-run output. It reviews actual pages, re-renders candidates and publishes only a qualified new version. Existing grant limits bound coverage to four pages, or two per version for automatic repair; do not claim full review for partial coverage. For long documents, continue_review=true accumulates up to 100 pages across authorized runs; combine with repair=true to stage and review a content-preserving candidate before final publication. Select the original and keep the exact criteria on continuation. For individual pages use computer_render_office_page or computer_read_pdf_page followed by image-hash-bound computer_review_render. Review the final version after any repair. Office compatibility rendering is not Google provider rendering.",
    "visualization": "Select the chart based on the question and actual data. Use the authorized computer for real Python plotting when requested. Verify axis units, scales, legend, labels and the actual output image; publish it separately. Never substitute QuickJS or a textual description for required Python execution.",
    "verification": "Check required files, integrity, native structure, numerical claims, cross-file consistency and rendered appearance separately. Use deterministic assertions for numerical correctness. Report unverified quality dimensions and missing outputs. Use the source-bound document mode of computer_review_render when available; separate structural, calculation, semantic and visual evidence. Use the repaired file ID only when its publication is verified. Preserve the original and report incomplete review or unsupported repair. Repair bounded defects without replaying uncertain external actions.",
    "software": "Implement runnable, maintainable code, clear usage instructions, inputs and validation. Use actual authorized execution and tests where requested. Report exact execution evidence rather than inferring success from generated source.",
}


def authoring_skill_tool():
    """Progressive disclosure of fixed reviewed procedures, without tool grants."""
    from langchain_core.tools import tool, ToolException
    @tool
    def load_authoring_skill(skill: Literal["document","spreadsheet","presentation","visualization","verification","software"]) -> str:
        """Load concise reviewed instructions for one authoring or verification skill."""
        if skill not in _AUTHORING_SKILLS:
            raise ToolException("Unknown authoring skill")
        from .document_templates import describe
        return _AUTHORING_SKILLS[skill]+describe(skill)
    load_authoring_skill.handle_tool_error=True
    return load_authoring_skill

