"""Run-local, progressively discovered native platform capability contract.

The model can request a fixed operation and reviewed capability ID, never an
HTTP route, owner identity, credential, arbitrary function or new authority.
Only explicitly bound native capabilities are visible in this request.
"""
from dataclasses import dataclass
import re
from typing import Any, Awaitable, Callable, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError


@dataclass(frozen=True)
class PlatformBinding:
    capability_id: str
    description: str
    effect: Literal["read","write"]
    arguments: type[BaseModel]
    invoke: Callable[[BaseModel],Awaitable[dict]]
    write_authorized: bool = False
    write_requirement: str | None = None


class PlatformRejected(PermissionError):
    """Trusted binding's definitive pre-dispatch denial."""
    def __init__(self,code="authorization_required"):
        self.code=code
        super().__init__("Native action not dispatched")


class EmptyArguments(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)


class ProjectNameArguments(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    name: str = Field(min_length=1,max_length=80)


def platform_tool(bindings,*,authorize):
    """Trusted composition only; discovery and invocation have separate checks."""
    from langchain_core.tools import tool,ToolException
    bound={}
    for binding in bindings:
        if (not isinstance(binding,PlatformBinding) or binding.capability_id in bound
                or not re.fullmatch(r"[a-z][a-z0-9_.]{2,79}",binding.capability_id)
                or binding.effect not in ("read","write") or not issubclass(binding.arguments,BaseModel)):
            raise ValueError("Invalid platform binding")
        bound[binding.capability_id]=binding

    def descriptor(item):
        return {"capability":item.capability_id,"description":item.description,
                "effect":item.effect,"arguments_schema":item.arguments.model_json_schema(),
                **({"current_request_authorizes_write":item.write_authorized,
                    "requirement":item.write_requirement} if item.effect=="write" else {})}

    @tool("platform")
    async def platform(operation:Literal["discover","describe","invoke"],
                       capability:str|None=None,arguments:dict[str,Any]|None=None)->dict:
        """Use DragonZpyder's own platform features, not an external connected app.
        Discover the bound capabilities or describe one for the exact schema.
        Invoke only a discovered capability. Native Personal Projects are private
        folders in this platform, with no separate connection or login required.
        For a vague request to add a project, ask what to name it; never invent
        a name unless the current user explicitly delegates naming. Do not
        invoke writes not authorized by this request or claim success without a
        confirmed receipt. No arbitrary routes, owner IDs, schedules or refetch
        of unrelated apps are allowed.
        """
        try:
            await authorize(False)
        except Exception:
            raise ToolException("Native platform authorization unavailable") from None
        args={} if arguments is None else arguments
        if operation=="discover":
            if capability is not None or args:
                raise ToolException("Discover accepts no capability or arguments")
            return {"status":"available","scope":"dragonzpyder_personal",
                    "capabilities":[descriptor(item) for item in bound.values()]}
        item=bound.get(capability)
        if item is None:
            raise ToolException("Native capability unavailable in this authorized request")
        if operation=="describe":
            if args:
                raise ToolException("Describe accepts no invocation arguments")
            return {"status":"available",**descriptor(item)}
        try:
            parsed=item.arguments.model_validate(args)
        except ValidationError:
            raise ToolException("Invalid native capability arguments; inspect its schema") from None
        if item.effect=="write" and not item.write_authorized:
            return {"status":"failed","effect_certainty":"not_dispatched","error_code":"authorization_required",
                    "capability":item.capability_id,"message":item.write_requirement or "Explicit user authorization required"}
        try:
            await authorize(item.effect=="write")
        except Exception:
            return {"status":"failed","effect_certainty":"not_dispatched","error_code":"authorization_required",
                    "capability":item.capability_id,"message":"Current native platform authority unavailable"}
        try:
            result=await item.invoke(parsed)
        except PlatformRejected as exc:
            code=exc.code if exc.code in {"authorization_required","invalid_arguments","policy_denied"} else "policy_denied"
            return {"status":"failed","effect_certainty":"not_dispatched","error_code":code,
                    "capability":item.capability_id,"message":"The request does not authorize this exact native action, or its resource constraint was not satisfied."}
        except Exception:
            # A store/commit failure is not proof of either success or absence.
            # Do not retry unknown writes by guessing a new resource identity.
            return {"status":"outcome_unconfirmed" if item.effect=="write" else "failed",
                    "effect_certainty":"unconfirmed" if item.effect=="write" else "not_applicable",
                    "capability":item.capability_id,"error_code":"effect_unconfirmed" if item.effect=="write" else "storage_unavailable",
                    "message":"Native platform action could not be verified; inspect the persisted state before retrying"}
        return {"status":"confirmed" if item.effect=="write" else "available",
                "capability":item.capability_id,**result}

    platform.handle_tool_error=True
    platform.handle_validation_error="Invalid native platform operation or arguments"
    return platform


def personal_project_bindings(*,owner,request_id:UUID,db_factory,authorize,intent,receipts):
    """First interactive native platform family. Not a durable workflow grant."""
    from .personal_projects import list_owned_projects,create_owned_project,project_name,request_project_id

    async def list_projects(_):
        async with db_factory() as db:
            data=await list_owned_projects(db,owner,include_conversations=False)
        await authorize(False)
        return {"projects":data}

    async def create_project(args):
        try:
            name=project_name(args.name)
        except HTTPException:
            raise PlatformRejected("invalid_arguments") from None
        if not intent.permits(name):
            raise PlatformRejected()
        ident=request_project_id(owner,request_id)
        async def before_write():
            try:
                await authorize(True)
            except Exception:
                raise PlatformRejected() from None
        async with db_factory() as db:
            try:
                result=await create_owned_project(db,owner,ident,name,authorize=before_write)
            except HTTPException as error:
                # These are the existing service's definitive validation/cap
                # and identity-conflict checks, before any project insert.
                if error.status_code in (409,422):
                    raise PlatformRejected("invalid_arguments" if error.status_code==422 else "policy_denied") from None
                raise
        receipt={"capability":"personal.projects.create","effect_certainty":"confirmed",
                 "project_id":result["id"],"name":result["name"],"created":result["created"]}
        if not any(row["project_id"]==receipt["project_id"] for row in receipts):
            receipts.append(receipt)
        return {"effect_certainty":"confirmed","project_id":result["id"],"name":result["name"],
                "created":result["created"],"receipt":receipt}

    return [
        PlatformBinding("personal.projects.list","List only this user's native Personal Projects","read",EmptyArguments,list_projects),
        PlatformBinding("personal.projects.create","Create one private Personal Project with exact name and committed readback",
                        "write",ProjectNameArguments,create_project,
                        write_authorized=intent.can_create,
                        write_requirement="Ask the user for the exact project name or explicit authorization to choose one; do not connect an external app."),
    ]
