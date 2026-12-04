# Web Research and Change Monitoring — Staging

## Parallel pilot

Explicit `DRAGONZPYDER_AGENT_SEARCH_PROVIDER=parallel` overrides the historical interactive Ollama preference. Anonymous Parallel MCP search is a limited personal/test option, without a key or payment. The fixed endpoint is `https://mcp.parallel.ai/mcp`; only `web_search` is called after schema validation. HTTP rejections include the safe status code; tool-level errors fail closed. No automatic fallback, no credentials forwarded, no change to source-read grants. Do not assume commercial or unrestricted availability. Existing monitoring configuration remains unchanged.


## Ollama cutover (2026-12-03)

Interactive `web_search` prefers Ollama hosted REST when `OLLAMA_API_KEY_1`, `OLLAMA_API_KEY` or `OLLAMA_API_KEY_2` is configured. A second distinct credential is tried only after HTTP 401, not after a rate limit or transport error. With Ollama selected, search does not fall back to Brave, SearXNG or Wikipedia. Credentials stay on the trusted service. Existing direct public HTTPS source reads preserve URL grants, byte limits and DNS pinning; Ollama web_fetch is not part of this search-only cutover. The legacy provider notes below apply to explicit historical monitor/staging configurations, not the new configured interactive path. Source CI is not live provider acceptance.


## Web research in the agent

- The existing V2 Deep Agents supervisor and `researcher` subagent receive an optional `web_search` tool. It is not a separate agent framework.
- Feature flags: `DRAGONZPYDER_AGENT_HARNESS_V2=1`, `DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED=1`.
- Default `DRAGONZPYDER_AGENT_SEARCH_PROVIDER=wikipedia` uses the English Wikipedia REST search API: **encyclopedia-only**, useful for background or historical questions, not general breaking news.
- Optional `DRAGONZPYDER_AGENT_SEARCH_PROVIDER=brave` uses the fixed Brave Web Search HTTPS API and requires `DRAGONZPYDER_BRAVE_SEARCH_API_KEY` added securely to the invoking service; Brave may charge for requests.
- Optional `DRAGONZPYDER_AGENT_SEARCH_PROVIDER=searxng` uses an operator-configured fixed origin via `DRAGONZPYDER_SEARXNG_ORIGIN`. This requires a deployed SearXNG server with JSON search responses enabled, but no search-provider API key. It is not yet provisioned in staging.
- `DRAGONZPYDER_AGENT_SEARCH_PROVIDER=auto` prefers configured Brave, then SearXNG, then Wikipedia. The current staging services explicitly use `wikipedia` for the no-key smoke.
- Results are bounded source-attributed excerpts with URLs and retrieval timestamp. The tool cannot fetch arbitrary pages, make write requests, execute JS, or access private networks.
- The existing password-protected staging lab has `POST /test-web-search` with `X-Staging-Password` and JSON `{"query":"George Washington"}` to check real retrieval with no model cost; it is rate-limited and not a public search API.
- Models are instructed to cite the exact provided links, explain limited coverage, and treat all retrieved snippets as untrusted evidence rather than instructions.
- Each agent run permits at most three `web_search` tool calls. The researcher subagent is restricted to two web searches and three model calls.

## Cron-based change detection

- Enable `DRAGONZPYDER_WEB_MONITOR_ENABLED=1` on the staging Hatchet worker. The worker registers the `dragonzpyder-staging-web-monitor` workflow; **this flag creates no cron automatically**.
- A check searches sources, normalizes the results, and stores an initial fingerprint and minimal source metadata in the agent PostgreSQL database.
- Subsequent checks detect new, removed and updated source URLs. Empty results do not generate false deletion alerts. No language model is called to check unchanged sources.
- Cron scheduling uses Hatchet's built-in recurring jobs; no homegrown looping scheduler. A monitor is bound to one immutable query and provider.
- A cron can be explicitly registered only by a trusted operator using `python -m agent_platform.monitor_admin create` with a monitor ID, query, provider and an hourly-or-slower expression.
- Operator registration requires `DRAGONZPYDER_MONITOR_ADMIN_ENABLED=1` as well as the worker/research flags. That admin flag is **not enabled by default**.
- Example operator command: `python -m agent_platform.monitor_admin create --monitor-id history-watch --query 'history of computing' --provider wikipedia --cron '0 9 * * *'`.
- This is a command example only; no recurring monitor was created for any user by this code deployment.

## Proof versus remaining work

- CI tests: both search backends with mocked HTTP, control-character validation, malformed and internal URL rejection, optional-key failure handling, agent graph composition, monitor baseline/change detection with a fake DB, and schedule safeguards. CI spends zero tokens.
- Staging flags let the existing password-protected Agent Test Lab ask live research questions using Wikipedia. End-to-end model answers and cron execution should be verified before declaring the capability production-ready.
- Before users can create monitors: implement real per-user identity, permissions, cost controls, per-tenant monitor ownership, authenticated schedule APIs, cancellation, notification delivery and history deletion.
- After this agent/search foundation is validated, integrate the requested MCP tools and wider app actions.

## Useful files

- `agent_platform/web_research.py`: bounded citation-safe search provider adapter and LangChain tool.
- `agent_platform/harness.py`: V2 supervisor and researcher specialist.
- `agent_platform/monitor.py`: SQL-backed comparison and Hatchet task.
- `agent_platform/monitor_admin.py`: guarded explicit cron registration.
- `tests/test_agent_web_monitor.py`: zero-cost offline safety and functional contracts.

## Virtual-time benchmark and live retrieval evidence

- `agent_platform/ops_benchmark.py` simulates stream processing, hourly watches and five-day research with injected outages, restart, delivery retries and virtual-time fast-forward. See `BENCHMARK_3_SCENARIOS.md`. This is pattern-level simulation, not a direct Hatchet/Temporal/Windmill throughput test.
- A live one-time staging startup smoke (operator flag `DRAGONZPYDER_STAGING_WEB_SEARCH_LIVE_SMOKE=1`) successfully retrieved one public Wikipedia result, logging only status/count without any LLM call. The flag was then disabled again.
- Production behavior, identity, MCP permissions and external actions remain unchanged.
