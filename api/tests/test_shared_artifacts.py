import base64
from io import BytesIO
import os

import pytest
from fastapi import HTTPException

from agent_platform import artifacts
from agent_platform.artifact_formats import render_document


def test_cipher_requires_explicit_gate_and_valid_key(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED",raising=False)
    with pytest.raises(HTTPException) as error:
        artifacts.cipher()
    assert error.value.status_code==503
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(os.urandom(32)).decode())
    enc=artifacts.cipher()
    nonce=os.urandom(12)
    raw=b"Private uploaded data"
    sealed=enc.encrypt(nonce,raw,b"owner-A")
    assert raw not in sealed and enc.decrypt(nonce,sealed,b"owner-A")==raw
    with pytest.raises(Exception):
        enc.decrypt(nonce,sealed,b"owner-B")


@pytest.mark.parametrize("value",["../bad","a/b","a\\b","a\r\nheader",".","..","\u202e.exe"])
def test_reject_unsafe_names(value):
    with pytest.raises(HTTPException):
        artifacts.filename(value)


def test_real_office_and_pdf_output():
    from pypdf import PdfReader
    from docx import Document
    from openpyxl import load_workbook
    from pptx import Presentation
    spec={"title":"Test report","paragraphs":["Evidence and results"]}
    pdf=render_document("pdf",spec)
    assert pdf.startswith(b"%PDF") and "Evidence" in PdfReader(BytesIO(pdf)).pages[0].extract_text()
    assert Document(BytesIO(render_document("docx",spec))).paragraphs[1].text=="Evidence and results"
    sheet=load_workbook(BytesIO(render_document("xlsx",{"rows":[["name","value"],["=1+1",4]]})))
    assert sheet.active["A2"].data_type=="s" and sheet.active["B2"].value==4
    deck=Presentation(BytesIO(render_document("pptx",{"slides":[{"title":"Evidence","bullets":["Verified output"]}]})))
    assert len(deck.slides)==1 and deck.slides[0].shapes.title.text=="Evidence"


def test_s3_object_store_uses_conditional_put_bounded_read_and_private_keys():
    import asyncio
    from uuid import uuid4
    from agent_platform.artifact_object_store import S3ArtifactStore,object_key
    fid=uuid4()
    key=object_key("sensitive-owner",fid)
    assert "sensitive-owner" not in key
    assert key!=object_key("other-owner",fid)
    class S3:
        objects={}
        def put_object(self,**args):
            assert args["Bucket"]=="private-artifacts"
            assert args["IfNoneMatch"]=="*" and "ACL" not in args
            self.objects[args["Key"]]=args["Body"]
        def get_object(self,**args):
            data=self.objects[args["Key"]]
            return {"ContentLength":len(data),"Body":BytesIO(data)}
        def delete_object(self,**args):
            self.objects.pop(args["Key"],None)
    async def run():
        s=S3ArtifactStore(S3(),"private-artifacts")
        data=b"x"*32
        await s.put_new(key,data)
        assert await s.read(key,32)==data
        with pytest.raises(ValueError):
            await s.read(key,31)
        await s.delete(key)
    asyncio.run(run())


def test_workbook_formula_fixture_and_mislabeled_binary():
    from agent_platform.artifact_formats import MIME, validate_generated_format, verify_workbook_fixture
    raw=render_document("xlsx",{"rows":[[17],[18]],"formulas":{"A3":"=SUM(A1:A2)"}})
    assert verify_workbook_fixture(raw,17) is True
    assert verify_workbook_fixture(raw,18) is False
    with pytest.raises(ValueError):
        render_document("xlsx",{"rows":[[1]],"formulas":{"A2":"=WEBSERVICE(\"https://example.com\")"}})
    with pytest.raises(Exception):
        validate_generated_format("fixture.xlsx",MIME["xlsx"],b"not a spreadsheet")


def test_typed_spreadsheet_tool_schema_exposes_rows_and_formula_mapping():
    from agent_platform.artifacts import native_tools
    from uuid import uuid4
    tools=native_tools(lambda:None,owner="test-owner",allowed_ids=[],run_id=uuid4())
    spreadsheet=next(t for t in tools if t.name=="create_spreadsheet_artifact")
    schema=spreadsheet.args_schema.model_json_schema()
    assert {"name","rows","formulas"}<=set(schema["properties"])
    assert schema["properties"]["rows"]["type"]=="array"
    raw=render_document("xlsx",{"rows":[[5],[6]],"formulas":{"A3":"=SUM(A1:A2)"}})
    from agent_platform.artifact_formats import verify_workbook_fixture
    assert verify_workbook_fixture(raw,5)
    wrong=render_document("xlsx",{"rows":[["5"],["6"]],"formulas":{"A3":"=SUM(A1:A2)"}})
    assert not verify_workbook_fixture(wrong,5)


def test_production_small_file_count_limit_keeps_byte_budget(monkeypatch):
    from agent_platform.artifacts import storage_limits
    monkeypatch.delenv("DRAGONZPYDER_ARTIFACT_ADMIN_OWNER_ID",raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    assert storage_limits(owner="regular-owner")== (1000,1024**3)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","staging")
    assert storage_limits(owner="regular-owner")== (100,1024**3)


def test_artifact_admin_quota_requires_exact_configured_owner(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    admin="00000000-0000-4000-8000-000000000001"
    other="00000000-0000-4000-8000-000000000002"
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_ADMIN_OWNER_ID",admin)
    assert artifacts.storage_limits(owner=admin)==(1000,10*1024**3)
    for owner in (other,admin+"-other","admin","",None):
        assert artifacts.storage_limits(owner=owner)==(1000,1024**3)
    for empty in ("", " "):
        monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_ADMIN_OWNER_ID",empty)
        assert artifacts.storage_limits(owner=admin)==(1000,1024**3)
        assert artifacts.storage_limits(owner="")== (1000,1024**3)


@pytest.mark.parametrize("is_admin,limit",[(False,1024**3),(True,10*1024**3)])
def test_artifact_quota_usage_and_capacity_share_owner_entitlement(monkeypatch,is_admin,limit):
    import asyncio
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME","production")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_ADMIN_OWNER_ID","admin-subject")
    owner="admin-subject" if is_admin else "regular-subject"
    class DB:
        files=1
        used=limit-1
        async def fetchrow(self,sql,subject):
            assert subject==owner
            assert "owner_id=$1" in sql and "storage_state<>'deleted'" in sql
            return {"files":self.files,"bytes":self.used}
    async def run():
        db=DB()
        usage=await artifacts.storage_usage(db,owner=owner)
        assert usage=={"files":1,"bytes":limit-1,"file_limit":1000,"byte_limit":limit}
        assert await artifacts.require_capacity(db,owner=owner,size=1)==usage
        with pytest.raises(HTTPException) as excess:
            await artifacts.require_capacity(db,owner=owner,size=2)
        assert excess.value.status_code==429
        db.files=1000
        db.used=1
        with pytest.raises(HTTPException) as count:
            await artifacts.require_capacity(db,owner=owner,size=1)
        assert count.value.status_code==429
    asyncio.run(run())


def test_editor_source_is_encrypted_and_bound_to_file_owner_and_digest(monkeypatch):
    from uuid import uuid4
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(os.urandom(32)).decode())
    fid=uuid4()
    spec={"title":"Private report","paragraphs":["Private text"]}
    sealed=artifacts.seal_editor_source("owner-A",fid,"a"*64,"docx",spec)
    assert b"Private text" not in sealed
    assert artifacts.open_editor_source("owner-A",fid,"a"*64,sealed)=={"kind":"docx","specification":spec}
    for owner,file_id,digest in [("owner-B",fid,"a"*64),("owner-A",uuid4(),"a"*64),("owner-A",fid,"b"*64)]:
        with pytest.raises(Exception):
            artifacts.open_editor_source(owner,file_id,digest,sealed)


