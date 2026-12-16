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
P="http://schemas.openxmlformats.org/presentationml/2006/main"
Q=lambda ns,name:"{"+ns+"}"+name

SUPPORTED={
    "docx":{"clipped_text","table_clipping","overlap","unreadable_text","layout"},
    "pptx":{"clipped_text","table_clipping","chart_clipping","overlap","unreadable_text","contrast","layout"},
    "xlsx":{"clipped_text","table_clipping","unreadable_text","layout"},
}

def _integer(value,default=None):
    try:return int(value)
    except (ValueError,TypeError):return default

def _set(node,key,value):
    value=str(value)
    if node.get(key)==value:return False
    node.set(key,value)
    return True

def _word_layout(root,issues):
    changed=False
    for node in root.iter(Q(W,"trHeight")):
        if node.get(Q(W,"hRule"))=="exact":changed|=_set(node,Q(W,"hRule"),"atLeast")
    if set(issues)&{"clipped_text","overlap","unreadable_text","layout"}:
        for node in root.iter(Q(W,"spacing")):
            if node.get(Q(W,"lineRule"))=="exact":
                changed|=_set(node,Q(W,"lineRule"),"auto")
                changed|=_set(node,Q(W,"line"),240)
    if set(issues)&{"table_clipping","layout"}:
        widths=[]
        for section in root.iter(Q(W,"sectPr")):
            size=section.find(Q(W,"pgSz")); margins=section.find(Q(W,"pgMar"))
            if size is not None and margins is not None:
                width=_integer(size.get(Q(W,"w")),12240)-_integer(margins.get(Q(W,"left")),1440)-_integer(margins.get(Q(W,"right")),1440)
                if width>1440:widths.append(width)
        available=min(widths) if widths else 9360
        for table in root.iter(Q(W,"tbl")):
            props=table.find(Q(W,"tblPr")); grid=table.find(Q(W,"tblGrid"))
            if props is None:continue
            layout=props.find(Q(W,"tblLayout"))
            if layout is not None and layout.get(Q(W,"type"))=="fixed":changed|=_set(layout,Q(W,"type"),"autofit")
            width=props.find(Q(W,"tblW"))
            if width is not None and width.get(Q(W,"type"))=="dxa" and _integer(width.get(Q(W,"w")),0)>available:
                changed|=_set(width,Q(W,"w"),available)
            if grid is not None:
                cols=grid.findall(Q(W,"gridCol"))
                sizes=[_integer(c.get(Q(W,"w")),0) for c in cols]
                if sizes and all(v>0 for v in sizes) and sum(sizes)>available:
                    factor=available/sum(sizes)
                    for col,value in zip(cols,sizes):changed|=_set(col,Q(W,"w"),max(1,int(value*factor)))
                    # Direct table cells only; preserve nested table widths.
                    for row in table.findall(Q(W,"tr")):
                        for cell in row.findall(Q(W,"tc")):
                            pr=cell.find(Q(W,"tcPr"))
                            w=pr.find(Q(W,"tcW")) if pr is not None else None
                            if w is not None and w.get(Q(W,"type"))=="dxa":
                                value=_integer(w.get(Q(W,"w")),0)
                                if value>0:changed|=_set(w,Q(W,"w"),max(1,int(value*factor)))
    if "unreadable_text" in issues:
        for node in root.iter(Q(W,"sz")):
            size=_integer(node.get(Q(W,"val")),0)
            if 0<size<16:changed|=_set(node,Q(W,"val"),16)
    return changed

