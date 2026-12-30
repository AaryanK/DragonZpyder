"""Public readiness projection for Personal clients; never an authority grant."""
import os


def _native_library_events_ready():
    from .hatchet_library_events import ready
    return ready()


def _native_cron_ready():
    from .hatchet_cron import ready
    return ready()


async def status():
    """Non-authority-bearing rollout signal for the web/Android shells."""
    enabled = (os.getenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED") == "1"
               and os.getenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED") == "1"
               and os.getenv("DRAGONZPYDER_AGENTS_ENABLED") == "1")
    from .openrouter_voice import enabled as openrouter_voice_enabled
    from .personal_execution_strategy import enabled as adaptive_model_enabled
    from .media_tools import enabled as media_ready
    from .media_policy import configured_operations
    sha = os.getenv("RAILWAY_GIT_COMMIT_SHA", "")
    staging = ({"staging_release": {"environment": "staging", "commit_sha": sha if len(sha)==40 and all(c in "0123456789abcdef" for c in sha) else None}}
               if os.getenv("RAILWAY_ENVIRONMENT_NAME")=="staging" else {})
    return {**staging, "native_chat_enabled": enabled,
            "frontend_diagnostics_enabled": enabled and os.getenv("DRAGONZPYDER_FRONTEND_DIAGNOSTICS_ENABLED") == "1",
            "adaptive_model_selection_enabled": enabled and adaptive_model_enabled(),
            "web_search_enabled": enabled and os.getenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED") == "1",
            "modular_voice_enabled": False,  # Retired transport; compatibility field.
            "openrouter_voice_enabled": enabled and openrouter_voice_enabled(),
            "artifacts_enabled": enabled and os.getenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED") == "1" and bool(os.getenv("DRAGONZPYDER_ARTIFACT_KEY_B64")),
            "computer_enabled": enabled and all(os.getenv(flag) == "1" for flag in (
                "DRAGONZPYDER_FIRST_PARTY_COMPUTER_ENABLED", "DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED",
                "DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED", "DRAGONZPYDER_FIRST_PARTY_STREAM_ENABLED"))
                and all(bool(os.getenv(key)) for key in ("DRAGONZPYDER_COMPUTER_MAX_SESSION_USD",
                "DRAGONZPYDER_COMPUTER_OWNER_DAILY_USD","DRAGONZPYDER_COMPUTER_GLOBAL_DAILY_USD",
                "DRAGONZPYDER_COMPUTER_RUNNER_URL","DRAGONZPYDER_COMPUTER_RUNNER_TOKEN",
                "DRAGONZPYDER_COMPUTER_RUNNER_SIGNING_KEY","DRAGONZPYDER_ARTIFACT_KEY_B64")),
            "computer_shell_cancellation_enabled": enabled and all(os.getenv(flag)=="1" for flag in (
                "DRAGONZPYDER_COMPUTER_PERSISTENT_FILES_ENABLED","DRAGONZPYDER_COMPUTER_PARALLEL_SHELLS_ENABLED")),
            "voice_enabled": False,  # Retired realtime transport.
            "durable_workflows_enabled": enabled and all(os.getenv(x)=="1" for x in ("DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED","DRAGONZPYDER_AGENT_USE_GATEWAY","DRAGONZPYDER_AGENT_PARALLEL_GATEWAY_ENABLED","DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED")) and bool(os.getenv("DRAGONZPYDER_NATIVE_DURABLE_MAX_USD")),
            "media_enabled": enabled and media_ready() and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED")=="1",
            "media_operations": sorted(configured_operations()) if enabled and media_ready() else [],
            "voice_agent_enabled": False,  # No separate voice agent.
            "request_ledger_enabled": enabled and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED") == "1",
            "agent_stream_enabled": enabled and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED") == "1" and os.getenv("DRAGONZPYDER_FIRST_PARTY_STREAM_ENABLED") == "1",
            "automatic_tools_enabled": enabled and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED") == "1",
            "automatic_workflow_selection": enabled and os.getenv("DRAGONZPYDER_FIRST_PARTY_REQUEST_LEDGER_ENABLED") == "1",
            "native_cron_enabled": enabled and _native_cron_ready(),
            "native_library_events_enabled": enabled and _native_library_events_ready(),
            "native_events_enabled": enabled and _native_library_events_ready(),
            "goal_management_enabled": enabled and os.getenv("DRAGONZPYDER_FIRST_PARTY_GOAL_MANAGEMENT_ENABLED") == "1",
            "web_cutover_enabled": (enabled and
                os.getenv("DRAGONZPYDER_FIRST_PARTY_WEB_CUTOVER_ENABLED") == "1")}
