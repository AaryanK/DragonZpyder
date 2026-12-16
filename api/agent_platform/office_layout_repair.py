"""Conservative static layout repairs for generated Office packages.

Only explicitly enumerated layout properties may change. No content rewriting,
formula edits, external relationship changes, macros or arbitrary code.
"""
from io import BytesIO
import re
import zipfile
from lxml import etree

W="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A="http://schemas.openxmlformats.org/drawingml/2006/main"
S="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
Q=lambda ns,name:"{"+ns+"}"+name

SUPPORTED={
    "docx":{"clipped_text","table_clipping"},
    "pptx":{"clipped_text"},
    "xlsx":{"clipped_text","table_clipping"},
}


def repair_office_layout(kind,data,issues):
    from .artifact_formats import computer_document_evidence
    if kind not in SUPPORTED or not issues or not set(issues)<=SUPPORTED[kind]:
        return None
    before=computer_document_evidence(kind,data)
    changed=False
    output=BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as src, zipfile.ZipFile(output,"w") as dst:
        infos=src.infolist()
        if (len(infos)>2048 or len({i.filename for i in infos})!=len(infos)
                or sum(i.file_size for i in infos)>40*1024*1024
                or any("_xmlsignatures/" in i.filename.lower() for i in infos)):
            return None
        for info in infos:
            raw=src.read(info)
            target=(kind=="docx" and info.filename=="word/document.xml"
                or kind=="pptx" and re.fullmatch(r"ppt/slides/slide[1-9][0-9]*\.xml",info.filename)
                or kind=="xlsx" and re.fullmatch(r"xl/worksheets/sheet[1-9][0-9]*\.xml",info.filename))
            if target:
                if len(raw)>4*1024*1024 or re.search(rb"<!\s*(DOCTYPE|ENTITY)",raw,re.I):
                    return None
                root=etree.fromstring(raw,parser=etree.XMLParser(resolve_entities=False,no_network=True,huge_tree=False))
                local=False
                if kind=="docx":
                    for node in root.iter(Q(W,"trHeight")):
                        key=Q(W,"hRule")
                        if node.get(key)=="exact":
                            node.set(key,"atLeast");local=True
                    if "table_clipping" in issues:
                        for node in root.iter(Q(W,"tblLayout")):
                            key=Q(W,"type")
                            if node.get(key)=="fixed":
                                node.set(key,"autofit");local=True
                elif kind=="pptx":
                    for body in root.iter(Q(A,"bodyPr")):
                        # Existing explicit no-fit only; don't touch tables,
                        # chart objects, text content or shape coordinates.
                        node=body.find(Q(A,"noAutofit"))
                        if node is not None:
                            node.tag=Q(A,"normAutofit");local=True
                else:
                    for node in root.iter(Q(S,"col")):
                        width=node.get("width")
                        if width is None or node.get("hidden") in ("1","true"):
                            continue
                        try:value=float(width)
                        except ValueError:continue
                        if 0<value<32:
                            node.set("width",str(min(32,max(14,value*1.35))))
                            node.set("customWidth","1");local=True
                    for node in root.iter(Q(S,"row")):
                        if node.get("hidden") in ("1","true"):continue
                        try:value=float(node.get("ht","0"))
                        except ValueError:continue
                        if 0<value<30 and node.get("customHeight") in ("1","true"):
                            node.set("ht",str(min(30,max(20,value*1.25))));local=True
                if local:
                    raw=etree.tostring(root,encoding="UTF-8",xml_declaration=True)
                    changed=True
            dst.writestr(info,raw)
    if not changed:return None
    candidate=output.getvalue()
    if len(candidate)>10*1024*1024:return None
    after=computer_document_evidence(kind,candidate)
    # Layout may change page count, but content inventory and formula
    # calculation evidence must not regress.
    for key in ("words","tables","sections","slides","charts","rows","columns","sheets","formulas",
                "all_formula_results_calculated","formula_results_calculated"):
        if key in before and before.get(key)!=after.get(key):return None
    if after.get("structural_readback") is not True or after.get("requirements_missing"):
        return None
    return candidate,after
