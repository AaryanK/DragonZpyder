"""Bounded read-only operational evidence from existing authoritative stores.

No arbitrary SQL, customer content, credentials, serialized state or raw
exception strings. Missing evidence is never interpreted as zero activity.
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID

CATALOG = """
SELECT schemaname AS schema, relname AS "table", n_live_tup AS estimated_rows,
       n_dead_tup AS estimated_dead_rows, seq_scan, idx_scan,
       pg_total_relation_size(relid) AS total_bytes,
       last_autovacuum, last_autoanalyze
FROM pg_stat_user_tables WHERE schemaname='public'
ORDER BY relname LIMIT 251
"""
COLUMNS = """
SELECT table_name AS "table", column_name AS "column", data_type, is_nullable
FROM information_schema.columns WHERE table_schema='public'
ORDER BY table_name, ordinal_position LIMIT 2001
"""
REQUEST_FIELDS = """
request_id, conversation_id, status, cancel_requested, created_at, updated_at,
CASE WHEN status='completed' THEN
    extract(epoch FROM (updated_at-created_at))::double precision*1000 END AS ledger_elapsed_ms,
CASE WHEN response->>'status' IN ('completed','incomplete','failed','cancelled','unknown')
    THEN response->>'status' END AS execution_status,
CASE WHEN jsonb_typeof(progress_events)='array'
    THEN jsonb_array_length(progress_events) END AS progress_count
"""
RECENT = "SELECT " + REQUEST_FIELDS + """
FROM dz_first_party_chat_requests WHERE created_at >= now()-interval '30 days'
ORDER BY created_at DESC, request_id LIMIT 101
"""
REQUEST = "SELECT " + REQUEST_FIELDS + """
FROM dz_first_party_chat_requests WHERE request_id=$1
ORDER BY created_at DESC LIMIT 21
"""
WORKFLOWS = """
SELECT w.goal_id, w.request_id, w.conversation_id, w.state, w.next_sequence,
       w.cancel_requested, w.created_at, w.updated_at, w.scheduled_wake_at,
       w.failure_report IS NOT NULL AS has_failure_report
FROM dz_native_workflows w WHERE w.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
AND EXISTS (SELECT 1 FROM dz_first_party_chat_requests r
            WHERE r.request_id=w.request_id AND r.owner_id=w.owner_id
            AND r.conversation_id=w.conversation_id)
ORDER BY w.created_at DESC LIMIT 101
"""
COVERAGE = """
SELECT count(*) AS recorded_calls, count(origin_request_id) AS with_origin_request,
       count(total_tokens) AS with_token_usage, count(provider_cost_usd) AS with_cost,
       count(nullif(trace_id,'')) AS with_trace_id, max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at >= now()-interval '30 days'
"""
FAILURES = """
SELECT app_id, requested_model, failure_code, count(*) AS occurrences,
       min(occurred_at) AS first_seen, max(occurred_at) AS last_seen
FROM model_usage_events WHERE occurred_at >= now()-interval '30 days'
AND status <> 'ok' GROUP BY app_id,requested_model,failure_code
ORDER BY occurrences DESC,app_id,requested_model,failure_code LIMIT 101
"""
# Only reviewed tool families leave the operations API. Dynamic tool names can
# contain account-specific identifiers; do not expose or group by those names.
TOOL_FAMILY = """
CASE WHEN e.event->>'name' IN ('ls','read_file','write_file','edit_file','glob','grep',
    'write_todos','task','eval','web_search','web_fetch','check_quadratic_gradient_step',
    'check_trilinear_interpolation','search_tools','describe_tool','invoke_tool',
    'operly_search','operly_execute') THEN e.event->>'name'
WHEN e.event->>'name' IN ('create_text_artifact','create_document_artifact',
    'create_spreadsheet_artifact','inspect_attachment') THEN 'artifact_capability'
WHEN e.event->>'name' ~ '^computer_' THEN 'computer_capability'
WHEN e.event->>'name' ~ '^mcp_read_' THEN 'mcp_capability'
WHEN e.event->>'name' ~ '^operly_' THEN 'operly_capability'
WHEN e.event->>'name' ~ '^(goal_|graph_|native_canary_)' THEN 'persistent_capability'
ELSE 'other' END
"""
EVENT_FILTER = """
e.event->>'type'='tool_status'
AND e.event->>'id' ~ '^[A-Za-z0-9_-]{1,128}$'
AND e.event->>'name' ~ '^[A-Za-z0-9_.-]{1,80}$'
AND e.event->>'status' IN ('dispatched','returned','failed','unconfirmed')
"""
TOOL_EVENTS = """
SELECT CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,10}$'
            THEN (e.event->>'sequence')::bigint END AS sequence,
       md5(e.event->>'id') AS call_id, """ + TOOL_FAMILY + """ AS tool,
       e.event->>'status' AS status,
       CASE WHEN e.event->>'elapsed_ms' ~ '^[0-9]{1,10}$'
            THEN (e.event->>'elapsed_ms')::bigint END AS elapsed_ms,
       CASE WHEN e.event->>'server_observed_at' ~ '^[0-9T:+.Z-]{1,40}$'
            THEN e.event->>'server_observed_at' END AS observed_at
FROM dz_first_party_chat_requests r
CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.progress_events)='array' THEN r.progress_events
         ELSE '[]'::jsonb END) AS e(event)
