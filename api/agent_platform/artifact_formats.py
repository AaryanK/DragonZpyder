"""Structured, bounded document generation; never evaluate user code."""
from io import BytesIO
import json
import zipfile
import re
import ast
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


_CELL = re.compile(r"[A-Z]{1,2}[1-9][0-9]{0,2}\Z")


def _formula_dependencies(address, formula):
    """Validate local Excel expressions without executing or evaluating them."""
    from openpyxl.utils.cell import coordinate_to_tuple

    def coordinate(ref):
        if not isinstance(ref, str) or not _CELL.fullmatch(ref):
            raise ValueError("Invalid local spreadsheet reference")
        row, col = coordinate_to_tuple(ref)
        if row > 500 or col > 40:
            raise ValueError("Formula outside spreadsheet bounds")
        return row, col

    target = coordinate(address)
    if not isinstance(formula, str) or len(formula) > 256 or not formula.startswith("="):
        raise ValueError("Invalid formula")
    summed = re.fullmatch(r"=SUM\(([A-Z]{1,2}[1-9][0-9]{0,2}):([A-Z]{1,2}[1-9][0-9]{0,2})\)", formula)
    if summed:
        (r1, c1), (r2, c2) = [coordinate(ref) for ref in summed.groups()]
        if r1 > r2 or c1 > c2:
            raise ValueError("Invalid SUM range")
        deps = {(r, c) for r in range(r1, r2+1) for c in range(c1, c2+1)}
    else:
        expr = formula[1:]
        if not re.fullmatch(r"[A-Z0-9 .()+*/-]+", expr):
            raise ValueError("Only local SUM or arithmetic formulas supported")
        try:
            tree = ast.parse(expr.strip(), mode="eval")
        except (SyntaxError, ValueError, RecursionError):
            raise ValueError("Invalid arithmetic formula") from None
        deps = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                deps.add(coordinate(node.id))
            elif isinstance(node, ast.Constant):
                if type(node.value) not in (int, float) or not math.isfinite(node.value):
                    raise ValueError("Invalid numeric formula literal")
            elif not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Load,
                                       ast.Add, ast.Sub, ast.Mult, ast.Div, ast.UAdd, ast.USub)):
                raise ValueError("Unsupported arithmetic formula")
    if target in deps:
        raise ValueError("Circular spreadsheet formula")
    return target, deps


def _validate_formulas(formulas):
    graph = dict(_formula_dependencies(address, formula) for address, formula in formulas.items())
    active, done = set(), set()

    def visit(cell):
        if cell in active:
            raise ValueError("Circular spreadsheet formula")
        if cell in done:
            return
        active.add(cell)
        for dep in graph[cell]:
            if dep in graph:
                visit(dep)
        active.remove(cell)
        done.add(cell)

    for cell in graph:
        visit(cell)


def _cell_readback_matches(actual, expected):
    # Excel serializes numeric values to finite decimal precision. Treat
    # equivalent rounded finite floats and blank cells as such; preserve exact
    # comparison for text, booleans and integers.
    if type(expected) is float:
        return type(actual) in (float,int) and math.isfinite(expected) and math.isfinite(actual) and math.isclose(actual,expected,rel_tol=1e-14,abs_tol=0.0)
    if expected is None or (type(expected) is str and expected==""):
        return actual is None or actual==""
    return type(actual) is type(expected) and actual==expected


def render_document(kind: str, spec: dict) -> bytes:
    if kind not in MIME or not isinstance(spec,dict):
        raise ValueError("Unsupported document type or invalid specification")
    if len(json.dumps(spec,ensure_ascii=False).encode())>100_000:
        raise ValueError("Document specification exceeds 100 KB")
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
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from xml.sax.saxutils import escape
        from pypdf import PdfReader
        style=getSampleStyleSheet()
        paragraphs=strings(spec.get("paragraphs",[]),100,30_000)
        font = _pdf_font()
        _check_pdf_glyphs(font, [title,*paragraphs])
        style["Title"].fontName = style["BodyText"].fontName = _PDF_FONT
        story=[Paragraph(escape(title),style["Title"])]
        for paragraph in paragraphs:
            story.extend([Paragraph(escape(paragraph).replace("\n","<br/>"),style["BodyText"]),Spacer(1,8)])
        SimpleDocTemplate(out,title=title).build(story)
        if not len(PdfReader(BytesIO(out.getvalue())).pages):
            raise ValueError("PDF readback failed")
    elif kind=="docx":
        from docx import Document
        doc=Document()
        doc.add_heading(title,0)
        for paragraph in strings(spec.get("paragraphs",[]),100,30_000):
            doc.add_paragraph(paragraph)
        doc.save(out)
        if not Document(BytesIO(out.getvalue())).paragraphs:
            raise ValueError("DOCX readback failed")
    elif kind=="xlsx":
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Font, PatternFill
        rows=spec.get("rows",[])
        if not isinstance(rows,list) or not rows or len(rows)>500:
            raise ValueError("Expected 1-500 spreadsheet rows")
        formulas=spec.get("formulas",{})
        if not isinstance(formulas,dict) or len(formulas)>100:
            raise ValueError("Invalid explicit formulas")
        book=Workbook()
        ws=book.active
        ws.title="Data"
        for i,row in enumerate(rows,1):
            if not isinstance(row,list) or len(row)>40:
                raise ValueError("Invalid spreadsheet row")
            for j,value in enumerate(row,1):
                if value is not None and type(value) not in (str,int,float,bool):
                    raise ValueError("Invalid spreadsheet value")
                if isinstance(value,str) and len(value)>3000:
                    raise ValueError("Cell exceeds length limit")
                cell=ws.cell(i,j,value)
                # Treat all strings as literal data, not spreadsheet formulas.
                if isinstance(value,str):
                    cell.data_type="s"
                if i==1:
                    cell.font=Font(bold=True,color="FFFFFF")
                    cell.fill=PatternFill("solid",fgColor="263746")
        # Only bounded local SUM ranges and arithmetic; strings remain literal.
        # Validate all dependencies before inserting any formula.
        _validate_formulas(formulas)
        for address,formula in formulas.items():
            ws[address]=formula
        ws.freeze_panes="A2"
        book.save(out)
        readback=load_workbook(BytesIO(out.getvalue()),read_only=True)
        try:
            if "Data" not in readback.sheetnames:
                raise ValueError("XLSX readback failed")
            from openpyxl.utils import get_column_letter
            actual = {(get_column_letter(j)+str(i)):cell for i,row in enumerate(readback["Data"].iter_rows(),1) for j,cell in enumerate(row,1)}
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
        finally:
            readback.close()
    else:
        from pptx import Presentation
        from pptx.util import Pt
        slides=spec.get("slides",[])
        if not isinstance(slides,list) or not 1<=len(slides)<=30:
            raise ValueError("Expected 1-30 slides")
        deck=Presentation()
        deck.core_properties.title=title
        for entry in slides:
            if not isinstance(entry,dict) or not isinstance(entry.get("title"),str) or len(entry["title"])>100:
                raise ValueError("Invalid slide title")
            bullets=strings(entry.get("bullets",[]),6)
            if any(len(b)>180 for b in bullets):
                raise ValueError("Slide bullet too long")
            slide=deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text=entry["title"]
            tf=slide.placeholders[1].text_frame
            tf.clear()
            for i,bullet in enumerate(bullets):
                p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
                p.text=bullet
                p.font.size=Pt(22)
        deck.save(out)
        if len(Presentation(BytesIO(out.getvalue())).slides)!=len(slides):
            raise ValueError("PPTX readback failed")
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
