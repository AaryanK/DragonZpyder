"""Source-bound Office rasterization in the existing network-isolated task VM.

The API constructs fixed code; it never parses untrusted office packages or
launches LibreOffice itself. Render admission rejects active/external content.
Conversion is a bounded compatibility operation, not a provider-native export.
"""
from __future__ import annotations
import re

def office_page_program(*,path,digest,page):
    if not isinstance(path,str) or not re.fullmatch(r"input-[0-9a-f-]{36}\.(docx|xlsx|pptx)",path):
        raise ValueError("Invalid Office source path")
    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
        raise ValueError("Invalid Office source digest")
    if type(page) is not int or not 1<=page<=100:
        raise ValueError("Invalid Office page")
    return "ARGS="+repr((path,digest,page))+"\n"+_PROGRAM

_PROGRAM=r'''
import hashlib, io, json, math, os, pathlib, re, resource, shutil, stat, subprocess, tempfile, zipfile
from xml.etree import ElementTree as ET
path,digest,page=ARGS
kind=path.rsplit(".",1)[-1]
with open(path,"rb") as f:
    raw=f.read(10*1024*1024+1)
if not 1<=len(raw)<=10*1024*1024 or hashlib.sha256(raw).hexdigest()!=digest:
    raise ValueError("Source integrity or byte limit")

def audit(data,kind,depth=0,budget=None):
    if budget is None:budget=[40*1024*1024]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        names=[x.filename for x in infos]
        if len(infos)>2048 or len(set(names))!=len(names):
            raise ValueError("Archive entry bound or duplicate")
        required={"docx":"word/document.xml","xlsx":"xl/workbook.xml","pptx":"ppt/presentation.xml"}[kind]
        if not {"[Content_Types].xml",required}<=set(names):
            raise ValueError("Invalid Office package")
        budget[0]-=sum(x.file_size for x in infos)
        if budget[0]<0:raise ValueError("Archive expansion limit")
        for entry in infos:
            name=entry.filename
            low=name.lower()
            if (not name or name.startswith("/") or "\\" in name or "\x00" in name or
                    ".." in name.split("/") or entry.flag_bits&1 or entry.compress_type not in (0,8) or
                    entry.file_size>16*1024*1024 or stat.S_ISLNK(entry.external_attr>>16)):
                raise ValueError("Unsafe archive member")
            if re.search(r"(^|/)(activex|externallinks|customui|_xmlsignatures)(/|$)|vbaproject|vbadata",low):
                raise ValueError("Active or linked Office content")
            if "/embeddings/" in low:
                # Native charts may have a plain embedded spreadsheet, but
                # no OLE, nested archive chains, scripts or arbitrary binaries.
                if depth or kind!="pptx" or not low.endswith(".xlsx"):
                    raise ValueError("Unsupported embedded content")
                audit(z.read(entry),"xlsx",depth+1,budget)
                continue
            if low.endswith(".bin") and not (kind=="pptx" and re.fullmatch(r"ppt/printersettings/printersettings[1-9][0-9]*\.bin",low)):
                raise ValueError("Unsupported binary part")
            if not low.endswith((".xml",".rels")):continue
            if entry.file_size>4*1024*1024:raise ValueError("XML limit")
            content=z.read(entry)
            if b"\x00" in content or re.search(br"<!\s*(DOCTYPE|ENTITY)",content,re.I):
                raise ValueError("Unsafe XML declarations")
            root=ET.fromstring(content.decode("utf-8-sig"))
            for node in root.iter():
                tag=node.tag.rsplit("}",1)[-1].lower()
                if tag in ("oleobject","ddelink","externalreference","externalbook","webquery","querytable","connection"):
                    raise ValueError("Active linked content")
                if tag=="relationship":
                    if node.get("TargetMode","").lower()=="external":
                        raise ValueError("External package relationship")
                    target=node.get("Target","")
                    if re.match(r"(?i)^[a-z][a-z0-9+.-]*:",target) or target.startswith("//"):
                        raise ValueError("External package target")
                if tag in ("default","override") and any("macroenabled" in v.lower() or "activex" in v.lower() for v in node.attrib.values()):
                    raise ValueError("Macro-enabled content")
                if tag in ("instrtext","fldsimple"):
                    text=(node.text or "")+" "+" ".join(node.attrib.values())
                    if re.search(r"\b(DDEAUTO|DDE|INCLUDETEXT|INCLUDEPICTURE|LINK|DATABASE|MACROBUTTON)\b",text,re.I):
                        raise ValueError("Active document field")
                if tag=="f" and re.search(r"\b(WEBSERVICE|IMPORTXML|IMPORTDATA|IMPORTHTML|IMPORTRANGE|RTD|IMAGE|HYPERLINK|DDE)\s*\(|\[|\|",node.text or "",re.I):
                    raise ValueError("External spreadsheet formula")
audit(raw,kind)
binary=shutil.which("soffice")
if not binary:raise RuntimeError("Office renderer unavailable")
with tempfile.TemporaryDirectory(prefix="dz-office-") as temporary:
    work=pathlib.Path(temporary)
    source=work/("source."+kind)
    source.write_bytes(raw)
    profile=work/"profile"
    user=profile/"user"; user.mkdir(parents=True)
    (user/"registrymodifications.xcu").write_text(
      '<?xml version="1.0" encoding="UTF-8"?><oor:items xmlns:oor="http://openoffice.org/2001/registry">'
      '<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item>'
      '</oor:items>',encoding="utf-8")
    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE,(64*1024*1024,64*1024*1024))
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    env={"PATH":"/usr/bin:/bin","HOME":str(work),"TMPDIR":str(work),"LANG":"C.UTF-8","SAL_USE_VCLPLUGIN":"svp"}
    version=subprocess.check_output([binary,"--version"],env=env,cwd=work,timeout=5).decode("utf-8","replace").strip()[:200]
    result=subprocess.run([binary,"-env:UserInstallation="+profile.as_uri(),"--headless","--invisible",
       "--nologo","--nodefault","--norestore","--nofirststartwizard","--convert-to","pdf","--outdir",str(work),str(source)],
       env=env,cwd=work,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
       timeout=38,check=False,preexec_fn=limits)
    pdf=work/"source.pdf"
    if result.returncode or not pdf.is_file() or not 1<=pdf.stat().st_size<=32*1024*1024:
        raise RuntimeError("Office conversion unconfirmed")
    import fitz
    with fitz.open(pdf) as doc:
        if not doc.is_pdf or doc.needs_pass or not 1<=len(doc)<=100 or page>len(doc):
            raise ValueError("Rendered page outside limit")
        p=doc[page-1]
        w,h=p.rect.width,p.rect.height
        if not math.isfinite(w) or not math.isfinite(h) or min(w,h)<=0:
            raise ValueError("Invalid page dimensions")
        scale=min(2.5,1800/max(w,h))
        pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
        if pix.width*pix.height>4_000_000:raise ValueError("Rendered pixel limit")
        # A uniform raster (including a solid non-white background) is
        # potential missing content. Quantization suppresses tiny variations;
        # a sparse but intentional page remains an advisory, never an approval.
        from collections import Counter
        samples=pix.samples
        stride=max(1,(pix.width*pix.height)//50000)
        colors=Counter((samples[i]>>4,samples[i+1]>>4,samples[i+2]>>4)
                       for i in range(0,len(samples),3*stride))
        dominant=max(colors.values())/sum(colors.values())
        visual_findings=[]
        if dominant>=.999:
            visual_findings.append("near_uniform_page")
        image=pix.tobytes("jpeg",jpg_quality=83)
        if not 16<=len(image)<=3*1024*1024:raise ValueError("Rendered image limit")
        output="office-preview-"+digest[:24]+"-"+str(page)+".jpg"
        # Atomic replacement does not follow an existing output symlink.
        fd,name=tempfile.mkstemp(prefix=".office-render-",dir=pathlib.Path.cwd())
        try:
            with os.fdopen(fd,"wb") as f:f.write(image)
            os.replace(name,pathlib.Path.cwd()/output)
        finally:
            if os.path.exists(name):os.unlink(name)
        print(json.dumps({"page":page,"total_pages":len(doc),"source_sha256":digest,
            "image_sha256":hashlib.sha256(image).hexdigest(),"path":output,"width":pix.width,"height":pix.height,
            "renderer":"libreoffice_pdf","renderer_profile":hashlib.sha256(("office-page-v2:"+version+":"+fitz.VersionBind).encode()).hexdigest(),"text_blocks":len(p.get_text("blocks")),
            "raster_diagnostics":{"dominant_color_fraction":round(dominant,6),"findings":visual_findings},
            "visual_verified":False,
            "limitations":["Office compatibility render, not Google provider pixels.","Pixel inspection and semantic checks are separate."]}))
'''
