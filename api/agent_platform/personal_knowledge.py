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
    "execution_tradeoff":(
        ("economy",r"(?:low[- ]cost|cost[- ]efficient|budget[- ]friendly) execution"),
        ("speed",r"(?:fast|low[- ]latency) execution"),
        ("quality",r"(?:quality[- ]first|high[- ]quality) execution"),
    ),
    "execution_visibility":(
        ("progress",r"(?:visible progress|step[- ]by[- ]step progress) updates"),
        ("results",r"(?:results[- ]only|final[- ]result) updates"),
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
    match=preference_identity(value)
    if not match:
        return None
    scope,category,choice=match
    candidate={"content":value.strip(),"category":category,"value":choice,"requires_confirmation":True}
    if scope is not None:
        candidate["scope"]=scope
    return candidate

def tokens(value):
    return [t for t in re.findall(r"[^\W_]+",normalized(value),flags=re.UNICODE) if len(t)>1 and t not in STOP]

def concepts(value):
    ts=set(tokens(value))
    return {i for i,group in enumerate(GROUPS) if ts.intersection(group)}

def rank_memories(records,query,limit=5):
    """Rank up to 200 permitted records, consolidating equivalent recall views.

    Only identical source text or complete, explicitly recognized
    preference statements share a group. Case-sensitive facts remain distinct.
    Contradictory preferences and
    arbitrary free-text facts remain distinct. Select the best matching
    source within each group, preserving stable input order for ties.
    Consolidation is derived on read; no source records are changed.
    """
    if not isinstance(query,str) or not 1<=len(query.strip())<=200:
        raise ValueError("Use a specific memory search term")
    if type(limit) is not int or not 1<=limit<=5:
        raise ValueError("Invalid memory retrieval bound")
    q=normalized(query)
    qt=set(tokens(query))
    qc=concepts(query)
    groups={}
    for i,row in enumerate(records[:200]):
        if row.get("recall_in_chat") is not True or not isinstance(row.get("content"),str):
            continue
        content=row["content"]
        body=normalized(content)
        key=knowledge_group_key(content)
        groups.setdefault(key,[]).append((i,row,body,set(tokens(content)),concepts(content)))
    # Repeated equivalent memories must not inflate document frequency.
    frequency=Counter(t for group in groups.values() for t in set().union(*(x[3] for x in group)))
    scored=[]
    for group in groups.values():
        best=None
        for i,row,body,doc,concept in group:
            exact=bool(q and q in body)
            overlap=qt&doc
            shared=qc&concept
            if not exact and not overlap and not shared:
                continue
            score=(8 if exact else 0)+sum(2/(1+frequency[t]/max(1,len(groups))) for t in sorted(overlap))+1.5*len(shared)
            if qt:
                score+=2*len(overlap)/len(qt)
            candidate=(-score,i,row)
            if best is None or candidate[:2]<best[:2]:
                best=candidate
        if best is not None:
            scored.append(best)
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


def consolidated_knowledge(records):
    """Lossless, derived grouping of approved recall sources.

    Group only exact text and explicitly recognized equivalent preferences.
    Never treat embedding proximity as equivalence or overwrite a source.
    Source IDs preserve provenance; changes/deletion take effect on next read.
    """
    grouped={}
    for row in records[:200]:
        if row.get("recall_in_chat") is not True or not isinstance(row.get("content"),str):
            continue
        text=row["content"]
        match=preference_identity(text)
        key=knowledge_group_key(text) if match else ("exact_text",text)
        if key not in grouped:
            grouped[key]={"kind":key[0],"representative_id":str(row["id"]),
                          "representative":text,"source_ids":[]}
            if match:
                scope,category,value=match
                grouped[key].update(category=category,value=value)
                if scope is not None:
                    grouped[key]["scope"]=scope
        ids=grouped[key]["source_ids"]
        if str(row["id"]) not in ids:
            ids.append(str(row["id"]))
    duplicates=[g for g in grouped.values() if len(g["source_ids"])>1]
    return {"source_count":sum(len(g["source_ids"]) for g in grouped.values()),
            "distinct_count":len(grouped),"equivalent_groups":duplicates,
            "policy":"non_destructive_explicit_equivalence"}

TASK_PREFERENCE_SCOPES=("research","authoring","analysis","engineering","business","learning","spatial","apps")


def preference_identity(value):
    """Return (scope or None, category, value); never merge different scopes."""
    if not isinstance(value,str) or not 1<=len(value)<=240 or "\n" in value or "\r" in value:
        return None
    global_match=preference_statement(value)
    if global_match:
        return (None,*global_match)
    match=re.fullmatch(r"for ("+"|".join(TASK_PREFERENCE_SCOPES)+r"),? (.+)",normalized(value))
    if match:
        preference=preference_statement(match[2])
        if preference:
            return (match[1],*preference)
    return None


def knowledge_group_key(content):
    match=preference_identity(content)
    if not match:
        return ("text",content)
    scope,category,choice=match
    return ("preference",category,choice) if scope is None else ("scoped_preference",scope,category,choice)


def scoped_preference_profile(records):
    """Separate explicitly saved task preferences from global preferences.

    Exact whole-statement scopes only. No inferred task, automatic write,
    or expansion of the existing execution-authority contract.
    """
    groups={}
    for row in records[:200]:
        if row.get("recall_in_chat") is not True:
            continue
        text=row.get("content")
        identity=preference_identity(text)
        if not identity or identity[0] is None:
            continue
        match=re.fullmatch(r"for ("+"|".join(TASK_PREFERENCE_SCOPES)+r"),? (.+)",normalized(text))
        groups.setdefault(identity[0],[]).append({**row,"content":match[2]})
    return {scope:preference_profile(rows) for scope,rows in groups.items()}
