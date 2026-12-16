"""Conservative repair of static generated PDF crop boxes.

Never synthesize missing content or claim a successful visual repair without
the existing independent all-page review and readback path.
"""
from io import BytesIO
import math
from hashlib import sha256


def repair_pdf_crop(data,issues):
    from pypdf import PdfReader,PdfWriter
    from pypdf.generic import RectangleObject
    from .artifact_formats import computer_document_evidence
    if not issues or not set(issues)<={"clipped_text","table_clipping"} or len(data)>10*1024*1024:
        return None
    try:
        reader=PdfReader(BytesIO(data),strict=True)
        if reader.is_encrypted or not 1<=len(reader.pages)<=100:
            return None
        root=reader.trailer["/Root"]
        if any(key in root for key in ("/AcroForm","/OpenAction","/AA","/Names","/Perms")):
            return None
        if any(any(key in page for key in ("/Annots","/AA")) for page in reader.pages):
            return None
        def box(value):
            result=tuple(float(v) for v in value)
            if len(result)!=4 or not all(math.isfinite(v) and abs(v)<20000 for v in result):
                raise ValueError("Invalid page box")
            if result[0]>=result[2] or result[1]>=result[3]:
                raise ValueError("Invalid page box")
            return result
        def inventory(pdf):
            items=[]
            for page in pdf.pages:
                contents=page.get_contents()
                raw=contents.get_data() if contents is not None else b""
                if len(raw)>10*1024*1024:
                    raise ValueError("Page content exceeds repair bound")
                items.append((box(page.mediabox),int(page.rotation),sha256(raw).hexdigest(),page.extract_text()))
            return items
        before=inventory(reader)
        writer=PdfWriter(clone_from=reader)
        changed=False
        for page in writer.pages:
            media=box(page.mediabox)
            crop=box(page.cropbox)
            if crop==media:continue
            if not (media[0]<=crop[0]<crop[2]<=media[2] and media[1]<=crop[1]<crop[3]<=media[3]):
                return None
            page.cropbox=RectangleObject(media)
            changed=True
        if not changed:return None
        out=BytesIO()
        writer.write(out)
        candidate=out.getvalue()
        if len(candidate)>10*1024*1024:return None
        after=PdfReader(BytesIO(candidate),strict=True)
        if inventory(after)!=before or any(box(page.cropbox)!=box(page.mediabox) for page in after.pages):
            return None
        structural=computer_document_evidence("pdf",candidate)
        if structural.get("structural_readback") is not True or structural.get("requirements_missing"):
            return None
        return candidate,structural
    except (ValueError,TypeError,KeyError,OverflowError,OSError,RecursionError):
        return None
