"""Trusted event descriptors, shared by publishers and workflow discovery.

Semantic descriptors retain reviewed committed-result publishers. Native HTTP
operation descriptors are generated from mounted, eligible authenticated routes.
No credentials, bodies, raw URLs or user-generated event types are admitted.
"""
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

@dataclass(frozen=True)
class EventSpec:
    source: str
    description: str
    fields: dict[str, str]
    title: str = ""
    category: str = ""
    aliases: tuple[str, ...] = ()

# These nine reviewed publishers have actual business semantics. Aliases
# describe trigger intent, not additional publishers or authorization grants.
EVENTS = {
    "library.file.uploaded": EventSpec("library", "A new authenticated Library upload is ready",
        {"content_type":"string","size":"integer","pdf_header":"boolean"},
        "File uploaded", "Files", ("upload file", "upload PDF", "add file to library", "upload document")),
    "library.file.generated": EventSpec("library", "A generated artifact passed publication integrity checks",
        {"content_type":"string","size":"integer"},
        "Generated file published", "Files", ("generate artifact", "generated document", "file generation completed")),
    "library.file.deleted": EventSpec("library", "A Library file was deleted", {},
        "File deleted", "Files", ("delete file", "remove document")),
    "user.session.surface.ui.changed": EventSpec("appearance",
        "The authenticated owner committed a changed account appearance revision", {"revision":"integer"},
        "Account appearance changed", "Appearance", ("change theme", "switch dark mode", "update appearance")),
    "memory.created": EventSpec("memory", "A new consented memory record was saved", {},
        "Memory saved", "Memory", ("save memory", "create memory", "remember something")),
    "memory.deleted": EventSpec("memory", "A memory record was deleted", {},
        "Memory deleted", "Memory", ("delete memory", "forget memory", "remove saved memory")),
    "chat.request.completed": EventSpec("chat",
        "A foreground chat request completed with a committed receipt, excluding workflow controls", {},
        "Chat request completed", "Conversations", ("chat finished", "assistant response completed")),
    "workflow.completed": EventSpec("workflows", "All required workflow phases committed their receipts", {},
        "Workflow completed", "Workflows", ("workflow finished", "workflow succeeded")),
    "workflow.failed": EventSpec("workflows", "A workflow reached a blocked or uncertain terminal state",
        {"state":"string"}, "Workflow failed", "Workflows", ("workflow blocked", "workflow failure")),
}

# API descriptors are populated once per serving process by the native middleware.
_API_EVENTS = {}


def set_api_events(specs):
    _API_EVENTS.clear()
    _API_EVENTS.update(specs)


def is_api_event(event_type):
    return event_type in _API_EVENTS


def _spec(event_type):
    return EVENTS.get(event_type) or _API_EVENTS.get(event_type)