@pytest.mark.parametrize("kind,spec",[
    ("pdf",{"title":"Edited","paragraphs":["New report"]}),
    ("docx",{"title":"Edited","paragraphs":["New report"]}),
    ("xlsx",{"rows":[[4],[5]],"formulas":{"A3":"=SUM(A1:A2)"}}),
    ("pptx",{"title":"Edited","slides":[{"title":"New slide","bullets":["Updated"]}]})
])
def test_revision_renderer_produces_real_supported_format(kind,spec):
    from agent_platform.artifact_formats import MIME,validate_generated_format
    raw=render_document(kind,spec)
    validate_generated_format("edited."+kind,MIME[kind],raw)
    assert len(raw)>100


def test_pdf_unicode_typography_and_long_document_blocks():
    from pathlib import Path
    from pypdf import PdfReader
    from agent_platform.artifact_formats import PdfGlyphUnsupported
    if not Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").is_file():
        pytest.skip("DejaVu installed in the API container")
    text = "Prime Minister\u202fBalen\u2011Shah — Nepal"
    data = render_document("pdf", {"title":"Report","paragraphs":[text,"word "*3500]})
    extracted = PdfReader(BytesIO(data)).pages[0].extract_text()
    # ReportLab may normalize whitespace while preserving visible typography.
    assert "Balen\u2011Shah" in extracted and "Nepal" in extracted
    with pytest.raises(PdfGlyphUnsupported):
        render_document("pdf", {"paragraphs":["\U0010ffff"]})


def test_local_arithmetic_formulas_and_indirect_cycles():
    from openpyxl import load_workbook
    data = render_document("xlsx", {"rows":[[120,90],[155,105]],
                          "formulas":{"C1":"=A1-B1","D1":"=C1/A1","C2":"=A2-B2",
                                      "D2":"=(A2-A1)/A1","C3":"=SUM(C1:C2)"}})
    ws = load_workbook(BytesIO(data)).active
    assert ws["D2"].value == "=(A2-A1)/A1"
    assert ws["C3"].value == "=SUM(C1:C2)"
    for formulas in ({"A1":"=B1","B1":"=A1"}, {"A1":"=A1+1"},
                     {"A1":"=WEBSERVICE(\"https://example.com\")"}, {"A1":"=ZZ1+1"},
                     {"A1":"=B1**2"}):
        with pytest.raises(ValueError):
            render_document("xlsx", {"rows":[[1,2]],"formulas":formulas})


def test_workbook_finite_decimal_and_blank_readback():
    from openpyxl import load_workbook
    from agent_platform.artifact_formats import _cell_readback_matches
    value=50000/155000
    raw=render_document("xlsx",{"rows":[["margin","note"],[value,""],[1.0,None]]})
    sheet=load_workbook(BytesIO(raw)).active
    assert _cell_readback_matches(sheet["A2"].value,value)
    assert _cell_readback_matches(sheet["B2"].value,"")
    assert not _cell_readback_matches(1,True)
    assert not _cell_readback_matches("12",12)
    assert not _cell_readback_matches(0.4,value)


def test_renderer_repair_cap_is_per_filename(monkeypatch):
    import asyncio
    from uuid import uuid4
    from langchain_core.tools import ToolException
    from agent_platform.artifact_formats import _render_document_once as original
    from agent_platform import artifact_formats
    calls=[]
    def render(kind,spec):
        calls.append(kind)
        return original(kind,spec)
    monkeypatch.setattr(artifact_formats,"_render_document_once",render)
    tools=artifacts.native_tools(lambda:None,owner="test-owner",allowed_ids=[],run_id=uuid4())
    document=next(t for t in tools if t.name=="create_document_artifact")
    specification={"rows":[[0,0]],"formulas":{"A1":"=B1","B1":"=A1"}}
    async def run():
        for _ in range(2):
            with pytest.raises(ToolException,match="Circular spreadsheet formula"):
                await document.coroutine(name="one.xlsx",kind="xlsx",specification=specification)
        with pytest.raises(ToolException,match="ARTIFACT_REPAIR_EXHAUSTED"):
            await document.coroutine(name="one.xlsx",kind="xlsx",specification=specification)
        with pytest.raises(ToolException,match="Circular spreadsheet formula"):
            await document.coroutine(name="other.xlsx",kind="xlsx",specification=specification)
    asyncio.run(run())
    assert calls==["xlsx","xlsx","xlsx"]


def test_structured_reports_and_native_chart():
    from pypdf import PdfReader
    from docx import Document
    from pptx import Presentation
    report={"title":"Quarterly review","sections":[{"heading":"Financial results","paragraphs":["Revenue increased."],"table":[["Metric","Value"],["Revenue","120"]]}]}
    doc=Document(BytesIO(render_document("docx",report)))
    assert doc.tables[0].cell(1,0).text=="Revenue"
    assert any(p.style.name=="Heading 1" and p.text=="Financial results" for p in doc.paragraphs)
    pdf=PdfReader(BytesIO(render_document("pdf",report)))
    content=" ".join(p.extract_text() for p in pdf.pages)
    assert all(v in content for v in ("Quarterly review","Financial results","Revenue","120"))
    pptx=Presentation(BytesIO(render_document("pptx",{"slides":[{"title":"Performance","bullets":["Revenue doubled"],"chart":{"categories":["Q1","Q2"],"series":[{"name":"Revenue","values":[10,20]}]}}]})))
    assert abs(pptx.slide_width/pptx.slide_height-16/9)<.001
    assert any(shape.has_chart for shape in pptx.slides[0].shapes)


