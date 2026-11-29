"""Shared, format-aware file processing procedures and isolated parser program.

Only trusted fixed code is dispatched to the already authorized task VM.
Never deserialize untrusted executable objects, execute attached scripts,
extract archives automatically or parse untrusted binary documents in the API.
"""
from __future__ import annotations

import json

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
print(json.dumps(out,ensure_ascii=True,allow_nan=False))
'''