class EventFilter(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    field: str=Field(min_length=1,max_length=40)
    op: Literal["eq","ne","lt","lte","gt","gte"]
    value: str|int|bool

def _valid(value,kind):
    return ((kind=="string" and type(value) is str and 0<len(value)<=200)
            or (kind=="integer" and type(value) is int and 0<=value<=2**53-1)
            or (kind=="boolean" and type(value) is bool))

def describe(event_type):
    spec=_spec(event_type)
    if spec is None:
        raise ValueError("Unknown or unavailable event source")
    return {"type":event_type,"source":spec.source,"description":spec.description,"fields":dict(spec.fields),
            "title":spec.title or event_type,"category":spec.category or spec.source,
            "aliases":list(spec.aliases),
            "semantics":"http_operation" if spec.source=="native_api" else "committed_business_event",
            "operators":{"string":["eq","ne"],"boolean":["eq","ne"],"integer":["eq","ne","lt","lte","gt","gte"]},
            "delivery":"one_shot","scope":"authenticated_owner"}

# Small reusable vocabulary, not a table of API operations. Search is local,
# deterministic and read-only; never infer a grant from a search hit.
_STOP = frozenset("a an the i me my our we you your whenever when everytime every time any if on after before upon to of in for with by is are was were it its this that successfully successful authenticated trigger triggers event events native please".split())
_WORD_GROUPS = {
    "create": "create created creates creating new add added adding",
    "change": "change changed changes changing update updated updates updating edit edited editing modify modified patch revise write written",
    "read": "read reads reading retrieve retrieved retrieving retrieval get gets getting fetch fetched view viewed open opened opening",
    "delete": "delete deleted deleting remove removed removing forget forgotten",
    "upload": "upload uploaded uploading uploads",
    "save": "save saved saving saves",
    "cancel": "cancel canceled cancelled cancelling canceling stop stopped stopping",
    "complete": "complete completed completion completes completing finish finished succeeded",
    "generate": "generate generated generating generation",
    "fail": "fail failed failure failures failing",
    "connect": "connect connected connecting connection connections",
    "list": "list listed listing",
    "conversation": "conversation conversations chat chats",
    "appearance": "appearance theme themes",
    "file": "file files document documents artifact artifacts",
    "application": "application applications app apps",
    "workflow": "workflow workflows automation automations",
    "memory": "memory memories",
}
_CANONICAL = {word: key for key, words in _WORD_GROUPS.items() for word in words.split()}
_ACTIONS = frozenset(("create","change","read","delete","upload","save","cancel","complete",
                      "generate","fail","connect","list"))


def _terms(text):
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return frozenset(_CANONICAL.get(w, w[:-1] if len(w)>3 and w.endswith("s") and not w.endswith("ss") else w)
                     for w in words if w not in _STOP)


def discover(query=""):
    """Return ranked real descriptors; blank enumerates the complete catalogue.

    Exact/prefix technical lookups stay possible. Natural-language matching
    requires a subject overlap when one is supplied, rewards coverage and
    title/alias relevance, and prefers a committed event only on equal intent
    relevance. A hit is a candidate, not proof of the user's intended trigger.
    """
    catalogue = {**EVENTS, **_API_EVENTS}
    query = query.strip().casefold()
    if not query:
        return [describe(k) for k in catalogue]
    if query in catalogue:
        return [describe(query)]
    if query == "api" or query.startswith("api.") or any(c in query for c in ":/") or re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)+", query):
        return [describe(k) for k in catalogue if query in k.casefold()]
    wanted = _terms(query)
    if not wanted:
        return []
    subjects = wanted - _ACTIONS
    ranked = []
    for key, spec in catalogue.items():
        title_terms = _terms(spec.title)
        aliases = [_terms(a) for a in spec.aliases]
        primary = title_terms.union(*aliases)
        secondary = _terms(" ".join((key, spec.category, spec.source, spec.description)))
        matched = wanted & (primary | secondary)
        if not matched or (subjects and not matched & subjects):
            continue
        # Full action+subject coverage beats a generic category match. Avoid
        # diluting exact aliases with unrelated words from the HTTP template.
        best_phrase, specificity = max(((len(wanted & a), -len(a - wanted))
                                        for a in [title_terms, *aliases]), default=(0, 0))
        score = (len(matched), best_phrase, len(wanted & primary),
                 spec.source != "native_api", len(wanted & title_terms), specificity)
        ranked.append((score, key))
    ranked.sort(key=lambda row: (tuple(-n for n in row[0]), row[1]))
    return [describe(k) for _, k in ranked]


def _delivery_spec(event_type):
    spec = _spec(event_type)
    if spec is None and isinstance(event_type, str) and event_type.startswith("api."):
        # Only used for trusted persisted outbox delivery; admission still
        # requires a currently mounted operation via validate_filters.
        return EventSpec("native_api", "Historical HTTP observation", {"status_code": "integer"})
    return spec


def validate_data(event_type,data, *, delivery=False):
    spec=_delivery_spec(event_type) if delivery else _spec(event_type)
    if spec is None or type(data) is not dict or set(data)!=set(spec.fields):
        raise ValueError("Event schema mismatch")
    if not all(_valid(data[k],kind) for k,kind in spec.fields.items()):
        raise ValueError("Event field type mismatch")
    return data

def validate_filters(event_type,filters, *, delivery=False):
    spec=_delivery_spec(event_type) if delivery else _spec(event_type)
    if spec is None or len(filters)>8:
        raise ValueError("Unsupported event or filter count")
    out=[]
    for raw in filters:
        f=EventFilter.model_validate(raw)
        kind=spec.fields.get(f.field)
        if not _valid(f.value,kind) or (kind!="integer" and f.op not in ("eq","ne")):
            raise ValueError("Unsupported event filter")
        out.append(f.model_dump())
    return out

def matches(event_type,data,filters):
    validate_data(event_type,data,delivery=True)
    for f in validate_filters(event_type,filters,delivery=True):
        a,b=data[f["field"]],f["value"]
        op=f["op"]
        if op=="eq": ok=a==b
        elif op=="ne": ok=a!=b
        elif op=="lt": ok=a<b
        elif op=="lte": ok=a<=b
        elif op=="gt": ok=a>b
        else: ok=a>=b
        if not ok:
            return False
    return True