def test_workbook_expected_values_and_number_formats():
    from openpyxl import load_workbook
    spec={"rows":[["Revenue","Expenses","Profit"],[120,90,None],[155,105,None]],
          "formulas":{"C2":"=A2-B2","C3":"=A3-B3","C4":"=SUM(C2:C3)"},
          "expected_values":{"C2":30,"C3":50,"C4":80},
          "number_formats":{"A":"currency","C":"currency"}}
    ws=load_workbook(BytesIO(render_document("xlsx",spec))).active
    assert ws["C4"].value=="=SUM(C2:C3)"
    assert "$" in ws["C2"].number_format and ws.column_dimensions["A"].width>=12
    with pytest.raises(ValueError,match="Expected formula value mismatch"):
        render_document("xlsx",{**spec,"expected_values":{"C2":50}})


def test_native_quality_metrics_and_explicit_length():
    from agent_platform.artifact_formats import native_quality_evidence
    spec={"title":"Review","paragraphs":["Short report."],"quality_requirements":{"min_words":100}}
    evidence=native_quality_evidence("pdf",render_document("pdf",spec),spec)
    assert evidence["requirements_missing"]==["min_words"]
    assert not evidence["visual_reviewed"] and not evidence["semantic_verified"]
    spec={"title":"Report","sections":[{"heading":"Results","table":[["Metric","Value"],["Profit","30"]]}],
          "quality_requirements":{"min_tables":1,"min_sections":1}}
    evidence=native_quality_evidence("docx",render_document("docx",spec),spec)
    assert evidence["tables"]==1 and evidence["requirements_missing"]==[]
    spec={"rows":[[1],[2]],"formulas":{"A3":"=SUM(A1:A2)"},"quality_requirements":{"all_formula_values_checked":True}}
    assert native_quality_evidence("xlsx",render_document("xlsx",spec),spec)["requirements_missing"]==["all_formula_values_checked"]


def test_format_profiles_and_isolated_inspection_program(tmp_path,monkeypatch,capsys):
    import hashlib,json
    from agent_platform.file_skills import file_profile,inspection_program
    from uuid import uuid4
    path="input-"+str(uuid4())+".docx"
    data=render_document("docx",{"title":"Source","sections":[{"heading":"Results","table":[["Metric","Value"],["Profit","30"]]}]})
    (tmp_path/path).write_bytes(data)
    monkeypatch.chdir(tmp_path)
    digest=hashlib.sha256(data).hexdigest()
    exec(inspection_program(path=path,kind="docx",unit=3,offset=0,digest=digest),{})
    observed=json.loads(capsys.readouterr().out)
    assert observed["unit_type"]=="block" and "Profit" in observed["text"]
    assert "30" in observed["text"] and observed["next_offset"] is None
    assert file_profile("study.PDF")["bounded_inspection"]
    assert file_profile("data.csv")["unit"]=="text"
    assert not file_profile("unknown.bin")["bounded_inspection"]
    with pytest.raises(ValueError):
        inspection_program(path="../../evil.pdf",kind="pdf",unit=1,offset=0,digest=digest)
    with pytest.raises(ValueError,match="Input identity mismatch"):
        exec(inspection_program(path=path,kind="docx",unit=1,offset=0,digest="0"*64),{})


def test_isolated_workbook_inspection_preserves_formula_and_coordinates(tmp_path,monkeypatch,capsys):
    import hashlib,json
    from uuid import uuid4
    from agent_platform.file_skills import inspection_program
    name="input-"+str(uuid4())+".xlsx"
    data=render_document("xlsx",{"rows":[[120,90,None]],"formulas":{"C1":"=A1-B1"}})
    (tmp_path/name).write_bytes(data)
    monkeypatch.chdir(tmp_path)
    exec(inspection_program(path=name,kind="xlsx",unit=1,offset=0,digest=hashlib.sha256(data).hexdigest()),{})
    cells=json.loads(capsys.readouterr().out)["cells"]
    assert cells[2]=={"row":1,"column":3,"value":"=A1-B1","cached_value":None,"formula":True}


def test_format_specific_file_skill_and_pdf_program_validation():
    from agent_platform.file_skills import file_skill_tool,pdf_page_program
    from uuid import uuid4
    tool=file_skill_tool()
    assert "source coverage" in tool.invoke({"format_hint":"pdf","operation":"verify"})["procedure"].lower()
    assert "formula" in tool.invoke({"format_hint":"xlsx","operation":"read"})["procedure"].lower()
    path="input-"+str(uuid4())+".pdf"
    code=pdf_page_program(path=path,digest="a"*64,page=1,ocr=True)
    compile(code,"<fixed-pdf-renderer>","exec")
    with pytest.raises(ValueError):
        pdf_page_program(path="../bad.pdf",digest="a"*64,page=1)
    with pytest.raises(ValueError):
        pdf_page_program(path=path,digest="a"*64,page=0)


def test_pdf_page_preview_when_pymupdf_available(tmp_path,monkeypatch,capsys):
    pytest.importorskip("fitz")
    import hashlib,json
    from uuid import uuid4
    from agent_platform.file_skills import pdf_page_program
    name="input-"+str(uuid4())+".pdf"
    data=render_document("pdf",{"title":"Source","paragraphs":["Example text."]})
    (tmp_path/name).write_bytes(data)
    monkeypatch.chdir(tmp_path)
    digest=hashlib.sha256(data).hexdigest()
    exec(pdf_page_program(path=name,digest=digest,page=1),{})
    preview=json.loads(capsys.readouterr().out)
    assert preview["page"]==1 and preview["source_sha256"]==digest
    raw=(tmp_path/preview["path"]).read_bytes()
    assert raw.startswith(b"\xff\xd8\xff") and hashlib.sha256(raw).hexdigest()==preview["image_sha256"]
    assert preview["ocr_status"]=="not_requested"


@pytest.mark.parametrize("kind,spec",[
    ("docx",{"title":"Original","paragraphs":["Body text"]}),
    ("pptx",{"title":"Original","slides":[{"title":"Slide title","bullets":["Body text"]}]}),
    ("xlsx",{"title":"Original","rows":[["Name",10],["Other",20]]}),
])
def test_imported_office_package_edit_preserves_other_parts(kind,spec):
    from zipfile import ZipFile
    from agent_platform.office_package_editor import inspect_office,edit_office
    original=render_document(kind,spec)
    fields=inspect_office(original,kind)["package_fields"]
    field=next(f for f in fields if f["value"] in ("Body text","Name"))
    changed=edit_office(original,kind,{field["id"]:"=1+1"})
    after={f["id"]:f["value"] for f in inspect_office(changed,kind)["package_fields"]}
    assert after[field["id"]]=="=1+1"
    with ZipFile(BytesIO(original)) as a,ZipFile(BytesIO(changed)) as b:
        assert a.namelist()==b.namelist()
        exceptions={field["id"].rsplit(":",1)[0],"xl/workbook.xml"}
        assert all(a.read(n)==b.read(n) for n in a.namelist() if n not in exceptions)
    if kind=="xlsx":
        from openpyxl import load_workbook
        cell=load_workbook(BytesIO(changed)).active["A1"]
        assert cell.value=="=1+1" and cell.data_type=="s"
    with pytest.raises(ValueError):
        edit_office(original,kind,{"not-an-editable-field":"x"})


