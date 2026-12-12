"""Read-only, administrator-gated API reference for the live FastAPI app.

The schema is derived from registered routes, including hidden aliases. The
gateway's catch-all dispatch requires a separate concrete-operation inventory.
No credential values, environment dumps or backend source are returned.
"""
from copy import copy, deepcopy
import inspect
import re

from fastapi import Request, HTTPException
from fastapi.openapi.utils import get_openapi
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
try:
    from fastapi.routing import RouteContext, iter_route_contexts
except ImportError:  # FastAPI versions which eagerly flatten included routers
    RouteContext = None
    iter_route_contexts = None

METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
DOC_PATHS = {"/docs", "/docs/openapi.json"}
CATCH_ALL = "/{prefix:path}"
COOKIE = "__Host-dz_identity"
AUTH = "Authorization: Bearer <credential>"
SESSION = "Cookie: __Host-dz_identity=<active session>"
CSRF = "X-DZ-CSRF: <session CSRF token>"
ORIGIN = "Origin: <configured identity issuer (normally https://dragonzpyder.xyz)>"
JSON = "Content-Type: application/json"
SCHEMES = {
    "ServiceBearer": {"type": "http", "scheme": "bearer", "description": "Application-scoped service credential; not a user session."},
    "AdminBearer": {"type": "http", "scheme": "bearer", "description": "Operator/admin credential; never use in an ordinary client."},
    "AgentBearer": {"type": "http", "scheme": "bearer", "description": "Dedicated agent gateway service credential."},
    "PersonalBackendBearer": {"type": "http", "scheme": "bearer", "description": "Dedicated personal backend credential."},
    "WorkerBearer": {"type": "http", "scheme": "bearer", "description": "Dedicated workflow or voice worker credential, scoped by operation."},
    "IdentityCookie": {"type": "apiKey", "in": "cookie", "name": COOKIE},
    "VoiceGrant": {"type": "http", "scheme": "bearer", "description": "Delegated voice-session grant; not a general API key."},
}

def field(name, where, required=False, description="", schema=None):
    return {"name": name, "in": where, "required": required, "description": description,
            "schema": schema or {"type": "string"}}

def add_param(op, param):
    if not any(p.get("name", "").lower() == param["name"].lower()
               and p.get("in") == param["in"] for p in op.setdefault("parameters", [])):
        op["parameters"].append(param)

def security(op, schemes, notes, *, csrf=False, origin=False):
    op["security"] = [{s: []} for s in schemes]
    op["x-authentication"] = notes
    if csrf:
        add_param(op, field("X-DZ-CSRF", "header", True, "Session-bound CSRF token."))
    if origin:
        add_param(op, field("Origin", "header", True, "Must equal the configured identity issuer."))

def object_body(properties=None, required=None, *, content_type="application/json"):
    schema = {"type": "object", "properties": properties or {}}
    if required:
        schema["required"] = required
    return {"required": True, "content": {content_type: {"schema": schema}}}

def operation(summary, tag, scheme, note, *, body=None, params=()):
    op = {"summary": summary, "tags": [tag], "description": note,
          "responses": {"200": {"description": "Successful response (actual payload/status depends on operation)"},
                        "400": {"description": "Invalid input"}, "401": {"description": "Authentication required"},
                        "403": {"description": "Scope or feature denied"}, "503": {"description": "Capability unavailable"}},
          "parameters": list(params)}
    security(op, [scheme] if scheme else [], note)
    if body:
        op["requestBody"] = body
    return op

def handler_text(route):
    try:
        return inspect.getsource(route.endpoint)
    except (OSError, TypeError):
        return ""

