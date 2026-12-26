"""Deterministic, authorization-scoped candidate retrieval for MCP tools.

No model calls, network requests, or permissions are inferred here. Keep
generic catalog discovery as a fallback. This is a high-precision shortlist
for direct binding, not an intent classifier or authorization decision.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

_STOP = frozenset({
    "a", "an", "the", "i", "me", "my", "our", "your", "please", "can", "could",
    "would", "should", "to", "of", "in", "on", "for", "from", "with", "and",
    "or", "is", "are", "what", "all", "this", "that", "now", "do", "you",
})
_GENERIC = frozenset({"list", "read", "get", "search", "find", "show", "fetch",
                      "lookup", "query", "view", "retrieve", "status", "record",
                      "data", "item", "info", "tool", "details"})
_MUTATION = frozenset({"create", "delete", "remove", "update", "modify", "change",
                       "send", "publish", "write", "buy", "cancel", "approve",
                       "schedule", "execute", "run", "deploy", "transfer"})


def terms(value: str) -> frozenset[str]:
    # Split snake/dotted/kebab and camel/Pascal names before lowercasing.
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value[:12000])
    value = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", value)
    words = re.findall(r"[a-z0-9]+", value.lower())
    def singular(word: str) -> str:
        if len(word) > 4 and word.endswith("ies"):
            return word[:-3] + "y"
        if len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            return word[:-1]
        return word
    return frozenset(singular(w) for w in words if w not in _STOP)


@dataclass(frozen=True)
class Candidate:
    provider_id: str
    tool_name: str
    score: int
    substantive_overlap: int


def rank_candidates(query: str, entries: Iterable[tuple[str, str, Iterable[str]]], *, capability_descriptions=None) -> list[Candidate]:
    query_terms = terms(query)
    ranked = []
    for provider_id, description, capabilities in entries:
        provider_words = terms(provider_id + " " + description[:500])
        for capability in capabilities:
            words = terms(capability)
            if capability_descriptions is not None:
                words |= terms(capability_descriptions.get((provider_id, capability), "")[:300])
            overlap = words & query_terms
            substantive = len(overlap - _GENERIC)
            score = 5 * substantive + 2 * len(overlap & _GENERIC) + len(provider_words & query_terms)
            if score:
                ranked.append(Candidate(provider_id, capability, score, substantive))
    return sorted(ranked, key=lambda c: (-c.score, c.provider_id, c.tool_name))


def direct_candidates(query: str, entries: Iterable[tuple[str, str, Iterable[str]]],
                      *, maximum: int = 3) -> list[Candidate]:
    if not isinstance(query, str) or not query.strip() or len(query) > 12000:
        return []
    if type(maximum) is not int or not 1 <= maximum <= 3:
        raise ValueError("Invalid direct binding limit")
    # Leave mutation or scheduled work to the full harness. The reviewed
    # read allowlist remains the actual security boundary.
    if terms(query) & _MUTATION:
        return []
    ranked = rank_candidates(query, entries)
    relevant = [c for c in ranked if c.substantive_overlap and c.score >= 5]
    # Never select an arbitrary account for the same capability if tied.
    if any(a.tool_name == b.tool_name and a.score == b.score
           and a.provider_id != b.provider_id
           for i, a in enumerate(relevant) for b in relevant[i + 1:]):
        return []
    return relevant[:maximum]

# Small provider-neutral vocabulary for locally reviewed read route hints.
# These are ranking synonyms only, never provider permissions or tool schemas.
_READ_VERBS = (
    frozenset({"search","find","lookup","query","locate","discover"}),
    frozenset({"list","recent","latest","browse","enumerate","upcoming"}),
    frozenset({"read","get","view","show","open","inspect","retrieve","fetch"}),
)
_READ_CONCEPTS = (
    frozenset({"email","mail","gmail","inbox","thread","message"}),
    frozenset({"document","doc","file","drive","attachment"}),
    frozenset({"spreadsheet","sheet","worksheet","cell"}),
    frozenset({"calendar","event","appointment","meeting","availability","freebusy"}),
    frozenset({"task","todo","issue","ticket"}),
    frozenset({"repository","repo","code","git","github"}),
    frozenset({"contact","person","people","directory"}),
    frozenset({"presentation","slides","slide","deck"}),
)
def managed_read_rank(query, entries):
    """Lexically rank only already-bound reviewed reads; no remote discovery."""
    q=terms(query)
    temporal={"recent","latest","upcoming","next","previous","last","today","yesterday","tomorrow","day","week","month","year"}
    verb_words=frozenset().union(*_READ_VERBS)
    substantive_q=q-_GENERIC-temporal-verb_words
    query_concepts={i for i,group in enumerate(_READ_CONCEPTS) if group & q}
    result=[]
    for alias,description,names in entries:
        provider_terms=terms(description)
        provider_concepts={i for i,group in enumerate(_READ_CONCEPTS) if group & provider_terms}
        for name in names:
            words=terms(name)
            tool_concepts={i for i,group in enumerate(_READ_CONCEPTS) if group & words}
            semantic=len(query_concepts & tool_concepts)
            intent=sum(bool(group&q and group&words) for group in _READ_VERBS)
            # A service name is not necessarily the requested object: calendar
            # appointments should rank event reads ahead of listing calendars.
            exact=words&substantive_q
            if substantive_q-provider_terms:
                exact-=provider_terms
            score=6*len(exact)+5*semantic+3*intent+6*len(provider_concepts&query_concepts)+len(provider_terms&q)+2*len(words&q&temporal)
            if score:
                result.append(Candidate(alias,name,score,len(exact)+semantic))
    return sorted(result,key=lambda c:(-c.score,c.provider_id,c.tool_name))


def has_mutation_intent(query):
    return bool(terms(query)&_MUTATION)


def workspace_read_intent(query):
    """High precision read shortlist for Google Workspace, never permission.

    Date-only agendas are different from calendar/account inventory and
    semantic event search. Keep named/resource-specific queries on the general
    catalog rather than guess account or calendar identity.
    """
    if not isinstance(query,str) or has_mutation_intent(query):
        return ()
    q=terms(query)
    lower=query.casefold()
    if contact_email_query(query) is not None:
        return (("googlepeople","search_contacts"),)
    wanted=[]
    if q & {"gmail","email","mail","inbox"} and q & {"latest","recent","inbox","read","show","list","find","search"}:
        wanted.append(("googlegmail","search_threads"))
    inventory=bool(re.search(r"\b(?:list|show|which|what|enumerate)\b[^.!?]{0,25}\bcalendars\b",lower))
    temporal=bool(q & {"today","tomorrow","yesterday","next","last","upcoming","week","month"})
    agenda=bool(q & {"calendar","agenda"} or (q & {"appointment","meeting"} and not q & {"project","workflow","task"}))
    keyword=bool(re.search(r"\b(?:with|about|called|named|matching|keyword|title)\b",lower))
    if agenda and not inventory and temporal and not keyword:
        wanted.append(("googlecalendar","list_events"))
    elif agenda and not inventory and q & {"search","find","lookup"} and keyword:
        wanted.append(("googlecalendar","search_events"))
    return tuple(wanted)


def primary_calendar_day(query,client_timezone,*,now=None):
    """Only an exact, uncomplicated request for my today/tomorrow agenda.

    The device's validated IANA timezone is request context. No assumed UTC;
    the read consists of a local half-open day range and an explicit zone.
    Never parse arbitrary names, multi-calendar queries or other date phrases.
    """
    from datetime import datetime,timedelta
    from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
    if not isinstance(query,str) or not client_timezone or has_mutation_intent(query):
        return None
    lowered=query.casefold().strip()
    if re.search(r"\b(?:all calendars|multiple calendars|shared calendars|list calendars|calendar ids|availability|free time|other calendars|primary and|with|about|time zone|do not|don't|dont|never|not)\b",lowered):
        return None
    match=re.search(r"\b(?:what(?:'s| is) on|show(?: me)?|see|list) my calendar (today|tomorrow)\s*[?.!]?\s*$",lowered)
    if not match:
        return None
    try:
        zone=ZoneInfo(client_timezone)
    except (ValueError,TypeError,ZoneInfoNotFoundError):
        return None
    if now is not None and now.tzinfo is None:
        return None
    local=(now.astimezone(zone) if now is not None else datetime.now(zone)).date()
    day=local+timedelta(days=match[1]=="tomorrow")
    return {"startTime":day.isoformat()+"T00:00:00","endTime":(day+timedelta(days=1)).isoformat()+"T00:00:00","timeZone":client_timezone}


def contact_email_query(query):
    """Exact owner-relative email lookup; no inference of a person's identity.

    Google Contacts searches saved names, not a genealogy. Use the user's
    literal label as a query, present candidates, and require confirmation
    before using any returned address in another operation.
    """
    if not isinstance(query,str) or len(query)>300 or has_mutation_intent(query):
        return None
    text=query.casefold().replace("’","'").strip()
    if re.search(r"\b(?:not|never|don't|dont|your|their|his|her)\b",text):return None
    match=re.fullmatch(r"(?:please )?(?:can you |could you )?(?:tell me )?(?:what(?:'s| is)|find|show(?: me)?|look up|check) my (dad|father|mom|mum|mother|brother|sister|grandma|grandmother|grandpa|grandfather|wife|husband)(?:'s|s)? (?:e-?mail)(?: address)?[?.! ]*",text)
    if not match:return None
    return {"query":match[1],"maxResults":5}