def _slide_layout(root,issues,slide_size):
    changed=False
    for body in root.iter(Q(A,"bodyPr")):
        node=body.find(Q(A,"noAutofit"))
        if node is not None and set(issues)&{"clipped_text","table_clipping","overlap","layout"}:
            node.tag=Q(A,"normAutofit");changed=True
    if "unreadable_text" in issues:
        for node in root.iter(Q(A,"rPr")):
            size=_integer(node.get("sz"),0)
            if 0<size<1200:changed|=_set(node,"sz",1200)
    if slide_size and set(issues)&{"clipped_text","table_clipping","chart_clipping","layout","overlap"}:
        width,height=slide_size
        tree=root.find(".//"+Q(P,"spTree"))
        boxes=[]
        if tree is not None:
            for shape in tree:
                # Top-level objects with explicit, unrotated geometry only.
                transform=shape.find(Q(P,"xfrm"))
                if transform is None:
                    props=shape.find(Q(P,"spPr"))
                    transform=props.find(Q(A,"xfrm")) if props is not None else None
                if transform is None or transform.get("rot") not in (None,"0") or transform.get("flipH") in ("1","true") or transform.get("flipV") in ("1","true"):
                    continue
                off=transform.find(Q(A,"off")); ext=transform.find(Q(A,"ext"))
                if off is None or ext is None:continue
                x,y,cx,cy=(_integer(off.get("x")),_integer(off.get("y")),_integer(ext.get("cx")),_integer(ext.get("cy")))
                if None in (x,y,cx,cy) or cx<=0 or cy<=0:continue
                # Clamp only objects that exceed the canvas. Do not move
                # intentionally contained objects for a generic layout issue.
                nx=max(0,min(x,width-1));ny=max(0,min(y,height-1))
                ncx=min(cx,width-nx);ncy=min(cy,height-ny)
                if min(ncx,ncy)<91440:continue
                for n,key,value in ((off,"x",nx),(off,"y",ny),(ext,"cx",ncx),(ext,"cy",ncy)):
                    changed|=_set(n,key,value)
                text_shape=(shape.tag==Q(P,"sp") and shape.find(Q(P,"txBody")) is not None
                    and shape.find(".//"+Q(P,"ph")) is None)
                boxes.append([off,nx,ny,ncx,ncy,text_shape])
            # Move overlapping non-placeholder text boxes into the nearest
            # feasible position; keep chart/picture and title geometry fixed.
            if "overlap" in issues:
                gap=91440
                def overlaps(a,b):
                    return a[1]<b[1]+b[3] and a[1]+a[3]>b[1] and a[2]<b[2]+b[4] and a[2]+a[4]>b[2]
                placed=[b for b in boxes if not b[5]]
                for box in (b for b in boxes if b[5]):
                    collisions=[b for b in placed if overlaps(box,b)]
                    if collisions:
                        options=sorted({(box[1],b[2]+b[4]+gap) for b in collisions}|
                            {(b[1]+b[3]+gap,box[2]) for b in collisions},key=lambda pos:abs(pos[0]-box[1])+abs(pos[1]-box[2]))
                        for x,y in options:
                            candidate=[box[0],x,y,box[3],box[4],True]
                            if x+box[3]<=width and y+box[4]<=height and not any(overlaps(candidate,b) for b in placed):
                                changed|=_set(box[0],"x",x);changed|=_set(box[0],"y",y)
                                box[1:3]=[x,y];break
                    placed.append(box)
    if "contrast" in issues:
        def luminance(hexcode):
            if not isinstance(hexcode,str) or not re.fullmatch(r"[0-9a-fA-F]{6}",hexcode):return None
            rgb=[int(hexcode[i:i+2],16)/255 for i in (0,2,4)]
            vals=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
            return sum(a*b for a,b in zip(vals,(.2126,.7152,.0722)))
        for shape in root.iter(Q(P,"sp")):
            props=shape.find(Q(P,"spPr"));body=shape.find(Q(P,"txBody"))
            if props is None or body is None:continue
            fill=props.find(Q(A,"solidFill"))
            bg=fill.find(Q(A,"srgbClr")) if fill is not None else None
            base=luminance(bg.get("val")) if bg is not None else None
            if base is None:continue
            for run in body.iter(Q(A,"rPr")):
                fill=run.find(Q(A,"solidFill"));color=fill.find(Q(A,"srgbClr")) if fill is not None else None
                fg=luminance(color.get("val")) if color is not None else None
                if fg is not None and (max(base,fg)+.05)/(min(base,fg)+.05)<4.5:
                    changed|=_set(color,"val","000000" if (base+.05)/.05>=1.05/(base+.05) else "FFFFFF")
    return changed


def repair_office_layout(kind,data,issues):
    from .artifact_formats import computer_document_evidence,office_text_blocks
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
        slide_size=None
        if kind=="pptx" and "ppt/presentation.xml" in src.namelist():
            raw=src.read("ppt/presentation.xml")
            if len(raw)>4*1024*1024 or re.search(rb"<!\\s*(DOCTYPE|ENTITY)",raw,re.I):return None
            presentation=etree.fromstring(raw,parser=etree.XMLParser(resolve_entities=False,no_network=True,huge_tree=False))
            size=presentation.find(Q(P,"sldSz"))
            if size is not None:
                dims=(_integer(size.get("cx"),0),_integer(size.get("cy"),0))
                if all(914400<=d<=100000000 for d in dims):slide_size=dims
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
                    local=_word_layout(root,issues)
                elif kind=="pptx":
                    local=_slide_layout(root,issues,slide_size)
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
                    if set(issues)&{"table_clipping","layout"}:
                        setup=root.find(Q(S,"pageSetup"))
                        if setup is not None:
                            local|=_set(setup,"orientation","landscape")
                            local|=_set(setup,"fitToHeight",0)
                if local:
                    raw=etree.tostring(root,encoding="UTF-8",xml_declaration=True)
                    changed=True
            dst.writestr(info,raw)
    if not changed:return None
    candidate=output.getvalue()
    if len(candidate)>10*1024*1024:return None
    after=computer_document_evidence(kind,candidate)
    if kind in ("docx","pptx") and office_text_blocks(kind,data)!=office_text_blocks(kind,candidate):return None
    # Layout may change page count, but content inventory and formula
    # calculation evidence must not regress.
    for key in ("words","tables","sections","slides","charts","rows","columns","sheets","formulas",
                "all_formula_results_calculated","formula_results_calculated"):
        if key in before and before.get(key)!=after.get(key):return None
    if after.get("structural_readback") is not True or after.get("requirements_missing"):
        return None
    return candidate,after