def annotate(op, route, method):
    path = route.path_format
    source = handler_text(route)
    changing = method not in {"get", "head", "options"}
    op["x-handler"] = route.endpoint.__name__
    op["x-originally-hidden"] = not route.include_in_schema
    # Identify the actual auth family, including special public and bridge cases.
    if path in DOC_PATHS:
        security(op, ["AdminBearer"] if path.endswith(".json") else [],
                 "The page is a public login shell. The complete schema requires the administrator bearer.")
    elif path == "/healthz" or path.startswith("/.well-known/") or path == "/v2/personal/status":
        security(op, [], "No caller authentication; readiness/discovery only.")
    elif path.startswith("/v2/personal/"):
        if "voice_owner(" in source:
            # Either a scoped delegated voice bearer or the browser session + CSRF.
            security(op, ["IdentityCookie", "VoiceGrant"],
                     "Either " + AUTH + " (delegated voice-session grant) OR " + SESSION + " plus " + CSRF + " and " + ORIGIN + ".")
            add_param(op, field("X-DZ-CSRF", "header", False, "Required with browser-session authentication."))
            add_param(op, field("Origin", "header", False, "Required with browser-session authentication."))
        else:
            # Status polling of an existing voice turn may also use the voice grant.
            csrf = changing or bool(re.search(r"changing\s*=\s*True", source))
            note = SESSION + ("; " + CSRF + "; " + ORIGIN if csrf else "")
            security(op, ["IdentityCookie"], note, csrf=csrf, origin=csrf)
        if method == "post" and re.fullmatch(r"/v2/personal/voice/(?:sessions|openrouter)/\{[^}]+\}/turn", path):
            add_param(op, field("Content-Length", "header", True, "Decimal byte count, <= 7,700,000; no Transfer-Encoding.",
                                {"type": "integer", "minimum": 0, "maximum": 7700000}))
        if path == "/v2/personal/files" and method == "post":
            op["requestBody"] = {"required": True, "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}
            op["description"] = (op.get("description", "") + "\nRaw file bytes; send the actual MIME type as Content-Type.").strip()
    elif path.startswith("/internal/mcp/"):
        if path == "/internal/mcp/native/return":
            security(op, [], "OAuth/native return page; follow provider flow.")
        else:
            security(op, ["IdentityCookie"], SESSION + ("; " + CSRF + "; " + ORIGIN if changing else ""),
                     csrf=changing, origin=changing)
    elif path.startswith("/internal/agents/operly/"):
        security(op, ["ServiceBearer"], AUTH + " (bridge-scoped service) plus X-Operly-Agent-Service: <service proof>.")
        for h in ("authorization", "x-operly-agent-service"):
            for p in op.get("parameters", []):
                if p.get("in") == "header" and p.get("name", "").lower() == h:
                    p["required"] = True
                    p["schema"].pop("default", None)
    elif path.startswith("/internal/agents/"):
        if path == "/internal/agents/run":
            security(op, ["ServiceBearer"], AUTH + " (authorized agent service).")
        else:
            security(op, ["WorkerBearer"], AUTH + " (dedicated worker credential; operation-specific scope).")
    elif path.startswith("/identity/v1/"):
        if path.startswith("/identity/v1/relying-party/"):
            security(op, ["ServiceBearer"], AUTH + " (registered relying-party service credential).")
        elif (path == "/identity/v1/authorize" and method == "post") or path == "/identity/v1/logout" or path == "/identity/v1/me" or path == "/identity/v1/avatar":
            security(op, ["IdentityCookie"], SESSION + ("; " + CSRF + "; " + ORIGIN if changing else ""),
                     csrf=changing, origin=changing)
            if path.endswith("/logout"):
                add_param(op, field("__Host-dz_csrf", "cookie", True, "CSRF cookie must match the submitted header."))
        elif path == "/identity/v1/token":
            security(op, [], "OAuth grant proof, not an API bearer. Send form-encoded data.")
            op["requestBody"] = {"required": True, "content": {"application/x-www-form-urlencoded": {"schema": {
                "oneOf": [
                    {"type": "object", "properties": {k: {"type": "string"} for k in ("grant_type", "code", "client_id", "redirect_uri", "code_verifier")},
                     "required": ["grant_type", "code", "client_id", "redirect_uri", "code_verifier"]},
                    {"type": "object", "properties": {k: {"type": "string"} for k in ("grant_type", "refresh_token", "client_id", "redirect_uri")},
                     "required": ["grant_type", "refresh_token", "client_id", "redirect_uri"]}]}}}}
        elif path.startswith("/identity/v1/mobile/"):
            security(op, [], "Native provider OAuth / PKCE challenge or redemption; no general API bearer.")
            if path.endswith("/callback"):
                add_param(op, field("__Host-dz_mobile_provider", "cookie", True, "Provider challenge binding cookie."))
        else:
            origin = changing and not path.startswith("/identity/v1/import-proof/recovery/")
            security(op, [], "Identity sign-in, consent, recovery or provider flow; follow challenge/session requirements.",
                     origin=origin)
            if path in {"/identity/v1/provider/google/complete", "/identity/v1/provider/google/signup"}:
                add_param(op, field("__Host-dz_provider", "cookie", True, "Google challenge binding cookie from provider start."))
            if path == "/identity/v1/provider/discord/callback":
                add_param(op, field("__Host-dz_discord_provider", "cookie", True, "Discord challenge binding cookie."))
    else:
        op["x-authentication"] = "Unclassified authentication; consult handler contract before sending credentials."
        op["x-review-required"] = True

    # Include manually parsed, literal query parameters that FastAPI cannot see.
    for name in sorted(set(re.findall(r'request\.query_params\.get\(["\']([^"\']+)["\']', source))):
        add_param(op, field(name, "query", False, "Parsed by handler; check endpoint constraints."))
    if "application/json" in op.get("requestBody", {}).get("content", {}):
        op["x-content-type"] = JSON
    # Explicitly distinguish incomplete response models from known schemas.
    if not route.response_model:
        op["x-response-schema-note"] = "No typed response model declared; generated response shape may be incomplete."
    return op

def gateway_operations():
    from provider_gateway import CATALOG_PATHS, PAID_PATHS
    routes = {}
    def add(path, method, summary, tag, scheme, note, body=None, params=()):
        op = operation(summary, tag, scheme, note, body=body, params=params)
        op["operationId"] = "gateway_" + method + "_" + re.sub(r"[^a-zA-Z0-9]+", "_", path).strip("_")
        op["x-dispatch"] = "Explicit branch of the catch-all gateway; not a separate FastAPI router."
        if body:
            op["x-content-type"] = JSON
        for name in re.findall(r"\{([^}]+)\}", path):
            add_param(op, field(name, "path", True, "Resource identifier."))
        routes.setdefault(path, {})[method] = op
    messages = {"type": "array", "minItems": 1, "maxItems": 24, "items": {
        "type": "object", "required": ["role", "content"], "properties": {
            "role": {"type": "string", "enum": ["system", "developer", "user", "assistant"]},
            "content": {"type": "string", "maxLength": 30000}}}}
    legacy_body = object_body({"model": {"type": "string"}, "messages": messages,
                               "max_tokens": {"type": "integer", "minimum": 1, "maximum": 4096, "default": 1200},
                               "temperature": {"type": "number", "minimum": 0, "maximum": 1.5, "default": 0.2},
                               "response_format": {"type": "object", "properties": {"type": {"enum": ["json_object"]}}}},
                              ["model", "messages"])
    for prefix in ("/v1", "/internal/v1"):
        for suffix, title in (("/health", "Inference health"), ("/models", "List allowed inference models")):
            add(prefix+suffix, "get", title, "Inference", "ServiceBearer", AUTH+"; application-scoped runtime access.")
        add(prefix+"/chat/completions", "post", "Create non-streaming chat completion", "Inference", "ServiceBearer",
            AUTH+"; JSON required; 160 KB bound; no tools or streaming; model must be allowlisted.", deepcopy(legacy_body))
    for path, title in (("/internal/admin/config", "Runtime configuration status"),
                        ("/internal/admin/activity", "Platform activity"),
                        ("/internal/admin/usage", "Usage accounting"),
                        ("/internal/admin/observations", "Inference observations"),
                        ("/internal/admin/evidence", "Operational evidence")):
        params = []
        if path.endswith(("/activity", "/usage")):
            params.append(field("days", "query", False, "Range 1–90; default 30.", {"type":"integer","minimum":1,"maximum":90,"default":30}))
        if path.endswith("/usage"):
            params.append(field("app", "query", False, "Optional application ID."))
        if path.endswith("/observations"):
            params.append(field("request_id", "query", False, "Optional origin request UUID.", {"type":"string","format":"uuid"}))
            params.extend([field("start","query",False,"Inclusive UTC start date, paired with end.",{"type":"string","format":"date"}),field("end","query",False,"Inclusive UTC end date; maximum 90 days.",{"type":"string","format":"date"}),field("app","query",False,"Exact application ID."),field("before_at","query",False,"Keyset cursor timestamp from previous page.",{"type":"string","format":"date-time"}),field("before_id","query",False,"Keyset cursor inference UUID from previous page.",{"type":"string","format":"uuid"})])
        if path.endswith("/evidence"):
            params.append(field("view", "query", False, "Bounded read-only view; defaults to coverage.", {"type":"string","enum":["catalog","recent","request","coverage","tools","workflows","product","incidents","hatchet","resources","costs","capabilities","live","delivery","alerts","invoices"]}))
            params.append(field("request_id", "query", False, "Required for request view only.", {"type":"string","format":"uuid"}))
            params.extend([field("start", "query", False, "Recent view: inclusive UTC start date, paired with end.", {"type":"string","format":"date"}),field("end", "query", False, "Recent view: inclusive UTC end date; maximum 90 days.", {"type":"string","format":"date"}),field("conversation_id", "query", False, "Recent view: exact conversation UUID.", {"type":"string","format":"uuid"}),field("offset", "query", False, "Recent view: page offset in increments of 100.", {"type":"integer","minimum":0,"maximum":100000})])
        add(path,"get",title,"Admin","AdminBearer",AUTH+"; operator/admin scope only.",params=params)
    agent_body = object_body({"model":{"type":"string"},"messages":{"type":"array","items":{"type":"object"}},
                              "tools":{"type":"array","items":{"type":"object"}},"tool_choice":{},
                              "stream":{"type":"boolean"}},["model","messages"])
    add("/internal/agent/v1/chat/completions","post","Agent tool-call inference","Agent gateway","AgentBearer",
        AUTH+"; agent-protocol validation and metering; voice streaming is separately scoped.",agent_body,
        [field(h,"header",False,"Trusted agent correlation or scoped execution metadata; never a user identity.") for h in
         ("X-Dragonzpyder-Parent-Job-Id","X-DZ-Interaction-Modality","X-DZ-Origin-Key","X-DZ-Origin-Request","X-DZ-Agent-Role","X-DZ-Workflow-Phase")])
    add("/internal/personal/v1/chat/completions","post","Personal backend inference","Inference","PersonalBackendBearer",
        AUTH+"; distinct personal backend scope, feature gate and metering.",object_body({"model":{"type":"string"},"messages":{"type":"array","items":{"type":"object"}}},["model","messages"]))
    add("/internal/agent/v1/decisions","post","Retired decision gateway","Agent gateway","AgentBearer",
        AUTH+"; retired compatibility endpoint returns 410 for authenticated agent callers; no provider dispatch.")
    add("/internal/agent/v1/key-budget","get","Verify staging key budget","Agent gateway","AgentBearer",AUTH+"; staging budget guard must be enabled.")
    add("/internal/agent/v1/parallel-budget","post","Create parent budget","Agent gateway","AgentBearer",
        AUTH+"; max 512 bytes; atomic budget and verified provider allowance required.",
        object_body({"job_id":{"type":"string"},"ceiling_usd":{"type":"number"}},["job_id","ceiling_usd"]))
    for suffix in sorted(CATALOG_PATHS | {"/videos/{video_id}", "/videos/{video_id}/content"}):
        params = [field("output_modalities","query",False,"Allowed filter.",{"type":"string","enum":["text","speech","transcription"]})] if suffix=="/models" else []
        add("/internal/provider"+suffix,"get","Provider "+suffix,"Provider gateway","ServiceBearer",
            AUTH+"; ai-mesh scope required; provider catalogue or video lookup.",params=params)
    for suffix in sorted(PAID_PATHS):
        add("/internal/provider"+suffix,"post","Provider "+suffix,"Provider gateway","ServiceBearer",
            AUTH+"; ai-mesh scope, or chat-lab/operly for chat completions only; JSON provider payload; rate/budget restrictions.",
            object_body({"model":{"type":"string"}},["model"]))
    for suffix in ("/chat/completions","/images","/audio/transcriptions","/audio/speech"):
        add("/internal/agent/v1/media"+suffix,"post","Agent media "+suffix,"Agent gateway","AgentBearer",
            AUTH+"; dedicated agent media gate, approved operation/model and budget required.",object_body({"model":{"type":"string"}},["model"]))
    return routes

def registered_operations(app):
    # Modern FastAPI lazily includes nested routers. Use effective route
    # contexts so prefixes, dependencies and router-level settings survive.
    candidates = iter_route_contexts(app.routes) if iter_route_contexts else app.routes
    return [r for r in candidates
            if isinstance(getattr(r, "original_route", r), APIRoute) and r.path != CATCH_ALL]

def visible_copy(route):
    if RouteContext is not None and isinstance(route, RouteContext):
        effective = route._route_context
        if effective is not None:
            clone = copy(effective)
            clone.include_in_schema = True
            return RouteContext(route.original_route, clone)
        route = route.original_route
    clone = copy(route)
    clone.include_in_schema = True
    return clone

def build_schema(app):
    registered = registered_operations(app)
    # Copy routes/contexts, never modify the app's actual routing or schema policy.
    copies = [visible_copy(r) for r in registered]
    schema = get_openapi(title="DragonZpyder API — complete route reference", version="1.0.0",
                         description="Live registered FastAPI routes, hidden aliases and explicitly dispatched gateway operations. "
                         "Feature gates and permissions still apply. This is read-only documentation; no credentials are included.",
                         routes=copies)
    schema.setdefault("components", {}).setdefault("securitySchemes", {}).update(SCHEMES)
    paths = schema.setdefault("paths", {})
    expected = set()
    for route in registered:
        for method in route.methods or ():
            method = method.lower()
            if method not in METHODS:
                continue
            expected.add((route.path_format, method))
            if method not in paths.get(route.path_format, {}):
                raise RuntimeError("Registered operation missing from generated schema")
            annotate(paths[route.path_format][method], route, method)
    dispatch = gateway_operations()
    for path, ops in dispatch.items():
        for method, op in ops.items():
            if method in paths.get(path, {}):
                raise RuntimeError("Duplicate gateway operation in reference")
            paths.setdefault(path, {})[method] = op
    actual = {(p,m) for p, ops in paths.items() for m in ops if m in METHODS}
    if not expected <= actual:
        raise RuntimeError("API documentation coverage failure")
    schema["x-coverage"] = {
        "registered_http_operations": len(expected),
        "registered_http_operations_documented": len(expected & actual),
        "gateway_operations_documented": sum(len(v) for v in dispatch.values()),
        "total_documented_operations": len(actual),
        "catch_all": "Unrecognized paths are rejected; the concrete allowed operations are listed separately.",
        "limitations": "Registration coverage is checked at generation. Custom parser bodies, hand-authored gateway schemas, untyped responses and indirect auth checks still need contract review. This reference does not assert every operation is enabled."
    }
    return schema

PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DragonZpyder API reference</title>
<style>
:root{color-scheme:dark;--muted:#a5a5a5;--border:#343434;--accent:#ff9556}*{box-sizing:border-box}body{margin:0;background:#111;color:#eee;font:15px/1.55 system-ui,sans-serif}main{max-width:1080px;margin:auto;padding:28px 18px 80px}h1{font-size:30px;margin-bottom:0}h2{font-size:19px;margin-top:32px}p{color:var(--muted)}input,button{font:inherit;background:#1d1d1d;color:#eee;border:1px solid var(--border);border-radius:8px;padding:10px 12px}button{cursor:pointer;border-color:#a45328}input{min-width:0;flex:1}form,.tools{display:flex;flex-wrap:wrap;gap:8px}#status{white-space:pre-wrap}details{border:1px solid var(--border);border-radius:8px;margin:8px 0;background:#171717}summary{cursor:pointer;padding:12px;overflow-wrap:anywhere}section{padding:0 14px 14px}.method{display:inline-block;color:var(--accent);font-weight:700;min-width:66px}code,pre{font-family:ui-monospace,monospace;overflow-wrap:anywhere}pre{background:#101010;border:1px solid var(--border);padding:12px;border-radius:8px;white-space:pre-wrap;overflow:auto;font-size:13px}.sub{color:var(--muted);font-size:13px}.hidden{display:none}a{color:var(--accent)}label{display:block;margin:12px 0 4px;font-weight:600}
</style><main><h1>DragonZpyder API</h1><p>Live route reference · HTTP methods, authentication, headers, request and response schemas.</p>
<p>Administrator access is required for the complete inventory. The token is sent only to this API to retrieve the reference, not to any external library or endpoint. It is not saved. Do not use it for ordinary application calls.</p>
<form id="login"><input id="token" type="password" autocomplete="off" placeholder="Administrator bearer token" required aria-label="Administrator bearer token"><button>Load reference</button></form>
<p id="status" role="status"></p>
<div id="reference" class="hidden"><p id="coverage"></p><div class="tools"><input id="search" placeholder="Filter routes, methods, tags or headers" aria-label="Filter routes"><button id="download" type="button">Download OpenAPI JSON</button></div><div id="routes"></div></div>
</main><script>
"use strict";
const $=id=>document.getElementById(id);
let spec=null;
function el(tag,txt,cls){const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n}
function resolved(s,depth=0){if(!s||depth>5)return {};if(s.$ref){let x=spec;for(const k of s.$ref.slice(2).split("/"))x=x?.[k];return resolved(x,depth+1)}return s}
function sample(s,depth=0){if(depth>5)return null;s=resolved(s);if(s.example!==undefined)return s.example;if(s.default!==undefined)return s.default;if(s.const!==undefined)return s.const;if(s.enum)return s.enum[0];if(s.oneOf||s.anyOf)return sample((s.oneOf||s.anyOf)[0],depth+1);if(s.type==="object"||s.properties){const o={};for(const [k,v] of Object.entries(s.properties||{}))if((s.required||[]).includes(k))o[k]=sample(v,depth+1);return o}if(s.type==="array")return [sample(s.items,depth+1)];if(s.type==="integer"||s.type==="number")return s.minimum??0;if(s.type==="boolean")return false;if(s.format==="uuid")return "00000000-0000-4000-8000-000000000000";return "<value>"}
function block(parent,label,data){parent.append(el("h3",label),el("pre",typeof data==="string"?data:JSON.stringify(data,null,2)))}
function curl(path,method,op){let cmd="curl -X "+method.toUpperCase()+" '"+location.origin+path.replace(/\{([^}]+)\}/g,"<$1>")+"'";let sec=(op.security||[])[0]||{};if(Object.keys(sec).some(k=>k!=="IdentityCookie"))cmd+=" \\\n  -H 'Authorization: Bearer <scope-specific-token>'";if(sec.IdentityCookie)cmd+=" \\\n  -b '__Host-dz_identity=<session>'";for(const p of op.parameters||[]){if(p.in==="header"&&p.required&&p.name.toLowerCase()!=="authorization"&&p.name.toLowerCase()!=="content-length")cmd+=" \\\n  -H '"+p.name+": <value>'"}const c=op.requestBody?.content||{};if(c["application/json"]){cmd+=" \\\n  -H 'Content-Type: application/json' \\\n  --data '"+JSON.stringify(sample(c["application/json"].schema))+"'"}else if(c["application/x-www-form-urlencoded"]){cmd+=" \\\n  -H 'Content-Type: application/x-www-form-urlencoded' \\\n  --data-urlencode 'grant_type=authorization_code' # add remaining grant fields"}else if(c["application/octet-stream"]){cmd+=" \\\n  -H 'Content-Type: application/octet-stream' \\\n  --data-binary @file"}return cmd}
function render(){const q=$("search").value.toLowerCase();$("routes").replaceChildren();let groups={};for(const [path,methods] of Object.entries(spec.paths)){for(const [method,op] of Object.entries(methods)){if(!["get","post","put","patch","delete","head","options","trace"].includes(method))continue;const text=[path,method,op.summary,op.tags,op["x-authentication"],JSON.stringify(op.parameters||[])].join(" ").toLowerCase();if(q&&!text.includes(q))continue;const tag=(op.tags||[])[0]||"Other";(groups[tag]??=[]).push([path,method,op])}}
for(const tag of Object.keys(groups).sort()){ $("routes").append(el("h2",tag+" ("+groups[tag].length+")"));for(const [path,method,op] of groups[tag].sort((a,b)=>a[0].localeCompare(b[0])||a[1].localeCompare(b[1]))){const d=el("details"),s=el("summary");s.append(el("span",method.toUpperCase(),"method"),el("code",path),el("div",op.summary||"","sub"));d.append(s);const body=el("section");body.append(el("p",op["x-authentication"]||"Authentication not classified"));if(op.description)body.append(el("p",op.description));if(op["x-review-required"])body.append(el("p","Contract review required."));if(op.parameters?.length)block(body,"Parameters and headers",op.parameters);if(op.requestBody){const c=op.requestBody.content||{};for(const [mime,v] of Object.entries(c)){block(body,"Request body · "+mime,resolved(v.schema));if(mime==="application/json")block(body,"Illustrative JSON (replace placeholders)",sample(v.schema))}}block(body,"Response definitions",op.responses||{});if(op["x-response-schema-note"])body.append(el("p",op["x-response-schema-note"]));const example=curl(path,method,op);block(body,"Illustrative cURL — review placeholders and required query/cookie fields before use",example);const copy=el("button","Copy cURL");copy.type="button";copy.onclick=()=>navigator.clipboard.writeText(example).then(()=>copy.textContent="Copied",()=>copy.textContent="Copy failed");body.append(copy);d.append(body);$("routes").append(d)}}}
$("login").onsubmit=async e=>{e.preventDefault();$("status").textContent="Loading reference…";$("reference").classList.add("hidden");spec=null;const token=$("token").value.trim();$("token").value="";try{const r=await fetch("/docs/openapi.json",{headers:{Authorization:"Bearer "+token},cache:"no-store",credentials:"omit",redirect:"error"});if(!r.ok)throw Error("Reference request failed (HTTP "+r.status+")");spec=await r.json();const c=spec["x-coverage"];$("coverage").textContent=c.total_documented_operations+" documented HTTP operations · "+c.registered_http_operations_documented+"/"+c.registered_http_operations+" registered operations · "+c.gateway_operations_documented+" gateway operations. "+c.limitations;$("status").textContent="Reference loaded.";$("reference").classList.remove("hidden");render()}catch(err){$("status").textContent=err.message}};
$("search").oninput=()=>{if(spec)render()};$("download").onclick=()=>{if(!spec)return;const url=URL.createObjectURL(new Blob([JSON.stringify(spec,null,2)],{type:"application/json"}));const a=el("a");a.href=url;a.download="dragonzpyder-openapi.json";a.click();URL.revokeObjectURL(url)};
</script></html>"""

def install_api_docs(app, admin_authorized):
    @app.get("/docs", include_in_schema=False)
    async def docs_page():
        return HTMLResponse(PAGE, headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            "X-Frame-Options": "DENY", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    @app.get("/docs/openapi.json", include_in_schema=False)
    async def docs_schema(request: Request):
        if not admin_authorized(request):
            raise HTTPException(status_code=401, detail="Administrator bearer required")
        return JSONResponse(build_schema(app), headers={"Cache-Control": "no-store"})
