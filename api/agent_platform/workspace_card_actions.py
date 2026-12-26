"""Selection-bound, authenticated native result actions.

Only completed owner-scoped chat receipts can identify a source. The browser
can select a card and a narrowly defined operation, never route a provider,
choose another account or pass arbitrary tool arguments.
"""
import json
import re
from fastapi import HTTPException

from .workspace_results import result_binding
from .mcp_connections import ConnectionDenied


async def lookup(db, owner, conversation_id, request_id, ref):
    raw=await db.fetchval("""SELECT r.response FROM dz_first_party_chat_requests r
        JOIN dz_first_party_conversations c ON c.id=r.conversation_id AND c.owner_id=r.owner_id
        WHERE r.owner_id=$1 AND r.conversation_id=$2 AND r.request_id=$3 AND r.status='completed'
        AND r.updated_at>now()-interval '1 day'""",owner,conversation_id,request_id)
    data=json.loads(raw) if isinstance(raw,str) else raw
    if not isinstance(data,dict) or data.get("dispatch")!="dragonzpyder_first_party" or data.get("status")!="completed":
        raise HTTPException(404,"Current source result unavailable")
    cards=data.get("workspace_cards")
    if not isinstance(cards,list) or len(cards)>24:
        raise HTTPException(404,"Current source result unavailable")
    found=[c for c in cards if isinstance(c,dict) and c.get("source_ref")==ref]
    if len(found)!=1:
        raise HTTPException(404,"Source selection unavailable or ambiguous")
    card=found[0]
    b=card.get("source_binding")
    if not isinstance(b,dict) or b.get("service") not in {"gmail","calendar"}:
        raise HTTPException(404,"Source selection unavailable")
    projected=result_binding(b.get("service"),b.get("account"),b.get("item"),b.get("calendar"))
    if projected!={"source_ref":ref,"source_binding":b} or card.get("kind")!={"gmail":"email","calendar":"event"}[b["service"]]:
        raise HTTPException(404,"Source selection unavailable")
    return b


def operation(binding, action, title):
    """No guessed account, destination, IDs or arbitrary parameters."""
    if action=="read_message" and binding["service"]=="gmail" and title is None:
        return "get_message", {"messageId":binding["item"],"messageFormat":"PLAIN_TEXT"}, "read"
    if action=="edit_event_title" and binding["service"]=="calendar" and isinstance(title,str) and 1<=len(title.strip())<=200 and title==title.strip() and not re.search(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]",title):
        return "update_event", {"calendarId":binding["calendar"],"eventId":binding["item"],"summary":title}, "action"
    raise ConnectionDenied("Unsupported source operation")