def test_office_rejects_active_and_oversized_parts():
    from zipfile import ZipFile
    from agent_platform.office_package_editor import inspect_office
    out=BytesIO()
    with ZipFile(out,"w") as z:
        z.writestr("[Content_Types].xml","<Types/>")
        z.writestr("word/document.xml","<document/>")
        z.writestr("word/vbaProject.bin",b"active")
    with pytest.raises(ValueError):
        inspect_office(out.getvalue(),"docx")

def test_pptx_printer_settings_exception_does_not_allow_other_binary_parts():
    from zipfile import ZipFile
    from agent_platform.office_package_editor import inspect_office
    original=render_document("pptx",{"title":"Original","slides":[{"title":"Slide","bullets":["Body"]}]})
    with ZipFile(BytesIO(original)) as z:
        printer=next(n for n in z.namelist() if n.startswith("ppt/printerSettings/") and n.endswith(".bin"))
        assert printer
    assert inspect_office(original,"pptx")["package_fields"]
    for extra in ("ppt/embeddings/object1.bin","ppt/arbitrary.bin","ppt/vbaProject.bin"):
        out=BytesIO()
        with ZipFile(BytesIO(original)) as src,ZipFile(out,"w") as dest:
            for name in src.namelist():
                dest.writestr(name,src.read(name))
            dest.writestr(extra,b"unsupported")
        with pytest.raises(ValueError):
            inspect_office(out.getvalue(),"pptx")
    out=BytesIO()
    with ZipFile(BytesIO(original)) as src,ZipFile(out,"w") as dest:
        for name in src.namelist():
            data=src.read(name)
            if name=="[Content_Types].xml":
                data=data.replace(b"application/vnd.openxmlformats-officedocument.presentationml.printerSettings",b"application/octet-stream")
            dest.writestr(name,data)
    with pytest.raises(ValueError,match="Unsupported binary Office part type"):
        inspect_office(out.getvalue(),"pptx")

def test_native_workbook_range_functions_and_dependency_validation():
    from openpyxl import load_workbook
    spec={"rows":[[2],[4],["text"],[None],[False]],"formulas":{
        "B1":"=AVERAGE(A1:A5)","B2":"=MIN(A1:A5)","B3":"=MAX(A1:A5)",
        "B4":"=COUNT(A1:A5)","B5":"=SUM(B1:B4)"},
        "expected_values":{"B1":3,"B2":2,"B3":4,"B4":2,"B5":11}}
    data=render_document("xlsx",spec)
    sheet=load_workbook(BytesIO(data)).active
    for ref,formula in spec["formulas"].items():
        assert sheet[ref].value==formula and sheet[ref].data_type=="f"
    for formula in ("=AVERAGE(B1:B2)","=MAX(A5:A1)","=COUNT(A1:ZZ500)",
                    "=WEBSERVICE(A1)"):
        with pytest.raises(ValueError):
            render_document("xlsx",{"rows":[[2]],"formulas":{"B1":formula}})
    with pytest.raises(ValueError,match="Formula calculation failed"):
        render_document("xlsx",{"rows":[["text"]],"formulas":{"B1":"=AVERAGE(A1:A2)"},
                                "expected_values":{"B1":0}})



def test_native_workbook_multisheet_and_charts():
    from openpyxl import load_workbook
    from openpyxl.chart import BarChart,LineChart
    chart={"type":"bar","title":"Sales","category_column":1,"value_columns":[2],"end_row":3}
    spec={"rows":[["Month","Sales"],["Jan",10],["Feb",20]],"charts":[chart],
          "sheets":[{"name":"Totals","rows":[["Type","Value"],["A",3],["B",4]],"formulas":{"B4":"=SUM(B2:B3)"},"expected_values":{"B4":7},
                     "charts":[{**chart,"type":"line","title":"Totals"}]}]}
    book=load_workbook(BytesIO(render_document("xlsx",spec)))
    assert book.sheetnames==["Data","Totals"]
    assert book["Data"]["B3"].value==20
    assert book["Totals"]["B4"].value=="=SUM(B2:B3)"
    assert isinstance(book["Data"]._charts[0],BarChart)
    assert isinstance(book["Totals"]._charts[0],LineChart)
    assert "Data" in book["Data"]._charts[0].series[0].val.numRef.f
    assert "Totals" in book["Totals"]._charts[0].series[0].val.numRef.f
    with pytest.raises(ValueError,match="sheet name"):
        render_document("xlsx",{**spec,"sheets":[{"name":"data","rows":[[1]]}]})
    with pytest.raises(ValueError,match="workbook chart"):
        render_document("xlsx",{**spec,"charts":[{**chart,"value_columns":[1]}]})
    with pytest.raises(ValueError):
        render_document("xlsx",{**spec,"sheets":[{"name":"Other","rows":[[1]],"formulas":{"A1":"=Missing!B2"}}]})


def test_word_native_rich_runs_and_inline_image_readback():
    from docx import Document
    from PIL import Image
    raw=BytesIO()
    Image.new("RGB",(8,8),(12,34,56)).save(raw,format="PNG")
    image={"format":"PNG","data_base64":base64.b64encode(raw.getvalue()).decode(),"width":2,"alt":"Example"}
    run={"text":"Formatted text","bold":True,"italic":True,"underline":True,"size":18,"color":"#123456"}
    spec={"title":"Report","rich_paragraphs":[{"alignment":"center","runs":[run]}],"images":[image]}
    doc=Document(BytesIO(render_document("docx",spec)))
    rich=next(p for p in doc.paragraphs if p.text=="Formatted text")
    assert rich.runs[0].bold and rich.runs[0].italic and rich.runs[0].underline
    assert rich.runs[0].font.size.pt==18 and str(rich.runs[0].font.color.rgb)=="123456"
    assert len(doc.inline_shapes)==1 and doc.inline_shapes[0]._inline.docPr.get("descr")=="Example"
    with pytest.raises(ValueError,match="Word image"):
        render_document("docx",{**spec,"images":[{**image,"data_base64":"not an image"}]})
    with pytest.raises(ValueError,match="Word run"):
        render_document("docx",{**spec,"rich_paragraphs":[{"alignment":"center","runs":[{**run,"size":200}]}]})


