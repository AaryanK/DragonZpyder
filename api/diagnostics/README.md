# api/diagnostics

Operator-only staging acceptance and simulated broker diagnostics, isolated from the canonical user-facing agent runtime. Never import these helpers into chat, production tool discovery or the Hatchet worker. Their original staging gates, scoped authorization, budget requirements and fixture checks remain unchanged.

| File | Purpose |
| --- | --- |
| [operly_broker.py](operly_broker.py) | Scoped historical read-only Operly broker used by the business canary. |
| [operly_readonly_tools.py](operly_readonly_tools.py) | Synthetic platform tool acceptance adapter; not the current MCP broker. |
| [business_canary.py](business_canary.py) | Staging-only read-only business acceptance. |
| [business_canary_cli.py](business_canary_cli.py) | Explicit operator command. |
| [synthetic_business_cron.py](synthetic_business_cron.py) | Credential-free synthetic broker suite launcher. |
| [live_platform_tool_smoke.py](live_platform_tool_smoke.py) | Explicit paid staging acceptance against simulated data. |

See [business canary](../agent_platform/OPERLY_BUSINESS_CANARY.md) and [synthetic cron](../agent_platform/BUSINESS_CANARY_FIVE_MINUTE_STAGING.md). Existing operator commands now use `python -m diagnostics.<module>` from `api/`. The live MCP and workflow implementations remain in `agent_platform`.