WHERE r.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
AND """ + EVENT_FILTER + """
ORDER BY sequence LIMIT 513
"""
TOOL_SUMMARY = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id, request_id, progress_events FROM dz_first_party_chat_requests
    WHERE created_at >= now()-interval '30 days'
    ORDER BY created_at DESC,owner_id,request_id LIMIT 1000
), events AS (
    SELECT s.owner_id, s.request_id, e.event->>'id' AS call_id,
           """ + TOOL_FAMILY + """ AS tool, e.event->>'status' AS status,
           CASE WHEN e.event->>'elapsed_ms' ~ '^[0-9]{1,10}$'
                THEN (e.event->>'elapsed_ms')::bigint END AS elapsed_ms
    FROM sampled s CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(s.progress_events)='array' THEN s.progress_events
             ELSE '[]'::jsonb END) AS e(event)
    WHERE """ + EVENT_FILTER + """
), calls AS (
    SELECT owner_id, request_id, call_id, tool,
           bool_or(status='dispatched') AS dispatched,
           bool_or(status='returned') AS returned,
           bool_or(status='failed') AS failed,
           max(elapsed_ms) FILTER (WHERE status IN ('returned','failed')) AS elapsed_ms
    FROM events GROUP BY owner_id, request_id, call_id, tool
)
SELECT tool, count(*) AS observed_calls,
       count(*) FILTER (WHERE dispatched) AS dispatch_observed,
       count(*) FILTER (WHERE returned AND NOT failed) AS returned,
       count(*) FILTER (WHERE failed) AS reported_failed,
       count(*) FILTER (WHERE NOT returned AND NOT failed) AS outcome_unconfirmed,
       count(elapsed_ms) AS timed_calls,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY elapsed_ms))::bigint AS p95_observed_ms
FROM calls GROUP BY tool ORDER BY observed_calls DESC,tool LIMIT 101
"""
TOOL_COVERAGE = """
WITH sampled AS (
    SELECT progress_events FROM dz_first_party_chat_requests
    WHERE created_at >= now()-interval '30 days'
    ORDER BY created_at DESC,owner_id,request_id LIMIT 1000
)
SELECT count(*) AS sampled_requests,
       count(*) FILTER (WHERE CASE WHEN jsonb_typeof(progress_events)='array'
           THEN jsonb_array_length(progress_events)>0 ELSE false END) AS with_progress,
       count(*) FILTER (WHERE CASE WHEN jsonb_typeof(progress_events)='array'
           THEN jsonb_array_length(progress_events)>=512 ELSE false END) AS at_snapshot_limit,
       count(*) FILTER (WHERE progress_events @> '[{"type":"tool_status"}]'::jsonb) AS with_tool_events
FROM sampled
"""
# Only extract reviewed scalar fields from stored execution receipts.
RECEIPTS = """
WITH target AS (
    SELECT owner_id, request_id, conversation_id, response, updated_at
    FROM dz_first_party_chat_requests WHERE request_id=$1
    AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
), receipts AS (
    SELECT 'chat'::text AS source, NULL::uuid AS goal_id, NULL::integer AS phase,
           t.updated_at AS recorded_at, t.response->'execution_telemetry' AS telemetry
    FROM target t WHERE jsonb_typeof(t.response->'execution_telemetry')='object'
    UNION ALL
    SELECT 'workflow_phase',w.goal_id,p.sequence,p.created_at,p.report->'execution_telemetry'
    FROM target t JOIN dz_native_workflows w ON w.request_id=t.request_id
         AND w.owner_id=t.owner_id AND w.conversation_id=t.conversation_id
    JOIN dz_native_workflow_phases p ON p.goal_id=w.goal_id
    WHERE jsonb_typeof(p.report->'execution_telemetry')='object'
)
"""
CALLBACK_RECEIPTS = RECEIPTS + """
SELECT source,goal_id,phase,recorded_at,
       CASE WHEN telemetry->>'status' IN ('completed','incomplete','failed','cancelled','unknown')
            THEN telemetry->>'status' END AS execution_status,
       CASE WHEN telemetry->>'elapsed_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (telemetry->>'elapsed_ms')::double precision END AS elapsed_ms,
       CASE WHEN telemetry->>'model_started' ~ '^[0-9]{1,9}$'
            THEN (telemetry->>'model_started')::integer END AS model_started,
       CASE WHEN telemetry->>'tool_started' ~ '^[0-9]{1,9}$'
            THEN (telemetry->>'tool_started')::integer END AS tool_started,
       CASE WHEN telemetry->>'tool_failed' ~ '^[0-9]{1,9}$'
            THEN (telemetry->>'tool_failed')::integer END AS tool_failed,
       CASE WHEN telemetry->>'unfinished_callbacks' ~ '^[0-9]{1,9}$'
            THEN (telemetry->>'unfinished_callbacks')::integer END AS unfinished_callbacks,
       CASE WHEN telemetry->>'callback_observation_complete' IN ('true','false')
            THEN (telemetry->>'callback_observation_complete')::boolean END AS callback_observation_complete,
       CASE WHEN jsonb_typeof(telemetry->'call_observations')='array'
            THEN jsonb_array_length(telemetry->'call_observations') END AS retained_observations,
       CASE WHEN telemetry->>'call_observations_omitted' ~ '^[0-9]{1,9}$'
            THEN (telemetry->>'call_observations_omitted')::integer END AS omitted_observations
FROM receipts ORDER BY recorded_at,source,goal_id,phase LIMIT 101
"""
CALLBACK_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,9}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'kind' AS kind,
       CASE WHEN e.event->>'family' IN ('model','ls','read_file','write_file','edit_file','glob','grep',
           'write_todos','task','eval','web_search','web_fetch','check_quadratic_gradient_step',
           'check_trilinear_interpolation','search_tools','describe_tool','invoke_tool',
           'operly_search','operly_execute','artifact_capability','computer_capability',
           'mcp_capability','operly_capability','persistent_capability','other')
            THEN e.event->>'family' ELSE 'other' END AS family,
       e.event->>'outcome' AS outcome,
       CASE WHEN e.event->>'started_offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'started_offset_ms')::double precision END AS started_offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'call_observations')='array'
         THEN r.telemetry->'call_observations' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'kind' IN ('model','tool')
