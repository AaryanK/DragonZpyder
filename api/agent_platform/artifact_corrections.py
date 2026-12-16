"""Bounded, verifier-issued corrections to immutable generated documents.

A correction is not a final revision. It must pass structural readback, followed
by independent content/visual/numeric qualification of its new digest.
"""
import asyncio
import copy
import hashlib
import json
import math
import re
from io import BytesIO
from uuid import UUID,uuid5
import zipfile

from . import artifacts

_TEXT_KEYS={"title","heading","paragraphs","paragraph","list_items","bullets","text","runs","table",
            "rows","categories","name","label","description","subtitle","notes","values"}
_CONTAINER_KEYS={"sections","slides","elements","sheets","chart","charts","series","content","rich_content"}
_CONTROL_KEYS={"quality_requirements","template_id","layout_repair","number_formats","expected_values","image","images","url","path"}

def _norm(text):
    return " ".join(text.split())

def checked_corrections(text,edits,review,records,primary):
    from .research_claim_review import _eligible
    from .web_research import research_claim_index
    if not isinstance(edits,list) or not 1<=len(edits)<=16:
        raise ValueError("Bounded correction list required")
    gaps={x.get("criterion_id") for x in review.get("criteria",[]) if isinstance(x,dict) and x.get("status") in ("gap","uncertain")}
    normalized=_norm(text)
    index=research_claim_index(records or {})
    result=[]
    seen=set()
    for edit in edits:
        if not isinstance(edit,dict) or set(edit)!={"expected","replacement","criterion_id","claim_sha256","kind"}:
            raise ValueError("Correction schema invalid")
        old,new,criterion,key,kind=(edit[k] for k in ("expected","replacement","criterion_id","claim_sha256","kind"))
        if (kind not in ("text","number","formula") or not isinstance(old,str) or not isinstance(new,str)
                or not 1<=len(old)<=500 or not 1<=len(new)<=800 or old==new
                or not _norm(old) or not _norm(new) or old in seen
                or _norm(old) not in normalized or (kind=="text" and len(old)<5)):
            raise ValueError("Exact correction target required")
        if key:
            row=index.get(key)
            if not _eligible(row,primary) or row["claim"] not in _norm(new):
                raise ValueError("Reviewed replacement claim required")
        elif criterion not in gaps:
            raise ValueError("Independent criterion gap or source claim required")
        if kind=="formula" and (not old.startswith("=") or not new.startswith("=")):
            raise ValueError("Exact formula pair required")
        if kind=="number":
            for value in (old,new):
                if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?",value) or not math.isfinite(float(value)):
                    raise ValueError("Exact finite numeric pair required")
        seen.add(old)
        result.append(dict(edit))
    return result

def patch_native_spec(spec,edits):
    if not isinstance(spec,dict):raise ValueError("Native source unavailable")
    revised=copy.deepcopy(spec)
    for edit in edits:
        old,new,kind=(edit[k] for k in ("expected","replacement","kind"))
        matches=[]
        def walk(node,active=False,formula=False):
            if isinstance(node,dict):
                for key,value in node.items():
                    if key in _CONTROL_KEYS:continue
                    allowed=active or key in _TEXT_KEYS
                    is_formula=formula or key=="formulas"
                    if isinstance(value,(dict,list)):
                        if allowed or is_formula or key in _CONTAINER_KEYS:walk(value,allowed,is_formula)
                    elif isinstance(value,str) and kind=="formula" and is_formula and value==old:
                        matches.append((node,key,new))
                    elif isinstance(value,str) and kind=="text" and allowed and not is_formula and old in value:
                        if value.count(old)!=1:raise ValueError("Ambiguous text replacement")
                        matches.append((node,key,value.replace(old,new,1)))
                    elif kind=="number" and allowed and type(value) in (int,float) and str(value)==old:
                        matches.append((node,key,float(new) if "." in new else int(new)))
            elif isinstance(node,list):
                for index,value in enumerate(node):
                    if isinstance(value,(dict,list)):walk(value,active,formula)
                    elif kind=="text" and active and not formula and isinstance(value,str) and old in value:
                        if value.count(old)!=1:raise ValueError("Ambiguous text replacement")
                        matches.append((node,index,value.replace(old,new,1)))
                    elif kind=="number" and active and type(value) in (int,float) and str(value)==old:
                        matches.append((node,index,float(new) if "." in new else int(new)))
        walk(revised)
        if len(matches)!=1:raise ValueError("Unique native correction target required")
        parent,key,value=matches[0]
        parent[key]=value
    return revised

