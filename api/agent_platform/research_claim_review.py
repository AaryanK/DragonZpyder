"""Exact delivered claim inventory; reviewer completeness remains an opinion."""
import hashlib
import re
from .web_research import research_claim_index,equivalent_claim_literals

def research_requirements(objective,research_available):
    if not isinstance(objective,str) or not research_available:return False,False
    primary=bool(re.search(r"\bprimary\s+sources?\b",objective,re.I))
    factual=bool(re.search(r"\b(?:fact[ -]?check|verify\s+(?:all\s+)?(?:material\s+)?(?:facts|claims)|factual\s+verification)\b",objective,re.I))
    return primary,factual

def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def _hash(value):
    return isinstance(value,str) and bool(re.fullmatch(r"[a-f0-9]{64}",value))

def _eligible(row,primary):
    return bool(row and row["support"] and not row["contradiction"]
        and not row["unreviewed"] and (not primary or row["authority"]))

def make_claim_inventory(text,assessments,material_claims_complete,no_external_claims,records,primary,excluded_claims=None):
    if (not isinstance(text,str) or not text.strip() or len(text)>250000
            or material_claims_complete is not True or type(no_external_claims) is not bool
            or not isinstance(assessments,list) or len(assessments)>128
            or no_external_claims != (len(assessments)==0)):
        raise ValueError("Complete material-claim inventory required")
    normalized=" ".join(text.split())
    index=research_claim_index(records)
    refs=[]
    seen=set()
    excluded=[]
    if excluded_claims is not None and (not isinstance(excluded_claims,list) or len(excluded_claims)>128):
        raise ValueError("Invalid excluded claim list")
    for key in excluded_claims or []:
        row=index.get(key) if _hash(key) else None
        if not row or row["unreviewed"] or row["claim"] in normalized or key in excluded:
            raise ValueError("Excluded claim is not reviewed or remains in delivered text")
        excluded.append(key)
    for item in assessments:
        if not isinstance(item,dict) or set(item) not in ({"claim_sha256","excerpt"},{"claim_sha256","excerpt","mapping"}):
            raise ValueError("Invalid claim assessment")
        key=item["claim_sha256"]
        excerpt=item["excerpt"]
        if not _hash(key) or not isinstance(excerpt,str) or len(excerpt)>500:
            raise ValueError("Invalid exact claim excerpt")
        quote=" ".join(excerpt.split())
        row=index.get(key)
        mapping=item.get("mapping","exact")
        if mapping not in ("exact","reviewed_paraphrase","disclosed_unresolved") or len(quote)<10 or quote not in normalized or not row or key in excluded:
            raise ValueError("Delivered claim or source review unconfirmed")
        if mapping=="disclosed_unresolved":
            # A fact-check may report that an observed statement is contradicted
            # or unconfirmed. It may never count that statement as supported.
            if (row["unreviewed"] or _eligible(row,primary) or row["claim"] not in quote
                    or not re.search(r"\b(?:contradicted|not supported|unconfirmed|insufficient evidence|conflicting|not established|disputed)\b",quote,re.I)):
                raise ValueError("Unresolved statement must be explicitly disclosed")
        elif (not _eligible(row,primary) or (mapping=="exact" and row["claim"] not in quote)
                or (mapping=="reviewed_paraphrase" and not equivalent_claim_literals(row["claim"],quote))):
            raise ValueError("Delivered factual assertion not supported")
        pair=(key,_digest(quote))
        if pair in seen:raise ValueError("Duplicate claim occurrence")
        seen.add(pair)
        refs.append({"claim_sha256":key,"excerpt_sha256":pair[1],"mapping":mapping})
    return {"text_sha256":_digest(normalized),"claims":refs,"excluded_claims":excluded,
        "all_material_claims_enumerated":True,"no_external_claims":no_external_claims,
        "primary_required":primary,"reviewer":"verifier_specialist","semantic_verified":False}

def validate_claim_inventory(receipt,records,primary,*,claim_index=None):
    """Validate against current evidence; a trusted synchronous caller may reuse its index."""
    if (not isinstance(receipt,dict) or receipt.get("reviewer")!="verifier_specialist"
            or receipt.get("all_material_claims_enumerated") is not True
            or receipt.get("semantic_verified") is not False or not _hash(receipt.get("text_sha256"))
            or receipt.get("primary_required") is not primary
            or type(receipt.get("no_external_claims")) is not bool):
        return False
    refs=receipt.get("claims")
    if not isinstance(refs,list) or len(refs)>128 or receipt["no_external_claims"]!=(len(refs)==0):
        return False
    index=research_claim_index(records) if claim_index is None else claim_index
    excluded=receipt.get("excluded_claims",[])
    if not isinstance(excluded,list) or len(excluded)>128 or any(not _hash(key) or key not in index or index[key]["unreviewed"] for key in excluded) or len(set(excluded))!=len(excluded):
        return False
    seen=set()
    for ref in refs:
        if not isinstance(ref,dict) or ref.get("mapping","exact") not in ("exact","reviewed_paraphrase","disclosed_unresolved") or not _hash(ref.get("claim_sha256")) or not _hash(ref.get("excerpt_sha256")):
            return False
        pair=(ref["claim_sha256"],ref["excerpt_sha256"])
        row=index.get(pair[0])
        if pair in seen or not row or pair[0] in excluded:return False
        if ref.get("mapping")=="disclosed_unresolved":
            if row["unreviewed"] or _eligible(row,primary):return False
        elif not _eligible(row,primary):return False
        seen.add(pair)
    return True


def inventory_disposition_coverage(receipts,records,primary,*,claim_index=None):
    """Combine independently reviewed outputs. Unreviewed observations and
    unsupported factual assertions never become a supported claim."""
    index=research_claim_index(records) if claim_index is None else claim_index
    groups={row["group_id"]:row for row in index.values()}
    supported=set();disclosed=set();excluded=set()
    for receipt in receipts:
        if not validate_claim_inventory(receipt,records,primary,claim_index=index):continue
        for ref in receipt["claims"]:
            group=index[ref["claim_sha256"]]["group_id"]
            if ref.get("mapping")=="disclosed_unresolved":disclosed.add(group)
            else:supported.add(group)
        excluded.update(index[key]["group_id"] for key in receipt.get("excluded_claims",[]))
    unresolved={key for key,row in groups.items() if not _eligible(row,primary)}
    return {"supported_delivered_groups":len(supported),"disclosed_unresolved_groups":len(disclosed),
        "reviewed_excluded_groups":len(excluded-supported-disclosed),
        "unaccounted_unresolved_groups":len(unresolved-disclosed-excluded),
        "unreviewed_groups":sum(bool(row["unreviewed"]) for row in groups.values())}
