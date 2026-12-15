"""Conservative, bounded personal knowledge interpretation.

No model calls, embedding transport, new authority or transcript ingestion.
All inputs are explicit user-reviewed recall-enabled records, or a proposed
user-authored excerpt awaiting review. Rules improve relevance without
pretending to be a semantic embedding service.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

STOP=frozenset("a an and are as at be by can could do does for from had has have how i in is it me my of on or our please should so than that the their them then there these they this to use was we what when where which who will with would you your".split())
GROUPS=(
    ("brief","concise","short","succinct","brevity"),
    ("detailed","thorough","comprehensive","depth","elaborate"),
    ("beginner","novice","introductory","simple"),
    ("expert","advanced","technical","specialist"),
    ("code","coding","programming","software","development","repository","github"),
    ("research","papers","literature","scholarly","academic"),
    ("spreadsheet","sheets","excel","tabular","worksheet"),
    ("presentation","slides","powerpoint","deck"),
    ("document","docs","docx","report","writing"),
    ("visual","visualization","visualizations","chart","charts","plot","plots","graph"),
    ("layout","workspace","interface","dashboard"),
    ("goal","goals","objective","objectives","target","plan"),
    ("project","projects","workstream"),
)
# These phrases are intentionally limited to ordinary interaction preferences.
# No inferred health, religion, political traits, demographics or credentials.
PREFERENCE_RULES={
    "answer_detail":(
        ("concise",r"(?:brief|concise|short|succinct) (?:answers|responses|explanations)"),
        ("detailed",r"(?:detailed|thorough|comprehensive) (?:answers|responses|explanations)"),
    ),
    "explanation_level":(
        ("introductory",r"(?:beginner[- ]friendly|introductory|simple) explanations"),
        ("technical",r"(?:technical|advanced|expert[- ]level) explanations"),
    ),
    "presentation":(
        ("visual",r"(?:charts and graphs|visual explanations|visual summaries)"),
        ("text",r"(?:text[- ]only|plain[- ]text) (?:answers|responses|summaries)"),
    ),
    "interaction":(
        ("guided",r"(?:step[- ]by[- ]step|guided) (?:instructions|guidance)"),
        ("direct",r"(?:direct answers|answer[- ]first responses)"),
    ),
}
PREFIX=r"(?:i (?:prefer|like|want)|my preference is|please remember(?: that)? i prefer)"
# Whole-statement matching, not sentiment inference or extracting instructions
# hidden inside longer text. Negation, quotation and unrelated content fail.
def normalized(value):
    return " ".join(unicodedata.normalize("NFKC",value).casefold().split())

def preference_statement(value):
    if not isinstance(value,str) or not 1<=len(value)<=240:
        return None
    text=normalized(value).rstrip(".!")
    for key,options in PREFERENCE_RULES.items():
        for choice,pattern in options:
            if re.fullmatch(PREFIX+r"\s+"+pattern,text):
                return key,choice
    return None

def proposed_preference(value):
    """Return only an explicit, complete preference statement for review."""
    match=preference_statement(value)
    return {"content":value.strip(),"category":match[0],"value":match[1],"requires_confirmation":True} if match else None

def tokens(value):
    return [t for t in re.findall(r"[^\W_]+",normalized(value),flags=re.UNICODE) if len(t)>1 and t not in STOP]

def concepts(value):
    ts=set(tokens(value))
    return {i for i,group in enumerate(GROUPS) if ts.intersection(group)}

def rank_memories(records,query,limit=5):
    """Exact phrase plus discriminative token and curated concept matches.

    At most 200 owner-filtered records, no remote service and no history scan.
    Stable input order (newest first) resolves score ties. Never return a
    stored-only record, even if a caller accidentally supplies one.
    """
    if not isinstance(query,str) or not 1<=len(query.strip())<=200:
        raise ValueError("Use a specific memory search term")
    if type(limit) is not int or not 1<=limit<=5:
        raise ValueError("Invalid memory retrieval bound")
    q=normalized(query)
    qt=set(tokens(query))
    qc=concepts(query)
    eligible=[r for r in records[:200] if r.get("recall_in_chat") is True and isinstance(r.get("content"),str)]
    docs=[set(tokens(r["content"])) for r in eligible]
    frequency=Counter(t for doc in docs for t in doc)
    scored=[]
    seen=set()
    for i,(row,doc) in enumerate(zip(eligible,docs)):
        body=normalized(row["content"])
        if body in seen:continue
        seen.add(body)
        exact=bool(q and q in body)
        overlap=qt&doc
        shared=qc&concepts(row["content"])
        if not exact and not overlap and not shared:continue
        score=(8 if exact else 0)+sum(2/(1+frequency[t]/max(1,len(docs))) for t in overlap)+1.5*len(shared)
        if qt:score+=2*len(overlap)/len(qt)
        scored.append((-score,i,row))
    return [row for _,_,row in sorted(scored,key=lambda x:(x[0],x[1]))[:limit]]

def preference_profile(records):
    """Interpret only explicitly saved, recall-enabled preference statements.

    Conflicting values are surfaced, not guessed from recency or frequency.
    Old free-text records remain valid knowledge, without implying that an
    inferred preference is fact or binding instruction.
    """
    by_key={}
    for row in records[:200]:
        if row.get("recall_in_chat") is not True:continue
        match=preference_statement(row.get("content"))
        if not match:continue
        key,value=match
        by_key.setdefault(key,{}).setdefault(value,[]).append(str(row["id"]))
    result={}
    for key,values in by_key.items():
        if len(values)==1:
            value,ids=next(iter(values.items()))
            result[key]={"status":"explicit","value":value,"memory_ids":ids[:5]}
        else:
            result[key]={"status":"conflict","choices":[{"value":v,"memory_ids":ids[:5]} for v,ids in values.items()]}
    return result