def patch_office_text(kind,data,edits):
    """Static, single-run text replacement without changing any relationships,
    formulas, drawings, package members, or untouched XML text."""
    from lxml import etree
    from .office_layout_repair import W,A,Q
    if kind not in ("docx","pptx") or any(x["kind"]!="text" for x in edits):
        raise ValueError("Use authorized regeneration for this format or edit")
    count=[0]*len(edits)
    output=BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as src,zipfile.ZipFile(output,"w") as dst:
        infos=src.infolist()
        if (len(infos)>2048 or len({i.filename for i in infos})!=len(infos)
                or sum(i.file_size for i in infos)>40*1024*1024
                or any("_xmlsignatures/" in i.filename.lower() for i in infos)):
            raise ValueError("Unsafe package")
        for info in infos:
            raw=src.read(info)
            target=(kind=="docx" and info.filename=="word/document.xml" or
                    kind=="pptx" and re.fullmatch(r"ppt/slides/slide[1-9][0-9]*\.xml",info.filename))
            if target:
                if len(raw)>4*1024*1024 or re.search(rb"<!\s*(DOCTYPE|ENTITY)",raw,re.I):
                    raise ValueError("Unsafe package XML")
                root=etree.fromstring(raw,parser=etree.XMLParser(resolve_entities=False,no_network=True,huge_tree=False))
                changed=False
                for node in root.iter(Q(W if kind=="docx" else A,"t")):
                    if not node.text:continue
                    for index,edit in enumerate(edits):
                        old,new=edit["expected"],edit["replacement"]
                        if old in node.text:
                            count[index]+=node.text.count(old)
                            node.text=node.text.replace(old,new)
                            if kind=="docx" and node.text!=node.text.strip():
                                node.set("{http://www.w3.org/XML/1998/namespace}space","preserve")
                            changed=True
                if changed:raw=etree.tostring(root,encoding="UTF-8",xml_declaration=True)
            dst.writestr(info,raw)
    if any(n!=1 for n in count):raise ValueError("Unique single-run correction target required")
    result=output.getvalue()
    if not 0<len(result)<=artifacts.MAX_BYTES:raise ValueError("Candidate exceeds storage limit")
    return result

def correction_id(parent_id,sha,objective_digest,edits):
    return hashlib.sha256(json.dumps([parent_id,sha,objective_digest,edits],ensure_ascii=False,
        sort_keys=True,separators=(",",":")).encode()).hexdigest()

