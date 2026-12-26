"""Composition root for durable provider adapters."""
from dataclasses import dataclass
from typing import Any
from .capability_hub import (DurableCapabilityProvider, DurableCapabilityRegistry,
                            declared_workflow_contracts)


@dataclass(frozen=True, repr=False)
class BindingContext:
    owner: str
    authorize: Any
    db_factory: Any
    app_state: Any
    run_id: Any
    attachment_ids: tuple
    telemetry: Any = None
    durable_goal_id: Any = None
    durable_expected_names: tuple = ()


def surface_contracts(plan):
    from .surfaces import SURFACES
    return declared_workflow_contracts(SURFACES.bind(
        product="dragonzpyder",name=plan.client_surface,modality="text").tools)


async def bind_surface(plan,context,names):
    from .surfaces import SURFACES
    return SURFACES.bind(product="dragonzpyder",name=plan.client_surface,modality="text").tools


def appearance_contracts(plan):
    from .product_appearance import APPEARANCE_WORKFLOW_CONTRACTS
    return APPEARANCE_WORKFLOW_CONTRACTS if plan.allow_appearance else {}


async def bind_appearance(plan,context,names):
    from .product_appearance import appearance_tools
    if not getattr(context.app_state,"personal_appearance_ready",False):
        raise PermissionError("Appearance capability unavailable")
    return appearance_tools(owner=context.owner,db_factory=context.db_factory,authorize=context.authorize)


def workspace_value_contracts(plan):
    from .first_party_chat import WORKSPACE_VALUE_CONTRACTS
    return WORKSPACE_VALUE_CONTRACTS


async def bind_workspace_values(plan,context,names):
    from .first_party_chat import workspace_value_tools
    if not getattr(context.app_state,"personal_workspace_values_ready",False):
        raise PermissionError("Workspace dataset capability unavailable")
    return workspace_value_tools(owner=context.owner,conversation_id=plan.conversation_id,
        db_factory=context.db_factory,authorize=context.authorize,durable=True)


def workspace_layout_contracts(plan):
    from .first_party_chat import WORKSPACE_LAYOUT_CONTRACTS
    return WORKSPACE_LAYOUT_CONTRACTS


async def bind_workspace_layout(plan,context,names):
    from .first_party_chat import workspace_layout_tools
    if not getattr(context.app_state,"personal_conversation_layouts_ready",False):
        raise PermissionError("Workspace layout capability unavailable")
    return workspace_layout_tools(owner=context.owner,conversation_id=plan.conversation_id,
        db_factory=context.db_factory,authorize=context.authorize,durable=True)


def shared_application_contracts(plan):
    from .first_party_chat import SHARED_APPLICATION_CONTRACTS
    return SHARED_APPLICATION_CONTRACTS

async def bind_shared_application(plan,context,names):
    from .first_party_chat import shared_application_tools
    if not getattr(context.app_state,'personal_shared_applications_ready',False):
        raise PermissionError('Shared application capability unavailable')
    return shared_application_tools(owner=context.owner,db_factory=context.db_factory,
        authorize=context.authorize,durable=True)


def memory_contracts(plan):
    from .memory import MEMORY_WORKFLOW_CONTRACTS
    return MEMORY_WORKFLOW_CONTRACTS


async def bind_memory(plan,context,names):
    import os
    from .memory import native_memory_tools
    if (not getattr(context.app_state,"personal_memory_ready",False)
            or os.getenv("DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED","1")!="1"):
        raise PermissionError("Memory recall unavailable")
    return native_memory_tools(owner=context.owner,db_factory=context.db_factory,
                               authorize=context.authorize,telemetry=context.telemetry)


def account_contracts(plan):
    from .user_context import ACCOUNT_WORKFLOW_CONTRACTS
    return ACCOUNT_WORKFLOW_CONTRACTS


async def bind_account(plan,context,names):
    import os
    from identity.http_bridge import _identity_db
    from .user_context import UserContext,user_context_tools
    return user_context_tools(UserContext(
        owner=context.owner,authorize=context.authorize,identity_db=_identity_db,
        conversation_db=context.db_factory,connections=getattr(context.app_state,"mcp_connections",None),
        selected_connections=tuple(plan.mcp_connection_ids),
        interaction_modality="scheduled",conversation_id=str(plan.conversation_id),
        appearance_ready=bool(getattr(context.app_state,"personal_appearance_ready",False)),
        memory_recall_ready=bool(getattr(context.app_state,"personal_memory_ready",False)
            and os.getenv("DRAGONZPYDER_PERSONAL_MEMORY_RECALL_ENABLED","1")=="1")))


def media_contracts(plan):
    from .media_tools import MEDIA_WORKFLOW_CONTRACTS
    return MEDIA_WORKFLOW_CONTRACTS if plan.allow_media else {}


async def bind_media(plan,context,names):
    from .media_tools import MediaRun,media_tools
    run=MediaRun(owner=context.owner,run_id=context.run_id,allowed_ids=list(context.attachment_ids),
                 db_factory=context.db_factory,authorize=context.authorize,http=context.app_state.http,
                 durable_goal_id=context.durable_goal_id,durable_expected_names=context.durable_expected_names)
    return media_tools(run)


def mcp_contracts(plan):
    if not plan.mcp_connection_ids:
        return {}
    from .mcp_managed_catalog import MCP_READ_WORKFLOW_CONTRACTS
    from .mcp_actions import (WORKFLOW_ACTION_NAME,WORKFLOW_ACTION_CONTRACT,
                              WORKFLOW_ARTIFACT_ACTION_NAME,WORKFLOW_ARTIFACT_ACTION_CONTRACT)
    return {**MCP_READ_WORKFLOW_CONTRACTS,WORKFLOW_ACTION_NAME:WORKFLOW_ACTION_CONTRACT,
            WORKFLOW_ARTIFACT_ACTION_NAME:WORKFLOW_ARTIFACT_ACTION_CONTRACT}


def state_contracts(plan):
    from .workflow_state import STATE_CONTRACTS
    return STATE_CONTRACTS


async def bind_state(plan,context,names):
    from .workflow_state import state_tools
    return state_tools(owner=context.owner,db_factory=context.db_factory,authorize=context.authorize)


REGISTRY=DurableCapabilityRegistry((
    DurableCapabilityProvider("state",state_contracts,bind_state),
    DurableCapabilityProvider("surface",surface_contracts,bind_surface),
    DurableCapabilityProvider("appearance",appearance_contracts,bind_appearance),
    DurableCapabilityProvider("workspace_values",workspace_value_contracts,bind_workspace_values),
    DurableCapabilityProvider("workspace_layout",workspace_layout_contracts,bind_workspace_layout),
    DurableCapabilityProvider("shared_application",shared_application_contracts,bind_shared_application),
    DurableCapabilityProvider("memory",memory_contracts,bind_memory),
    DurableCapabilityProvider("account",account_contracts,bind_account),
    DurableCapabilityProvider("media",media_contracts,bind_media),
    # MCP is already rebound under its phase-specific grants.
    DurableCapabilityProvider("mcp",mcp_contracts),
))
