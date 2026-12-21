"""Owner-scoped, bounded database observations for deterministic workflows."""
from typing import Literal
from langchain_core.tools import tool, ToolException
from .capability_hub import WorkflowContract, with_workflow_contract

Resource = Literal["conversations", "uploads", "generated_files", "completed_chat_requests"]
QUERIES = {
    "conversations": "SELECT count(*) FROM dz_first_party_conversations WHERE owner_id=$1",
    "uploads": "SELECT count(*) FROM dz_agent_artifacts WHERE owner_id=$1 AND direction='upload' AND storage_state='ready'",
    "generated_files": "SELECT count(*) FROM dz_agent_artifacts WHERE owner_id=$1 AND direction='generated' AND storage_state='ready'",
    "completed_chat_requests": "SELECT count(*) FROM dz_first_party_chat_requests WHERE owner_id=$1 AND status='completed'",
}
STATE_CONTRACTS = {
    "workflow_state_count": WorkflowContract("Owner-scoped resource count: count (integer), resource", "read"),
}


def state_tools(*, owner=None, db_factory=None, authorize=None):
    """Absent authority yields a schema-only candidate which cannot execute."""
    @tool
    async def workflow_state_count(resource: Resource) -> dict:
        """Count authorized personal resources for scheduled conditions; no raw SQL, owner IDs or platform logs."""
        if not owner or db_factory is None or authorize is None:
            raise ToolException("State observation not authorized in this context")
        await authorize()
        async with db_factory() as db:
            count = await db.fetchval(QUERIES[resource], owner)
        await authorize()
        return {"resource": resource, "count": int(count)}

    return [with_workflow_contract(workflow_state_count, STATE_CONTRACTS["workflow_state_count"])]