async def apply_plan(db_factory,*,owner,allowed,run_id,conversation_id,authorize,objective,quality_receipts,
                     parent_id,parent_sha256,plan_id,research_source_records):
    from .artifact_content_review import generated_text
    from .artifact_formats import MIME,render_document_with_repair,native_quality_evidence,computer_document_evidence
    from .research_claim_review import research_requirements
    if not isinstance(plan_id,str) or not re.fullmatch(r"[a-f0-9]{64}",plan_id):
        raise ValueError("Invalid plan ID")
    parent_uuid=UUID(parent_id)
    objective_digest=hashlib.sha256(objective.encode()).hexdigest()
    await authorize()
    async with db_factory() as db:
        parent,raw=await artifacts.get_for_run(db,owner=owner,file_id=parent_uuid,selected_ids=allowed,
            run_id=run_id,conversation_id=conversation_id)
        if parent["sha256"]!=parent_sha256 or parent["direction"]!="generated":raise ValueError("Original changed")
        row=await db.fetchrow("""SELECT payload,criterion_review,candidate_sha256 FROM dz_agent_artifact_correction_plans
            WHERE owner_id=$1 AND parent_id=$2 AND source_sha256=$3 AND objective_sha256=$4 AND plan_id=$5""",
            owner,parent_uuid,parent_sha256,objective_digest,plan_id)
        editor=await db.fetchval("""SELECT editor_source FROM dz_agent_artifacts
            WHERE owner_id=$1 AND id=$2 AND sha256=$3 AND storage_state='ready'""",owner,parent_uuid,parent_sha256)
        candidate_id=uuid5(parent_uuid,"reviewed-correction:"+plan_id)
        existing=await db.fetchrow("""SELECT storage_state,sha256 FROM dz_agent_artifacts
            WHERE owner_id=$1 AND id=$2""",owner,candidate_id)
    if row is None:raise ValueError("Verifier-issued plan not observed")
    kind=parent["filename"].rsplit(".",1)[-1].lower()
    if kind not in MIME:raise ValueError("Unsupported repair format")
    plan=artifacts.open_editor_source(owner,parent_id,parent_sha256,row["payload"])
    if plan.get("kind")!="correction_plan":raise ValueError("Plan type mismatch")
    review=row["criterion_review"]
    if isinstance(review,str):review=json.loads(review)
    text,truncated=await asyncio.to_thread(generated_text,kind,raw)
    if truncated:raise ValueError("Original text incomplete")
    primary,_=research_requirements(objective,True)
    edits=checked_corrections(text,plan["specification"],review,research_source_records,primary)
    if correction_id(parent_id,parent_sha256,objective_digest,edits)!=plan_id:
        raise ValueError("Plan digest mismatch")
    revised_spec=None
    if existing is not None:
        if existing["storage_state"]!="ready":raise ValueError("Existing candidate publication unconfirmed")
        if row["candidate_sha256"] is not None and existing["sha256"]!=row["candidate_sha256"]:
            raise ValueError("Existing candidate identity changed")
        async with db_factory() as db:
            info,data=await artifacts.get_for_run(db,owner=owner,file_id=candidate_id,selected_ids=allowed,
                run_id=run_id,conversation_id=conversation_id)
        if info["filename"]!=parent["filename"] or info["content_type"]!=parent["content_type"] or info["direction"]!="generated":
            raise ValueError("Candidate provenance mismatch")
        quality=await asyncio.to_thread(computer_document_evidence,kind,data)
    else:
        if editor:
            source=artifacts.open_editor_source(owner,parent_id,parent_sha256,editor)
            if source.get("kind")!=kind:raise ValueError("Editor source mismatch")
            revised_spec=patch_native_spec(source["specification"],edits)
            data,_=await asyncio.to_thread(render_document_with_repair,kind,revised_spec)
            quality=await asyncio.to_thread(native_quality_evidence,kind,data,revised_spec)
        else:
            data=await asyncio.to_thread(patch_office_text,kind,raw,edits)
            quality=await asyncio.to_thread(computer_document_evidence,kind,data)
        info=None
    if quality.get("structural_readback") is not True or quality.get("requirements_missing"):
        raise ValueError("Candidate structural qualification failed")
    candidate_text,truncated=await asyncio.to_thread(generated_text,kind,data)
    if truncated:raise ValueError("Candidate text incomplete")
    normalized=_norm(candidate_text)
    if all(x["kind"]=="text" for x in edits):
        expected=_norm(text)
        for edit in edits:
            old,new=_norm(edit["expected"]),_norm(edit["replacement"])
            if expected.count(old)!=1:raise ValueError("Ambiguous extracted correction")
            expected=expected.replace(old,new,1)
        if expected!=normalized:raise ValueError("Unrelated content changed")
    elif any(_norm(edit["replacement"]) not in normalized for edit in edits):
        raise ValueError("Corrected value not read back")
    digest=hashlib.sha256(data).hexdigest()
    if digest==parent_sha256:raise ValueError("Correction unchanged")
    await authorize()
    if info is None:
        async with db_factory() as db:
            admitted=await db.fetchval("""SELECT EXISTS(SELECT 1 FROM dz_first_party_chat_requests r
                WHERE r.owner_id=$1 AND r.request_id=$2 AND r.status='accepted' AND NOT r.cancel_requested)""",owner,run_id)
            if admitted is not True:raise PermissionError("Correction admission changed")
            info=await artifacts.put(db,owner=owner,name=parent["filename"],mime=MIME[kind],data=data,
                direction="generated",run_id=run_id,artifact_id=candidate_id)
            actual,readback=await artifacts.get(db,owner=owner,file_id=candidate_id)
            if readback!=data or actual["sha256"]!=digest:raise ValueError("Candidate storage unconfirmed")
            if revised_spec is not None:
                await artifacts.save_editor_metadata(db,owner=owner,info=actual,kind=kind,spec=revised_spec)
    async with db_factory() as db:
        saved=await db.fetchval("""UPDATE dz_agent_artifact_correction_plans SET candidate_sha256=$6,updated_at=now()
            WHERE owner_id=$1 AND parent_id=$2 AND source_sha256=$3 AND objective_sha256=$4 AND plan_id=$5
            AND (candidate_sha256 IS NULL OR candidate_sha256=$6)
            AND EXISTS(SELECT 1 FROM dz_first_party_chat_requests r WHERE r.owner_id=$1 AND r.request_id=$7
                AND r.status='accepted' AND NOT r.cancel_requested) RETURNING plan_id""",
            owner,parent_uuid,parent_sha256,objective_digest,plan_id,digest,run_id)
    if saved is None:raise ValueError("Candidate plan reconciliation unconfirmed")
    quality_receipts[info["id"]]={**quality,"sha256":digest}
    return {"status":"returned","candidate":info,"parent_id":parent_id,"parent_sha256":parent_sha256,
        "plan_id":plan_id,"independent_requalification_required":True,"semantic_verified":False}