AND e.event->>'outcome' IN ('returned','failed','unknown','approval_required','unfinished')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 513
"""

# State is an application record, not a worker heartbeat or a Hatchet receipt.
WORKFLOW_INVENTORY = """
SELECT state,count(*) AS workflows,
       count(*) FILTER (WHERE cancel_requested) AS cancellation_requested,
       count(*) FILTER (WHERE failure_report IS NOT NULL) AS with_failure_report,
       count(*) FILTER (WHERE state='inflight' AND updated_at < now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       count(*) FILTER (WHERE state='active' AND capacity_retry_at IS NOT NULL) AS with_capacity_retry,
       max(updated_at) AS latest_update
FROM dz_native_workflows
WHERE created_at>=now()-interval '30 days' OR state IN ('active','inflight','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
WORKFLOW_RECENT = """
SELECT goal_id,request_id,conversation_id,state,next_sequence,cancel_requested,
       created_at,updated_at,scheduled_wake_at,capacity_wait_since,capacity_retry_at,
       failure_report IS NOT NULL AS has_failure_report,
       blocked_reason IS NOT NULL AS has_blocked_reason
FROM dz_native_workflows
WHERE created_at>=now()-interval '30 days' OR state IN ('active','inflight','uncertain')
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
CRON_INVENTORY = """
SELECT state,count(*) AS schedules,
       count(*) FILTER (WHERE expires_at>now()) AS not_expired,
       sum(claimed_runs)::bigint AS claimed_runs,
       sum(max_runs)::bigint AS configured_run_limit
FROM dz_native_crons
WHERE created_at>=now()-interval '30 days' OR state IN ('active','preparing','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
CRON_RECENT = """
SELECT cron_id,run_id,state,goal_id,created_at FROM dz_native_cron_runs
WHERE created_at>=now()-interval '30 days'
ORDER BY created_at DESC,run_id LIMIT 101
"""
EVENT_OUTBOX = """
SELECT CASE WHEN event_type IN ('chat.request.completed','workflow.completed','workflow.failed',
         'library.file.uploaded','library.file.generated','user.session.surface.ui.changed')
         THEN event_type ELSE 'other' END AS event_family,
       count(*) AS recorded_events,
       count(*) FILTER (WHERE sent_at IS NOT NULL) AS marked_sent,
       count(*) FILTER (WHERE sent_at IS NULL) AS pending,
       count(*) FILTER (WHERE attempts>1) AS multiple_attempts,
       count(*) FILTER (WHERE sent_at IS NULL AND retry_at<=now()) AS pending_retry_due,
       min(created_at) FILTER (WHERE sent_at IS NULL) AS oldest_pending,
       max(sent_at) AS latest_marked_sent
FROM dz_event_outbox WHERE created_at>=now()-interval '30 days' OR sent_at IS NULL
GROUP BY 1 ORDER BY 1 LIMIT 101
"""
# All retained request owners, including possible test/imported identities.
# "Active" denotes at least one persisted request, not a visitor or login.
PRODUCT_ACTIVITY = """
WITH now_utc AS (SELECT (now() AT TIME ZONE 'UTC')::date AS today)
SELECT count(DISTINCT owner_id) FILTER (WHERE created_at >= (today::timestamp AT TIME ZONE 'UTC'))
           AS active_owners_today,
       count(DISTINCT owner_id) FILTER (WHERE created_at >= ((today-6)::timestamp AT TIME ZONE 'UTC'))
           AS active_owners_7_calendar_days,
       count(DISTINCT owner_id) AS active_owners_30_calendar_days,
       count(*) AS requests_30_calendar_days,
       count(*) FILTER (WHERE status='completed') AS persisted_responses,
       count(*) FILTER (WHERE status='uncertain') AS uncertain_requests,
       count(*) FILTER (WHERE status='accepted') AS accepted_not_finalized,
       count(*) FILTER (WHERE response->>'status'='completed') AS reported_completed_tasks,
       count(*) FILTER (WHERE response->>'status'='incomplete') AS reported_incomplete_tasks,
       count(*) FILTER (WHERE status='completed' AND
           coalesce(response->>'status','') NOT IN ('completed','incomplete','failed','cancelled','unknown'))
           AS stored_responses_without_known_task_status
FROM dz_first_party_chat_requests CROSS JOIN now_utc
WHERE created_at>=((today-29)::timestamp AT TIME ZONE 'UTC')
"""
PRODUCT_DAILY = """
SELECT (created_at AT TIME ZONE 'UTC')::date::text AS day,
       count(DISTINCT owner_id) AS active_owners,count(*) AS requests,
       count(*) FILTER (WHERE status='completed') AS persisted_responses,
       count(*) FILTER (WHERE response->>'status'='completed') AS reported_completed_tasks,
       count(*) FILTER (WHERE status='uncertain') AS uncertain_requests,
       count(*) FILTER (WHERE cancel_requested) AS cancellation_requested
FROM dz_first_party_chat_requests
WHERE created_at>=(((now() AT TIME ZONE 'UTC')::date-29)::timestamp AT TIME ZONE 'UTC')
GROUP BY 1 ORDER BY 1 LIMIT 31
"""
PRODUCT_RETENTION = """
WITH days AS MATERIALIZED (
    SELECT DISTINCT owner_id,(created_at AT TIME ZONE 'UTC')::date AS day
    FROM dz_first_party_chat_requests
), first_seen AS (
    SELECT owner_id,min(day) AS cohort_day FROM days GROUP BY owner_id
), cohorts AS (
    SELECT f.owner_id,f.cohort_day,
           EXISTS(SELECT 1 FROM days d WHERE d.owner_id=f.owner_id AND d.day=f.cohort_day+1) AS d1,
           EXISTS(SELECT 1 FROM days d WHERE d.owner_id=f.owner_id AND d.day=f.cohort_day+7) AS d7,
           EXISTS(SELECT 1 FROM days d WHERE d.owner_id=f.owner_id AND d.day=f.cohort_day+30) AS d30
    FROM first_seen f
    WHERE cohort_day>=((now() AT TIME ZONE 'UTC')::date-59)
), mature AS (
    SELECT *, (now() AT TIME ZONE 'UTC')::date AS today FROM cohorts
)
SELECT cohort_day::text AS cohort_day,count(*) AS first_observed_owners,
       count(*) FILTER (WHERE cohort_day+1<today) AS d1_eligible,
       count(*) FILTER (WHERE cohort_day+1<today AND d1) AS d1_returned,
       count(*) FILTER (WHERE cohort_day+7<today) AS d7_eligible,
       count(*) FILTER (WHERE cohort_day+7<today AND d7) AS d7_returned,
       count(*) FILTER (WHERE cohort_day+30<today) AS d30_eligible,
       count(*) FILTER (WHERE cohort_day+30<today AND d30) AS d30_returned
FROM mature GROUP BY cohort_day ORDER BY cohort_day DESC LIMIT 61
"""
# Incident candidates, not a proven error/incident census. No payload details.
REQUEST_ATTENTION = "SELECT " + REQUEST_FIELDS + """
FROM dz_first_party_chat_requests
WHERE (status='uncertain' AND created_at>=now()-interval '30 days')
   OR (status='accepted' AND updated_at<now()-interval '20 minutes')
   OR (status='completed' AND response->>'status' IN ('failed','incomplete','cancelled')
       AND created_at>=now()-interval '30 days')
ORDER BY updated_at DESC,request_id LIMIT 101
"""

# Keep optional diagnostic schema independent of the core request projections.
FAILED_CHAT = """
SELECT request_id,
       CASE WHEN failure_evidence->>'category' IN ('cancelled','timeout','http_client_error',
            'http_server_error','http_other','database_error','permission_error','unclassified')
            THEN failure_evidence->>'category' END AS failure_category,
       CASE WHEN failure_evidence->>'stage' IN ('execution','persistence')
            THEN failure_evidence->>'stage' END AS failure_stage,
       updated_at AS ledger_updated_at
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='uncertain'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
AND jsonb_typeof(failure_evidence)='object' LIMIT 21
"""
FAILURE_RECEIPTS = """
WITH receipts AS (
    SELECT 'uncertain_chat'::text AS source,NULL::uuid AS goal_id,NULL::integer AS phase,
           updated_at AS recorded_at,failure_evidence->'execution_telemetry' AS telemetry
    FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='uncertain'
    AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
    AND jsonb_typeof(failure_evidence->'execution_telemetry')='object'
)
"""
FAILED_CALLBACK_RECEIPTS = FAILURE_RECEIPTS + CALLBACK_RECEIPTS.removeprefix(RECEIPTS)
FAILED_CALLBACK_EVENTS = FAILURE_RECEIPTS + CALLBACK_EVENTS.removeprefix(RECEIPTS)
FAILURE_COVERAGE = """
SELECT count(*) AS uncertain_requests,
       count(*) FILTER (WHERE jsonb_typeof(failure_evidence)='object') AS with_failure_evidence,
       count(*) FILTER (WHERE jsonb_typeof(failure_evidence->'execution_telemetry')='object') AS with_callbacks
FROM dz_first_party_chat_requests WHERE status='uncertain'
AND created_at>=now()-interval '30 days'
"""
FAILURE_GROUPS = """
SELECT CASE WHEN failure_evidence->>'category' IN ('cancelled','timeout','http_client_error',
           'http_server_error','http_other','database_error','permission_error','unclassified')
           THEN failure_evidence->>'category' ELSE 'not_recorded' END AS category,
       CASE WHEN failure_evidence->>'stage' IN ('execution','persistence')
           THEN failure_evidence->>'stage' ELSE 'not_recorded' END AS stage,
       count(*) AS uncertain_requests,min(created_at) AS first_seen,max(created_at) AS last_seen
FROM dz_first_party_chat_requests WHERE status='uncertain'
AND created_at>=now()-interval '30 days' GROUP BY 1,2 ORDER BY 3 DESC,1,2 LIMIT 101
"""

WORKFLOW_FAILURE_RECEIPTS = """
WITH target AS (
    SELECT owner_id,request_id,conversation_id FROM dz_first_party_chat_requests
    WHERE request_id=$1 AND
    (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
), receipts AS (
    SELECT 'terminal_workflow_phase'::text AS source,w.goal_id,w.next_sequence AS phase,
           w.updated_at AS recorded_at,w.failure_evidence->'execution_telemetry' AS telemetry
    FROM target t JOIN dz_native_workflows w ON w.request_id=t.request_id
         AND w.owner_id=t.owner_id AND w.conversation_id=t.conversation_id
    WHERE w.state IN ('blocked','uncertain','cancelled')
    AND jsonb_typeof(w.failure_evidence->'execution_telemetry')='object'
    AND w.failure_evidence->>'phase'=w.next_sequence::text
)
"""
FAILED_WORKFLOW_CALLBACK_RECEIPTS = WORKFLOW_FAILURE_RECEIPTS + CALLBACK_RECEIPTS.removeprefix(RECEIPTS)
FAILED_WORKFLOW_CALLBACK_EVENTS = WORKFLOW_FAILURE_RECEIPTS + CALLBACK_EVENTS.removeprefix(RECEIPTS)
WORKFLOW_FAILURE_COVERAGE = """
SELECT state,count(*) AS terminal_workflows,
       count(*) FILTER (WHERE jsonb_typeof(failure_evidence)='object') AS with_diagnostics,
       count(*) FILTER (WHERE jsonb_typeof(failure_evidence->'execution_telemetry')='object') AS with_callbacks,
       count(*) FILTER (WHERE failure_evidence->>'recovery'='true') AS recovery_observed
FROM dz_native_workflows
WHERE state IN ('blocked','uncertain','cancelled')
AND (updated_at>=now()-interval '30 days' OR state='uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""

# Resource ledgers are not invoice records. Never add reservations to actual
# provider usage or assume a declared artifact size equals backend bytes.
ARTIFACT_STORAGE = """
SELECT direction,storage_state,count(*) AS artifact_records,
       count(DISTINCT owner_id) AS owners,
       sum(byte_count)::bigint AS declared_content_bytes,
       count(*) FILTER (WHERE object_key IS NOT NULL) AS with_object_reference,
       count(*) FILTER (WHERE ciphertext IS NOT NULL) AS with_inline_ciphertext
FROM dz_agent_artifacts GROUP BY direction,storage_state ORDER BY 1,2 LIMIT 101
"""
ARTIFACT_ADOPTION = """
SELECT direction,count(*) AS artifact_records,count(DISTINCT owner_id) AS owners,
       sum(byte_count)::bigint AS declared_content_bytes
FROM dz_agent_artifacts WHERE created_at>=now()-interval '30 days'
GROUP BY direction ORDER BY 1 LIMIT 101
"""
COMPUTER_RESOURCES = """
SELECT state,CASE WHEN runtime_backend='railway_vm' THEN 'railway_vm'
                 WHEN runtime_backend ~ '^namespace:[0-9a-f]{32}
       count(*) AS allocation_records,count(DISTINCT owner_id) AS owners,
       count(*) FILTER (WHERE sandbox_id IS NOT NULL) AS with_sandbox_reference,
       count(*) FILTER (WHERE dispatch_started) AS dispatch_started,
       count(*) FILTER (WHERE warm_until>now()) AS warm_until_future,
       sum(held_usd)::text AS recorded_held_usd,
       min(created_at) AS oldest_record,max(updated_at) AS latest_update
FROM dz_computer_allocations
WHERE created_at>=now()-interval '30 days' OR state<>'destroyed'
GROUP BY 1,2 ORDER BY 1,2 LIMIT 101
"""
MEDIA_ADOPTION = """
SELECT kind,state,count(*) AS attempts,count(DISTINCT owner_id) AS owners,
       count(*) FILTER (WHERE gateway_request_id IS NOT NULL) AS with_gateway_reference
FROM dz_agent_media_attempts WHERE created_at>=now()-interval '30 days'
GROUP BY kind,state ORDER BY kind,state LIMIT 101
"""
VOICE_ADOPTION = """
SELECT CASE WHEN transport IN ('livekit','openrouter') THEN transport
            WHEN transport IS NULL THEN NULL ELSE 'other' END AS transport,
       state,count(*) AS session_records,count(DISTINCT owner_id) AS owners,
       count(*) FILTER (WHERE expires_at>now()) AS unexpired_session_records
FROM dz_native_voice_sessions WHERE created_at>=now()-interval '30 days' OR expires_at>now()
GROUP BY 1,2 ORDER BY 1,2 LIMIT 101
"""
VOICE_TURNS = """
SELECT count(*) AS turn_records,count(DISTINCT owner_id) AS owners,
       count(DISTINCT session_id) AS sessions
FROM dz_openrouter_voice_turns WHERE created_at>=now()-interval '30 days'
"""
BUDGET_RESERVATIONS = """
SELECT status,count(*) AS reservation_records,
       sum(estimate_usd)::text AS estimated_usd,
       count(actual_usd) AS with_actual_amount,
       sum(actual_usd)::text AS recorded_actual_usd
FROM agent_budget_reservations GROUP BY status ORDER BY status LIMIT 101
"""
JOB_BUDGETS = """
SELECT count(*) AS budget_records,sum(ceiling_usd)::text AS ceiling_usd,
       sum(reserved_usd)::text AS reserved_usd,sum(settled_usd)::text AS settled_usd
FROM agent_job_budgets
"""
PROVIDER_COSTS = """
SELECT app_id,provider,operation,count(*) AS calls,
       count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd,
       count(*) FILTER (WHERE status<>'ok') AS non_ok_calls,
       sum(provider_cost_usd) FILTER (WHERE status<>'ok')::text AS non_ok_reported_cost_usd
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY 1,2,3 ORDER BY count(*) DESC,1,2,3 LIMIT 101
"""


def _safe(rows, limit):
    def value(v):
        if v is None or isinstance(v, (str, int, float, bool)):
            return v
        if isinstance(v, datetime):
            return v.isoformat()
        if isinstance(v, UUID):
            return str(v)
        raise TypeError("Unexpected evidence type")
    return {"state": "available", "rows": [
        {k: value(v) for k, v in dict(row).items()} for row in rows[:limit]],
        "truncated": len(rows) > limit}


async def _read(connect, sql, *args, limit=100):
    try:
        async with asyncio.timeout(5):
            async with connect() as db:
                async with db.transaction(readonly=True):
                    rows = await db.fetch(sql, *args)
        return _safe(rows, limit)
    except Exception:
        return {"state": "unavailable", "rows": [], "truncated": False}


async def _origin_key(connect, request_id):
    # Resolve a unique owner internally; never return owner IDs or origin keys.
    from agent_platform.inference_telemetry import origin_key
    try:
        async with asyncio.timeout(5):
            async with connect() as db:
                async with db.transaction(readonly=True):
                    rows = await db.fetch(
                        "SELECT owner_id FROM dz_first_party_chat_requests WHERE request_id=$1 LIMIT 2",
                        request_id)
        if len(rows) == 1:
            return origin_key(rows[0]["owner_id"], request_id)
    except Exception:
        pass
    return None


async def evidence(ledger, view, request_id=None):
    from agent_platform.first_party_chat import _conversation_db
    from identity.http_bridge import _identity_db

    @asynccontextmanager
    async def usage_db():
        if ledger.pool is None:
            raise RuntimeError("Usage unavailable")
        async with ledger.pool.acquire() as db:
            yield db

    result = {"view": view, "observed_at": datetime.now(timezone.utc).isoformat(),
              "sources": {}}
    if view == "catalog":
        async def store(connect):
            tables, columns = await asyncio.gather(
                _read(connect, CATALOG, limit=250), _read(connect, COLUMNS, limit=2000))
            return {"tables": tables, "columns": columns}
        names = ("application", "identity", "usage")
        stores = await asyncio.gather(*(store(c) for c in
                                       (_conversation_db, _identity_db, usage_db)))
        result["sources"] = dict(zip(names, stores))
        result["note"] = ("Logical connection roles may point to the same physical database. "
                          "Public schema metadata only; counts are PostgreSQL estimates; "
                          "column visibility depends on grants. Hatchet and runner-only stores not included.")
    elif view == "recent":
        result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        result["note"] = ("Latest 100 persisted requests in 30 days, not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512))
            result["sources"].update(zip(names, reports))
            try:
                key = await _origin_key(_conversation_db, request_id)
                async with asyncio.timeout(5):
                    result["inference"] = (
                        await ledger.observations(origin_key=key, request_id=request_id, limit=100)
                        if key else None)
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them.")
        else:
            result["note"] = "Correlation withheld: exactly one matching persisted chat request is required."
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["note"] = ("Sample: latest 1000 persisted chat requests in 30 days; bounded root streaming "
                          "snapshots only. Missing or evicted events are not zero. Returned is not "
                          "verified success. Durations are observed between stream events, not precise "
                          "dispatcher timing. Nonstreaming, subagent and workflow calls may be absent.")
    elif view == "workflows":
        names = ("workflow_states", "recent_workflows", "cron_states", "recent_cron_runs", "event_outbox",
                 "terminal_workflow_diagnostic_coverage")
        queries = (WORKFLOW_INVENTORY, WORKFLOW_RECENT, CRON_INVENTORY, CRON_RECENT, EVENT_OUTBOX,
                   WORKFLOW_FAILURE_COVERAGE)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("30-day persisted native records plus relevant older active/uncertain/pending records. "
                          "Old inflight timestamps and retry due dates are attention signals, not proof of a stalled worker. "
                          "Claimed cron runs do not establish completion. Outbox sent markers do not establish downstream "
                          "receipt. Hatchet internal queues and worker heartbeats are not queried.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups}
        result["note"] = ("Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
                          "requests last updated over 20 minutes ago. The latter can be legitimate long-running tasks. "
                          "Failure categories are best-effort observations, not evidence of absent external effects. Not exhaustive incidents or proof of user-visible failure.")
    elif view == "resources":
        names = ("artifact_storage", "artifact_adoption_30d", "computer_allocations",
                 "media_attempts_30d", "voice_sessions", "voice_turns_30d")
        queries = ((ARTIFACT_STORAGE,100),(ARTIFACT_ADOPTION,100),(COMPUTER_RESOURCES,100),
                   (MEDIA_ADOPTION,100),(VOICE_ADOPTION,100),(VOICE_TURNS,1))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql,limit in queries))
        result["sources"].update(zip(names,reports))
        result["note"] = ("Declared artifact content bytes, not billed object storage or physical database bytes. "
                          "Computer allocation and voice session rows are not confirmed live instances. "
                          "Media attempts do not prove a result was delivered. Owners may include operator tests.")
    elif view == "costs":
        provider, reservations, jobs = await asyncio.gather(
            _read(usage_db,PROVIDER_COSTS),_read(_conversation_db,BUDGET_RESERVATIONS),
            _read(_conversation_db,JOB_BUDGETS,limit=1))
        result["sources"] = {"provider_cost_30d":provider,"reservation_ledger_all_retained":reservations,
                             "job_budget_ledger_all_retained":jobs}
        result["note"] = ("Provider-reported costs may be incomplete. Reservations, estimates, settled budgets and "
                          "provider usage overlap and must not be added. Budget tables have no period timestamp; "
                          "these totals cover all retained rows, not the same 30-day window. Not invoices or total operating cost.")
    elif view == "hatchet":
        from admin_hatchet import monitor
        result["sources"] = await monitor.snapshot()
        result["note"] = ("Scheduler-reported workers, heartbeat timestamps, queue metrics and task status counts "
                          "for the configured Hatchet tenant. Cached for up to 15 seconds per process; each source has "
                          "its own observation time. Status counts cover the previous 24 hours and may include internal "
                          "or test tasks. A worker marked active is not evidence of end-to-end capability success.")
    elif view == "coverage":
        coverage, failures = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
                                                  _read(usage_db, FAILURES))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures}
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
 THEN 'namespace'
                 WHEN runtime_backend IS NULL THEN NULL ELSE 'other' END AS backend,
       count(*) AS allocation_records,count(DISTINCT owner_id) AS owners,
       count(*) FILTER (WHERE sandbox_id IS NOT NULL) AS with_sandbox_reference,
       count(*) FILTER (WHERE dispatch_started) AS dispatch_started,
       count(*) FILTER (WHERE warm_until>now()) AS warm_until_future,
       sum(held_usd)::text AS recorded_held_usd,
       min(created_at) AS oldest_record,max(updated_at) AS latest_update
FROM dz_computer_allocations
WHERE created_at>=now()-interval '30 days' OR state<>'destroyed'
GROUP BY 1,2 ORDER BY 1,2 LIMIT 101
"""
MEDIA_ADOPTION = """
SELECT kind,state,count(*) AS attempts,count(DISTINCT owner_id) AS owners,
       count(*) FILTER (WHERE gateway_request_id IS NOT NULL) AS with_gateway_reference
FROM dz_agent_media_attempts WHERE created_at>=now()-interval '30 days'
GROUP BY kind,state ORDER BY kind,state LIMIT 101
"""
VOICE_ADOPTION = """
SELECT CASE WHEN transport IN ('livekit','openrouter') THEN transport
            WHEN transport IS NULL THEN NULL ELSE 'other' END AS transport,
       state,count(*) AS session_records,count(DISTINCT owner_id) AS owners,
       count(*) FILTER (WHERE expires_at>now()) AS unexpired_session_records
FROM dz_native_voice_sessions WHERE created_at>=now()-interval '30 days' OR expires_at>now()
GROUP BY 1,2 ORDER BY 1,2 LIMIT 101
"""
VOICE_TURNS = """
SELECT count(*) AS turn_records,count(DISTINCT owner_id) AS owners,
       count(DISTINCT session_id) AS sessions
FROM dz_openrouter_voice_turns WHERE created_at>=now()-interval '30 days'
"""
BUDGET_RESERVATIONS = """
SELECT status,count(*) AS reservation_records,
       sum(estimate_usd)::text AS estimated_usd,
       count(actual_usd) AS with_actual_amount,
       sum(actual_usd)::text AS recorded_actual_usd
FROM agent_budget_reservations GROUP BY status ORDER BY status LIMIT 101
"""
JOB_BUDGETS = """
SELECT count(*) AS budget_records,sum(ceiling_usd)::text AS ceiling_usd,
       sum(reserved_usd)::text AS reserved_usd,sum(settled_usd)::text AS settled_usd
FROM agent_job_budgets
"""
PROVIDER_COSTS = """
SELECT app_id,provider,operation,count(*) AS calls,
       count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd,
       count(*) FILTER (WHERE status<>'ok') AS non_ok_calls,
       sum(provider_cost_usd) FILTER (WHERE status<>'ok')::text AS non_ok_reported_cost_usd
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY 1,2,3 ORDER BY count(*) DESC,1,2,3 LIMIT 101
"""


def _safe(rows, limit):
    def value(v):
        if v is None or isinstance(v, (str, int, float, bool)):
            return v
        if isinstance(v, datetime):
            return v.isoformat()
        if isinstance(v, UUID):
            return str(v)
        raise TypeError("Unexpected evidence type")
    return {"state": "available", "rows": [
        {k: value(v) for k, v in dict(row).items()} for row in rows[:limit]],
        "truncated": len(rows) > limit}


async def _read(connect, sql, *args, limit=100):
    try:
        async with asyncio.timeout(5):
            async with connect() as db:
                async with db.transaction(readonly=True):
                    rows = await db.fetch(sql, *args)
        return _safe(rows, limit)
    except Exception:
        return {"state": "unavailable", "rows": [], "truncated": False}


async def _origin_key(connect, request_id):
    # Resolve a unique owner internally; never return owner IDs or origin keys.
    from agent_platform.inference_telemetry import origin_key
    try:
        async with asyncio.timeout(5):
            async with connect() as db:
                async with db.transaction(readonly=True):
                    rows = await db.fetch(
                        "SELECT owner_id FROM dz_first_party_chat_requests WHERE request_id=$1 LIMIT 2",
                        request_id)
        if len(rows) == 1:
            return origin_key(rows[0]["owner_id"], request_id)
    except Exception:
        pass
    return None


async def evidence(ledger, view, request_id=None):
    from agent_platform.first_party_chat import _conversation_db
    from identity.http_bridge import _identity_db

    @asynccontextmanager
    async def usage_db():
        if ledger.pool is None:
            raise RuntimeError("Usage unavailable")
        async with ledger.pool.acquire() as db:
            yield db

    result = {"view": view, "observed_at": datetime.now(timezone.utc).isoformat(),
              "sources": {}}
    if view == "catalog":
        async def store(connect):
            tables, columns = await asyncio.gather(
                _read(connect, CATALOG, limit=250), _read(connect, COLUMNS, limit=2000))
            return {"tables": tables, "columns": columns}
        names = ("application", "identity", "usage")
        stores = await asyncio.gather(*(store(c) for c in
                                       (_conversation_db, _identity_db, usage_db)))
        result["sources"] = dict(zip(names, stores))
        result["note"] = ("Logical connection roles may point to the same physical database. "
                          "Public schema metadata only; counts are PostgreSQL estimates; "
                          "column visibility depends on grants. Hatchet and runner-only stores not included.")
    elif view == "recent":
        result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        result["note"] = ("Latest 100 persisted requests in 30 days, not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512))
            result["sources"].update(zip(names, reports))
            try:
                key = await _origin_key(_conversation_db, request_id)
                async with asyncio.timeout(5):
                    result["inference"] = (
                        await ledger.observations(origin_key=key, request_id=request_id, limit=100)
                        if key else None)
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them.")
        else:
            result["note"] = "Correlation withheld: exactly one matching persisted chat request is required."
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["note"] = ("Sample: latest 1000 persisted chat requests in 30 days; bounded root streaming "
                          "snapshots only. Missing or evicted events are not zero. Returned is not "
                          "verified success. Durations are observed between stream events, not precise "
                          "dispatcher timing. Nonstreaming, subagent and workflow calls may be absent.")
    elif view == "workflows":
        names = ("workflow_states", "recent_workflows", "cron_states", "recent_cron_runs", "event_outbox",
                 "terminal_workflow_diagnostic_coverage")
        queries = (WORKFLOW_INVENTORY, WORKFLOW_RECENT, CRON_INVENTORY, CRON_RECENT, EVENT_OUTBOX,
                   WORKFLOW_FAILURE_COVERAGE)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("30-day persisted native records plus relevant older active/uncertain/pending records. "
                          "Old inflight timestamps and retry due dates are attention signals, not proof of a stalled worker. "
                          "Claimed cron runs do not establish completion. Outbox sent markers do not establish downstream "
                          "receipt. Hatchet internal queues and worker heartbeats are not queried.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups}
        result["note"] = ("Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
                          "requests last updated over 20 minutes ago. The latter can be legitimate long-running tasks. "
                          "Failure categories are best-effort observations, not evidence of absent external effects. Not exhaustive incidents or proof of user-visible failure.")
    elif view == "resources":
        names = ("artifact_storage", "artifact_adoption_30d", "computer_allocations",
                 "media_attempts_30d", "voice_sessions", "voice_turns_30d")
        queries = ((ARTIFACT_STORAGE,100),(ARTIFACT_ADOPTION,100),(COMPUTER_RESOURCES,100),
                   (MEDIA_ADOPTION,100),(VOICE_ADOPTION,100),(VOICE_TURNS,1))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql,limit in queries))
        result["sources"].update(zip(names,reports))
        result["note"] = ("Declared artifact content bytes, not billed object storage or physical database bytes. "
                          "Computer allocation and voice session rows are not confirmed live instances. "
                          "Media attempts do not prove a result was delivered. Owners may include operator tests.")
    elif view == "costs":
        provider, reservations, jobs = await asyncio.gather(
            _read(usage_db,PROVIDER_COSTS),_read(_conversation_db,BUDGET_RESERVATIONS),
            _read(_conversation_db,JOB_BUDGETS,limit=1))
        result["sources"] = {"provider_cost_30d":provider,"reservation_ledger_all_retained":reservations,
                             "job_budget_ledger_all_retained":jobs}
        result["note"] = ("Provider-reported costs may be incomplete. Reservations, estimates, settled budgets and "
                          "provider usage overlap and must not be added. Budget tables have no period timestamp; "
                          "these totals cover all retained rows, not the same 30-day window. Not invoices or total operating cost.")
    elif view == "hatchet":
        from admin_hatchet import monitor
        result["sources"] = await monitor.snapshot()
        result["note"] = ("Scheduler-reported workers, heartbeat timestamps, queue metrics and task status counts "
                          "for the configured Hatchet tenant. Cached for up to 15 seconds per process; each source has "
                          "its own observation time. Status counts cover the previous 24 hours and may include internal "
                          "or test tasks. A worker marked active is not evidence of end-to-end capability success.")
    elif view == "coverage":
        coverage, failures = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
                                                  _read(usage_db, FAILURES))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures}
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