def test_native_slide_elements_and_blank_layout_readback():
    from pptx import Presentation
    from pptx.util import Inches
    element={"type":"rectangle","text":"Custom text","x":1,"y":2,"w":3,"h":1,"fill":"#D9E9ED","color":"#17354A","size":18,"bold":True}
    spec={"title":"Composition","slides":[{"title":"Canvas","layout":"blank","elements":[element]},
          {"title":"Standard","bullets":["Body"],"elements":[{**element,"type":"ellipse","text":"Circle"}]}]}
    deck=Presentation(BytesIO(render_document("pptx",spec)))
    assert len(deck.slides)==2
    shape=next(x for x in deck.slides[0].shapes if x.name=="DZ authored element 1")
    assert (shape.left,shape.top,shape.width,shape.height)==tuple(Inches(n) for n in (1,2,3,1))
    assert shape.text=="Custom text"
    assert shape.text_frame.paragraphs[0].font.bold
    assert str(shape.fill.fore_color.rgb)=="D9E9ED"
    with pytest.raises(ValueError,match="slide element position"):
        render_document("pptx",{"slides":[{"title":"Outside","elements":[{**element,"x":13}]}]})
    with pytest.raises(ValueError,match="slide layout"):
        render_document("pptx",{"slides":[{"title":"Invalid","layout":"blank","bullets":["Hidden content"]}]})


def test_builtin_template_profiles_and_native_docx_layout():
    from agent_platform.document_templates import catalog,profile
    from agent_platform.artifact_formats import render_document
    from docx import Document
    from io import BytesIO
    assert len(catalog())>=9
    report=Document(BytesIO(render_document("docx",{"template_id":"executive_report","title":"Decision report",
        "sections":[{"heading":"Findings","paragraphs":["Evidence"],"table":[["Metric","Value"],["Cost","10"]]}]})))
    assert report.core_properties.subject=="Executive report"
    assert len(report.tables)==1 and report.sections[0].different_first_page_header_footer
    assert "PAGE" in report.sections[0].footer._element.xml
    assert report.styles["Title"].font.size.pt==30
    with pytest.raises(ValueError):
        profile("docx","../private/template")
    with pytest.raises(ValueError):
        profile("xlsx","technical_whitepaper")


def test_template_native_workspace_style_and_card_grid():
    from agent_platform.workspace_authoring import compile_authoring
    doc=compile_authoring("docs",{"template_id":"technical_whitepaper","title":"Architecture",
        "sections":[{"heading":"System","paragraphs":["Body"]}]})
    assert "updateDocumentStyle" in doc["requests"][0]
    assert any("updateTextStyle" in r for r in doc["requests"])
    slide=compile_authoring("slides",{"template_id":"technical_deck","slides":[{"title":"Architecture",
        "cards":[{"heading":str(i),"body":"System component"} for i in range(4)]}]})
    cards=[r["createShape"] for r in slide["requests"] if "createShape" in r and "_card_" in r["createShape"]["objectId"]]
    assert len(cards)==4
    assert cards[0]["elementProperties"]["transform"]["translateY"]<cards[2]["elementProperties"]["transform"]["translateY"]


def test_downloadable_sections_lists_and_page_breaks():
    from docx import Document
    from pypdf import PdfReader
    spec={"title":"Work plan","sections":[
        {"heading":"Overview","paragraphs":["Scope"]},
        {"heading":"Actions","level":2,"page_break_before":True,
         "list_style":"numbered","list_items":["Prepare evidence","Review findings"]},
        {"heading":"Notes","level":3,"list_items":["Retain original"]}]}
    doc=Document(BytesIO(render_document("docx",spec)))
    by_text={p.text:p for p in doc.paragraphs}
    assert by_text["Actions"].style.name=="Heading 2"
    assert by_text["Actions"].paragraph_format.page_break_before is True
    assert by_text["Prepare evidence"].style.name=="List Number"
    assert by_text["Retain original"].style.name=="List Bullet"
    pdf=PdfReader(BytesIO(render_document("pdf",spec)))
    assert len(pdf.pages)>=2
    assert "Prepare evidence" in pdf.pages[1].extract_text()
    with pytest.raises(ValueError):
        render_document("docx",{"sections":[{"heading":"Bad","list_items":["A"],"level":9}]})


def test_primary_worksheet_name_and_quality_readback():
    from openpyxl import load_workbook
    from agent_platform.artifact_formats import native_quality_evidence
    spec={"sheet_name":"Inventory","rows":[["Product","Quantity"],["A",3]],
        "sheets":[{"name":"Notes","rows":[["Note"],["Sample"]]}]}
    raw=render_document("xlsx",spec)
    book=load_workbook(BytesIO(raw))
    try:
        assert book.sheetnames==["Inventory","Notes"]
        assert book["Inventory"]["B2"].value==3
    finally:
        book.close()
    evidence=native_quality_evidence("xlsx",raw,spec)
    assert evidence["rows"]==2 and evidence["sheets"]==2
    with pytest.raises(ValueError):
        render_document("xlsx",{**spec,"sheet_name":"notes"})


def test_local_xlsx_absolute_references_and_aggregate_oracle():
    from io import BytesIO
    from openpyxl import load_workbook
    from agent_platform.artifact_formats import render_document
    spec={"rows":[["Input","Result"],[3,None],[4,None]],
          "formulas":{"B2":"=PRODUCT($A$2:$A$3)","B3":"=$A2+A$3"},
          "expected_values":{"B2":12,"B3":7}}
    wb=load_workbook(BytesIO(render_document("xlsx",spec)))
    try:
        assert wb.active["B2"].value=="=PRODUCT($A$2:$A$3)"
        assert wb.active["B3"].value=="=$A2+A$3"
    finally:
        wb.close()


@pytest.mark.parametrize("kind",["pdf","docx","pptx","xlsx"])
def test_compact_layout_repair_preserves_native_content(kind):
    from io import BytesIO
    from agent_platform.artifact_formats import render_document,native_quality_evidence
    if kind in ("pdf","docx"):
        spec={"title":"Original evidence","sections":[{"heading":"Results",
              "paragraphs":["Revenue was 250."],"table":[["Metric","Value"],["Revenue","250"]]}]}
    elif kind=="pptx":
        spec={"slides":[{"title":"Original evidence","bullets":["Revenue was 250.","Source is preserved."]}]}
    else:
        spec={"rows":[["Metric","Value"],["Revenue",250],[None,None]],
              "formulas":{"B3":"=B2*2"},"expected_values":{"B3":500}}
    original=render_document(kind,spec)
    revised_spec={**spec,"layout_repair":"compact"}
    revised=render_document(kind,revised_spec)
    assert original!=revised
    first=native_quality_evidence(kind,original,spec)
    second=native_quality_evidence(kind,revised,revised_spec)
    assert second["requirements_missing"]==[]
    if kind=="docx":
        from docx import Document
        def read(raw):
            doc=Document(BytesIO(raw))
            return [p.text for p in doc.paragraphs],[[[c.text for c in r.cells] for r in t.rows] for t in doc.tables]
        assert read(original)==read(revised)
    elif kind=="pdf":
        from pypdf import PdfReader
        def read(raw):
            return " ".join(" ".join(p.extract_text().split()) for p in PdfReader(BytesIO(raw)).pages)
        assert read(original)==read(revised)
    elif kind=="pptx":
        from pptx import Presentation
        def read(raw):
            return [shape.text for slide in Presentation(BytesIO(raw)).slides for shape in slide.shapes if shape.has_text_frame]
        assert read(original)==read(revised)
    else:
        from openpyxl import load_workbook
        def read(raw):
            book=load_workbook(BytesIO(raw))
            try:return list(book.active.values)
            finally:book.close()
        assert read(original)==read(revised)
        assert first["expected_values_checked"]==second["expected_values_checked"]==1


