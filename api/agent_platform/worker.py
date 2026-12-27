"""Private Hatchet worker entrypoint; opt-in and intentionally separate from API."""
import os

from hatchet_sdk import Hatchet

from .jobs import make_agent_task, make_ping_task


def main() -> None:
    if os.getenv("DRAGONZPYDER_AGENTS_ENABLED") != "1":
        raise RuntimeError("Agent runtime is not enabled")
    if os.getenv("DRAGONZPYDER_AGENT_WORKER_ALLOWED") != "1":
        raise RuntimeError("Dedicated agent worker not approved for this environment")
    if not os.getenv("HATCHET_CLIENT_TOKEN"):
        raise RuntimeError("Hatchet client token missing")
    hatchet = Hatchet()
    task = make_agent_task(hatchet)
    workflows = [make_ping_task(hatchet), task]
    # Retired staging monitors retain diagnostic logic, not scheduler registration.
    # Legacy Personal MCP wakes and execution graphs are retired from worker
    # registration. Stale environment flags cannot re-enable dispatch.
    # Keep historical status and cancellation on the separately signed API.
    if os.getenv("DRAGONZPYDER_NATIVE_CANARY_ENABLED") == "1":
        # Native-only scheduling smoke test. No Operly/MCP/user token/model.
        from .native_canary import make_native_canary_hatchet_task
        workflows.append(make_native_canary_hatchet_task(hatchet))
    if os.getenv("DRAGONZPYDER_OPERLY_WORKFLOW_DISPATCH_ENABLED") == "1":
        from .operly_workflow_dispatch import make_operly_workflow_pulse
        workflows.append(make_operly_workflow_pulse(hatchet))
    if os.getenv("DRAGONZPYDER_NATIVE_DURABLE_WORKFLOWS_ENABLED")=="1":
        from .native_workflows import make_native_workflow_task,make_sandbox_maintenance_task,_worker_endpoint
        _worker_endpoint()
        workflows.append(make_native_workflow_task(hatchet))
        workflows.append(make_sandbox_maintenance_task(hatchet))
        if os.getenv("DRAGONZPYDER_FOREGROUND_RECOVERY_ENABLED")=="1":
            from .native_workflows import make_foreground_recovery_task
            workflows.append(make_foreground_recovery_task(hatchet))
        from .hatchet_cron import make_cron_task
        # The worker does not need API-only artifact or gateway feature flags;
        # its authenticated wake endpoint rechecks those gates on the API.
        if os.getenv("DRAGONZPYDER_NATIVE_CRON_ENABLED")=="1":
            workflows.append(make_cron_task(hatchet))
        from .hatchet_library_events import enabled_flag,make_event_task
        if enabled_flag():
            workflows.append(make_event_task(hatchet))
    worker = hatchet.worker("dragonzpyder-agent-worker", slots=2, workflows=workflows)
    from observability import setup_telemetry,shutdown_telemetry
    setup_telemetry(service_name="dragonzpyder-worker")
    from service_telemetry import start_worker,stop_worker
    start_worker()
    try:
        worker.start()
    finally:
        stop_worker()
        shutdown_telemetry()


if __name__ == "__main__":
    main()
