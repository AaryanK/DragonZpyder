"""Pinned Google Workspace MCP service profiles.

No Google identity/sign-in settings are reused. Activation is opt-in after
provider qualification. See https://developers.google.com/workspace/guides/configure-mcp-servers
and https://developers.google.com/identity/protocols/oauth2/web-server.
"""
import os

ISSUER = "https://accounts.google.com"
AUTHORIZE = ISSUER + "/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
SECRET_ENV = "DZ_GOOGLE_WORKSPACE_CLIENT_SECRET"
CLIENT_ID_ENV = "DZ_GOOGLE_WORKSPACE_CLIENT_ID"
ENABLE_ENV = "DRAGONZPYDER_GOOGLE_WORKSPACE_MCP_ENABLED"
SCOPE_PREFIX = "https://www.googleapis.com/auth/"
# Each service gets a separate connection and scope set; no blanket Google grant.
SERVICES = {
    "gmail": ("gmailmcp", "Gmail", ("gmail.readonly", "gmail.compose", "gmail.modify", "gmail.settings.basic")),
    "drive": ("drivemcp", "Google Drive", ("drive.readonly", "drive.file")),
    "docs": ("docsmcp", "Google Docs", ("drive.readonly", "drive.file", "documents.readonly", "documents")),
    "sheets": ("sheetsmcp", "Google Sheets", ("drive.readonly", "drive.file", "spreadsheets.readonly", "spreadsheets")),
    "slides": ("slidesmcp", "Google Slides", ("drive.readonly", "drive.file", "presentations.readonly", "presentations")),
    "calendar": ("calendarmcp", "Google Calendar", ("calendar.calendarlist.readonly", "calendar.events.freebusy", "calendar.events.readonly", "calendar.events")),
    "chat": ("chatmcp", "Google Chat", ("chat.spaces.readonly", "chat.memberships.readonly", "chat.messages.readonly", "chat.messages.create", "chat.users.readstate", "chat.users.spacesettings")),
    "tasks": ("tasksmcp", "Google Tasks", ("tasks.readonly", "tasks")),
    "people": ("people", "Google Contacts", ("directory.readonly", "userinfo.profile", "contacts.readonly")),
}

def endpoint(service):
    return "https://" + SERVICES[service][0] + ".googleapis.com/mcp/v1"

def is_google_workspace(provider_id, issuer, resource):
    return (issuer == ISSUER and isinstance(provider_id, str) and
            provider_id.startswith("google") and provider_id[6:] in SERVICES and
            resource == endpoint(provider_id[6:]))

def provider_is_google(provider):
    return is_google_workspace(provider.provider_id, provider.issuer, provider.mcp_url)

def provider_rows():
    if os.getenv(ENABLE_ENV) != "1":
        return []
    client_id = os.getenv(CLIENT_ID_ENV, "")
    if not client_id or not os.getenv(SECRET_ENV):
        # Missing credentials must not break unrelated connected apps.
        return []
    return [
        {"provider_id": "google" + service, "description": label + " via Google Workspace MCP",
         "mcp_url": endpoint(service), "issuer": ISSUER,
         "registration": "pre_registered", "client_id": client_id,
         "client_secret_env": SECRET_ENV, "token_endpoint_auth_method": "client_secret_post",
         "requested_scopes": [SCOPE_PREFIX + scope for scope in scopes],
         "sdk_mode": "sdk_auto"}
        for service, (_, label, scopes) in SERVICES.items()
    ]

def authorization_metadata():
    # Explicit, documented OAuth web-server endpoints, not arbitrary metadata.
    return {"issuer": ISSUER, "authorization_endpoint": AUTHORIZE,
            "token_endpoint": TOKEN, "code_challenge_methods_supported": ["S256"],
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"]}

def authorization_parameters(provider):
    if provider_is_google(provider):
        return {"access_type": "offline", "prompt": "consent"}
    return {"resource": provider.mcp_url}

def token_parameters(provider):
    return {} if provider_is_google(provider) else {"resource": provider.mcp_url}