def test_workbook_rejects_calculation_errors_without_declared_oracle():
    from agent_platform.artifact_formats import render_document,native_quality_evidence
    for formula in ("=1/0","=AVERAGE(A2:A3)","=A1/0"):
        with pytest.raises(ValueError,match="Formula calculation failed"):
            render_document("xlsx",{"rows":[[2]],"formulas":{"B1":formula}})
    spec={"rows":[[2],[3]],"formulas":{"A3":"=SUM(A1:A2)"}}
    evidence=native_quality_evidence("xlsx",render_document("xlsx",spec),spec)
    assert evidence["formula_results_calculated"]==1
    assert evidence["all_formula_results_calculated"] is True
    assert evidence["expected_values_checked"]==0
    assert evidence["all_formula_values_checked"] is False


def test_general_workbook_formula_compiler_and_independent_results():
    from agent_platform.artifact_formats import render_document,native_quality_evidence
    from openpyxl import load_workbook
    from io import BytesIO
    spec={"sheet_name":"Inputs","rows":[["Item","Units","Price"],["Alpha",2,10],["Beta",3,20],["Alpha",4,15]],
          "sheets":[{"name":"Model","rows":[["Metric","Result"]],
              "formulas":{"B2":"=SUMPRODUCT(Inputs!B2:B4,Inputs!C2:C4)","B3":"=SUMIF(Inputs!A2:A4,\"Alpha\",Inputs!B2:B4)",
                          "B4":"=SUMIFS(Inputs!C2:C4,Inputs!A2:A4,\"Alpha\",Inputs!B2:B4,\">2\")",
                          "B5":"=IF(B3>5,ROUND(B4/2,0),0)",
                          "B6":"=IFERROR(1/0,7)",
                          "B7":"=VLOOKUP(\"Beta\",Inputs!A2:C4,3,FALSE)",
                          "B8":"=INDEX(Inputs!C2:C4,MATCH(\"Alpha\",Inputs!A2:A4,0))",
                          "B9":"=PMT(0,12,1200)",
                          "B10":"=COUNTIF(Inputs!A2:A4,\"Al*\")",
                          "B11":"=Inputs!$B$2^2+50%",
                          "B12":"=IF(B3=6,\"OK\",\"FAIL\")"},
              "expected_values":{"B2":140,"B3":6,"B4":15,"B5":8,"B6":7,"B7":20,"B8":10,"B9":-100,"B10":2,"B11":4.5}}]}
    data=render_document("xlsx",spec)
    wb=load_workbook(BytesIO(data))
    try:
        assert wb["Model"]["B7"].value==spec["sheets"][0]["formulas"]["B7"]
        assert wb["Model"]["B12"].data_type=="f"
    finally:wb.close()
    evidence=native_quality_evidence("xlsx",data,spec)
    assert evidence["formula_results_calculated"]==11
    assert evidence["expected_values_checked"]==10


@pytest.mark.parametrize("formula",["='[other.xlsx]Data'!A1","=INDIRECT(\"A1\")","=SUM(A1:A2)+WEBSERVICE(\"https://example.invalid\")","=B2**2","=VLOOKUP(1,A1:B2,2,TRUE)"])
def test_bounded_workbook_rejects_unsupported_formula(formula):
    from agent_platform.artifact_formats import render_document
    with pytest.raises(ValueError):
        render_document("xlsx",{"rows":[[1,2],[3,4]],"formulas":{"C1":formula}})


def test_workbook_cross_sheet_cycle_and_quoted_names():
    from agent_platform.artifact_formats import render_document
    spec={"sheet_name":"Input Data","rows":[[10]],"sheets":[{"name":"Model","rows":[[None]],
          "formulas":{"A1":"='Input Data'!$A$1+2"},"expected_values":{"A1":12}}]}
    assert render_document("xlsx",spec)
    with pytest.raises(ValueError,match="Circular spreadsheet formula"):
        render_document("xlsx",{**spec,"formulas":{"A1":"=Model!A1"}})


@pytest.mark.parametrize("kind",["docx","pdf","xlsx"])
def test_wide_repair_preserves_table_content_and_formulas(kind):
    from io import BytesIO
    from agent_platform.artifact_formats import render_document,native_quality_evidence
    spec={"title":"Wide","sections":[{"heading":"Data","table":[["A","B","C"],["1","2","3"]]}]}
    if kind=="xlsx":
        spec={"rows":[["A","B","C"],[1,2,None]],"formulas":{"C2":"=SUM(A2:B2)"},"expected_values":{"C2":3}}
    revised={**spec,"layout_repair":"wide"}
    raw=render_document(kind,revised)
    assert not native_quality_evidence(kind,raw,revised)["requirements_missing"]
    if kind=="docx":
        from docx import Document
        doc=Document(BytesIO(raw))
        assert doc.sections[0].page_width>doc.sections[0].page_height
        assert [[c.text for c in row.cells] for row in doc.tables[0].rows]==spec["sections"][0]["table"]
    elif kind=="pdf":
        from pypdf import PdfReader
        page=PdfReader(BytesIO(raw)).pages[0]
        assert page.mediabox.width>page.mediabox.height
        assert "Data" in page.extract_text()
    else:
        from openpyxl import load_workbook
        wb=load_workbook(BytesIO(raw))
        assert wb.active["C2"].value=="=SUM(A2:B2)"
        assert wb.active.page_setup.orientation=="landscape"
        wb.close()


def test_slide_reflow_preserves_text_and_corrects_overlap():
    from io import BytesIO
    from pptx import Presentation
    from agent_platform.artifact_formats import render_document
    element={"type":"rectangle","text":"First","x":1,"y":2,"w":3,"h":1,
             "fill":"#FFFFFF","color":"#FFFFFF","size":20,"bold":False}
    spec={"layout_repair":"reflow","slides":[{"title":"Workflow","elements":[element,{**element,"text":"Second"}]}]}
    deck=Presentation(BytesIO(render_document("pptx",spec)))
    shapes=[s for s in deck.slides[0].shapes if s.name.startswith("DZ authored element ")]
    assert [s.text for s in shapes]==["First","Second"]
    a,b=shapes
    assert a.left+a.width<=b.left or b.left+b.width<=a.left or a.top+a.height<=b.top or b.top+b.height<=a.top
    assert str(a.text_frame.paragraphs[0].font.color.rgb)=="000000"


