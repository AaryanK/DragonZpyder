"""Bounded Office package edits; preserve unrelated parts and never execute content."""
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile
from decimal import Decimal, InvalidOperation
import re
from lxml import etree as ET

W="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A="http://schemas.openxmlformats.org/drawingml/2006/main"
S="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
XML="{http://www.w3.org/XML/1998/namespace}"
LIMIT=400
MAX_BYTES=10*1024*1024

def q(ns,name):
    return "{"+ns+"}"+name

def _xml(raw):
    if len(raw)>4*1024*1024 or re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):
        raise ValueError("Unsafe XML part")
    root=ET.fromstring(raw,parser=ET.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False))
    if root.getroottree().docinfo.doctype:
        raise ValueError("Document declarations not supported")
    return root

def _package(data,kind):
    if kind not in {"docx","xlsx","pptx"} or not 0<len(data)<=MAX_BYTES:
        raise ValueError("Unsupported Office package")
    z=ZipFile(BytesIO(data))
    try:
        infos=z.infolist()
        names=[i.filename for i in infos]
        if len(infos)>2048 or len(names)!=len(set(names)) or sum(i.file_size for i in infos)>40*1024*1024:
            raise ValueError("Package exceeds editing limits")
        for i in infos:
            n=i.filename
            if (not n or n.startswith("/") or "\\" in n or "\x00" in n or ".." in n.split("/") or
                i.flag_bits&1 or i.compress_type not in (0,8) or i.file_size>16*1024*1024 or
                re.search(r"(^|/)(_xmlsignatures|activeX|embeddings)(/|$)|vbaProject",n,re.I) or
                (n.lower().endswith(".bin") and not (kind=="pptx" and re.fullmatch(r"ppt/printerSettings/printerSettings[1-9][0-9]*\.bin",n)))):
                raise ValueError("Unsupported or active Office package")
        required={"docx":"word/document.xml","xlsx":"xl/workbook.xml","pptx":"ppt/presentation.xml"}[kind]
        if required not in names or "[Content_Types].xml" not in names:
            raise ValueError("Missing Office document parts")
        ct=_xml(z.read("[Content_Types].xml"))
        # Ordinary PPTX templates include opaque printer settings. Preserve only
        # this exact non-executable package part type, not arbitrary binary data.
        ct_ns="http://schemas.openxmlformats.org/package/2006/content-types"
        printer_type="application/vnd.openxmlformats-officedocument.presentationml.printerSettings"
        defaults={node.get("Extension","").lower():node.get("ContentType") for node in ct if node.tag==q(ct_ns,"Default")}
        overrides={node.get("PartName"):node.get("ContentType") for node in ct if node.tag==q(ct_ns,"Override")}
        for name in names:
            if name.lower().endswith(".bin") and overrides.get("/"+name,defaults.get("bin"))!=printer_type:
                raise ValueError("Unsupported binary Office part type")
        if any("macroenabled" in (v or "").lower() for node in ct for v in node.attrib.values()):
            raise ValueError("Macro-enabled documents are not editable")
        return z
    except BaseException:
        z.close()
        raise

def _entries(z,kind):
    if kind=="docx":
        paths=["word/document.xml"]
        tag=q(W,"t")
    elif kind=="pptx":
        paths=sorted(n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide[1-9][0-9]*\.xml",n))
        tag=q(A,"t")
    else:
        paths=sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet[1-9][0-9]*\.xml",n))
        tag=q(S,"c")
    shared=[]
    if kind=="xlsx" and "xl/sharedStrings.xml" in z.namelist():
        shared=list(_xml(z.read("xl/sharedStrings.xml")).iter(q(S,"si")))
    roots={}
    count=0
    for path in paths:
        root=_xml(z.read(path))
        roots[path]=root
        for j,node in enumerate(root.iter(tag)):
            if count>=LIMIT:
                return
            typ="text"
            if kind=="xlsx":
                address=node.get("r","")
                if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}",address) or node.find(q(S,"f")) is not None:
                    continue
                v=node.find(q(S,"v"))
                mode=node.get("t","n")
                if mode=="n" and v is not None and v.text is not None:
                    value=v.text
                    typ="number"
                elif mode=="b" and v is not None and v.text in ("0","1"):
                    value=v.text
                    typ="boolean"
                elif mode=="inlineStr":
                    inline=node.find(q(S,"is"))
                    if inline is None or len(inline)!=1 or inline[0].tag!=q(S,"t"):
                        continue
                    value=inline[0].text or ""
                elif mode=="s" and v is not None:
                    if not (v.text or "").isdigit() or len(v.text)>8:
                        continue
                    index=int(v.text)
                    if index>=len(shared) or len(shared[index])!=1 or shared[index][0].tag!=q(S,"t"):
                        continue
                    value=shared[index][0].text or ""
                else:
                    continue
                label=path.rsplit("/",1)[-1]+" · "+address
            else:
                value=node.text or ""
                label=("Document" if kind=="docx" else path.rsplit("/",1)[-1])+" · text run "+str(j+1)
            if len(value)>3000:
                continue
            count+=1
            yield {"id":path+":"+str(j),"label":label,"type":typ,"value":value},root,node

