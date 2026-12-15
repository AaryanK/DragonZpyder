import hashlib
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_platform.office_visual_render import office_page_program


def execute(tmp_path,raw,kind="docx",page=1):
    name="input-00000000-0000-0000-0000-000000000001."+kind
    (tmp_path/name).write_bytes(raw)
    digest=hashlib.sha256(raw).hexdigest()
    code=office_page_program(path=name,digest=digest,page=page)
    return subprocess.run([sys.executable,"-c",code],cwd=tmp_path,capture_output=True,text=True,timeout=60)


@pytest.mark.parametrize("name,body",[
    ("word/vbaProject.bin",b"not-a-macro"),
    ("../escape.xml",b"<x/>"),
    ("word/_rels/document.xml.rels",b'<Relationships><Relationship TargetMode="External" Target="https://example.invalid"/></Relationships>'),
    ("word/styles.xml",b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x>&e;</x>'),
])
def test_reject_before_office_dispatch(tmp_path,name,body):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr("[Content_Types].xml",b"<Types/>")
        z.writestr("word/document.xml",b"<document/>")
        z.writestr(name,body)
    r=execute(tmp_path,buf.getvalue())
    assert r.returncode!=0 and not list(tmp_path.glob("office-preview-*.jpg"))


def test_path_and_digest_validation():
    with pytest.raises(ValueError):
        office_page_program(path="../secret.docx",digest="a"*64,page=1)
    with pytest.raises(ValueError):
        office_page_program(path="input-00000000-0000-0000-0000-000000000001.docx",digest="a"*64,page=0)


@pytest.mark.skipif(not shutil.which("soffice"),reason="requires LibreOffice")
@pytest.mark.parametrize("kind",["docx","pptx","xlsx"])
def test_real_native_office_raster(tmp_path,kind):
    out=io.BytesIO()
    if kind=="docx":
        from docx import Document
        doc=Document(); doc.add_heading("Professional report",0); doc.add_paragraph("Evidence and recommendations.")
        doc.save(out)
    elif kind=="pptx":
        from pptx import Presentation
        p=Presentation(); s=p.slides.add_slide(p.slide_layouts[0]); s.shapes.title.text="Architecture"
        p.save(out)
    else:
        from openpyxl import Workbook
        w=Workbook(); w.active.append(["Revenue","Cost"]); w.active.append([200,100]); w.save(out)
    raw=out.getvalue()
    r=execute(tmp_path,raw,kind)
    assert r.returncode==0,r.stderr
    info=json.loads(r.stdout)
    assert info["source_sha256"]==hashlib.sha256(raw).hexdigest()
    image=(tmp_path/info["path"]).read_bytes()
    assert image.startswith(b"\xff\xd8") and hashlib.sha256(image).hexdigest()==info["image_sha256"]
    assert info["total_pages"]>=1 and info["width"]>0


@pytest.mark.skipif(not shutil.which("soffice"),reason="requires LibreOffice")
def test_blank_slide_raster_has_advisory_not_visual_approval(tmp_path):
    from pptx import Presentation
    deck=Presentation()
    deck.slides.add_slide(deck.slide_layouts[6])
    out=io.BytesIO()
    deck.save(out)
    result=execute(tmp_path,out.getvalue(),"pptx")
    assert result.returncode==0,result.stderr
    receipt=json.loads(result.stdout)
    assert receipt["visual_verified"] is False
    assert "near_uniform_page" in receipt["raster_diagnostics"]["findings"]