@pytest.mark.parametrize("formula",["=IFERROR(VLOOKUP(2,A1:B2,2,TRUE),0)","=IFERROR(MATCH(2,A1:A2,1),0)"])
def test_unsupported_lookup_cannot_be_hidden_by_iferror(formula):
    from agent_platform.artifact_formats import render_document
    with pytest.raises(ValueError,match="Approximate lookups"):
        render_document("xlsx",{"rows":[[1,2],[3,4]],"formulas":{"C1":formula}})


def test_durable_repair_stages_and_qualifies_all_candidate_pages(monkeypatch):
    import ast,asyncio,hashlib,json
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4
    from agent_platform.computer_artifacts import _durable_document_repair
    from agent_platform import workspace_document_review as review_module
    from agent_platform.artifact_formats import MIME

    source_id=uuid4()
    source_spec={"title":"Report","paragraphs":["Preserve the original content."]}
    source_data=render_document("docx",source_spec)
    source_digest=hashlib.sha256(source_data).hexdigest()
    source_info={"id":str(source_id),"filename":"report.docx","sha256":source_digest,"content_type":MIME["docx"]}
    rows={source_id:{"editor_source":b"sealed","sha256":source_digest}}
    payloads={}
    pages={}
    publications=[]
    class DB:
        async def fetchrow(self,query,owner,file_id):
            return rows.get(file_id)
    @asynccontextmanager
    async def database():
        yield DB()
    async def put(db,**kwargs):
        fid=kwargs["artifact_id"];data=kwargs["data"]
        assert fid not in rows
        digest=hashlib.sha256(data).hexdigest()
        metadata={"id":str(fid),"filename":kwargs["name"],"sha256":digest,"content_type":kwargs["mime"],"direction":"generated"}
        payloads[fid]=(metadata,data)
        rows[fid]={**metadata,"storage_state":"ready","delivery_role":"intermediate" if kwargs.get("internal_preview") else "final",
                   "parent_artifact_id":kwargs.get("review_parent"),"editor_source":None}
        publications.append(kwargs)
        return metadata
    async def get(db,*,owner,file_id):
        return payloads[file_id]
    async def save_editor(db,*,owner,info,kind,spec,parent):
        from uuid import UUID
        rows[UUID(info["id"])].update(editor_source=b"sealed",parent_artifact_id=parent)
        assert spec["paragraphs"]==source_spec["paragraphs"]
    async def load(db,*,owner,artifact_id,source,review_key):
        return list(pages.get((owner,artifact_id,source,review_key),[]))
    async def save(db,*,owner,artifact_id,source,review_key,run_id,row,receipt):
        pages.setdefault((owner,artifact_id,source,review_key),[]).append(row)
    async def execute(operation,args):
        if operation=="artifact.import":
            data=base64.b64decode(args["content_base64"])
            return {"ok":True,"path":args["path"],"size_bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        assert operation=="python.exec"
        path,digest,page=ast.literal_eval(args["code"].splitlines()[0].split("=",1)[1])
        preview={"path":"office-preview-"+digest[:24]+"-"+str(page)+".jpg","source_sha256":digest,
                 "page":page,"total_pages":5,"renderer_profile":"a"*64,"image_sha256":format(page,"064x")}
        return {"exit_code":0,"stdout":json.dumps(preview)}
    async def review(preview):
        return '{"status":"pass","issues":[]}',{"model":"vision"}
    monkeypatch.setattr(artifacts,"require_run_artifact",AsyncMock())
    monkeypatch.setattr(artifacts,"open_editor_source",lambda *args:{"kind":"docx","specification":source_spec})
    monkeypatch.setattr(artifacts,"put",put)
    monkeypatch.setattr(artifacts,"get",get)
    monkeypatch.setattr(artifacts,"save_editor_metadata",save_editor)
    monkeypatch.setattr(review_module,"load_durable_pages",load)
    monkeypatch.setattr(review_module,"save_durable_page",save)
    binding=SimpleNamespace(owner="owner",run_id=uuid4(),allowed_ids={source_id},db_factory=database,
                            run=SimpleNamespace(execute=execute))
    media=SimpleNamespace(authorize=AsyncMock())
    def run():
        binding.run_id=uuid4()
        return asyncio.run(_durable_document_repair(binding,media,fid=source_id,info=source_info,kind="docx",
            source_review_key="b"*64,issues=["clipped_text"],prompt="criteria",model="vision",
            review=review,defer_review=False))
    first=run()
    assert first["reason"]=="candidate_staged" and first["repaired_artifact"] is None
    assert len(publications)==1 and publications[0]["internal_preview"] is True
    assert publications[0]["review_parent"]==source_id
    second=run()
    assert second["status"]=="incomplete" and second["reviewed_pages"]==4
    assert len(publications)==1
    third=run()
    assert third["status"]=="repaired_visual_pass" and third["reviewed_pages"]==5
    assert len(publications)==2 and not publications[1].get("internal_preview")
    fourth=run()
    assert fourth["repaired_artifact"]["previously_published"] is True
    assert len(publications)==2


def test_workspace_specification_uses_existing_state_and_rejects_ambiguous_json():
    from agent_platform.artifacts import workspace_document_spec
    state={"files":{"/workspace/draft.json":{"content":["{","\"title\":\"Report\"","}"]},
                    "/workspace/duplicate.json":{"content":['{"title":"A","title":"B"}']}}}
    assert workspace_document_spec(state,"/workspace/draft.json")=={"title":"Report"}
    for path in ("/tmp/draft.json","/workspace/../draft.json","/workspace/missing.json","/workspace/duplicate.json"):
        with pytest.raises(ValueError): workspace_document_spec(state,path)


def test_real_36_month_workbook_recalculates_multiple_dependent_columns():
    from openpyxl import load_workbook
    from agent_platform.workspace_local_formula import evaluate_workbook
    from agent_platform.artifact_formats import native_quality_evidence
    spec={"sheet_name":"Model","rows":[["Month","Units","Price","Revenue","Cost","Profit","Cash"]],
          "formulas":{},"expected_values":{}}
    for month in range(1,37):
        row=month+1
        spec["rows"].append([month,10,5,None,None,None,None])
        spec["formulas"].update({f"D{row}":f"=B{row}*C{row}",f"E{row}":f"=B{row}*2",
                                 f"F{row}":f"=D{row}-E{row}",f"G{row}":f"=SUM(F2:F{row})"})
    spec["expected_values"]={"G37":1080}
    raw=render_document("xlsx",spec)
    evidence=native_quality_evidence("xlsx",raw,spec)
    assert evidence["formulas"]==144 and evidence["monthly_formula_periods"]==36
    assert evidence["all_formula_results_calculated"]
    book=load_workbook(BytesIO(raw))
    try:
        book["Model"]["C2"]=6
        assert evaluate_workbook(book,{"Model":{"D2":60,"F2":40,"G37":1090}})=={"Model":144}
    finally: book.close()


def test_financial_evidence_rejects_disconnected_assumptions_and_label_only_cashflow():
    from openpyxl import Workbook
    from agent_platform.artifact_formats import assumption_sensitivity_evidence,financial_label_evidence
    book=Workbook()
    assumptions=book.active
    assumptions.title="Assumptions"
    assumptions.append(["Price",10])
    model=book.create_sheet("Forecast")
    model.append(["Month","Cash flow","Break-even"])
    for i in range(1,37):
        model.append([i,10,None])
    model["C2"]="=1"
    assert not assumption_sensitivity_evidence(book)["assumption_sensitivity_verified"]
    assert financial_label_evidence(book)["cash_flow_formula_periods"]==0
    for i in range(2,38):
        model[f"B{i}"]="=Assumptions!B1*2"
    result=assumption_sensitivity_evidence(book)
    assert result["assumption_sensitivity_verified"] and result["assumptions_tested"]==1
    assert assumptions["B1"].value==10
    evidence=financial_label_evidence(book)
    assert evidence["cash_flow_formula_periods"]==36
    assert evidence["break_even_formula_present"]
    for i in range(2,38):
        model[f"B{i}"]="=Assumptions!B1*0"
    assert not assumption_sensitivity_evidence(book)["assumption_sensitivity_verified"]
    book.close()


def test_numeric_claims_read_actual_office_bytes_and_recalculate():
    from agent_platform.artifact_formats import verify_numeric_artifact_claims
    workbook=render_document("xlsx",{"sheet_name":"Model","rows":[["Metric","Amount"],["Revenue",10],["Cost",4],["Profit",None]],
        "formulas":{"B4":"=B2-B3"}})
    good=render_document("docx",{"title":"Plan","paragraphs":["Profit: $6.00"]})
    wrong=render_document("pptx",{"slides":[{"title":"Forecast","bullets":["Profit: $8.00"]}]})
    checks=[{"target_file_id":ident,"sheet":"Model","cell":"B4","label":"Profit","scale":"number"} for ident in ("doc","deck")]
    result=verify_numeric_artifact_claims(workbook,{"doc":("docx",good),"deck":("pptx",wrong)},checks)
    assert [x["status"] for x in result]==["matched","mismatch"]
    assert all(x["formula_backed"] for x in result)
    assert result[1]["expected"]==6 and result[1]["observed"]==[8]


def test_computer_generated_document_structural_evidence_reads_real_bytes():
    from agent_platform.artifact_formats import computer_document_evidence
    raw=render_document("pptx",{"slides":[{"title":"Forecast","bullets":["Revenue"]},{"title":"Risk","bullets":["Costs"]}]})
    assert computer_document_evidence("pptx",raw)["slides"]==2
    doc=render_document("docx",{"title":"Report","paragraphs":["Measured result."]})
    assert computer_document_evidence("docx",doc)["structural_readback"]
    assert not computer_document_evidence("docx",doc)["visual_reviewed"]


def test_interactive_scenario_obligation_requires_linked_outputs_and_guidance():
    import json
    from agent_platform.execution_contract import interactive_scenario_evidence
    prompt="Build an interactive workspace with editable assumptions, financial projections and recommendations."
    widget={"version":7,"type":"scientific_view","title":"Plan","columns":2,
        "controls":[{"id":"price","label":"Price","min":1,"max":20,"step":1,"initial":10,"unit":"USD"}],
        "panels":[{"kind":"value","title":"Revenue","expr":["mul","price",10],"unit":"USD"},
                  {"kind":"plot","title":"Forecast","xLabel":"Month","yLabel":"Revenue","domain":[1,36],"range":None,
                   "series":[{"label":"Revenue","color":"blue","expr":["mul","price","x"]}]},
                  {"kind":"decision","title":"Guidance","cases":[{"when":["gt","price",12],"text":"Review retention"}],"otherwise":"Test pricing"}]}
    def answer():return "\x60\x60\x60dz-ui\n"+json.dumps(widget)+"\n\x60\x60\x60"
    assert interactive_scenario_evidence(prompt,"A dashboard is ready.")["required"]
    assert not interactive_scenario_evidence(prompt,"A dashboard is ready.")["observed"]
    assert interactive_scenario_evidence(prompt,answer())=={"required":True,"observed":True,"browser_verified":False}
    widget["panels"][2]["cases"][0]["when"]=1
    assert not interactive_scenario_evidence(prompt,answer())["observed"]
    assert not interactive_scenario_evidence("Explain a forecast","")["required"]


def test_native_exact_named_file_intent_and_read_scope(monkeypatch):
    from contextlib import asynccontextmanager
    from uuid import uuid4
    from agent_platform import artifacts
    from agent_platform.platform_capabilities import file_content_intent,personal_file_content_bindings,platform_tool
    import asyncio
    assert file_content_intent("Please read my file named notes.txt")==("read","notes.txt")
    assert file_content_intent('edit "Q4 report.csv"')==("edit","Q4 report.csv")
    assert file_content_intent("Open the monthly_budget.html file I just made so I can edit it here.")==("open","monthly_budget.html")
    assert file_content_intent("Can you open the budget.csv I just created in another chat?")==("open","budget.csv")
    for prompt in ["read all my files","read ../notes.txt","open secret.bin","read Google Drive:/notes.txt","read notes.txt and send it"]:
        assert file_content_intent(prompt) is None
    async def run():
        uid=uuid4()
        class DB:
            async def fetch(self,query,owner,name):
                assert owner=="owner-a" and name=="notes.txt"
                return [{"id":uid,"filename":name,"content_type":"text/plain","byte_count":5,"editable_source":False}]
        @asynccontextmanager
        async def db():yield DB()
        async def get(db,*,owner,file_id):
            assert owner=="owner-a" and file_id==uid
            return {"id":str(uid),"filename":"notes.txt","size":5,"sha256":"a"*64,"direction":"upload"},b"hello"
        monkeypatch.setattr(artifacts,"get",get)
        async def auth(changing):assert changing is False
        receipts=[]
        tool=platform_tool(personal_file_content_bindings(owner="owner-a",db_factory=db,authorize=auth,
            intent=file_content_intent("read notes.txt"),receipts=receipts,request_id=uuid4(),web_surface=True),authorize=auth)
        result=await tool.ainvoke({"operation":"invoke","capability":"personal.files.open","arguments":{}})
        assert result["text"]=="hello" and receipts[0]["file"]["id"]==str(uid)
        assert "hello" not in str(receipts)
        assert "Invalid native" in str(await tool.ainvoke({"operation":"invoke","capability":"personal.files.open","arguments":{"name":"other.txt"}}))
    asyncio.run(run())