def inspect_office(data,kind):
    with _package(data,kind) as z:
        fields=[field for field,_,_ in _entries(z,kind)]
        return {"kind":kind,"package_fields":fields,"limited":len(fields)==LIMIT}

def _write_value(node,kind,typ,value):
    if not isinstance(value,str) or len(value)>3000 or any(ord(c)<32 and c not in "\t\n\r" for c in value):
        raise ValueError("Invalid text value")
    if kind!="xlsx":
        node.text=value
        node.set(XML+"space","preserve")
        return
    if typ=="number":
        if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",value) or len(value)>32:
            raise ValueError("Invalid numeric cell")
        try:
            num=Decimal(value)
            if not num.is_finite() or abs(num)>Decimal("1e100") or num and abs(num)<Decimal("1e-100"):
                raise ValueError("Numeric cell outside bounds")
        except InvalidOperation:
            raise ValueError("Invalid numeric cell") from None
        node.find(q(S,"v")).text=value
    elif typ=="boolean":
        if value not in ("0","1"):
            raise ValueError("Invalid boolean cell")
        node.find(q(S,"v")).text=value
    else:
        for child in list(node):
            if child.tag in (q(S,"v"),q(S,"is")):
                node.remove(child)
        node.set("t","inlineStr")
        inline=ET.Element(q(S,"is"))
        text=ET.SubElement(inline,q(S,"t"))
        text.set(XML+"space","preserve")
        text.text=value
        node.insert(0,inline)

def edit_office(data,kind,edits):
    if not isinstance(edits,dict) or not 1<=len(edits)<=LIMIT or any(not isinstance(k,str) or len(k)>150 for k in edits):
        raise ValueError("Invalid Office edits")
    with _package(data,kind) as z:
        pending=dict(edits)
        changed={}
        for field,root,node in _entries(z,kind):
            key=field["id"]
            if key not in pending:
                continue
            value=pending.pop(key)
            if value!=field["value"]:
                _write_value(node,kind,field["type"],value)
                changed[key.rsplit(":",1)[0]]=root
        if pending or not changed:
            raise ValueError("Unknown field or no changes")
        if kind=="xlsx":
            root=_xml(z.read("xl/workbook.xml"))
            calc=root.find(q(S,"calcPr"))
            if calc is None:
                # Insert before optional extLst to maintain schema order.
                calc=ET.Element(q(S,"calcPr"))
                ext=root.find(q(S,"extLst"))
                root.insert(root.index(ext) if ext is not None else len(root),calc)
            calc.set("fullCalcOnLoad","1")
            calc.set("forceFullCalc","1")
            changed["xl/workbook.xml"]=root
        out=BytesIO()
        with ZipFile(out,"w",compression=ZIP_DEFLATED) as dest:
            for entry in z.infolist():
                raw=ET.tostring(changed[entry.filename],encoding="UTF-8",xml_declaration=True) if entry.filename in changed else z.read(entry)
                dest.writestr(entry,raw)
    result=out.getvalue()
    if len(result)>MAX_BYTES:
        raise ValueError("Edited copy exceeds storage limit")
    # Exact edit readback; unmodified parts are copied byte-for-byte.
    actual={f["id"]:f["value"] for f in inspect_office(result,kind)["package_fields"]}
    if any(actual.get(key)!=value for key,value in edits.items()):
        raise ValueError("Edited Office field readback failed")
    return result
