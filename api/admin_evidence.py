"""Bounded read-only operational evidence from existing authoritative stores.

No arbitrary SQL, customer content, credentials, serialized state or raw
exception strings. Missing evidence is never interpreted as zero activity.
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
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
FILTERED_RECENT = "SELECT " + REQUEST_FIELDS + """
FROM dz_first_party_chat_requests
WHERE created_at >= $1 AND created_at < $2
AND ($3::uuid IS NULL OR conversation_id=$3)
ORDER BY created_at DESC, request_id, owner_id LIMIT 101 OFFSET $4
"""


CONVERSATION_REQUESTS = "SELECT " + REQUEST_FIELDS + """
FROM dz_first_party_chat_requests WHERE conversation_id=$1 AND created_at<=$2
ORDER BY created_at ASC,request_id,owner_id LIMIT 101 OFFSET $3
"""

def conversation_filters(params):
    """Exact conversation lookup across retained history, with fixed export cutoff."""
    conversation=UUID(params.get("conversation_id",""))
    raw=params.get("offset","0")
    if not raw.isascii() or not raw.isdecimal() or len(raw)>6:
        raise ValueError("Invalid conversation offset")
    offset=int(raw)
    if not 0<=offset<=100000 or offset%100:
        raise ValueError("Invalid conversation offset")
    snapshot=params.get("snapshot")
    if snapshot:
        cutoff=datetime.fromisoformat(snapshot.replace("Z","+00:00"))
        if cutoff.tzinfo is None or cutoff>datetime.now(timezone.utc)+timedelta(seconds=5):
            raise ValueError("Invalid conversation snapshot")
    else:
        if offset:raise ValueError("Snapshot required for subsequent pages")
        cutoff=datetime.now(timezone.utc)
    return conversation,cutoff.astimezone(timezone.utc),offset


def recent_filters(params):
    """Validate operator filters, using a fixed exclusive UTC upper bound."""
    start, end = params.get("start"), params.get("end")
    if bool(start) != bool(end):
        raise ValueError("Both UTC dates are required")
    if start:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if start != first.isoformat() or end != last.isoformat():
            raise ValueError("Expected ISO dates")
        if not 0 <= (last-first).days < 90:
            raise ValueError("Date range must contain 1–90 days")
    else:
        last = datetime.now(timezone.utc).date()
        first = last-timedelta(days=29)
    raw = params.get("offset", "0")
    if not raw.isascii() or not raw.isdecimal() or len(raw)>6:
        raise ValueError("Invalid offset")
    offset = int(raw)
    if not 0 <= offset <= 100000 or offset % 100:
        raise ValueError("Invalid offset")
    conversation = params.get("conversation_id")
    return (datetime.combine(first,time.min,timezone.utc),
            datetime.combine(last+timedelta(days=1),time.min,timezone.utc),
            UUID(conversation) if conversation else None,offset)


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
COMPUTER_REQUEST_DIAGNOSTICS = """
SELECT a.run_id AS allocation_run_id, a.created_at, a.updated_at,
       CASE WHEN a.state IN ('reserved','active','uncertain','destroyed') THEN a.state ELSE 'other' END AS allocation_state,
       CASE WHEN to_jsonb(a)->>'dispatch_started' IN ('true','false') THEN (to_jsonb(a)->>'dispatch_started')::boolean END AS dispatch_started,
       CASE WHEN to_jsonb(a)->>'cleanup_stage' IN ('allocation_lookup','destroy_authorized','confirm_absence','ledger_update') THEN to_jsonb(a)->>'cleanup_stage' END AS cleanup_stage,
       CASE WHEN to_jsonb(a)->>'cleanup_outcome' IN ('lookup_unavailable','lookup_unconfirmed','unconfirmed','confirmed','failed') THEN to_jsonb(a)->>'cleanup_outcome' END AS cleanup_outcome,
       to_jsonb(a)->>'cleanup_observed_at' AS cleanup_observed_at
FROM dz_computer_allocations a JOIN dz_first_party_chat_requests r
 ON r.owner_id=a.owner_id AND (r.request_id=a.run_id OR to_jsonb(a)->>'foreground_request_id'=r.request_id::text)
WHERE r.request_id=$1 AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
ORDER BY a.created_at,a.run_id LIMIT 101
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
       CASE WHEN e.event->>'outcome' IN ('returned','failed','uncertain','approval_required',
            'authorization_required','provider_response') THEN e.event->>'outcome' END AS reported_outcome,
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
           CASE WHEN e.event->>'outcome' IN ('returned','failed','uncertain','approval_required',
                'authorization_required','provider_response') THEN e.event->>'outcome' END AS reported_outcome,
           CASE WHEN e.event->>'elapsed_ms' ~ '^[0-9]{1,10}$'
                THEN (e.event->>'elapsed_ms')::bigint END AS elapsed_ms
    FROM sampled s CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(s.progress_events)='array' THEN s.progress_events
             ELSE '[]'::jsonb END) AS e(event)
    WHERE """ + EVENT_FILTER + """
), calls AS (
    SELECT owner_id, request_id, call_id, tool,
           bool_or(status='dispatched') AS dispatched,
           bool_or(status='returned' AND coalesce(reported_outcome,'returned') IN ('returned','provider_response')) AS returned,
           bool_or(status='failed' OR coalesce(reported_outcome,'')='failed') AS failed,
           bool_or(status='unconfirmed' OR coalesce(reported_outcome,'') IN ('uncertain','approval_required','authorization_required')) AS unresolved,
           max(elapsed_ms) FILTER (WHERE status IN ('returned','failed')) AS elapsed_ms
    FROM events GROUP BY owner_id, request_id, call_id, tool
)
SELECT tool, count(*) AS observed_calls,
       count(*) FILTER (WHERE dispatched) AS dispatch_observed,
       count(*) FILTER (WHERE returned AND NOT failed AND NOT unresolved) AS returned,
       count(*) FILTER (WHERE failed) AS reported_failed,
       count(*) FILTER (WHERE NOT failed AND (NOT returned OR unresolved)) AS outcome_unconfirmed,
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
       CASE WHEN telemetry->>'termination_reason' IN (
           'graph_recursion_limit','model_call_limit','tool_call_limit','execution_deadline',
           'repeated_tool_cycle','external_approval_required','external_connection_required',
           'external_outcome_unconfirmed','external_action_failed','computer_execution_unconfirmed','inference_limit_reached','inference_provider_unavailable',
           'inference_output_limit_reached','inference_tool_selection_rejected',
           'inference_invalid_tool_arguments','inference_tool_batch_rejected','inference_payment_required','inference_provider_access_denied',
           'inference_request_rejected','no_progress','turn_limit','cancelled','workflow_not_confirmed',
           'workflow_not_scheduled','workflow_outcome_unconfirmed','artifact_not_delivered',
           'artifact_requirements_unmet','media_not_delivered','execution_requirements_unmet',
           'research_evidence_missing','other') THEN telemetry->>'termination_reason'
            WHEN telemetry->>'termination_reason' IS NOT NULL THEN 'other'
            END AS termination_reason,
       CASE WHEN telemetry->>'observed_input_tokens' ~ '^[0-9]{1,12}$'
            THEN (telemetry->>'observed_input_tokens')::bigint END AS callback_observed_input_tokens,
       CASE WHEN telemetry->>'observed_output_tokens' ~ '^[0-9]{1,12}$'
            THEN (telemetry->>'observed_output_tokens')::bigint END AS callback_observed_output_tokens,
       CASE WHEN telemetry->>'token_usage_complete' IN ('true','false')
            THEN (telemetry->>'token_usage_complete')::boolean END AS callback_token_usage_complete,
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
            THEN (telemetry->>'call_observations_omitted')::integer END AS omitted_observations,
       CASE WHEN telemetry->>'relationship_tracking_complete' IN ('true','false')
            THEN (telemetry->>'relationship_tracking_complete')::boolean END AS relationship_tracking_complete,
       CASE WHEN telemetry->'initial_route'->>'tier' IN ('default','fast','reasoning','authoring')
            THEN telemetry->'initial_route'->>'tier' END AS route_tier,
       CASE WHEN telemetry->'initial_route'->>'reason' IN ('routing_disabled','explicit_artifact_requirements',
           'complex_or_recovery','reasoning_unavailable','simple_conversation','conservative_default',
           'reviewed_benchmark_profile','not_recorded') THEN telemetry->'initial_route'->>'reason' END AS route_reason,
       CASE WHEN jsonb_typeof(telemetry->'selection_events')='array'
            THEN jsonb_array_length(telemetry->'selection_events') END AS selection_events,
       CASE WHEN telemetry->>'selection_events_omitted' ~ '^[0-9]{1,9}$'
            THEN (telemetry->>'selection_events_omitted')::integer END AS selection_events_omitted,
       CASE WHEN jsonb_typeof(telemetry->'boundary_events')='array'
            THEN jsonb_array_length(telemetry->'boundary_events') END AS boundary_events,
       CASE WHEN telemetry->>'boundary_events_omitted' ~ '^[0-9]{1,9}$'
            THEN (telemetry->>'boundary_events_omitted')::integer END AS boundary_events_omitted
FROM receipts ORDER BY recorded_at,source,goal_id,phase LIMIT 101
"""
# Exact reviewed callback error codes emitted by the objective reliability collector.
# Keep in sync with its producer; never pass unknown strings through.
CALLBACK_ERROR_CODES = "'mcp_action_not_advertised','action_policy_denied','local_permission_denied','invalid_arguments','http_auth_denied','http_not_found','http_rate_limited','http_client_error','http_server_error','http_redirect','transport_connect','transport_timeout','transport_protocol','provider_timeout','sdk_validation','sdk_protocol','tool_unavailable','endpoint_rejected','child_rejected','schema_changed','output_schema','connection_failure','approval_required','source_url_not_granted','source_read_quota_exhausted','research_search_quota_exhausted','source_read_denied','research_provider_unavailable','agent_tool_batch_rejected','filesystem_namespace_mismatch','filesystem_not_found','strategy_change_required','source_excerpt_not_observed','artifact_quality_requirements_unmet','source_read_failed','source_evidence_unavailable','source_authority_unconfirmed','artifact_correction_unconfirmed','artifact_render_rejected','artifact_storage_quota','artifact_glyph_unsupported','artifact_publication_unconfirmed','database_error','database_timeout','storage_unavailable','computer_cleanup_unconfirmed','computer_operation_unconfirmed','owner_concurrency_exhausted','global_concurrency_exhausted','owner_spend_reservation_exhausted','global_spend_reservation_exhausted','graph_recursion_limit','model_call_limit','tool_call_limit','tool_exposure_limit','cancelled','deadline_exceeded','permission_denied','internal_error','output_limit','provider_unavailable','rate_limited','provider_rejected','authorization_required','effect_unconfirmed','missing_receipt','resource_exhausted','connection_required','retry_exhausted','policy_denied'"
CALLBACK_ERROR_EXPRESSION = (
    "CASE WHEN e.event->>'error_code' IN (" + CALLBACK_ERROR_CODES + ") "
    "THEN e.event->>'error_code' END"
)
CALLBACK_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,9}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       CASE WHEN e.event->>'operation_id' ~ '^[0-9a-f]{32}
       CASE WHEN e.event->>'family' IN ('model','ls','read_file','write_file','edit_file','glob','grep',
           'write_todos','task','eval','web_search','web_fetch','check_quadratic_gradient_step',
           'check_trilinear_interpolation','search_tools','describe_tool','invoke_tool',
           'operly_search','operly_execute','artifact_capability','computer_capability',
           'mcp_capability','operly_capability','persistent_capability','select_capabilities','memory_search',
           'discover_workflow_tools','discover_mcp_actions','describe_mcp_action','prepare_mcp_action','discover_events','other')
            THEN e.event->>'family' ELSE 'other' END AS family,
       e.event->>'outcome' AS outcome,
       """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code,
       CASE WHEN e.event->>'started_offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'started_offset_ms')::double precision END AS started_offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'parent_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'parent_sequence')::integer END AS parent_sequence,
       CASE WHEN e.event->>'delegation_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'delegation_sequence')::integer END AS delegation_sequence,
       CASE WHEN e.event->>'ancestry_observed' IN ('true','false')
            THEN (e.event->>'ancestry_observed')::boolean END AS ancestry_observed,
       CASE WHEN e.event->>'exposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed_tool_count')::integer END AS callback_exposed_tool_count,
       CASE WHEN e.event->>'proposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'proposed_tool_count')::integer END AS model_proposed_tool_count
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'call_observations')='array'
         THEN r.telemetry->'call_observations' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'kind' IN ('model','tool')
AND e.event->>'outcome' IN ('returned','failed','unknown','approval_required','unfinished')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 513
"""

SELECTION_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'action' AS action,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'available' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'available')::integer END AS optional_catalog_count,
       CASE WHEN e.event->>'requested' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'requested')::integer END AS requested_count,
       CASE WHEN e.event->>'exposed' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed')::integer END AS selector_exposed_count,
       CASE WHEN e.event->>'capacity' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'capacity')::integer END AS optional_capacity
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'selection_events')='array'
         THEN r.telemetry->'selection_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'action' IN ('catalog','selection_accepted','selection_unknown',
    'selection_over_capacity','selection_out_of_bounds','exposure_all','exposure_selected',
    'exposure_reset','core_over_limit')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
"""

BOUNDARY_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       CASE WHEN e.event->>'operation_id' ~ '^[0-9a-f]{32}
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'result_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'result_count')::integer END AS result_count,
       CASE WHEN e.event->>'score_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'score_count')::integer END AS score_count,
       CASE WHEN e.event->>'mean_backend_score' ~ '^-?[0-9]{1,7}([.][0-9]{1,6})?$'
            THEN (e.event->>'mean_backend_score')::double precision END AS mean_backend_score,
       CASE WHEN e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
            THEN left(e.event->>'connection_key',20) END AS connection_reference
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'boundary_events')='array'
         THEN r.telemetry->'boundary_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'stage' IN ('model_escalation','model_provider_fallback','model_provider_retry',
    'memory_retrieval','mcp_describe','mcp_invoke','mcp_discovery','computer_admission',
    'computer_allocate','computer_execute','computer_cleanup','computer_warm_claim',
    'memory_context_exposure','semantic_memory_retrieval','pure_discovery_cache','tool_dispatch')
AND e.event->>'outcome' IN ('attempted','returned','failed','cancelled','denied','unknown',
    'retained','confirmed','unconfirmed')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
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
FAILED_SELECTION_EVENTS = FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_BOUNDARY_EVENTS = FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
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
FAILED_WORKFLOW_SELECTION_EVENTS = WORKFLOW_FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_WORKFLOW_BOUNDARY_EVENTS = WORKFLOW_FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
# Additive producer contract: optional typed diagnostics on the existing
# execution_telemetry receipt. Do not read arbitrary JSON or raw provider text.
# Missing producer fields mean no recorded evidence, not an absence of failure.
_DIAGNOSTIC_RECEIPTS = "WITH combined AS (" + " UNION ALL ".join(
    "(" + prefix + " SELECT * FROM receipts)" for prefix in
    (RECEIPTS, FAILURE_RECEIPTS, WORKFLOW_FAILURE_RECEIPTS)
) + ") "

def _diagnostic_query(field, columns, limit=257):
    """Only fixed internal field names, SQL expressions and limits are used."""
    return _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
""" + columns + """
FROM combined r
CROSS JOIN LATERAL generate_series(0,
    CASE WHEN jsonb_typeof(r.telemetry->'""" + field + """')='array'
         THEN least(jsonb_array_length(r.telemetry->'""" + field + """'),257)-1
         ELSE -1 END) AS i(idx)
CROSS JOIN LATERAL (SELECT (r.telemetry->'""" + field + """')->i.idx AS event,
                          i.idx+1 AS ordinal) AS e
WHERE jsonb_typeof(e.event)='object'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,e.ordinal LIMIT """ + str(limit)

# All strings below are reviewed enums or fixed-format opaque identifiers.
# Unknown codes never leave the evidence API verbatim.
_DIAGNOSTIC_CODES = (
    "'timeout','deadline_exceeded','rate_limited','invalid_arguments','permission_denied',"
    "'authorization_required','approval_required','provider_rejected','provider_unavailable',"
    "'connection_required','not_found','transport_error','effect_unconfirmed','context_limit',"
    "'output_limit','cancelled','retry_exhausted','resource_exhausted','policy_denied',"
    "'computer_operation_unconfirmed','missing_receipt','internal_error','other',"
    + CALLBACK_ERROR_CODES
)
def _enum(key, allowed, alias):
    return ("CASE WHEN e.event->>'"+key+"' IN ("+allowed+") THEN e.event->>'"+key+
            "' WHEN e.event->>'"+key+"' IS NOT NULL THEN 'other' END AS "+alias)

def _number(key, alias=None):
    return ("CASE WHEN jsonb_typeof(e.event->'"+key+"')='number' AND e.event->>'"+key+
            "' ~ '^[0-9]{1,12}$' THEN (e.event->>'"+key+"')::bigint END AS "+(alias or key))

def _identifier(key, pattern, alias=None):
    return ("CASE WHEN e.event->>'"+key+"' ~ '"+pattern+"' THEN e.event->>'"+key+
            "' END AS "+(alias or key))

_SEQUENCE = _number("sequence")
_EFFECT = _enum("effect_certainty","'not_dispatched','confirmed','unconfirmed','not_applicable','unknown'","effect_certainty")
_REASON = _enum("reason_code",_DIAGNOSTIC_CODES,"reason_code")
TOOL_FAILURE_DETAILS = _diagnostic_query("tool_failure_details", ",\n".join((
    _SEQUENCE, _number("call_sequence"), _identifier("operation_id","^[0-9a-f]{32}$"),
    _enum("stage","'admission','dispatch','provider','execution','verification','persistence','cleanup'","stage"),
    _REASON, _EFFECT,
    "CASE WHEN e.event->>'http_status' ~ '^[1-5][0-9]{2}$' THEN (e.event->>'http_status')::integer END AS http_status",
    _enum("tool_family","'native','mcp','computer','surface','workflow','inference','other'","tool_family"),
)))
CONTEXT_ATTRIBUTION = _diagnostic_query("context_attribution", ",\n".join((
    _SEQUENCE, _number("model_call_sequence"),
    _enum("component","'system','developer','current_request','history','summary','memory','tool_definitions','tool_results','attachments','multimodal','overhead','other'","component"),
    _number("bytes"), _number("tokens"), _number("context_limit"), _number("reserved_output_tokens"),
    _enum("measurement","'exact','estimated','unavailable'","measurement"),
)))
RETRY_HISTORY = _diagnostic_query("retry_history", ",\n".join((
    _SEQUENCE, _identifier("operation_id","^[0-9a-f]{32}$"), _number("attempt"),
    _number("parent_attempt"), _number("backoff_ms"), _number("offset_ms"),
    _enum("kind","'retry','fallback','continuation','reconciliation'","kind"),
    _enum("outcome","'attempted','returned','failed','cancelled','denied','unconfirmed','exhausted'","outcome"),
    _REASON, _EFFECT,
)))
DEPLOYED_REVISIONS = _diagnostic_query("deployed_revisions", ",\n".join((
    _SEQUENCE, _enum("service","'api','web','worker','runner','android','other'","service"),
    _identifier("commit_sha","^[0-9a-f]{40}$"),
    _identifier("image_digest","^sha256:[0-9a-f]{64}$"),
    _identifier("deployment_id","^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
    _enum("environment","'production','staging','development'","environment"),
)))
TERMINATION_DETAILS = _diagnostic_query("termination_details", ",\n".join((
    _SEQUENCE, _REASON,
    _enum("source","'harness','provider','policy','user','worker','scheduler','recovery'","stop_source"),
    _enum("phase","'admission','inference','tool_execution','verification','persistence','cleanup'","stop_phase"),
    _enum("limit","'model_calls','tool_calls','recursion','deadline_ms','context_tokens','output_tokens'","limit_kind"),
    _number("consumed"), _number("configured"), _number("outstanding_calls"), _EFFECT,
)))
# Expose receipt coverage explicitly even when producers are not yet emitting.
DIAGNOSTIC_COVERAGE = _DIAGNOSTIC_RECEIPTS + """
SELECT count(*) AS retained_receipts,
""" + ",\n".join(
    "count(*) FILTER (WHERE jsonb_typeof(telemetry->'"+field+"')='array') AS with_"+field+
    ",count(*) FILTER (WHERE CASE WHEN jsonb_typeof(telemetry->'"+field+"')='array' "
    "THEN jsonb_array_length(telemetry->'"+field+"')>256 ELSE false END) AS capped_"+field
    for field in ("tool_failure_details","context_attribution","retry_history","deployed_revisions","termination_details")
) + " FROM combined"

# Query only the already retained callback observations. A reported failure
# does not establish dispatch or effect certainty; old or unclassified codes
# stay null. Reuse the owner/phase fences of the existing callback queries.
# Numeric gateway attribution uses the existing owner-derived origin key and
# gateway invocation identity. No payload escrow decryption, guessed tokenizer
# split, or association based merely on time/model similarity.
GATEWAY_CONTEXT_SIZES = """
SELECT request_id AS model_call_id,occurred_at,workflow_phase,agent_role,requested_model,
       status,input_tokens AS provider_input_tokens,output_tokens AS provider_output_tokens,
       context_request_bytes AS normalized_request_bytes,
       context_instruction_bytes AS instruction_message_bytes,
       context_user_bytes AS user_role_message_bytes,
       context_assistant_bytes AS assistant_role_message_bytes,
       context_tool_result_bytes AS tool_result_message_bytes,
       context_other_message_bytes AS other_message_bytes,
       context_schema_bytes AS tool_definition_array_bytes,
       context_overhead_bytes AS envelope_other_bytes,
       context_reserved_output_tokens AS reserved_output_tokens,
       CASE WHEN context_request_bytes IS NOT NULL THEN 'gateway_normalized_json' END AS measurement,
       CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
       deployment_id
FROM model_usage_events
WHERE origin_key=$1 AND origin_request_id=$2
ORDER BY occurred_at DESC,request_id DESC LIMIT 101
"""

CALLBACK_TOOL_FAILURES = """
WITH calls AS (
""" + " UNION ALL ".join("(" + sql + ")" for sql in (
    CALLBACK_EVENTS, FAILED_CALLBACK_EVENTS, FAILED_WORKFLOW_CALLBACK_EVENTS
)) + """
)
SELECT source,goal_id,phase,recorded_at,sequence,family,outcome,error_code,
       started_offset_ms,duration_ms
FROM calls WHERE kind='tool' AND outcome IN ('failed','unknown','approval_required','unfinished')
ORDER BY recorded_at,source,goal_id,phase,sequence LIMIT 513
"""

# Recent, bounded chat-only sample; counts refer to callback observations,
# not unique incidents, provider dispatches, or an exhaustive failure history.
RECENT_CALLBACK_FAILURE_GROUPS = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id,request_id,updated_at,
           CASE WHEN status='uncertain' THEN failure_evidence->'execution_telemetry'
                ELSE response->'execution_telemetry' END AS telemetry
    FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '30 days'
      AND status IN ('completed','uncertain')
    ORDER BY updated_at DESC,owner_id,request_id LIMIT 1000
), failures AS (
    SELECT s.owner_id,s.request_id,s.updated_at,
           CASE WHEN e.event->>'family' IN ('prepare_mcp_action','describe_mcp_action','invoke_tool',
               'describe_tool','mcp_capability','computer_capability','artifact_capability',
               'operly_capability','persistent_capability','web_search','web_fetch','read_file',
               'write_file','edit_file','ls','glob','grep','task','eval')
               THEN e.event->>'family' ELSE 'other' END AS family,
           e.event->>'outcome' AS outcome,
           """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code
    FROM sampled s
    CROSS JOIN LATERAL generate_series(0,
       CASE WHEN jsonb_typeof(s.telemetry->'call_observations')='array'
            THEN least(jsonb_array_length(s.telemetry->'call_observations'),256)-1
            ELSE -1 END) AS i(idx)
    CROSS JOIN LATERAL (SELECT (s.telemetry->'call_observations')->i.idx AS event) AS e
    WHERE e.event->>'kind'='tool'
      AND e.event->>'outcome' IN ('failed','unknown','approval_required','unfinished')
)
SELECT family,outcome,error_code,count(*) AS observed_callbacks,
       count(DISTINCT (owner_id,request_id)) AS affected_requests,
       min(updated_at) AS first_receipt_at,max(updated_at) AS last_receipt_at
FROM failures GROUP BY family,outcome,error_code
ORDER BY observed_callbacks DESC,family,outcome,error_code LIMIT 101
"""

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
                 WHEN runtime_backend ~ '^namespace:[0-9a-f]{32}$' THEN 'namespace'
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

# Existing canary is a two-wake built-in arithmetic test, not general capability
# certification. Match the existing native canary status receipt contract.
CANARY_RECENT = """
WITH goals AS (
    SELECT goal_id,state,next_sequence,created_at,updated_at,blocked_reason
    FROM dz_native_canary_goals ORDER BY updated_at DESC,goal_id LIMIT 101
)
SELECT g.state,g.next_sequence,g.created_at,g.updated_at,
       g.blocked_reason IS NOT NULL AS has_blocked_reason,
       r.receipt_count,r.expected_receipts,r.latest_receipt_at,
       (g.state='completed' AND g.next_sequence=2 AND r.receipt_count=2
          AND r.expected_receipts=2 AND r.first_sequence=0 AND r.last_sequence=1)
           AS two_wake_receipt_contract_met
FROM goals g CROSS JOIN LATERAL (
    SELECT count(*) AS receipt_count,
           count(*) FILTER (WHERE tool_name='check_quadratic_gradient_step') AS expected_receipts,
           min(sequence) AS first_sequence,max(sequence) AS last_sequence,
           max(created_at) AS latest_receipt_at
    FROM dz_native_canary_receipts WHERE goal_id=g.goal_id
) r ORDER BY g.updated_at DESC,g.goal_id LIMIT 101
"""
GRAPH_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_execution_graphs
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
GRAPH_RECEIPTS = """
SELECT CASE WHEN kind IN ('tool','report') THEN kind ELSE 'other' END AS step_kind,
       count(*) AS step_records,count(DISTINCT goal_id) AS goals,max(executed_at) AS latest_receipt
FROM dz_execution_graph_steps WHERE executed_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""
MCP_GOAL_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_personal_mcp_goals
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain','paused_budget')
GROUP BY state ORDER BY state LIMIT 101
"""
MCP_WAKE_RECEIPTS = """
SELECT CASE WHEN status IN ('completed','success','failed','blocked','uncertain','cancelled','incomplete')
            THEN status ELSE 'other' END AS recorded_status,
       count(*) AS receipt_records,count(DISTINCT goal_id) AS goals,max(created_at) AS latest_receipt
FROM dz_personal_mcp_receipts WHERE created_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""

DELIVERY_REQUEST = """
SELECT request_id,created_at,updated_at AS ledger_finalized_at,client_received_at,
       extract(epoch FROM (client_received_at-created_at))::double precision*1000
           AS admission_to_ack_ms,
       extract(epoch FROM (client_received_at-updated_at))::double precision*1000
           AS last_ledger_update_to_ack_ms
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
DELIVERY_COVERAGE = """
SELECT count(*) AS stored_responses,
       count(client_received_at) AS client_acknowledgments,
       count(*) FILTER (WHERE client_received_at IS NULL) AS without_acknowledgment,
       round(percentile_cont(0.95) WITHIN GROUP
           (ORDER BY extract(epoch FROM (client_received_at-created_at))*1000))::bigint
           AS p95_admission_to_ack_ms
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '24 hours'
"""
# Each source retains only its latest durable state, not every state transition.
ACTIVITY_CHAT = """
SELECT updated_at AS observed_at,'chat_request' AS family,request_id,status AS state,
       created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,request_id LIMIT 101
"""
ACTIVITY_WORKFLOW = """
SELECT updated_at AS observed_at,'workflow' AS family,request_id,state,created_at,goal_id
FROM dz_native_workflows WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
ACTIVITY_INFERENCE = """
SELECT occurred_at AS observed_at,'inference' AS family,origin_request_id AS request_id,
       status AS state,occurred_at AS created_at,NULL::uuid AS goal_id
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
ORDER BY occurred_at DESC,request_id LIMIT 101
"""
ACTIVITY_DELIVERY = """
SELECT client_received_at AS observed_at,'client_ack' AS family,request_id,
       'acknowledged' AS state,created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE client_received_at>=now()-interval '24 hours'
ORDER BY client_received_at DESC,request_id LIMIT 101
"""
INCIDENT_WORKFLOWS = """
SELECT goal_id,request_id,state,next_sequence,created_at,updated_at,
       failure_report IS NOT NULL AS has_failure_report,
       blocked_reason IS NOT NULL AS has_blocked_reason
FROM dz_native_workflows
WHERE (state IN ('blocked','cancelled','uncertain') AND updated_at>=now()-interval '30 days')
OR (state='inflight' AND updated_at<now()-interval '20 minutes')
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
# Fixed default warning thresholds, not a statistical anomaly detector.
# Full aggregate denominators; never infer counts from the truncated feed.
ALERT_REQUESTS = """
SELECT count(*) FILTER (WHERE status='accepted' AND updated_at<now()-interval '20 minutes')
           AS stale_accepted,
       count(*) FILTER (WHERE status='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_first_party_chat_requests
"""
ALERT_INFERENCE = """
SELECT count(*) AS calls,count(*) FILTER (WHERE status<>'ok') AS non_ok,
       count(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '1 hour'
"""
ALERT_OUTBOX = """
SELECT count(*) FILTER (WHERE sent_at IS NULL AND created_at<now()-interval '20 minutes')
           AS old_pending,
       count(*) FILTER (WHERE sent_at IS NULL AND attempts>=20) AS retry_exhausted
FROM dz_event_outbox
"""
ALERT_WORKFLOWS = """
SELECT count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS stale_inflight,
       count(*) FILTER (WHERE state='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_native_workflows
"""


def alert_rules(sources):
    def count(source, key):
        report = sources.get(source, {})
        rows = report.get("rows", [])
        value = rows[0].get(key) if report.get("state")=="available" and rows else None
        return value if type(value) is int and value>=0 else None
    rules = (
        ("stale_chat", "requests", "stale_accepted", 1),
        ("uncertain_chat", "requests", "recent_uncertain", 1),
        ("stale_workflow", "workflows", "stale_inflight", 1),
        ("uncertain_workflow", "workflows", "recent_uncertain", 1),
        ("old_outbox", "outbox", "old_pending", 1),
        ("outbox_retry_exhausted", "outbox", "retry_exhausted", 1),
    )
    rows = []
    for rule,source,key,threshold in rules:
        value=count(source,key)
        rows.append({"rule":rule,"value":value,"threshold":threshold,
                     "status":"unknown" if value is None else "warning" if value>=threshold else "clear"})
    calls,failures=count("inference","calls"),count("inference","non_ok")
    rate=round(failures/calls*100,2) if calls and failures is not None else None
    status="unknown" if calls is None or failures is None else (
        "insufficient_sample" if calls<20 else "warning" if rate>=10 else "clear")
    rows.append({"rule":"inference_non_ok_percent","value":rate,"threshold":10,"status":status})
    return _safe(rows,100)

# Operator-provided finalized invoice summaries. The operator must establish that
# each provider total covers this ledger's account/scope and exact UTC period.
# No claim of a provider API/invoice fetch is made.
INVOICE_USAGE = """
SELECT count(*) AS recorded_calls,count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd
FROM model_usage_events
WHERE provider=$1 AND occurred_at >= $2 AND occurred_at < $3
"""


def invoice_inputs(raw):
    import json
    import re
    from datetime import date
    from decimal import Decimal
    if not raw or len(raw)>24000:
        return None
    rows=json.loads(raw)
    if not isinstance(rows,list) or not 1<=len(rows)<=6:
        raise ValueError("Invalid invoice summaries")
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"provider","period_start","period_end","amount_usd","scope_confirmed"}:
            raise ValueError("Invalid invoice summary")
        provider=row["provider"]
        if not isinstance(provider,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",provider):
            raise ValueError("Invalid provider")
        if row["scope_confirmed"] is not True:
            raise ValueError("Invoice scope not confirmed")
        start=date.fromisoformat(row["period_start"])
        end=date.fromisoformat(row["period_end"])
        if not 1<=(end-start).days<=366 or end>datetime.now(timezone.utc).date():
            raise ValueError("Invalid finalized period")
        amount=row["amount_usd"]
        if not isinstance(amount,str) or not re.fullmatch(r"[0-9]{1,12}([.][0-9]{1,8})?",amount):
            raise ValueError("Invalid USD total")
        if any(p==provider and start<e and end>s for p,s,e,_ in out):
            raise ValueError("Overlapping invoices")
        out.append((provider,start,end,Decimal(amount)))
    return out


async def invoice_report(connect):
    import os
    from datetime import time
    from decimal import Decimal
    try:
        inputs=invoice_inputs(os.getenv("DRAGONZPYDER_ADMIN_INVOICE_TOTALS_JSON",""))
    except (ValueError,TypeError,KeyError,OverflowError):
        return {"state":"unavailable","rows":[],"truncated":False}
    if inputs is None:
        return {"state":"unavailable","rows":[],"truncated":False}
    async def one(provider,start,end,amount):
        usage=await _read(connect,INVOICE_USAGE,provider,
            datetime.combine(start,time.min,tzinfo=timezone.utc),
            datetime.combine(end,time.min,tzinfo=timezone.utc),limit=1)
        row=usage["rows"][0] if usage["state"]=="available" and usage["rows"] else {}
        cost=row.get("reported_cost_usd")
        complete=(row.get("recorded_calls") is not None and
                  row["recorded_calls"]==row.get("calls_with_cost"))
        # Empty ledger means no recorded calls, not proof of zero spend.
        return {"provider":provider,"period_start":start.isoformat(),"period_end_exclusive":end.isoformat(),
                "operator_supplied_invoice_usd":str(amount),"recorded_cost_usd":cost,
                "recorded_calls":row.get("recorded_calls"),"calls_with_cost":row.get("calls_with_cost"),
                "ledger_cost_fields_complete":complete if row else None,
                "difference_usd":str(amount-Decimal(cost)) if cost is not None else None,
                "invoice_source":"operator_supplied_not_provider_verified",
                "usage_state":usage["state"]}
    # Bound connection fan-out and total read duration (at most six invoice periods).
    rows=[]
    for i in range(0,len(inputs),3):
        rows.extend(await asyncio.gather(*(one(*args) for args in inputs[i:i+3])))
    return _safe(rows,6)

# A denominator of persisted completed responses, not all incoming requests.
RECEIPT_INTEGRITY = """
WITH recent AS (
    SELECT response->'execution_telemetry' AS t
    FROM dz_first_party_chat_requests
    WHERE status='completed' AND created_at>=now()-interval '30 days'
)
SELECT count(*) AS stored_responses,
       count(*) FILTER (WHERE jsonb_typeof(t)='object') AS callback_receipts,
       count(*) FILTER (WHERE jsonb_typeof(t->'call_observations')='array') AS with_call_observations,
       count(*) FILTER (WHERE t->>'callback_observation_complete'='true') AS callback_complete_flag,
       count(*) FILTER (WHERE t->>'relationship_tracking_complete'='true') AS ancestry_complete_flag,
       count(*) FILTER (WHERE jsonb_typeof(t->'selection_events')='array') AS with_selection_field,
       count(*) FILTER (WHERE jsonb_typeof(t->'boundary_events')='array') AS with_boundary_field,
       count(*) FILTER (WHERE t->>'call_observations_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'call_observations_omitted' <> '0') AS with_omitted_calls,
       count(*) FILTER (WHERE t->>'selection_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'selection_events_omitted' <> '0') AS with_omitted_selections,
       count(*) FILTER (WHERE t->>'boundary_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'boundary_events_omitted' <> '0') AS with_omitted_boundaries
FROM recent
"""
VOICE_CORRELATION = """
SELECT count(*) AS recorded_audio_calls,
       count(origin_request_id) AS with_origin_request,
       count(origin_key) AS with_owner_origin_key,
       count(*) FILTER (WHERE operation='transcription') AS transcription_calls,
       count(*) FILTER (WHERE operation='speech') AS speech_calls,
       count(*) FILTER (WHERE status<>'ok') AS non_ok
FROM model_usage_events WHERE app_id='agent-voice'
AND occurred_at>=now()-interval '30 days'
"""

CLIENT_TIMINGS = """
SELECT request_id,client_received_at,
       CASE WHEN client_delivery_metrics->>'first_delta_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'first_delta_ms')::integer END AS first_content_ms,
       CASE WHEN client_delivery_metrics->>'applied_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'applied_ms')::integer END AS applied_ms,
       CASE WHEN client_delivery_metrics->>'visible_at_apply' IN ('true','false')
            THEN (client_delivery_metrics->>'visible_at_apply')::boolean END AS visible_at_apply
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
CLIENT_TIMING_COVERAGE = """
WITH recent AS (
    SELECT client_delivery_metrics AS m
    FROM dz_first_party_chat_requests WHERE status='completed'
      AND created_at>=now()-interval '24 hours'
), timings AS (
    SELECT CASE WHEN m->>'first_delta_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'first_delta_ms')::integer END AS first_content_ms,
           CASE WHEN m->>'applied_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'applied_ms')::integer END AS applied_ms,
           m->>'visible_at_apply'='true' AS visible
    FROM recent
)
SELECT count(*) AS stored_responses,count(first_content_ms) AS with_first_content,
       count(applied_ms) AS with_apply_timing,
       count(*) FILTER (WHERE applied_ms IS NOT NULL AND visible) AS visible_at_apply,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY first_content_ms))::bigint AS p95_first_content_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY applied_ms))::bigint AS p95_applied_ms
FROM timings
"""

# Independent cross-store correlation: use owner keys internally, never expose
# them. One sampled completed request is a denominator, not one model call.
ORIGIN_SAMPLE = """
SELECT owner_id,request_id,
       CASE WHEN response->'execution_telemetry'->>'model_started' ~ '^[0-9]{1,9}$'
       THEN (response->'execution_telemetry'->>'model_started')::integer END AS model_started
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '30 days'
ORDER BY created_at DESC,owner_id,request_id LIMIT 100
"""
ORIGIN_SAMPLE_USAGE = """
SELECT origin_key,count(*) AS recorded_calls,
       count(*) FILTER (WHERE operation='chat') AS chat_calls,
       count(*) FILTER (WHERE nullif(trace_id,'') IS NOT NULL) AS trace_id_calls
FROM model_usage_events WHERE origin_key=ANY($1::text[])
GROUP BY origin_key
"""
ORIGIN_BY_OPERATION = """
SELECT app_id,operation,count(*) AS recorded_calls,
       count(origin_request_id) AS with_request_id,
       count(origin_key) AS with_origin_key,
       count(nullif(trace_id,'')) AS with_trace_id,
       count(provider_cost_usd) AS with_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY app_id,operation ORDER BY recorded_calls DESC,app_id,operation LIMIT 101
"""


async def origin_integrity(application_db,usage_db):
    from agent_platform.inference_telemetry import origin_key
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    try:
        async with asyncio.timeout(8):
            async with application_db() as db:
                async with db.transaction(readonly=True):
                    sample=await db.fetch(ORIGIN_SAMPLE)
            if not sample:
                return _safe([{"sampled_completed_requests":0,
                    "with_any_metered_call":0,"with_observed_model_start":0,
                    "model_started_with_chat_meter":0,"model_started_without_chat_meter":0}],1)
            keys={origin_key(r["owner_id"],r["request_id"]):r["model_started"] for r in sample}
            async with usage_db() as db:
                async with db.transaction(readonly=True):
                    rows=await db.fetch(ORIGIN_SAMPLE_USAGE,list(keys))
            matched={r["origin_key"]:r for r in rows}
            started={key for key,count in keys.items() if count is not None and count>0}
            return _safe([{"sampled_completed_requests":len(keys),
                "with_any_metered_call":len(matched),
                "with_observed_model_start":len(started),
                "model_started_with_chat_meter":sum(key in matched and matched[key]["chat_calls"]>0 for key in started),
                "model_started_without_chat_meter":sum(key not in matched or matched[key]["chat_calls"]==0 for key in started)}],1)
    except Exception:
        return unavailable

# Monthly longitudinal evidence for pseudonymous selected connections. This
# samples retained bounded receipts, including uncertainty and failure.
MCP_CONNECTION_HISTORY = """
WITH receipts AS (
    SELECT response->'execution_telemetry' AS t,updated_at AS at
    FROM dz_first_party_chat_requests WHERE status='completed'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at
    FROM dz_first_party_chat_requests WHERE status='uncertain'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT report->'execution_telemetry',created_at FROM dz_native_workflow_phases
    WHERE created_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at FROM dz_native_workflows
    WHERE updated_at>=now()-interval '30 days' AND state IN ('blocked','uncertain','cancelled')
    AND failure_evidence->>'phase'=next_sequence::text
), events AS (
    SELECT at,e.event FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.t->'boundary_events')='array' THEN r.t->'boundary_events'
             ELSE '[]'::jsonb END) AS e(event)
    WHERE e.event->>'stage' IN ('mcp_describe','mcp_invoke')
    AND e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
    AND e.event->>'outcome' IN ('returned','failed','denied','cancelled','unknown','unconfirmed')
), timings AS (
    SELECT at,event->>'connection_key' AS connection_key,event->>'stage' AS stage,
           event->>'outcome' AS outcome,
           CASE WHEN event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
                THEN (event->>'duration_ms')::double precision END AS duration_ms
    FROM events
)
SELECT left(connection_key,20) AS connection_reference,stage,
       count(*) AS observed_operations,
       count(*) FILTER (WHERE outcome='returned') AS returned,
       count(*) FILTER (WHERE outcome='failed') AS failed,
       count(*) FILTER (WHERE outcome='denied') AS denied,
       count(*) FILTER (WHERE outcome NOT IN ('returned','failed','denied')) AS other_outcomes,
       count(duration_ms) AS timed_operations,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms))::bigint AS p95_ms,
       min(at) AS first_seen,max(at) AS last_seen
FROM timings GROUP BY connection_key,stage
ORDER BY observed_operations DESC,connection_reference,stage LIMIT 101
"""

# Full keys are internal only for provider matching. Public history continues
# to expose only the existing shortened pseudonymous connection reference.
MCP_CONNECTION_HISTORY_INTERNAL = MCP_CONNECTION_HISTORY.replace(
    "left(connection_key,20) AS connection_reference",
    "connection_key AS connection_reference"
)

TRACE_EXPORT_SAMPLE = """
SELECT trace_id,max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
AND occurred_at<now()-interval '15 minutes'
AND trace_id ~ '^[0-9a-f]{32}$'
AND trace_id<>replace(request_id::text,'-','')
GROUP BY trace_id ORDER BY latest_event DESC,trace_id LIMIT 5
"""


async def trace_readback(usage_db):
    import os
    import httpx
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    host=os.getenv("DRAGONZPYDER_LANGFUSE_HOST","").rstrip("/")
    public=os.getenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY","")
    secret=os.getenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY","")
    # Fixed allowlist; never send exporter credentials to an arbitrary host.
    if host not in {"https://cloud.langfuse.com","https://us.cloud.langfuse.com",
                    "https://jp.cloud.langfuse.com","https://hipaa.cloud.langfuse.com"} or not public or not secret:
        return unavailable
    sample=await _read(usage_db,TRACE_EXPORT_SAMPLE,limit=5)
    if sample["state"]!="available":
        return unavailable
    try:
        async with asyncio.timeout(6):
            async with httpx.AsyncClient(timeout=4,follow_redirects=False,trust_env=False) as http:
                async def check(row):
                    try:
                        r=await http.get(host+"/api/public/v2/observations",
                            params={"traceId":row["trace_id"],"fields":"core","limit":1},
                            auth=(public,secret))
                        if r.status_code!=200:
                            return "unknown"
                        data=r.json().get("data")
                        if not isinstance(data,list):
                            return "unknown"
                        if not data:
                            return "not_found"
                        if any(isinstance(x,dict) and x.get("traceId")==row["trace_id"] for x in data):
                            return "found"
                        return "unknown"
                    except Exception:
                        return "unknown"
                states=await asyncio.gather(*(check(row) for row in sample["rows"]))
        return _safe([{"sampled_traces":len(states),"found":states.count("found"),
                       "not_found":states.count("not_found"),"unknown":states.count("unknown")}],1)
    except Exception:
        return unavailable


VOICE_PLAYBACK_COVERAGE = """
SELECT count(*) AS attempted_segments,count(playback_ended_at) AS client_reported_ended,
       count(*) FILTER (WHERE playback_ended_at IS NULL) AS without_playback_receipt
FROM dz_openrouter_voice_speech WHERE created_at>=now()-interval '24 hours'
"""

CLIENT_ACTIVITY_DAILY = """
SELECT day::text AS day,surface,event,sum(event_count)::bigint AS reported_events,
       count(DISTINCT owner_id) AS reporting_owners,
       count(*) FILTER (WHERE event_count=1000) AS capped_owner_days
FROM dz_client_daily_activity
WHERE day>=((now() AT TIME ZONE 'UTC')::date-29)
GROUP BY day,surface,event ORDER BY day DESC,surface,event LIMIT 241
"""

# Append-only callback journal is independent of completion receipts.
JOURNAL_EVENTS = """
SELECT j.attempt_id,j.goal_id,j.phase,j.ordinal,j.event,j.kind,j.family,
       j.offset_ms,j.duration_ms,j.outcome,j.omitted,j.recorded_at,
       CASE WHEN to_jsonb(j)->>'deployed_sha' ~ '^[0-9a-f]{40}$'
            THEN to_jsonb(j)->>'deployed_sha' END AS deployed_sha,
       CASE WHEN to_jsonb(j)->>'deployment_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            THEN (to_jsonb(j)->>'deployment_id')::uuid END AS deployment_id
FROM dz_execution_journal j
JOIN dz_first_party_chat_requests r ON r.owner_id=j.owner_id AND r.request_id=j.request_id
WHERE j.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
ORDER BY j.recorded_at,j.attempt_id,j.ordinal LIMIT 1025
"""
JOURNAL_ATTENTION = """
WITH attempts AS (
    SELECT attempt_id,request_id,goal_id,phase,min(recorded_at) AS first_record,
           max(recorded_at) AS latest_record,
           bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal
    WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id,request_id,goal_id,phase
)
SELECT * FROM attempts WHERE NOT has_end AND latest_record<now()-interval '2 minutes'
ORDER BY latest_record DESC,attempt_id LIMIT 101
"""
JOURNAL_COVERAGE = """
WITH attempts AS (
    SELECT attempt_id,bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           max(recorded_at) AS latest_record,
           count(*) FILTER (WHERE event='writer_checkpoint') AS checkpoints,
           max(ordinal-1000) FILTER (WHERE event='writer_checkpoint') AS highest_checkpoint,
           max(omitted) AS max_reported_omissions,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id
)
SELECT count(*) AS observed_attempts,count(*) FILTER (WHERE has_start) AS with_start,
       count(*) FILTER (WHERE has_end) AS with_end,
       count(*) FILTER (WHERE NOT has_end AND latest_record<now()-interval '2 minutes') AS stale_without_end,
       count(*) FILTER (WHERE checkpoints<highest_checkpoint) AS with_checkpoint_gaps,
       count(*) FILTER (WHERE max_reported_omissions>0) AS with_reported_omissions,
       sum(callback_starts)::bigint AS callback_starts,
       sum(callback_finishes)::bigint AS callback_finishes
FROM attempts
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


async def evidence(ledger, view, request_id=None, *, filters=None, request=None):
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
        if filters is None:
            result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        else:
            start,end,conversation,offset = filters
            report = await _read(_conversation_db,FILTERED_RECENT,start,end,conversation,offset)
            result["sources"]["requests"] = report
            result["pagination"] = {"offset":offset,"next_offset":offset+100 if report["truncated"] and offset<100000 else None,
                                    "start":start.date().isoformat(),"end":(end-timedelta(days=1)).date().isoformat(),
                                    "conversation_id":str(conversation) if conversation else None}
        result["note"] = ("Up to 100 persisted requests per page; not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "conversation":
        if filters is None:raise ValueError("Conversation UUID required")
        conversation,cutoff,offset=filters
        report=await _read(_conversation_db,CONVERSATION_REQUESTS,conversation,cutoff,offset)
        result["sources"]["requests"]=report
        result["conversation_id"]=str(conversation)
        result["pagination"]={"offset":offset,"snapshot":cutoff.isoformat(),
            "next_offset":offset+100 if report["state"]=="available" and report["truncated"] and offset<100000 else None}
        result["note"]=("Exact conversation request inventory across retained history; no inference. "
            "Read each request by its UUID for detailed diagnostics. The cutoff excludes later creations; "
            "updates and retention may change between reads. Missing sources are unknown.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events", "browser_delivery",
                     "tool_selection", "failed_chat_tool_selection", "failed_workflow_tool_selection",
                     "subsystem_boundaries", "failed_chat_boundaries", "failed_workflow_boundaries", "browser_client_timings", "durable_execution_journal", "computer_request_allocations")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, DELIVERY_REQUEST, request_id, limit=20),
                _read(_conversation_db, SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, CLIENT_TIMINGS,request_id,limit=20),
                _read(_conversation_db, JOURNAL_EVENTS,request_id,limit=1024),
                _read(_conversation_db, COMPUTER_REQUEST_DIAGNOSTICS,request_id))
            result["sources"].update(zip(names, reports))
            diagnostic_names = ("tool_failure_details","context_attribution","retry_history",
                                "deployed_revisions","termination_details","diagnostic_coverage","callback_tool_failures")
            diagnostic_reports = await asyncio.gather(*(
                _read(_conversation_db,sql,request_id,limit=limit) for sql,limit in (
                    (TOOL_FAILURE_DETAILS,256),(CONTEXT_ATTRIBUTION,256),(RETRY_HISTORY,256),
                    (DEPLOYED_REVISIONS,256),(TERMINATION_DETAILS,256),(DIAGNOSTIC_COVERAGE,1),(CALLBACK_TOOL_FAILURES,512))))
            result["sources"].update(zip(diagnostic_names,diagnostic_reports))
            result["sources"]["gateway_context_sizes"]={"state":"unavailable","rows":[],"truncated":False}
            try:
                key = await _origin_key(_conversation_db, request_id)
                if key:
                    result["sources"]["gateway_context_sizes"] = await _read(
                        usage_db,GATEWAY_CONTEXT_SIZES,key,request_id)
                    async with asyncio.timeout(5):
                        result["inference"] = await ledger.observations(origin_key=key,request_id=request_id,limit=100)
                else:
                    result["inference"] = None
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them. "
                              "Selection counts describe the harness boundary, not verified provider acceptance. "
                              "Callback ancestry links only within each collector, not a complete distributed trace. "
                              "Termination codes are allowlisted observations, not inferred root causes; callback token totals are not per-source attribution or billing. Detailed diagnostics depend on producer receipt coverage; missing fields are unknown. Gateway context sizes partition normalized JSON bytes, not tokenizer counts or exact outbound provider wire bytes. User/assistant roles may include history. "
                              "Journal records are best-effort writer commits, not dispatch or external-effect receipts; "
                              "the most recent batch can be lost on a crash. Journal deployment identity is recorded by the process that observed the execution; missing identity is unknown.")
        else:
            # An absent or inaccessible application ledger must not hide
            # whether the gateway independently observed the origin UUID.
            # Return aggregate metadata only: no owner, trace or call IDs.
            if requests["state"] != "available":
                reason = "Application request lookup unavailable"
            elif not requests["rows"]:
                reason = "No persisted application request matched"
            else:
                reason = "Multiple persisted application requests matched"
            result["sources"]["uncorrelated_gateway_coverage"] = await _read(
                usage_db, """SELECT count(*) AS recorded_calls,
                    count(nullif(trace_id,'')) AS with_trace_id,
                    min(occurred_at) AS first_observed_at,
                    max(occurred_at) AS last_observed_at
                    FROM model_usage_events WHERE origin_request_id=$1""",
                request_id, limit=1)
            result["note"] = (reason + ". Gateway counts are independent evidence only; "
                              "owner-scoped call details remain withheld until exactly one "
                              "persisted application request is resolved.")
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["sources"]["managed_mcp_connection_history"]=await _read(_conversation_db,MCP_CONNECTION_HISTORY)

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
    elif view == "analytics":
        from admin_metrics import TOKEN_TOTALS,TOKEN_DAILY,attributed_tokens
        names=("retained_token_totals","daily_token_usage","engagement","daily_activity","attributed_daily_tokens")
        reports=await asyncio.gather(_read(usage_db,TOKEN_TOTALS,limit=1),_read(usage_db,TOKEN_DAILY,limit=90),
            _read(_conversation_db,PRODUCT_ACTIVITY,limit=1),_read(_conversation_db,PRODUCT_DAILY,limit=30),
            attributed_tokens(_conversation_db,usage_db))
        result["sources"].update(zip(names,reports))
        result["note"]=("UTC calendar days. Cumulative totals cover retained model usage records, not necessarily all historical consumption. "
            "Missing tokens are unknown, not zero. Daily average is known tokens per distinct owner of matched recent first-party chat origins; "
            "not a platform-wide average or a count of registered accounts. Scheduled and unlinked usage is not included in that average.")
    elif view == "errors":
        from admin_metrics import MODEL_ERRORS
        from admin_records import HTTP_ERRORS,HTTP_ERROR_GROUPS
        names=("recent_http_errors","http_error_groups","recent_model_failures","requests_needing_attention","workflow_attention","tool_failure_summary","client_daily_activity","stale_journal_attempts","recent_callback_failure_groups")
        reports=await asyncio.gather(_read(_conversation_db,HTTP_ERRORS),_read(_conversation_db,HTTP_ERROR_GROUPS),
            _read(usage_db,MODEL_ERRORS),_read(_conversation_db,REQUEST_ATTENTION),
            _read(_conversation_db,INCIDENT_WORKFLOWS),_read(_conversation_db,TOOL_SUMMARY),
            _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240),_read(_conversation_db,JOURNAL_ATTENTION),
            _read(_conversation_db,RECENT_CALLBACK_FAILURE_GROUPS))
        result["sources"].update(zip(names,reports))
        result["note"]=("Separate bounded sources for recent HTTP, model, request, workflow and tool failures. "
            "They can overlap; do not sum them into a unique incident count. HTTP history begins with journal deployment; "
            "handled logical failures may not have HTTP error status. Callback failure groups sample at most 1,000 recent chat receipts and 256 callbacks per receipt; workflow phases are excluded. Missing records do not establish success.")
    elif view == "mcp":
        from admin_metrics import mcp_inventory,mcp_accounts,mcp_observed_providers
        registry,connections,internal_history=await asyncio.gather(mcp_inventory(),
            mcp_accounts(request) if request is not None else asyncio.sleep(0,result={"state":"unavailable","rows":[],"truncated":False}),
            _read(_conversation_db,MCP_CONNECTION_HISTORY_INTERNAL))
        provider_operations=await mcp_observed_providers(request,internal_history,registry)
        history={**internal_history,"rows":[{**r,"connection_reference":r["connection_reference"][:20]}
                                            for r in internal_history["rows"]]}
        result["sources"].update({"reviewed_provider_catalog":registry,"connection_counts":connections,
            "recent_connection_operations":history,"observed_provider_operations":provider_operations})
        result["note"]=("Reviewed registry capabilities are not a live remote tool list or proof of account authorization. "
            "Connection state is persisted; an expired access token may be refreshable. Counts are grouped by provider and state; "
            "owners can appear in several groups. History is pseudonymous and bounded. Provider aggregates match retained describe/invoke observations to the current reviewed catalog and sampled connection inventory; describe may use a cache. Unmatched or omitted groups are unknown, not zero. No account secrets are returned.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["sources"]["client_daily_activity"]=await _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240)
        result["note"] = ("Client activity is authenticated, capped and best-effort; navigation counts are requests to open a conversation, not confirmed visits. Client error reports have no payload. UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups, workflow_attention = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS),
            _read(_conversation_db, INCIDENT_WORKFLOWS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups, "workflow_attention": workflow_attention}
        result["sources"]["stale_journal_attempts"] = await _read(_conversation_db, JOURNAL_ATTENTION)
        result["note"] = ("Journal attempts without a recent checkpoint or end marker require investigation, not automatic replay. "
                          "Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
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
    elif view == "capabilities":
        names = ("native_two_wake_canary", "execution_graph_states", "execution_graph_receipts",
                 "scheduled_mcp_goal_states", "scheduled_mcp_receipts")
        queries = (CANARY_RECENT, GRAPH_STATES, GRAPH_RECEIPTS, MCP_GOAL_STATES, MCP_WAKE_RECEIPTS)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("Historical persisted capability evidence only. The native canary contract checks two "
                          "stored arithmetic wake receipts and completion state, not live service availability or "
                          "receipt payload integrity. No canary is dispatched here. Graph/MCP receipt counts "
                          "are not general success rates. Empty history means no matching records, not a failed or passed test.")
    elif view == "live":
        names=("chat_activity","workflow_activity","inference_activity","client_receipts")
        reports=await asyncio.gather(_read(_conversation_db, ACTIVITY_CHAT),
            _read(_conversation_db, ACTIVITY_WORKFLOW), _read(usage_db, ACTIVITY_INFERENCE),
            _read(_conversation_db, ACTIVITY_DELIVERY))
        result["sources"].update(zip(names,reports))
        combined=sorted((row for report in reports for row in report["rows"]),
                        key=lambda row:row["observed_at"],reverse=True)
        result["sources"]["combined_recent_activity"]=_safe(combined,100)
        result["sources"]["combined_recent_activity"]["truncated"] |= any(r["truncated"] for r in reports)
        if not any(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["state"]="unavailable"
        if not all(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["partial_sources"]=True
        result["note"]=("24-hour polling view from persisted state and inference rows, not a lossless event bus. "
                        "Repeated state transitions can be overwritten. Per-source errors and truncation remain visible.")
    elif view == "delivery":
        a,b,voice=await asyncio.gather(_read(_conversation_db,DELIVERY_COVERAGE,limit=1),
            _read(_conversation_db,CLIENT_TIMING_COVERAGE,limit=1),
            _read(_conversation_db,VOICE_PLAYBACK_COVERAGE,limit=1))
        result["sources"]={"client_acknowledgments_24h":a,"browser_reported_timings_24h":b,
                           "voice_playback_receipts_24h":voice}
        result["note"]=( "First authenticated browser or Android acknowledgment after applying a completed native response. "
                        "Older, disconnected, voice-only or uninstrumented clients may not acknowledge. "
                         "Client timings are unverified elapsed measurements from the browser, not server spans. "
                        "Admission-to-ack includes execution and transport; first content is not provider TTFT or proof of human reading. "
                        "Missing acknowledgment is not proof of failed delivery.")
    elif view == "alerts":
        names=("requests","workflows","inference","outbox")
        reports=await asyncio.gather(_read(_conversation_db,ALERT_REQUESTS,limit=1),
            _read(_conversation_db,ALERT_WORKFLOWS,limit=1),_read(usage_db,ALERT_INFERENCE,limit=1),
            _read(_conversation_db,ALERT_OUTBOX,limit=1))
        result["sources"].update(zip(names,reports))
        result["sources"]["evaluated_rules"]=alert_rules(result["sources"])
        result["note"]=("Fixed initial attention thresholds: 20-minute stale records, uncertain records in the last hour, "
                        "outbox retries and at least 20 inference calls with 10% non-ok. "
                        "Warnings need investigation; they are not confirmed incidents. Unknown sources never clear a rule.")
    elif view == "invoices":
        result["sources"]["invoice_comparison"]=await invoice_report(usage_db)
        result["note"]=("Finalized USD provider invoice totals supplied by an operator via configuration, "
                        "not fetched or verified with the billing provider. Account scope must match the usage ledger. "
                        "Difference can reflect taxes, credits, unmetered usage, pricing changes or missing records. "
                        "No input means unavailable; no invoice total or zero spending is inferred. "
                        "Railway infrastructure invoices and other non-inference expenses are not covered.")
    elif view == "coverage":
        coverage, failures, receipts, voice, operations, origins, traces = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
            _read(usage_db, FAILURES),_read(_conversation_db, RECEIPT_INTEGRITY,limit=1),
            _read(usage_db, VOICE_CORRELATION,limit=1),_read(usage_db,ORIGIN_BY_OPERATION),
            origin_integrity(_conversation_db,usage_db),trace_readback(usage_db))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures,
                             "completed_request_receipt_integrity":receipts,"voice_origin_coverage":voice,
                             "origin_coverage_by_operation":operations,"owner_correlated_request_sample":origins,
                             "langfuse_trace_readback_sample":traces}
        result["sources"]["durable_journal_coverage"] = await _read(_conversation_db,JOURNAL_COVERAGE,limit=1)
        from observability import export_health
        result["sources"]["local_export_counters"]=_safe([export_health()],1)
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100. "
                          "Receipt-field coverage describes stored responses; flags reflect the collector’s local observations, "
                          "not proof that all operations were captured. Voice counts cover ledgered provider calls only. "
                          "Latest 100 completed request sample is independently matched to owner-derived usage origins. "
                          "A model callback without a chat meter may be rejected before dispatch or unmetered; "
                          "counts are not a billing discrepancy or proof of missing charges. "
                          "Langfuse readback samples up to five ledger traces aged at least 15 minutes; not found is "
                          "an investigation signal, not proof of loss, and found does not prove every span arrived. "
                          "Exporter counters are process-local; ended minus attempted includes queue backlog and loss.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
 THEN e.event->>'operation_id' END AS operation_id,
       e.event->>'kind' AS kind,
       CASE WHEN e.event->>'family' IN ('model','ls','read_file','write_file','edit_file','glob','grep',
           'write_todos','task','eval','web_search','web_fetch','check_quadratic_gradient_step',
           'check_trilinear_interpolation','search_tools','describe_tool','invoke_tool',
           'operly_search','operly_execute','artifact_capability','computer_capability',
           'mcp_capability','operly_capability','persistent_capability','select_capabilities','memory_search',
           'discover_workflow_tools','discover_mcp_actions','describe_mcp_action','prepare_mcp_action','discover_events','other')
            THEN e.event->>'family' ELSE 'other' END AS family,
       e.event->>'outcome' AS outcome,
       """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code,
       CASE WHEN e.event->>'started_offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'started_offset_ms')::double precision END AS started_offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'parent_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'parent_sequence')::integer END AS parent_sequence,
       CASE WHEN e.event->>'delegation_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'delegation_sequence')::integer END AS delegation_sequence,
       CASE WHEN e.event->>'ancestry_observed' IN ('true','false')
            THEN (e.event->>'ancestry_observed')::boolean END AS ancestry_observed,
       CASE WHEN e.event->>'exposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed_tool_count')::integer END AS callback_exposed_tool_count,
       CASE WHEN e.event->>'proposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'proposed_tool_count')::integer END AS model_proposed_tool_count
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'call_observations')='array'
         THEN r.telemetry->'call_observations' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'kind' IN ('model','tool')
AND e.event->>'outcome' IN ('returned','failed','unknown','approval_required','unfinished')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 513
"""

SELECTION_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'action' AS action,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'available' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'available')::integer END AS optional_catalog_count,
       CASE WHEN e.event->>'requested' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'requested')::integer END AS requested_count,
       CASE WHEN e.event->>'exposed' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed')::integer END AS selector_exposed_count,
       CASE WHEN e.event->>'capacity' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'capacity')::integer END AS optional_capacity
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'selection_events')='array'
         THEN r.telemetry->'selection_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'action' IN ('catalog','selection_accepted','selection_unknown',
    'selection_over_capacity','selection_out_of_bounds','exposure_all','exposure_selected',
    'exposure_reset','core_over_limit')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
"""

BOUNDARY_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'stage' AS stage,e.event->>'outcome' AS outcome,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'result_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'result_count')::integer END AS result_count,
       CASE WHEN e.event->>'score_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'score_count')::integer END AS score_count,
       CASE WHEN e.event->>'mean_backend_score' ~ '^-?[0-9]{1,7}([.][0-9]{1,6})?$'
            THEN (e.event->>'mean_backend_score')::double precision END AS mean_backend_score,
       CASE WHEN e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
            THEN left(e.event->>'connection_key',20) END AS connection_reference
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'boundary_events')='array'
         THEN r.telemetry->'boundary_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'stage' IN ('model_escalation','model_provider_fallback','model_provider_retry',
    'memory_retrieval','mcp_describe','mcp_invoke','mcp_discovery','computer_admission',
    'computer_allocate','computer_execute','computer_cleanup','computer_warm_claim',
    'memory_context_exposure','semantic_memory_retrieval','tool_dispatch','research_search','research_source_read',
    'research_evidence_persist','research_answer_review_persist','graph_node','retrieval')
AND e.event->>'outcome' IN ('attempted','returned','failed','cancelled','denied','unknown',
    'retained','confirmed','unconfirmed')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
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
FAILED_SELECTION_EVENTS = FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_BOUNDARY_EVENTS = FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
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
FAILED_WORKFLOW_SELECTION_EVENTS = WORKFLOW_FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_WORKFLOW_BOUNDARY_EVENTS = WORKFLOW_FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
# Additive producer contract: optional typed diagnostics on the existing
# execution_telemetry receipt. Do not read arbitrary JSON or raw provider text.
# Missing producer fields mean no recorded evidence, not an absence of failure.
_DIAGNOSTIC_RECEIPTS = "WITH combined AS (" + " UNION ALL ".join(
    "(" + prefix + " SELECT * FROM receipts)" for prefix in
    (RECEIPTS, FAILURE_RECEIPTS, WORKFLOW_FAILURE_RECEIPTS)
) + ") "

def _diagnostic_query(field, columns, limit=257):
    """Only fixed internal field names, SQL expressions and limits are used."""
    return _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
""" + columns + """
FROM combined r
CROSS JOIN LATERAL generate_series(0,
    CASE WHEN jsonb_typeof(r.telemetry->'""" + field + """')='array'
         THEN least(jsonb_array_length(r.telemetry->'""" + field + """'),257)-1
         ELSE -1 END) AS i(idx)
CROSS JOIN LATERAL (SELECT (r.telemetry->'""" + field + """')->i.idx AS event,
                          i.idx+1 AS ordinal) AS e
WHERE jsonb_typeof(e.event)='object'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,e.ordinal LIMIT """ + str(limit)

# All strings below are reviewed enums or fixed-format opaque identifiers.
# Unknown codes never leave the evidence API verbatim.
_DIAGNOSTIC_CODES = (
    "'timeout','deadline_exceeded','rate_limited','invalid_arguments','permission_denied',"
    "'authorization_required','approval_required','provider_rejected','provider_unavailable',"
    "'connection_required','not_found','transport_error','effect_unconfirmed','context_limit',"
    "'output_limit','cancelled','retry_exhausted','resource_exhausted','policy_denied',"
    "'computer_operation_unconfirmed','missing_receipt','internal_error','other',"
    + CALLBACK_ERROR_CODES
)
def _enum(key, allowed, alias):
    return ("CASE WHEN e.event->>'"+key+"' IN ("+allowed+") THEN e.event->>'"+key+
            "' WHEN e.event->>'"+key+"' IS NOT NULL THEN 'other' END AS "+alias)

def _number(key, alias=None):
    return ("CASE WHEN jsonb_typeof(e.event->'"+key+"')='number' AND e.event->>'"+key+
            "' ~ '^[0-9]{1,12}$' THEN (e.event->>'"+key+"')::bigint END AS "+(alias or key))

def _identifier(key, pattern, alias=None):
    return ("CASE WHEN e.event->>'"+key+"' ~ '"+pattern+"' THEN e.event->>'"+key+
            "' END AS "+(alias or key))

_SEQUENCE = _number("sequence")
_EFFECT = _enum("effect_certainty","'not_dispatched','confirmed','unconfirmed','not_applicable','unknown'","effect_certainty")
_REASON = _enum("reason_code",_DIAGNOSTIC_CODES,"reason_code")
TOOL_FAILURE_DETAILS = _diagnostic_query("tool_failure_details", ",\n".join((
    _SEQUENCE, _number("call_sequence"),
    _enum("stage","'admission','dispatch','provider','execution','verification','persistence','cleanup'","stage"),
    _REASON, _EFFECT,
    "CASE WHEN e.event->>'http_status' ~ '^[1-5][0-9]{2}$' THEN (e.event->>'http_status')::integer END AS http_status",
    _enum("tool_family","'native','mcp','computer','surface','workflow','inference','other'","tool_family"),
)))
CONTEXT_ATTRIBUTION = _diagnostic_query("context_attribution", ",\n".join((
    _SEQUENCE, _number("model_call_sequence"),
    _enum("component","'system','developer','current_request','history','summary','memory','tool_definitions','tool_results','attachments','multimodal','overhead','other'","component"),
    _number("bytes"), _number("tokens"), _number("context_limit"), _number("reserved_output_tokens"),
    _enum("measurement","'exact','estimated','unavailable'","measurement"),
)))
RETRY_HISTORY = _diagnostic_query("retry_history", ",\n".join((
    _SEQUENCE, _identifier("operation_id","^[0-9a-f]{32}$"), _number("attempt"),
    _number("parent_attempt"), _number("backoff_ms"), _number("offset_ms"),
    _enum("kind","'retry','fallback','continuation','reconciliation'","kind"),
    _enum("outcome","'attempted','returned','failed','cancelled','denied','unconfirmed','exhausted'","outcome"),
    _REASON, _EFFECT,
)))
DEPLOYED_REVISIONS = _diagnostic_query("deployed_revisions", ",\n".join((
    _SEQUENCE, _enum("service","'api','web','worker','runner','android','other'","service"),
    _identifier("commit_sha","^[0-9a-f]{40}$"),
    _identifier("image_digest","^sha256:[0-9a-f]{64}$"),
    _identifier("deployment_id","^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
    _enum("environment","'production','staging','development'","environment"),
)))
TERMINATION_DETAILS = _diagnostic_query("termination_details", ",\n".join((
    _SEQUENCE, _REASON,
    _enum("source","'harness','provider','policy','user','worker','scheduler','recovery'","stop_source"),
    _enum("phase","'admission','inference','tool_execution','verification','persistence','cleanup'","stop_phase"),
    _enum("limit","'model_calls','tool_calls','recursion','deadline_ms','context_tokens','output_tokens'","limit_kind"),
    _number("consumed"), _number("configured"), _number("outstanding_calls"), _EFFECT,
)))
# Expose receipt coverage explicitly even when producers are not yet emitting.
DIAGNOSTIC_COVERAGE = _DIAGNOSTIC_RECEIPTS + """
SELECT count(*) AS retained_receipts,
""" + ",\n".join(
    "count(*) FILTER (WHERE jsonb_typeof(telemetry->'"+field+"')='array') AS with_"+field+
    ",count(*) FILTER (WHERE CASE WHEN jsonb_typeof(telemetry->'"+field+"')='array' "
    "THEN jsonb_array_length(telemetry->'"+field+"')>256 ELSE false END) AS capped_"+field
    for field in ("tool_failure_details","context_attribution","retry_history","deployed_revisions","termination_details")
) + " FROM combined"

# Query only the already retained callback observations. A reported failure
# does not establish dispatch or effect certainty; old or unclassified codes
# stay null. Reuse the owner/phase fences of the existing callback queries.
# Numeric gateway attribution uses the existing owner-derived origin key and
# gateway invocation identity. No payload escrow decryption, guessed tokenizer
# split, or association based merely on time/model similarity.
GATEWAY_CONTEXT_SIZES = """
SELECT request_id AS model_call_id,occurred_at,workflow_phase,agent_role,requested_model,
       status,input_tokens AS provider_input_tokens,output_tokens AS provider_output_tokens,
       context_request_bytes AS normalized_request_bytes,
       context_instruction_bytes AS instruction_message_bytes,
       context_user_bytes AS user_role_message_bytes,
       context_assistant_bytes AS assistant_role_message_bytes,
       context_tool_result_bytes AS tool_result_message_bytes,
       context_other_message_bytes AS other_message_bytes,
       context_schema_bytes AS tool_definition_array_bytes,
       context_overhead_bytes AS envelope_other_bytes,
       context_reserved_output_tokens AS reserved_output_tokens,
       CASE WHEN context_request_bytes IS NOT NULL THEN 'gateway_normalized_json' END AS measurement,
       CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
       deployment_id
FROM model_usage_events
WHERE origin_key=$1 AND origin_request_id=$2
ORDER BY occurred_at DESC,request_id DESC LIMIT 101
"""

CALLBACK_TOOL_FAILURES = """
WITH calls AS (
""" + " UNION ALL ".join("(" + sql + ")" for sql in (
    CALLBACK_EVENTS, FAILED_CALLBACK_EVENTS, FAILED_WORKFLOW_CALLBACK_EVENTS
)) + """
)
SELECT source,goal_id,phase,recorded_at,sequence,family,outcome,error_code,
       started_offset_ms,duration_ms
FROM calls WHERE kind='tool' AND outcome IN ('failed','unknown','approval_required','unfinished')
ORDER BY recorded_at,source,goal_id,phase,sequence LIMIT 513
"""

# Recent, bounded chat-only sample; counts refer to callback observations,
# not unique incidents, provider dispatches, or an exhaustive failure history.
RECENT_CALLBACK_FAILURE_GROUPS = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id,request_id,updated_at,
           CASE WHEN status='uncertain' THEN failure_evidence->'execution_telemetry'
                ELSE response->'execution_telemetry' END AS telemetry
    FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '30 days'
      AND status IN ('completed','uncertain')
    ORDER BY updated_at DESC,owner_id,request_id LIMIT 1000
), failures AS (
    SELECT s.owner_id,s.request_id,s.updated_at,
           CASE WHEN e.event->>'family' IN ('prepare_mcp_action','describe_mcp_action','invoke_tool',
               'describe_tool','mcp_capability','computer_capability','artifact_capability',
               'operly_capability','persistent_capability','web_search','web_fetch','read_file',
               'write_file','edit_file','ls','glob','grep','task','eval')
               THEN e.event->>'family' ELSE 'other' END AS family,
           e.event->>'outcome' AS outcome,
           """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code
    FROM sampled s
    CROSS JOIN LATERAL generate_series(0,
       CASE WHEN jsonb_typeof(s.telemetry->'call_observations')='array'
            THEN least(jsonb_array_length(s.telemetry->'call_observations'),256)-1
            ELSE -1 END) AS i(idx)
    CROSS JOIN LATERAL (SELECT (s.telemetry->'call_observations')->i.idx AS event) AS e
    WHERE e.event->>'kind'='tool'
      AND e.event->>'outcome' IN ('failed','unknown','approval_required','unfinished')
)
SELECT family,outcome,error_code,count(*) AS observed_callbacks,
       count(DISTINCT (owner_id,request_id)) AS affected_requests,
       min(updated_at) AS first_receipt_at,max(updated_at) AS last_receipt_at
FROM failures GROUP BY family,outcome,error_code
ORDER BY observed_callbacks DESC,family,outcome,error_code LIMIT 101
"""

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
                 WHEN runtime_backend ~ '^namespace:[0-9a-f]{32}$' THEN 'namespace'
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

# Existing canary is a two-wake built-in arithmetic test, not general capability
# certification. Match the existing native canary status receipt contract.
CANARY_RECENT = """
WITH goals AS (
    SELECT goal_id,state,next_sequence,created_at,updated_at,blocked_reason
    FROM dz_native_canary_goals ORDER BY updated_at DESC,goal_id LIMIT 101
)
SELECT g.state,g.next_sequence,g.created_at,g.updated_at,
       g.blocked_reason IS NOT NULL AS has_blocked_reason,
       r.receipt_count,r.expected_receipts,r.latest_receipt_at,
       (g.state='completed' AND g.next_sequence=2 AND r.receipt_count=2
          AND r.expected_receipts=2 AND r.first_sequence=0 AND r.last_sequence=1)
           AS two_wake_receipt_contract_met
FROM goals g CROSS JOIN LATERAL (
    SELECT count(*) AS receipt_count,
           count(*) FILTER (WHERE tool_name='check_quadratic_gradient_step') AS expected_receipts,
           min(sequence) AS first_sequence,max(sequence) AS last_sequence,
           max(created_at) AS latest_receipt_at
    FROM dz_native_canary_receipts WHERE goal_id=g.goal_id
) r ORDER BY g.updated_at DESC,g.goal_id LIMIT 101
"""
GRAPH_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_execution_graphs
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
GRAPH_RECEIPTS = """
SELECT CASE WHEN kind IN ('tool','report') THEN kind ELSE 'other' END AS step_kind,
       count(*) AS step_records,count(DISTINCT goal_id) AS goals,max(executed_at) AS latest_receipt
FROM dz_execution_graph_steps WHERE executed_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""
MCP_GOAL_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_personal_mcp_goals
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain','paused_budget')
GROUP BY state ORDER BY state LIMIT 101
"""
MCP_WAKE_RECEIPTS = """
SELECT CASE WHEN status IN ('completed','success','failed','blocked','uncertain','cancelled','incomplete')
            THEN status ELSE 'other' END AS recorded_status,
       count(*) AS receipt_records,count(DISTINCT goal_id) AS goals,max(created_at) AS latest_receipt
FROM dz_personal_mcp_receipts WHERE created_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""

DELIVERY_REQUEST = """
SELECT request_id,created_at,updated_at AS ledger_finalized_at,client_received_at,
       extract(epoch FROM (client_received_at-created_at))::double precision*1000
           AS admission_to_ack_ms,
       extract(epoch FROM (client_received_at-updated_at))::double precision*1000
           AS last_ledger_update_to_ack_ms
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
DELIVERY_COVERAGE = """
SELECT count(*) AS stored_responses,
       count(client_received_at) AS client_acknowledgments,
       count(*) FILTER (WHERE client_received_at IS NULL) AS without_acknowledgment,
       round(percentile_cont(0.95) WITHIN GROUP
           (ORDER BY extract(epoch FROM (client_received_at-created_at))*1000))::bigint
           AS p95_admission_to_ack_ms
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '24 hours'
"""
# Each source retains only its latest durable state, not every state transition.
ACTIVITY_CHAT = """
SELECT updated_at AS observed_at,'chat_request' AS family,request_id,status AS state,
       created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,request_id LIMIT 101
"""
ACTIVITY_WORKFLOW = """
SELECT updated_at AS observed_at,'workflow' AS family,request_id,state,created_at,goal_id
FROM dz_native_workflows WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
ACTIVITY_INFERENCE = """
SELECT occurred_at AS observed_at,'inference' AS family,origin_request_id AS request_id,
       status AS state,occurred_at AS created_at,NULL::uuid AS goal_id
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
ORDER BY occurred_at DESC,request_id LIMIT 101
"""
ACTIVITY_DELIVERY = """
SELECT client_received_at AS observed_at,'client_ack' AS family,request_id,
       'acknowledged' AS state,created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE client_received_at>=now()-interval '24 hours'
ORDER BY client_received_at DESC,request_id LIMIT 101
"""
INCIDENT_WORKFLOWS = """
SELECT goal_id,request_id,state,next_sequence,created_at,updated_at,
       failure_report IS NOT NULL AS has_failure_report,
       blocked_reason IS NOT NULL AS has_blocked_reason
FROM dz_native_workflows
WHERE (state IN ('blocked','cancelled','uncertain') AND updated_at>=now()-interval '30 days')
OR (state='inflight' AND updated_at<now()-interval '20 minutes')
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
# Fixed default warning thresholds, not a statistical anomaly detector.
# Full aggregate denominators; never infer counts from the truncated feed.
ALERT_REQUESTS = """
SELECT count(*) FILTER (WHERE status='accepted' AND updated_at<now()-interval '20 minutes')
           AS stale_accepted,
       count(*) FILTER (WHERE status='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_first_party_chat_requests
"""
ALERT_INFERENCE = """
SELECT count(*) AS calls,count(*) FILTER (WHERE status<>'ok') AS non_ok,
       count(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '1 hour'
"""
ALERT_OUTBOX = """
SELECT count(*) FILTER (WHERE sent_at IS NULL AND created_at<now()-interval '20 minutes')
           AS old_pending,
       count(*) FILTER (WHERE sent_at IS NULL AND attempts>=20) AS retry_exhausted
FROM dz_event_outbox
"""
ALERT_WORKFLOWS = """
SELECT count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS stale_inflight,
       count(*) FILTER (WHERE state='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_native_workflows
"""


def alert_rules(sources):
    def count(source, key):
        report = sources.get(source, {})
        rows = report.get("rows", [])
        value = rows[0].get(key) if report.get("state")=="available" and rows else None
        return value if type(value) is int and value>=0 else None
    rules = (
        ("stale_chat", "requests", "stale_accepted", 1),
        ("uncertain_chat", "requests", "recent_uncertain", 1),
        ("stale_workflow", "workflows", "stale_inflight", 1),
        ("uncertain_workflow", "workflows", "recent_uncertain", 1),
        ("old_outbox", "outbox", "old_pending", 1),
        ("outbox_retry_exhausted", "outbox", "retry_exhausted", 1),
    )
    rows = []
    for rule,source,key,threshold in rules:
        value=count(source,key)
        rows.append({"rule":rule,"value":value,"threshold":threshold,
                     "status":"unknown" if value is None else "warning" if value>=threshold else "clear"})
    calls,failures=count("inference","calls"),count("inference","non_ok")
    rate=round(failures/calls*100,2) if calls and failures is not None else None
    status="unknown" if calls is None or failures is None else (
        "insufficient_sample" if calls<20 else "warning" if rate>=10 else "clear")
    rows.append({"rule":"inference_non_ok_percent","value":rate,"threshold":10,"status":status})
    return _safe(rows,100)

# Operator-provided finalized invoice summaries. The operator must establish that
# each provider total covers this ledger's account/scope and exact UTC period.
# No claim of a provider API/invoice fetch is made.
INVOICE_USAGE = """
SELECT count(*) AS recorded_calls,count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd
FROM model_usage_events
WHERE provider=$1 AND occurred_at >= $2 AND occurred_at < $3
"""


def invoice_inputs(raw):
    import json
    import re
    from datetime import date
    from decimal import Decimal
    if not raw or len(raw)>24000:
        return None
    rows=json.loads(raw)
    if not isinstance(rows,list) or not 1<=len(rows)<=6:
        raise ValueError("Invalid invoice summaries")
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"provider","period_start","period_end","amount_usd","scope_confirmed"}:
            raise ValueError("Invalid invoice summary")
        provider=row["provider"]
        if not isinstance(provider,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",provider):
            raise ValueError("Invalid provider")
        if row["scope_confirmed"] is not True:
            raise ValueError("Invoice scope not confirmed")
        start=date.fromisoformat(row["period_start"])
        end=date.fromisoformat(row["period_end"])
        if not 1<=(end-start).days<=366 or end>datetime.now(timezone.utc).date():
            raise ValueError("Invalid finalized period")
        amount=row["amount_usd"]
        if not isinstance(amount,str) or not re.fullmatch(r"[0-9]{1,12}([.][0-9]{1,8})?",amount):
            raise ValueError("Invalid USD total")
        if any(p==provider and start<e and end>s for p,s,e,_ in out):
            raise ValueError("Overlapping invoices")
        out.append((provider,start,end,Decimal(amount)))
    return out


async def invoice_report(connect):
    import os
    from datetime import time
    from decimal import Decimal
    try:
        inputs=invoice_inputs(os.getenv("DRAGONZPYDER_ADMIN_INVOICE_TOTALS_JSON",""))
    except (ValueError,TypeError,KeyError,OverflowError):
        return {"state":"unavailable","rows":[],"truncated":False}
    if inputs is None:
        return {"state":"unavailable","rows":[],"truncated":False}
    async def one(provider,start,end,amount):
        usage=await _read(connect,INVOICE_USAGE,provider,
            datetime.combine(start,time.min,tzinfo=timezone.utc),
            datetime.combine(end,time.min,tzinfo=timezone.utc),limit=1)
        row=usage["rows"][0] if usage["state"]=="available" and usage["rows"] else {}
        cost=row.get("reported_cost_usd")
        complete=(row.get("recorded_calls") is not None and
                  row["recorded_calls"]==row.get("calls_with_cost"))
        # Empty ledger means no recorded calls, not proof of zero spend.
        return {"provider":provider,"period_start":start.isoformat(),"period_end_exclusive":end.isoformat(),
                "operator_supplied_invoice_usd":str(amount),"recorded_cost_usd":cost,
                "recorded_calls":row.get("recorded_calls"),"calls_with_cost":row.get("calls_with_cost"),
                "ledger_cost_fields_complete":complete if row else None,
                "difference_usd":str(amount-Decimal(cost)) if cost is not None else None,
                "invoice_source":"operator_supplied_not_provider_verified",
                "usage_state":usage["state"]}
    # Bound connection fan-out and total read duration (at most six invoice periods).
    rows=[]
    for i in range(0,len(inputs),3):
        rows.extend(await asyncio.gather(*(one(*args) for args in inputs[i:i+3])))
    return _safe(rows,6)

# A denominator of persisted completed responses, not all incoming requests.
RECEIPT_INTEGRITY = """
WITH recent AS (
    SELECT response->'execution_telemetry' AS t
    FROM dz_first_party_chat_requests
    WHERE status='completed' AND created_at>=now()-interval '30 days'
)
SELECT count(*) AS stored_responses,
       count(*) FILTER (WHERE jsonb_typeof(t)='object') AS callback_receipts,
       count(*) FILTER (WHERE jsonb_typeof(t->'call_observations')='array') AS with_call_observations,
       count(*) FILTER (WHERE t->>'callback_observation_complete'='true') AS callback_complete_flag,
       count(*) FILTER (WHERE t->>'relationship_tracking_complete'='true') AS ancestry_complete_flag,
       count(*) FILTER (WHERE jsonb_typeof(t->'selection_events')='array') AS with_selection_field,
       count(*) FILTER (WHERE jsonb_typeof(t->'boundary_events')='array') AS with_boundary_field,
       count(*) FILTER (WHERE t->>'call_observations_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'call_observations_omitted' <> '0') AS with_omitted_calls,
       count(*) FILTER (WHERE t->>'selection_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'selection_events_omitted' <> '0') AS with_omitted_selections,
       count(*) FILTER (WHERE t->>'boundary_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'boundary_events_omitted' <> '0') AS with_omitted_boundaries
FROM recent
"""
VOICE_CORRELATION = """
SELECT count(*) AS recorded_audio_calls,
       count(origin_request_id) AS with_origin_request,
       count(origin_key) AS with_owner_origin_key,
       count(*) FILTER (WHERE operation='transcription') AS transcription_calls,
       count(*) FILTER (WHERE operation='speech') AS speech_calls,
       count(*) FILTER (WHERE status<>'ok') AS non_ok
FROM model_usage_events WHERE app_id='agent-voice'
AND occurred_at>=now()-interval '30 days'
"""

CLIENT_TIMINGS = """
SELECT request_id,client_received_at,
       CASE WHEN client_delivery_metrics->>'first_delta_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'first_delta_ms')::integer END AS first_content_ms,
       CASE WHEN client_delivery_metrics->>'applied_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'applied_ms')::integer END AS applied_ms,
       CASE WHEN client_delivery_metrics->>'visible_at_apply' IN ('true','false')
            THEN (client_delivery_metrics->>'visible_at_apply')::boolean END AS visible_at_apply
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
CLIENT_TIMING_COVERAGE = """
WITH recent AS (
    SELECT client_delivery_metrics AS m
    FROM dz_first_party_chat_requests WHERE status='completed'
      AND created_at>=now()-interval '24 hours'
), timings AS (
    SELECT CASE WHEN m->>'first_delta_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'first_delta_ms')::integer END AS first_content_ms,
           CASE WHEN m->>'applied_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'applied_ms')::integer END AS applied_ms,
           m->>'visible_at_apply'='true' AS visible
    FROM recent
)
SELECT count(*) AS stored_responses,count(first_content_ms) AS with_first_content,
       count(applied_ms) AS with_apply_timing,
       count(*) FILTER (WHERE applied_ms IS NOT NULL AND visible) AS visible_at_apply,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY first_content_ms))::bigint AS p95_first_content_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY applied_ms))::bigint AS p95_applied_ms
FROM timings
"""

# Independent cross-store correlation: use owner keys internally, never expose
# them. One sampled completed request is a denominator, not one model call.
ORIGIN_SAMPLE = """
SELECT owner_id,request_id,
       CASE WHEN response->'execution_telemetry'->>'model_started' ~ '^[0-9]{1,9}$'
       THEN (response->'execution_telemetry'->>'model_started')::integer END AS model_started
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '30 days'
ORDER BY created_at DESC,owner_id,request_id LIMIT 100
"""
ORIGIN_SAMPLE_USAGE = """
SELECT origin_key,count(*) AS recorded_calls,
       count(*) FILTER (WHERE operation='chat') AS chat_calls,
       count(*) FILTER (WHERE nullif(trace_id,'') IS NOT NULL) AS trace_id_calls
FROM model_usage_events WHERE origin_key=ANY($1::text[])
GROUP BY origin_key
"""
ORIGIN_BY_OPERATION = """
SELECT app_id,operation,count(*) AS recorded_calls,
       count(origin_request_id) AS with_request_id,
       count(origin_key) AS with_origin_key,
       count(nullif(trace_id,'')) AS with_trace_id,
       count(provider_cost_usd) AS with_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY app_id,operation ORDER BY recorded_calls DESC,app_id,operation LIMIT 101
"""


async def origin_integrity(application_db,usage_db):
    from agent_platform.inference_telemetry import origin_key
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    try:
        async with asyncio.timeout(8):
            async with application_db() as db:
                async with db.transaction(readonly=True):
                    sample=await db.fetch(ORIGIN_SAMPLE)
            if not sample:
                return _safe([{"sampled_completed_requests":0,
                    "with_any_metered_call":0,"with_observed_model_start":0,
                    "model_started_with_chat_meter":0,"model_started_without_chat_meter":0}],1)
            keys={origin_key(r["owner_id"],r["request_id"]):r["model_started"] for r in sample}
            async with usage_db() as db:
                async with db.transaction(readonly=True):
                    rows=await db.fetch(ORIGIN_SAMPLE_USAGE,list(keys))
            matched={r["origin_key"]:r for r in rows}
            started={key for key,count in keys.items() if count is not None and count>0}
            return _safe([{"sampled_completed_requests":len(keys),
                "with_any_metered_call":len(matched),
                "with_observed_model_start":len(started),
                "model_started_with_chat_meter":sum(key in matched and matched[key]["chat_calls"]>0 for key in started),
                "model_started_without_chat_meter":sum(key not in matched or matched[key]["chat_calls"]==0 for key in started)}],1)
    except Exception:
        return unavailable

# Monthly longitudinal evidence for pseudonymous selected connections. This
# samples retained bounded receipts, including uncertainty and failure.
MCP_CONNECTION_HISTORY = """
WITH receipts AS (
    SELECT response->'execution_telemetry' AS t,updated_at AS at
    FROM dz_first_party_chat_requests WHERE status='completed'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at
    FROM dz_first_party_chat_requests WHERE status='uncertain'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT report->'execution_telemetry',created_at FROM dz_native_workflow_phases
    WHERE created_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at FROM dz_native_workflows
    WHERE updated_at>=now()-interval '30 days' AND state IN ('blocked','uncertain','cancelled')
    AND failure_evidence->>'phase'=next_sequence::text
), events AS (
    SELECT at,e.event FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.t->'boundary_events')='array' THEN r.t->'boundary_events'
             ELSE '[]'::jsonb END) AS e(event)
    WHERE e.event->>'stage' IN ('mcp_describe','mcp_invoke')
    AND e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
    AND e.event->>'outcome' IN ('returned','failed','denied','cancelled','unknown','unconfirmed')
), timings AS (
    SELECT at,event->>'connection_key' AS connection_key,event->>'stage' AS stage,
           event->>'outcome' AS outcome,
           CASE WHEN event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
                THEN (event->>'duration_ms')::double precision END AS duration_ms
    FROM events
)
SELECT left(connection_key,20) AS connection_reference,stage,
       count(*) AS observed_operations,
       count(*) FILTER (WHERE outcome='returned') AS returned,
       count(*) FILTER (WHERE outcome='failed') AS failed,
       count(*) FILTER (WHERE outcome='denied') AS denied,
       count(*) FILTER (WHERE outcome NOT IN ('returned','failed','denied')) AS other_outcomes,
       count(duration_ms) AS timed_operations,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms))::bigint AS p95_ms,
       min(at) AS first_seen,max(at) AS last_seen
FROM timings GROUP BY connection_key,stage
ORDER BY observed_operations DESC,connection_reference,stage LIMIT 101
"""

# Full keys are internal only for provider matching. Public history continues
# to expose only the existing shortened pseudonymous connection reference.
MCP_CONNECTION_HISTORY_INTERNAL = MCP_CONNECTION_HISTORY.replace(
    "left(connection_key,20) AS connection_reference",
    "connection_key AS connection_reference"
)

TRACE_EXPORT_SAMPLE = """
SELECT trace_id,max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
AND occurred_at<now()-interval '15 minutes'
AND trace_id ~ '^[0-9a-f]{32}$'
AND trace_id<>replace(request_id::text,'-','')
GROUP BY trace_id ORDER BY latest_event DESC,trace_id LIMIT 5
"""


async def trace_readback(usage_db):
    import os
    import httpx
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    host=os.getenv("DRAGONZPYDER_LANGFUSE_HOST","").rstrip("/")
    public=os.getenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY","")
    secret=os.getenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY","")
    # Fixed allowlist; never send exporter credentials to an arbitrary host.
    if host not in {"https://cloud.langfuse.com","https://us.cloud.langfuse.com",
                    "https://jp.cloud.langfuse.com","https://hipaa.cloud.langfuse.com"} or not public or not secret:
        return unavailable
    sample=await _read(usage_db,TRACE_EXPORT_SAMPLE,limit=5)
    if sample["state"]!="available":
        return unavailable
    try:
        async with asyncio.timeout(6):
            async with httpx.AsyncClient(timeout=4,follow_redirects=False,trust_env=False) as http:
                async def check(row):
                    try:
                        r=await http.get(host+"/api/public/v2/observations",
                            params={"traceId":row["trace_id"],"fields":"core","limit":1},
                            auth=(public,secret))
                        if r.status_code!=200:
                            return "unknown"
                        data=r.json().get("data")
                        if not isinstance(data,list):
                            return "unknown"
                        if not data:
                            return "not_found"
                        if any(isinstance(x,dict) and x.get("traceId")==row["trace_id"] for x in data):
                            return "found"
                        return "unknown"
                    except Exception:
                        return "unknown"
                states=await asyncio.gather(*(check(row) for row in sample["rows"]))
        return _safe([{"sampled_traces":len(states),"found":states.count("found"),
                       "not_found":states.count("not_found"),"unknown":states.count("unknown")}],1)
    except Exception:
        return unavailable


VOICE_PLAYBACK_COVERAGE = """
SELECT count(*) AS attempted_segments,count(playback_ended_at) AS client_reported_ended,
       count(*) FILTER (WHERE playback_ended_at IS NULL) AS without_playback_receipt
FROM dz_openrouter_voice_speech WHERE created_at>=now()-interval '24 hours'
"""

CLIENT_ACTIVITY_DAILY = """
SELECT day::text AS day,surface,event,sum(event_count)::bigint AS reported_events,
       count(DISTINCT owner_id) AS reporting_owners,
       count(*) FILTER (WHERE event_count=1000) AS capped_owner_days
FROM dz_client_daily_activity
WHERE day>=((now() AT TIME ZONE 'UTC')::date-29)
GROUP BY day,surface,event ORDER BY day DESC,surface,event LIMIT 241
"""

# Append-only callback journal is independent of completion receipts.
JOURNAL_EVENTS = """
SELECT j.attempt_id,j.goal_id,j.phase,j.ordinal,j.event,j.kind,j.family,
       j.offset_ms,j.duration_ms,j.outcome,j.omitted,j.recorded_at,
       CASE WHEN to_jsonb(j)->>'deployed_sha' ~ '^[0-9a-f]{40}$'
            THEN to_jsonb(j)->>'deployed_sha' END AS deployed_sha,
       CASE WHEN to_jsonb(j)->>'deployment_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            THEN (to_jsonb(j)->>'deployment_id')::uuid END AS deployment_id
FROM dz_execution_journal j
JOIN dz_first_party_chat_requests r ON r.owner_id=j.owner_id AND r.request_id=j.request_id
WHERE j.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
ORDER BY j.recorded_at,j.attempt_id,j.ordinal LIMIT 1025
"""
JOURNAL_ATTENTION = """
WITH attempts AS (
    SELECT attempt_id,request_id,goal_id,phase,min(recorded_at) AS first_record,
           max(recorded_at) AS latest_record,
           bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal
    WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id,request_id,goal_id,phase
)
SELECT * FROM attempts WHERE NOT has_end AND latest_record<now()-interval '2 minutes'
ORDER BY latest_record DESC,attempt_id LIMIT 101
"""
JOURNAL_COVERAGE = """
WITH attempts AS (
    SELECT attempt_id,bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           max(recorded_at) AS latest_record,
           count(*) FILTER (WHERE event='writer_checkpoint') AS checkpoints,
           max(ordinal-1000) FILTER (WHERE event='writer_checkpoint') AS highest_checkpoint,
           max(omitted) AS max_reported_omissions,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id
)
SELECT count(*) AS observed_attempts,count(*) FILTER (WHERE has_start) AS with_start,
       count(*) FILTER (WHERE has_end) AS with_end,
       count(*) FILTER (WHERE NOT has_end AND latest_record<now()-interval '2 minutes') AS stale_without_end,
       count(*) FILTER (WHERE checkpoints<highest_checkpoint) AS with_checkpoint_gaps,
       count(*) FILTER (WHERE max_reported_omissions>0) AS with_reported_omissions,
       sum(callback_starts)::bigint AS callback_starts,
       sum(callback_finishes)::bigint AS callback_finishes
FROM attempts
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


async def evidence(ledger, view, request_id=None, *, filters=None, request=None):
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
        if filters is None:
            result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        else:
            start,end,conversation,offset = filters
            report = await _read(_conversation_db,FILTERED_RECENT,start,end,conversation,offset)
            result["sources"]["requests"] = report
            result["pagination"] = {"offset":offset,"next_offset":offset+100 if report["truncated"] and offset<100000 else None,
                                    "start":start.date().isoformat(),"end":(end-timedelta(days=1)).date().isoformat(),
                                    "conversation_id":str(conversation) if conversation else None}
        result["note"] = ("Up to 100 persisted requests per page; not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "conversation":
        if filters is None:raise ValueError("Conversation UUID required")
        conversation,cutoff,offset=filters
        report=await _read(_conversation_db,CONVERSATION_REQUESTS,conversation,cutoff,offset)
        result["sources"]["requests"]=report
        result["conversation_id"]=str(conversation)
        result["pagination"]={"offset":offset,"snapshot":cutoff.isoformat(),
            "next_offset":offset+100 if report["state"]=="available" and report["truncated"] and offset<100000 else None}
        result["note"]=("Exact conversation request inventory across retained history; no inference. "
            "Read each request by its UUID for detailed diagnostics. The cutoff excludes later creations; "
            "updates and retention may change between reads. Missing sources are unknown.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events", "browser_delivery",
                     "tool_selection", "failed_chat_tool_selection", "failed_workflow_tool_selection",
                     "subsystem_boundaries", "failed_chat_boundaries", "failed_workflow_boundaries", "browser_client_timings", "durable_execution_journal")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, DELIVERY_REQUEST, request_id, limit=20),
                _read(_conversation_db, SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, CLIENT_TIMINGS,request_id,limit=20),
                _read(_conversation_db, JOURNAL_EVENTS,request_id,limit=1024))
            result["sources"].update(zip(names, reports))
            diagnostic_names = ("tool_failure_details","context_attribution","retry_history",
                                "deployed_revisions","termination_details","diagnostic_coverage","callback_tool_failures")
            diagnostic_reports = await asyncio.gather(*(
                _read(_conversation_db,sql,request_id,limit=limit) for sql,limit in (
                    (TOOL_FAILURE_DETAILS,256),(CONTEXT_ATTRIBUTION,256),(RETRY_HISTORY,256),
                    (DEPLOYED_REVISIONS,256),(TERMINATION_DETAILS,256),(DIAGNOSTIC_COVERAGE,1),(CALLBACK_TOOL_FAILURES,512))))
            result["sources"].update(zip(diagnostic_names,diagnostic_reports))
            result["sources"]["gateway_context_sizes"]={"state":"unavailable","rows":[],"truncated":False}
            try:
                key = await _origin_key(_conversation_db, request_id)
                if key:
                    result["sources"]["gateway_context_sizes"] = await _read(
                        usage_db,GATEWAY_CONTEXT_SIZES,key,request_id)
                    async with asyncio.timeout(5):
                        result["inference"] = await ledger.observations(origin_key=key,request_id=request_id,limit=100)
                else:
                    result["inference"] = None
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them. "
                              "Selection counts describe the harness boundary, not verified provider acceptance. "
                              "Callback ancestry links only within each collector, not a complete distributed trace. "
                              "Termination codes are allowlisted observations, not inferred root causes; callback token totals are not per-source attribution or billing. Detailed diagnostics depend on producer receipt coverage; missing fields are unknown. Gateway context sizes partition normalized JSON bytes, not tokenizer counts or exact outbound provider wire bytes. User/assistant roles may include history. "
                              "Journal records are best-effort writer commits, not dispatch or external-effect receipts; "
                              "the most recent batch can be lost on a crash. Journal deployment identity is recorded by the process that observed the execution; missing identity is unknown.")
        else:
            # An absent or inaccessible application ledger must not hide
            # whether the gateway independently observed the origin UUID.
            # Return aggregate metadata only: no owner, trace or call IDs.
            if requests["state"] != "available":
                reason = "Application request lookup unavailable"
            elif not requests["rows"]:
                reason = "No persisted application request matched"
            else:
                reason = "Multiple persisted application requests matched"
            result["sources"]["uncorrelated_gateway_coverage"] = await _read(
                usage_db, """SELECT count(*) AS recorded_calls,
                    count(nullif(trace_id,'')) AS with_trace_id,
                    min(occurred_at) AS first_observed_at,
                    max(occurred_at) AS last_observed_at
                    FROM model_usage_events WHERE origin_request_id=$1""",
                request_id, limit=1)
            result["note"] = (reason + ". Gateway counts are independent evidence only; "
                              "owner-scoped call details remain withheld until exactly one "
                              "persisted application request is resolved.")
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["sources"]["managed_mcp_connection_history"]=await _read(_conversation_db,MCP_CONNECTION_HISTORY)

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
    elif view == "analytics":
        from admin_metrics import TOKEN_TOTALS,TOKEN_DAILY,attributed_tokens
        names=("retained_token_totals","daily_token_usage","engagement","daily_activity","attributed_daily_tokens")
        reports=await asyncio.gather(_read(usage_db,TOKEN_TOTALS,limit=1),_read(usage_db,TOKEN_DAILY,limit=90),
            _read(_conversation_db,PRODUCT_ACTIVITY,limit=1),_read(_conversation_db,PRODUCT_DAILY,limit=30),
            attributed_tokens(_conversation_db,usage_db))
        result["sources"].update(zip(names,reports))
        result["note"]=("UTC calendar days. Cumulative totals cover retained model usage records, not necessarily all historical consumption. "
            "Missing tokens are unknown, not zero. Daily average is known tokens per distinct owner of matched recent first-party chat origins; "
            "not a platform-wide average or a count of registered accounts. Scheduled and unlinked usage is not included in that average.")
    elif view == "errors":
        from admin_metrics import MODEL_ERRORS
        from admin_records import HTTP_ERRORS,HTTP_ERROR_GROUPS
        names=("recent_http_errors","http_error_groups","recent_model_failures","requests_needing_attention","workflow_attention","tool_failure_summary","client_daily_activity","stale_journal_attempts","recent_callback_failure_groups")
        reports=await asyncio.gather(_read(_conversation_db,HTTP_ERRORS),_read(_conversation_db,HTTP_ERROR_GROUPS),
            _read(usage_db,MODEL_ERRORS),_read(_conversation_db,REQUEST_ATTENTION),
            _read(_conversation_db,INCIDENT_WORKFLOWS),_read(_conversation_db,TOOL_SUMMARY),
            _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240),_read(_conversation_db,JOURNAL_ATTENTION),
            _read(_conversation_db,RECENT_CALLBACK_FAILURE_GROUPS))
        result["sources"].update(zip(names,reports))
        result["note"]=("Separate bounded sources for recent HTTP, model, request, workflow and tool failures. "
            "They can overlap; do not sum them into a unique incident count. HTTP history begins with journal deployment; "
            "handled logical failures may not have HTTP error status. Callback failure groups sample at most 1,000 recent chat receipts and 256 callbacks per receipt; workflow phases are excluded. Missing records do not establish success.")
    elif view == "mcp":
        from admin_metrics import mcp_inventory,mcp_accounts,mcp_observed_providers
        registry,connections,internal_history=await asyncio.gather(mcp_inventory(),
            mcp_accounts(request) if request is not None else asyncio.sleep(0,result={"state":"unavailable","rows":[],"truncated":False}),
            _read(_conversation_db,MCP_CONNECTION_HISTORY_INTERNAL))
        provider_operations=await mcp_observed_providers(request,internal_history,registry)
        history={**internal_history,"rows":[{**r,"connection_reference":r["connection_reference"][:20]}
                                            for r in internal_history["rows"]]}
        result["sources"].update({"reviewed_provider_catalog":registry,"connection_counts":connections,
            "recent_connection_operations":history,"observed_provider_operations":provider_operations})
        result["note"]=("Reviewed registry capabilities are not a live remote tool list or proof of account authorization. "
            "Connection state is persisted; an expired access token may be refreshable. Counts are grouped by provider and state; "
            "owners can appear in several groups. History is pseudonymous and bounded. Provider aggregates match retained describe/invoke observations to the current reviewed catalog and sampled connection inventory; describe may use a cache. Unmatched or omitted groups are unknown, not zero. No account secrets are returned.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["sources"]["client_daily_activity"]=await _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240)
        result["note"] = ("Client activity is authenticated, capped and best-effort; navigation counts are requests to open a conversation, not confirmed visits. Client error reports have no payload. UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups, workflow_attention = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS),
            _read(_conversation_db, INCIDENT_WORKFLOWS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups, "workflow_attention": workflow_attention}
        result["sources"]["stale_journal_attempts"] = await _read(_conversation_db, JOURNAL_ATTENTION)
        result["note"] = ("Journal attempts without a recent checkpoint or end marker require investigation, not automatic replay. "
                          "Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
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
    elif view == "capabilities":
        names = ("native_two_wake_canary", "execution_graph_states", "execution_graph_receipts",
                 "scheduled_mcp_goal_states", "scheduled_mcp_receipts")
        queries = (CANARY_RECENT, GRAPH_STATES, GRAPH_RECEIPTS, MCP_GOAL_STATES, MCP_WAKE_RECEIPTS)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("Historical persisted capability evidence only. The native canary contract checks two "
                          "stored arithmetic wake receipts and completion state, not live service availability or "
                          "receipt payload integrity. No canary is dispatched here. Graph/MCP receipt counts "
                          "are not general success rates. Empty history means no matching records, not a failed or passed test.")
    elif view == "live":
        names=("chat_activity","workflow_activity","inference_activity","client_receipts")
        reports=await asyncio.gather(_read(_conversation_db, ACTIVITY_CHAT),
            _read(_conversation_db, ACTIVITY_WORKFLOW), _read(usage_db, ACTIVITY_INFERENCE),
            _read(_conversation_db, ACTIVITY_DELIVERY))
        result["sources"].update(zip(names,reports))
        combined=sorted((row for report in reports for row in report["rows"]),
                        key=lambda row:row["observed_at"],reverse=True)
        result["sources"]["combined_recent_activity"]=_safe(combined,100)
        result["sources"]["combined_recent_activity"]["truncated"] |= any(r["truncated"] for r in reports)
        if not any(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["state"]="unavailable"
        if not all(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["partial_sources"]=True
        result["note"]=("24-hour polling view from persisted state and inference rows, not a lossless event bus. "
                        "Repeated state transitions can be overwritten. Per-source errors and truncation remain visible.")
    elif view == "delivery":
        a,b,voice=await asyncio.gather(_read(_conversation_db,DELIVERY_COVERAGE,limit=1),
            _read(_conversation_db,CLIENT_TIMING_COVERAGE,limit=1),
            _read(_conversation_db,VOICE_PLAYBACK_COVERAGE,limit=1))
        result["sources"]={"client_acknowledgments_24h":a,"browser_reported_timings_24h":b,
                           "voice_playback_receipts_24h":voice}
        result["note"]=( "First authenticated browser or Android acknowledgment after applying a completed native response. "
                        "Older, disconnected, voice-only or uninstrumented clients may not acknowledge. "
                         "Client timings are unverified elapsed measurements from the browser, not server spans. "
                        "Admission-to-ack includes execution and transport; first content is not provider TTFT or proof of human reading. "
                        "Missing acknowledgment is not proof of failed delivery.")
    elif view == "alerts":
        names=("requests","workflows","inference","outbox")
        reports=await asyncio.gather(_read(_conversation_db,ALERT_REQUESTS,limit=1),
            _read(_conversation_db,ALERT_WORKFLOWS,limit=1),_read(usage_db,ALERT_INFERENCE,limit=1),
            _read(_conversation_db,ALERT_OUTBOX,limit=1))
        result["sources"].update(zip(names,reports))
        result["sources"]["evaluated_rules"]=alert_rules(result["sources"])
        result["note"]=("Fixed initial attention thresholds: 20-minute stale records, uncertain records in the last hour, "
                        "outbox retries and at least 20 inference calls with 10% non-ok. "
                        "Warnings need investigation; they are not confirmed incidents. Unknown sources never clear a rule.")
    elif view == "invoices":
        result["sources"]["invoice_comparison"]=await invoice_report(usage_db)
        result["note"]=("Finalized USD provider invoice totals supplied by an operator via configuration, "
                        "not fetched or verified with the billing provider. Account scope must match the usage ledger. "
                        "Difference can reflect taxes, credits, unmetered usage, pricing changes or missing records. "
                        "No input means unavailable; no invoice total or zero spending is inferred. "
                        "Railway infrastructure invoices and other non-inference expenses are not covered.")
    elif view == "coverage":
        coverage, failures, receipts, voice, operations, origins, traces = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
            _read(usage_db, FAILURES),_read(_conversation_db, RECEIPT_INTEGRITY,limit=1),
            _read(usage_db, VOICE_CORRELATION,limit=1),_read(usage_db,ORIGIN_BY_OPERATION),
            origin_integrity(_conversation_db,usage_db),trace_readback(usage_db))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures,
                             "completed_request_receipt_integrity":receipts,"voice_origin_coverage":voice,
                             "origin_coverage_by_operation":operations,"owner_correlated_request_sample":origins,
                             "langfuse_trace_readback_sample":traces}
        result["sources"]["durable_journal_coverage"] = await _read(_conversation_db,JOURNAL_COVERAGE,limit=1)
        from observability import export_health
        result["sources"]["local_export_counters"]=_safe([export_health()],1)
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100. "
                          "Receipt-field coverage describes stored responses; flags reflect the collector’s local observations, "
                          "not proof that all operations were captured. Voice counts cover ledgered provider calls only. "
                          "Latest 100 completed request sample is independently matched to owner-derived usage origins. "
                          "A model callback without a chat meter may be rejected before dispatch or unmetered; "
                          "counts are not a billing discrepancy or proof of missing charges. "
                          "Langfuse readback samples up to five ledger traces aged at least 15 minutes; not found is "
                          "an investigation signal, not proof of loss, and found does not prove every span arrived. "
                          "Exporter counters are process-local; ended minus attempted includes queue backlog and loss.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
 THEN e.event->>'operation_id' END AS operation_id,
       CASE WHEN e.event->>'resource_id' ~ '^[0-9a-f]{32}
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'result_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'result_count')::integer END AS result_count,
       CASE WHEN e.event->>'score_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'score_count')::integer END AS score_count,
       CASE WHEN e.event->>'mean_backend_score' ~ '^-?[0-9]{1,7}([.][0-9]{1,6})?$'
            THEN (e.event->>'mean_backend_score')::double precision END AS mean_backend_score,
       CASE WHEN e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
            THEN left(e.event->>'connection_key',20) END AS connection_reference
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'boundary_events')='array'
         THEN r.telemetry->'boundary_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'stage' IN ('model_escalation','model_provider_fallback','model_provider_retry',
    'memory_retrieval','mcp_describe','mcp_invoke','mcp_discovery','computer_admission',
    'computer_allocate','computer_execute','computer_cleanup','computer_warm_claim',
    'memory_context_exposure','semantic_memory_retrieval','tool_dispatch','research_search','research_source_read',
    'research_evidence_persist','research_answer_review_persist','graph_node','retrieval')
AND e.event->>'outcome' IN ('attempted','returned','failed','cancelled','denied','unknown',
    'retained','confirmed','unconfirmed')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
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
FAILED_SELECTION_EVENTS = FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_BOUNDARY_EVENTS = FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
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
FAILED_WORKFLOW_SELECTION_EVENTS = WORKFLOW_FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_WORKFLOW_BOUNDARY_EVENTS = WORKFLOW_FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
# Additive producer contract: optional typed diagnostics on the existing
# execution_telemetry receipt. Do not read arbitrary JSON or raw provider text.
# Missing producer fields mean no recorded evidence, not an absence of failure.
_DIAGNOSTIC_RECEIPTS = "WITH combined AS (" + " UNION ALL ".join(
    "(" + prefix + " SELECT * FROM receipts)" for prefix in
    (RECEIPTS, FAILURE_RECEIPTS, WORKFLOW_FAILURE_RECEIPTS)
) + ") "

def _diagnostic_query(field, columns, limit=257):
    """Only fixed internal field names, SQL expressions and limits are used."""
    return _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
""" + columns + """
FROM combined r
CROSS JOIN LATERAL generate_series(0,
    CASE WHEN jsonb_typeof(r.telemetry->'""" + field + """')='array'
         THEN least(jsonb_array_length(r.telemetry->'""" + field + """'),257)-1
         ELSE -1 END) AS i(idx)
CROSS JOIN LATERAL (SELECT (r.telemetry->'""" + field + """')->i.idx AS event,
                          i.idx+1 AS ordinal) AS e
WHERE jsonb_typeof(e.event)='object'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,e.ordinal LIMIT """ + str(limit)

# All strings below are reviewed enums or fixed-format opaque identifiers.
# Unknown codes never leave the evidence API verbatim.
_DIAGNOSTIC_CODES = (
    "'timeout','deadline_exceeded','rate_limited','invalid_arguments','permission_denied',"
    "'authorization_required','approval_required','provider_rejected','provider_unavailable',"
    "'connection_required','not_found','transport_error','effect_unconfirmed','context_limit',"
    "'output_limit','cancelled','retry_exhausted','resource_exhausted','policy_denied',"
    "'computer_operation_unconfirmed','missing_receipt','internal_error','other',"
    + CALLBACK_ERROR_CODES
)
def _enum(key, allowed, alias):
    return ("CASE WHEN e.event->>'"+key+"' IN ("+allowed+") THEN e.event->>'"+key+
            "' WHEN e.event->>'"+key+"' IS NOT NULL THEN 'other' END AS "+alias)

def _number(key, alias=None):
    return ("CASE WHEN jsonb_typeof(e.event->'"+key+"')='number' AND e.event->>'"+key+
            "' ~ '^[0-9]{1,12}$' THEN (e.event->>'"+key+"')::bigint END AS "+(alias or key))

def _identifier(key, pattern, alias=None):
    return ("CASE WHEN e.event->>'"+key+"' ~ '"+pattern+"' THEN e.event->>'"+key+
            "' END AS "+(alias or key))

_SEQUENCE = _number("sequence")
_EFFECT = _enum("effect_certainty","'not_dispatched','confirmed','unconfirmed','not_applicable','unknown'","effect_certainty")
_REASON = _enum("reason_code",_DIAGNOSTIC_CODES,"reason_code")
TOOL_FAILURE_DETAILS = _diagnostic_query("tool_failure_details", ",\n".join((
    _SEQUENCE, _number("call_sequence"),
    _enum("stage","'admission','dispatch','provider','execution','verification','persistence','cleanup'","stage"),
    _REASON, _EFFECT,
    "CASE WHEN e.event->>'http_status' ~ '^[1-5][0-9]{2}$' THEN (e.event->>'http_status')::integer END AS http_status",
    _enum("tool_family","'native','mcp','computer','surface','workflow','inference','other'","tool_family"),
)))
CONTEXT_ATTRIBUTION = _diagnostic_query("context_attribution", ",\n".join((
    _SEQUENCE, _number("model_call_sequence"),
    _enum("component","'system','developer','current_request','history','summary','memory','tool_definitions','tool_results','attachments','multimodal','overhead','other'","component"),
    _number("bytes"), _number("tokens"), _number("context_limit"), _number("reserved_output_tokens"),
    _enum("measurement","'exact','estimated','unavailable'","measurement"),
)))
RETRY_HISTORY = _diagnostic_query("retry_history", ",\n".join((
    _SEQUENCE, _identifier("operation_id","^[0-9a-f]{32}$"), _number("attempt"),
    _number("parent_attempt"), _number("backoff_ms"), _number("offset_ms"),
    _enum("kind","'retry','fallback','continuation','reconciliation'","kind"),
    _enum("outcome","'attempted','returned','failed','cancelled','denied','unconfirmed','exhausted'","outcome"),
    _REASON, _EFFECT,
)))
DEPLOYED_REVISIONS = _diagnostic_query("deployed_revisions", ",\n".join((
    _SEQUENCE, _enum("service","'api','web','worker','runner','android','other'","service"),
    _identifier("commit_sha","^[0-9a-f]{40}$"),
    _identifier("image_digest","^sha256:[0-9a-f]{64}$"),
    _identifier("deployment_id","^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
    _enum("environment","'production','staging','development'","environment"),
)))
TERMINATION_DETAILS = _diagnostic_query("termination_details", ",\n".join((
    _SEQUENCE, _REASON,
    _enum("source","'harness','provider','policy','user','worker','scheduler','recovery'","stop_source"),
    _enum("phase","'admission','inference','tool_execution','verification','persistence','cleanup'","stop_phase"),
    _enum("limit","'model_calls','tool_calls','recursion','deadline_ms','context_tokens','output_tokens'","limit_kind"),
    _number("consumed"), _number("configured"), _number("outstanding_calls"), _EFFECT,
)))
# Expose receipt coverage explicitly even when producers are not yet emitting.
DIAGNOSTIC_COVERAGE = _DIAGNOSTIC_RECEIPTS + """
SELECT count(*) AS retained_receipts,
""" + ",\n".join(
    "count(*) FILTER (WHERE jsonb_typeof(telemetry->'"+field+"')='array') AS with_"+field+
    ",count(*) FILTER (WHERE CASE WHEN jsonb_typeof(telemetry->'"+field+"')='array' "
    "THEN jsonb_array_length(telemetry->'"+field+"')>256 ELSE false END) AS capped_"+field
    for field in ("tool_failure_details","context_attribution","retry_history","deployed_revisions","termination_details")
) + " FROM combined"

# Query only the already retained callback observations. A reported failure
# does not establish dispatch or effect certainty; old or unclassified codes
# stay null. Reuse the owner/phase fences of the existing callback queries.
# Numeric gateway attribution uses the existing owner-derived origin key and
# gateway invocation identity. No payload escrow decryption, guessed tokenizer
# split, or association based merely on time/model similarity.
GATEWAY_CONTEXT_SIZES = """
SELECT request_id AS model_call_id,occurred_at,workflow_phase,agent_role,requested_model,
       status,input_tokens AS provider_input_tokens,output_tokens AS provider_output_tokens,
       context_request_bytes AS normalized_request_bytes,
       context_instruction_bytes AS instruction_message_bytes,
       context_user_bytes AS user_role_message_bytes,
       context_assistant_bytes AS assistant_role_message_bytes,
       context_tool_result_bytes AS tool_result_message_bytes,
       context_other_message_bytes AS other_message_bytes,
       context_schema_bytes AS tool_definition_array_bytes,
       context_overhead_bytes AS envelope_other_bytes,
       context_reserved_output_tokens AS reserved_output_tokens,
       CASE WHEN context_request_bytes IS NOT NULL THEN 'gateway_normalized_json' END AS measurement,
       CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
       deployment_id
FROM model_usage_events
WHERE origin_key=$1 AND origin_request_id=$2
ORDER BY occurred_at DESC,request_id DESC LIMIT 101
"""

CALLBACK_TOOL_FAILURES = """
WITH calls AS (
""" + " UNION ALL ".join("(" + sql + ")" for sql in (
    CALLBACK_EVENTS, FAILED_CALLBACK_EVENTS, FAILED_WORKFLOW_CALLBACK_EVENTS
)) + """
)
SELECT source,goal_id,phase,recorded_at,sequence,family,outcome,error_code,
       started_offset_ms,duration_ms
FROM calls WHERE kind='tool' AND outcome IN ('failed','unknown','approval_required','unfinished')
ORDER BY recorded_at,source,goal_id,phase,sequence LIMIT 513
"""

# Recent, bounded chat-only sample; counts refer to callback observations,
# not unique incidents, provider dispatches, or an exhaustive failure history.
RECENT_CALLBACK_FAILURE_GROUPS = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id,request_id,updated_at,
           CASE WHEN status='uncertain' THEN failure_evidence->'execution_telemetry'
                ELSE response->'execution_telemetry' END AS telemetry
    FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '30 days'
      AND status IN ('completed','uncertain')
    ORDER BY updated_at DESC,owner_id,request_id LIMIT 1000
), failures AS (
    SELECT s.owner_id,s.request_id,s.updated_at,
           CASE WHEN e.event->>'family' IN ('prepare_mcp_action','describe_mcp_action','invoke_tool',
               'describe_tool','mcp_capability','computer_capability','artifact_capability',
               'operly_capability','persistent_capability','web_search','web_fetch','read_file',
               'write_file','edit_file','ls','glob','grep','task','eval')
               THEN e.event->>'family' ELSE 'other' END AS family,
           e.event->>'outcome' AS outcome,
           """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code
    FROM sampled s
    CROSS JOIN LATERAL generate_series(0,
       CASE WHEN jsonb_typeof(s.telemetry->'call_observations')='array'
            THEN least(jsonb_array_length(s.telemetry->'call_observations'),256)-1
            ELSE -1 END) AS i(idx)
    CROSS JOIN LATERAL (SELECT (s.telemetry->'call_observations')->i.idx AS event) AS e
    WHERE e.event->>'kind'='tool'
      AND e.event->>'outcome' IN ('failed','unknown','approval_required','unfinished')
)
SELECT family,outcome,error_code,count(*) AS observed_callbacks,
       count(DISTINCT (owner_id,request_id)) AS affected_requests,
       min(updated_at) AS first_receipt_at,max(updated_at) AS last_receipt_at
FROM failures GROUP BY family,outcome,error_code
ORDER BY observed_callbacks DESC,family,outcome,error_code LIMIT 101
"""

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
                 WHEN runtime_backend ~ '^namespace:[0-9a-f]{32}$' THEN 'namespace'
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

# Existing canary is a two-wake built-in arithmetic test, not general capability
# certification. Match the existing native canary status receipt contract.
CANARY_RECENT = """
WITH goals AS (
    SELECT goal_id,state,next_sequence,created_at,updated_at,blocked_reason
    FROM dz_native_canary_goals ORDER BY updated_at DESC,goal_id LIMIT 101
)
SELECT g.state,g.next_sequence,g.created_at,g.updated_at,
       g.blocked_reason IS NOT NULL AS has_blocked_reason,
       r.receipt_count,r.expected_receipts,r.latest_receipt_at,
       (g.state='completed' AND g.next_sequence=2 AND r.receipt_count=2
          AND r.expected_receipts=2 AND r.first_sequence=0 AND r.last_sequence=1)
           AS two_wake_receipt_contract_met
FROM goals g CROSS JOIN LATERAL (
    SELECT count(*) AS receipt_count,
           count(*) FILTER (WHERE tool_name='check_quadratic_gradient_step') AS expected_receipts,
           min(sequence) AS first_sequence,max(sequence) AS last_sequence,
           max(created_at) AS latest_receipt_at
    FROM dz_native_canary_receipts WHERE goal_id=g.goal_id
) r ORDER BY g.updated_at DESC,g.goal_id LIMIT 101
"""
GRAPH_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_execution_graphs
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
GRAPH_RECEIPTS = """
SELECT CASE WHEN kind IN ('tool','report') THEN kind ELSE 'other' END AS step_kind,
       count(*) AS step_records,count(DISTINCT goal_id) AS goals,max(executed_at) AS latest_receipt
FROM dz_execution_graph_steps WHERE executed_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""
MCP_GOAL_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_personal_mcp_goals
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain','paused_budget')
GROUP BY state ORDER BY state LIMIT 101
"""
MCP_WAKE_RECEIPTS = """
SELECT CASE WHEN status IN ('completed','success','failed','blocked','uncertain','cancelled','incomplete')
            THEN status ELSE 'other' END AS recorded_status,
       count(*) AS receipt_records,count(DISTINCT goal_id) AS goals,max(created_at) AS latest_receipt
FROM dz_personal_mcp_receipts WHERE created_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""

DELIVERY_REQUEST = """
SELECT request_id,created_at,updated_at AS ledger_finalized_at,client_received_at,
       extract(epoch FROM (client_received_at-created_at))::double precision*1000
           AS admission_to_ack_ms,
       extract(epoch FROM (client_received_at-updated_at))::double precision*1000
           AS last_ledger_update_to_ack_ms
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
DELIVERY_COVERAGE = """
SELECT count(*) AS stored_responses,
       count(client_received_at) AS client_acknowledgments,
       count(*) FILTER (WHERE client_received_at IS NULL) AS without_acknowledgment,
       round(percentile_cont(0.95) WITHIN GROUP
           (ORDER BY extract(epoch FROM (client_received_at-created_at))*1000))::bigint
           AS p95_admission_to_ack_ms
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '24 hours'
"""
# Each source retains only its latest durable state, not every state transition.
ACTIVITY_CHAT = """
SELECT updated_at AS observed_at,'chat_request' AS family,request_id,status AS state,
       created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,request_id LIMIT 101
"""
ACTIVITY_WORKFLOW = """
SELECT updated_at AS observed_at,'workflow' AS family,request_id,state,created_at,goal_id
FROM dz_native_workflows WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
ACTIVITY_INFERENCE = """
SELECT occurred_at AS observed_at,'inference' AS family,origin_request_id AS request_id,
       status AS state,occurred_at AS created_at,NULL::uuid AS goal_id
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
ORDER BY occurred_at DESC,request_id LIMIT 101
"""
ACTIVITY_DELIVERY = """
SELECT client_received_at AS observed_at,'client_ack' AS family,request_id,
       'acknowledged' AS state,created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE client_received_at>=now()-interval '24 hours'
ORDER BY client_received_at DESC,request_id LIMIT 101
"""
INCIDENT_WORKFLOWS = """
SELECT goal_id,request_id,state,next_sequence,created_at,updated_at,
       failure_report IS NOT NULL AS has_failure_report,
       blocked_reason IS NOT NULL AS has_blocked_reason
FROM dz_native_workflows
WHERE (state IN ('blocked','cancelled','uncertain') AND updated_at>=now()-interval '30 days')
OR (state='inflight' AND updated_at<now()-interval '20 minutes')
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
# Fixed default warning thresholds, not a statistical anomaly detector.
# Full aggregate denominators; never infer counts from the truncated feed.
ALERT_REQUESTS = """
SELECT count(*) FILTER (WHERE status='accepted' AND updated_at<now()-interval '20 minutes')
           AS stale_accepted,
       count(*) FILTER (WHERE status='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_first_party_chat_requests
"""
ALERT_INFERENCE = """
SELECT count(*) AS calls,count(*) FILTER (WHERE status<>'ok') AS non_ok,
       count(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '1 hour'
"""
ALERT_OUTBOX = """
SELECT count(*) FILTER (WHERE sent_at IS NULL AND created_at<now()-interval '20 minutes')
           AS old_pending,
       count(*) FILTER (WHERE sent_at IS NULL AND attempts>=20) AS retry_exhausted
FROM dz_event_outbox
"""
ALERT_WORKFLOWS = """
SELECT count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS stale_inflight,
       count(*) FILTER (WHERE state='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_native_workflows
"""


def alert_rules(sources):
    def count(source, key):
        report = sources.get(source, {})
        rows = report.get("rows", [])
        value = rows[0].get(key) if report.get("state")=="available" and rows else None
        return value if type(value) is int and value>=0 else None
    rules = (
        ("stale_chat", "requests", "stale_accepted", 1),
        ("uncertain_chat", "requests", "recent_uncertain", 1),
        ("stale_workflow", "workflows", "stale_inflight", 1),
        ("uncertain_workflow", "workflows", "recent_uncertain", 1),
        ("old_outbox", "outbox", "old_pending", 1),
        ("outbox_retry_exhausted", "outbox", "retry_exhausted", 1),
    )
    rows = []
    for rule,source,key,threshold in rules:
        value=count(source,key)
        rows.append({"rule":rule,"value":value,"threshold":threshold,
                     "status":"unknown" if value is None else "warning" if value>=threshold else "clear"})
    calls,failures=count("inference","calls"),count("inference","non_ok")
    rate=round(failures/calls*100,2) if calls and failures is not None else None
    status="unknown" if calls is None or failures is None else (
        "insufficient_sample" if calls<20 else "warning" if rate>=10 else "clear")
    rows.append({"rule":"inference_non_ok_percent","value":rate,"threshold":10,"status":status})
    return _safe(rows,100)

# Operator-provided finalized invoice summaries. The operator must establish that
# each provider total covers this ledger's account/scope and exact UTC period.
# No claim of a provider API/invoice fetch is made.
INVOICE_USAGE = """
SELECT count(*) AS recorded_calls,count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd
FROM model_usage_events
WHERE provider=$1 AND occurred_at >= $2 AND occurred_at < $3
"""


def invoice_inputs(raw):
    import json
    import re
    from datetime import date
    from decimal import Decimal
    if not raw or len(raw)>24000:
        return None
    rows=json.loads(raw)
    if not isinstance(rows,list) or not 1<=len(rows)<=6:
        raise ValueError("Invalid invoice summaries")
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"provider","period_start","period_end","amount_usd","scope_confirmed"}:
            raise ValueError("Invalid invoice summary")
        provider=row["provider"]
        if not isinstance(provider,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",provider):
            raise ValueError("Invalid provider")
        if row["scope_confirmed"] is not True:
            raise ValueError("Invoice scope not confirmed")
        start=date.fromisoformat(row["period_start"])
        end=date.fromisoformat(row["period_end"])
        if not 1<=(end-start).days<=366 or end>datetime.now(timezone.utc).date():
            raise ValueError("Invalid finalized period")
        amount=row["amount_usd"]
        if not isinstance(amount,str) or not re.fullmatch(r"[0-9]{1,12}([.][0-9]{1,8})?",amount):
            raise ValueError("Invalid USD total")
        if any(p==provider and start<e and end>s for p,s,e,_ in out):
            raise ValueError("Overlapping invoices")
        out.append((provider,start,end,Decimal(amount)))
    return out


async def invoice_report(connect):
    import os
    from datetime import time
    from decimal import Decimal
    try:
        inputs=invoice_inputs(os.getenv("DRAGONZPYDER_ADMIN_INVOICE_TOTALS_JSON",""))
    except (ValueError,TypeError,KeyError,OverflowError):
        return {"state":"unavailable","rows":[],"truncated":False}
    if inputs is None:
        return {"state":"unavailable","rows":[],"truncated":False}
    async def one(provider,start,end,amount):
        usage=await _read(connect,INVOICE_USAGE,provider,
            datetime.combine(start,time.min,tzinfo=timezone.utc),
            datetime.combine(end,time.min,tzinfo=timezone.utc),limit=1)
        row=usage["rows"][0] if usage["state"]=="available" and usage["rows"] else {}
        cost=row.get("reported_cost_usd")
        complete=(row.get("recorded_calls") is not None and
                  row["recorded_calls"]==row.get("calls_with_cost"))
        # Empty ledger means no recorded calls, not proof of zero spend.
        return {"provider":provider,"period_start":start.isoformat(),"period_end_exclusive":end.isoformat(),
                "operator_supplied_invoice_usd":str(amount),"recorded_cost_usd":cost,
                "recorded_calls":row.get("recorded_calls"),"calls_with_cost":row.get("calls_with_cost"),
                "ledger_cost_fields_complete":complete if row else None,
                "difference_usd":str(amount-Decimal(cost)) if cost is not None else None,
                "invoice_source":"operator_supplied_not_provider_verified",
                "usage_state":usage["state"]}
    # Bound connection fan-out and total read duration (at most six invoice periods).
    rows=[]
    for i in range(0,len(inputs),3):
        rows.extend(await asyncio.gather(*(one(*args) for args in inputs[i:i+3])))
    return _safe(rows,6)

# A denominator of persisted completed responses, not all incoming requests.
RECEIPT_INTEGRITY = """
WITH recent AS (
    SELECT response->'execution_telemetry' AS t
    FROM dz_first_party_chat_requests
    WHERE status='completed' AND created_at>=now()-interval '30 days'
)
SELECT count(*) AS stored_responses,
       count(*) FILTER (WHERE jsonb_typeof(t)='object') AS callback_receipts,
       count(*) FILTER (WHERE jsonb_typeof(t->'call_observations')='array') AS with_call_observations,
       count(*) FILTER (WHERE t->>'callback_observation_complete'='true') AS callback_complete_flag,
       count(*) FILTER (WHERE t->>'relationship_tracking_complete'='true') AS ancestry_complete_flag,
       count(*) FILTER (WHERE jsonb_typeof(t->'selection_events')='array') AS with_selection_field,
       count(*) FILTER (WHERE jsonb_typeof(t->'boundary_events')='array') AS with_boundary_field,
       count(*) FILTER (WHERE t->>'call_observations_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'call_observations_omitted' <> '0') AS with_omitted_calls,
       count(*) FILTER (WHERE t->>'selection_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'selection_events_omitted' <> '0') AS with_omitted_selections,
       count(*) FILTER (WHERE t->>'boundary_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'boundary_events_omitted' <> '0') AS with_omitted_boundaries
FROM recent
"""
VOICE_CORRELATION = """
SELECT count(*) AS recorded_audio_calls,
       count(origin_request_id) AS with_origin_request,
       count(origin_key) AS with_owner_origin_key,
       count(*) FILTER (WHERE operation='transcription') AS transcription_calls,
       count(*) FILTER (WHERE operation='speech') AS speech_calls,
       count(*) FILTER (WHERE status<>'ok') AS non_ok
FROM model_usage_events WHERE app_id='agent-voice'
AND occurred_at>=now()-interval '30 days'
"""

CLIENT_TIMINGS = """
SELECT request_id,client_received_at,
       CASE WHEN client_delivery_metrics->>'first_delta_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'first_delta_ms')::integer END AS first_content_ms,
       CASE WHEN client_delivery_metrics->>'applied_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'applied_ms')::integer END AS applied_ms,
       CASE WHEN client_delivery_metrics->>'visible_at_apply' IN ('true','false')
            THEN (client_delivery_metrics->>'visible_at_apply')::boolean END AS visible_at_apply
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
CLIENT_TIMING_COVERAGE = """
WITH recent AS (
    SELECT client_delivery_metrics AS m
    FROM dz_first_party_chat_requests WHERE status='completed'
      AND created_at>=now()-interval '24 hours'
), timings AS (
    SELECT CASE WHEN m->>'first_delta_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'first_delta_ms')::integer END AS first_content_ms,
           CASE WHEN m->>'applied_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'applied_ms')::integer END AS applied_ms,
           m->>'visible_at_apply'='true' AS visible
    FROM recent
)
SELECT count(*) AS stored_responses,count(first_content_ms) AS with_first_content,
       count(applied_ms) AS with_apply_timing,
       count(*) FILTER (WHERE applied_ms IS NOT NULL AND visible) AS visible_at_apply,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY first_content_ms))::bigint AS p95_first_content_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY applied_ms))::bigint AS p95_applied_ms
FROM timings
"""

# Independent cross-store correlation: use owner keys internally, never expose
# them. One sampled completed request is a denominator, not one model call.
ORIGIN_SAMPLE = """
SELECT owner_id,request_id,
       CASE WHEN response->'execution_telemetry'->>'model_started' ~ '^[0-9]{1,9}$'
       THEN (response->'execution_telemetry'->>'model_started')::integer END AS model_started
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '30 days'
ORDER BY created_at DESC,owner_id,request_id LIMIT 100
"""
ORIGIN_SAMPLE_USAGE = """
SELECT origin_key,count(*) AS recorded_calls,
       count(*) FILTER (WHERE operation='chat') AS chat_calls,
       count(*) FILTER (WHERE nullif(trace_id,'') IS NOT NULL) AS trace_id_calls
FROM model_usage_events WHERE origin_key=ANY($1::text[])
GROUP BY origin_key
"""
ORIGIN_BY_OPERATION = """
SELECT app_id,operation,count(*) AS recorded_calls,
       count(origin_request_id) AS with_request_id,
       count(origin_key) AS with_origin_key,
       count(nullif(trace_id,'')) AS with_trace_id,
       count(provider_cost_usd) AS with_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY app_id,operation ORDER BY recorded_calls DESC,app_id,operation LIMIT 101
"""


async def origin_integrity(application_db,usage_db):
    from agent_platform.inference_telemetry import origin_key
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    try:
        async with asyncio.timeout(8):
            async with application_db() as db:
                async with db.transaction(readonly=True):
                    sample=await db.fetch(ORIGIN_SAMPLE)
            if not sample:
                return _safe([{"sampled_completed_requests":0,
                    "with_any_metered_call":0,"with_observed_model_start":0,
                    "model_started_with_chat_meter":0,"model_started_without_chat_meter":0}],1)
            keys={origin_key(r["owner_id"],r["request_id"]):r["model_started"] for r in sample}
            async with usage_db() as db:
                async with db.transaction(readonly=True):
                    rows=await db.fetch(ORIGIN_SAMPLE_USAGE,list(keys))
            matched={r["origin_key"]:r for r in rows}
            started={key for key,count in keys.items() if count is not None and count>0}
            return _safe([{"sampled_completed_requests":len(keys),
                "with_any_metered_call":len(matched),
                "with_observed_model_start":len(started),
                "model_started_with_chat_meter":sum(key in matched and matched[key]["chat_calls"]>0 for key in started),
                "model_started_without_chat_meter":sum(key not in matched or matched[key]["chat_calls"]==0 for key in started)}],1)
    except Exception:
        return unavailable

# Monthly longitudinal evidence for pseudonymous selected connections. This
# samples retained bounded receipts, including uncertainty and failure.
MCP_CONNECTION_HISTORY = """
WITH receipts AS (
    SELECT response->'execution_telemetry' AS t,updated_at AS at
    FROM dz_first_party_chat_requests WHERE status='completed'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at
    FROM dz_first_party_chat_requests WHERE status='uncertain'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT report->'execution_telemetry',created_at FROM dz_native_workflow_phases
    WHERE created_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at FROM dz_native_workflows
    WHERE updated_at>=now()-interval '30 days' AND state IN ('blocked','uncertain','cancelled')
    AND failure_evidence->>'phase'=next_sequence::text
), events AS (
    SELECT at,e.event FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.t->'boundary_events')='array' THEN r.t->'boundary_events'
             ELSE '[]'::jsonb END) AS e(event)
    WHERE e.event->>'stage' IN ('mcp_describe','mcp_invoke')
    AND e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
    AND e.event->>'outcome' IN ('returned','failed','denied','cancelled','unknown','unconfirmed')
), timings AS (
    SELECT at,event->>'connection_key' AS connection_key,event->>'stage' AS stage,
           event->>'outcome' AS outcome,
           CASE WHEN event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
                THEN (event->>'duration_ms')::double precision END AS duration_ms
    FROM events
)
SELECT left(connection_key,20) AS connection_reference,stage,
       count(*) AS observed_operations,
       count(*) FILTER (WHERE outcome='returned') AS returned,
       count(*) FILTER (WHERE outcome='failed') AS failed,
       count(*) FILTER (WHERE outcome='denied') AS denied,
       count(*) FILTER (WHERE outcome NOT IN ('returned','failed','denied')) AS other_outcomes,
       count(duration_ms) AS timed_operations,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms))::bigint AS p95_ms,
       min(at) AS first_seen,max(at) AS last_seen
FROM timings GROUP BY connection_key,stage
ORDER BY observed_operations DESC,connection_reference,stage LIMIT 101
"""

# Full keys are internal only for provider matching. Public history continues
# to expose only the existing shortened pseudonymous connection reference.
MCP_CONNECTION_HISTORY_INTERNAL = MCP_CONNECTION_HISTORY.replace(
    "left(connection_key,20) AS connection_reference",
    "connection_key AS connection_reference"
)

TRACE_EXPORT_SAMPLE = """
SELECT trace_id,max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
AND occurred_at<now()-interval '15 minutes'
AND trace_id ~ '^[0-9a-f]{32}$'
AND trace_id<>replace(request_id::text,'-','')
GROUP BY trace_id ORDER BY latest_event DESC,trace_id LIMIT 5
"""


async def trace_readback(usage_db):
    import os
    import httpx
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    host=os.getenv("DRAGONZPYDER_LANGFUSE_HOST","").rstrip("/")
    public=os.getenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY","")
    secret=os.getenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY","")
    # Fixed allowlist; never send exporter credentials to an arbitrary host.
    if host not in {"https://cloud.langfuse.com","https://us.cloud.langfuse.com",
                    "https://jp.cloud.langfuse.com","https://hipaa.cloud.langfuse.com"} or not public or not secret:
        return unavailable
    sample=await _read(usage_db,TRACE_EXPORT_SAMPLE,limit=5)
    if sample["state"]!="available":
        return unavailable
    try:
        async with asyncio.timeout(6):
            async with httpx.AsyncClient(timeout=4,follow_redirects=False,trust_env=False) as http:
                async def check(row):
                    try:
                        r=await http.get(host+"/api/public/v2/observations",
                            params={"traceId":row["trace_id"],"fields":"core","limit":1},
                            auth=(public,secret))
                        if r.status_code!=200:
                            return "unknown"
                        data=r.json().get("data")
                        if not isinstance(data,list):
                            return "unknown"
                        if not data:
                            return "not_found"
                        if any(isinstance(x,dict) and x.get("traceId")==row["trace_id"] for x in data):
                            return "found"
                        return "unknown"
                    except Exception:
                        return "unknown"
                states=await asyncio.gather(*(check(row) for row in sample["rows"]))
        return _safe([{"sampled_traces":len(states),"found":states.count("found"),
                       "not_found":states.count("not_found"),"unknown":states.count("unknown")}],1)
    except Exception:
        return unavailable


VOICE_PLAYBACK_COVERAGE = """
SELECT count(*) AS attempted_segments,count(playback_ended_at) AS client_reported_ended,
       count(*) FILTER (WHERE playback_ended_at IS NULL) AS without_playback_receipt
FROM dz_openrouter_voice_speech WHERE created_at>=now()-interval '24 hours'
"""

CLIENT_ACTIVITY_DAILY = """
SELECT day::text AS day,surface,event,sum(event_count)::bigint AS reported_events,
       count(DISTINCT owner_id) AS reporting_owners,
       count(*) FILTER (WHERE event_count=1000) AS capped_owner_days
FROM dz_client_daily_activity
WHERE day>=((now() AT TIME ZONE 'UTC')::date-29)
GROUP BY day,surface,event ORDER BY day DESC,surface,event LIMIT 241
"""

# Append-only callback journal is independent of completion receipts.
JOURNAL_EVENTS = """
SELECT j.attempt_id,j.goal_id,j.phase,j.ordinal,j.event,j.kind,j.family,
       j.offset_ms,j.duration_ms,j.outcome,j.omitted,j.recorded_at,
       CASE WHEN to_jsonb(j)->>'deployed_sha' ~ '^[0-9a-f]{40}$'
            THEN to_jsonb(j)->>'deployed_sha' END AS deployed_sha,
       CASE WHEN to_jsonb(j)->>'deployment_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            THEN (to_jsonb(j)->>'deployment_id')::uuid END AS deployment_id
FROM dz_execution_journal j
JOIN dz_first_party_chat_requests r ON r.owner_id=j.owner_id AND r.request_id=j.request_id
WHERE j.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
ORDER BY j.recorded_at,j.attempt_id,j.ordinal LIMIT 1025
"""
JOURNAL_ATTENTION = """
WITH attempts AS (
    SELECT attempt_id,request_id,goal_id,phase,min(recorded_at) AS first_record,
           max(recorded_at) AS latest_record,
           bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal
    WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id,request_id,goal_id,phase
)
SELECT * FROM attempts WHERE NOT has_end AND latest_record<now()-interval '2 minutes'
ORDER BY latest_record DESC,attempt_id LIMIT 101
"""
JOURNAL_COVERAGE = """
WITH attempts AS (
    SELECT attempt_id,bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           max(recorded_at) AS latest_record,
           count(*) FILTER (WHERE event='writer_checkpoint') AS checkpoints,
           max(ordinal-1000) FILTER (WHERE event='writer_checkpoint') AS highest_checkpoint,
           max(omitted) AS max_reported_omissions,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id
)
SELECT count(*) AS observed_attempts,count(*) FILTER (WHERE has_start) AS with_start,
       count(*) FILTER (WHERE has_end) AS with_end,
       count(*) FILTER (WHERE NOT has_end AND latest_record<now()-interval '2 minutes') AS stale_without_end,
       count(*) FILTER (WHERE checkpoints<highest_checkpoint) AS with_checkpoint_gaps,
       count(*) FILTER (WHERE max_reported_omissions>0) AS with_reported_omissions,
       sum(callback_starts)::bigint AS callback_starts,
       sum(callback_finishes)::bigint AS callback_finishes
FROM attempts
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


async def evidence(ledger, view, request_id=None, *, filters=None, request=None):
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
        if filters is None:
            result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        else:
            start,end,conversation,offset = filters
            report = await _read(_conversation_db,FILTERED_RECENT,start,end,conversation,offset)
            result["sources"]["requests"] = report
            result["pagination"] = {"offset":offset,"next_offset":offset+100 if report["truncated"] and offset<100000 else None,
                                    "start":start.date().isoformat(),"end":(end-timedelta(days=1)).date().isoformat(),
                                    "conversation_id":str(conversation) if conversation else None}
        result["note"] = ("Up to 100 persisted requests per page; not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "conversation":
        if filters is None:raise ValueError("Conversation UUID required")
        conversation,cutoff,offset=filters
        report=await _read(_conversation_db,CONVERSATION_REQUESTS,conversation,cutoff,offset)
        result["sources"]["requests"]=report
        result["conversation_id"]=str(conversation)
        result["pagination"]={"offset":offset,"snapshot":cutoff.isoformat(),
            "next_offset":offset+100 if report["state"]=="available" and report["truncated"] and offset<100000 else None}
        result["note"]=("Exact conversation request inventory across retained history; no inference. "
            "Read each request by its UUID for detailed diagnostics. The cutoff excludes later creations; "
            "updates and retention may change between reads. Missing sources are unknown.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events", "browser_delivery",
                     "tool_selection", "failed_chat_tool_selection", "failed_workflow_tool_selection",
                     "subsystem_boundaries", "failed_chat_boundaries", "failed_workflow_boundaries", "browser_client_timings", "durable_execution_journal")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, DELIVERY_REQUEST, request_id, limit=20),
                _read(_conversation_db, SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, CLIENT_TIMINGS,request_id,limit=20),
                _read(_conversation_db, JOURNAL_EVENTS,request_id,limit=1024))
            result["sources"].update(zip(names, reports))
            diagnostic_names = ("tool_failure_details","context_attribution","retry_history",
                                "deployed_revisions","termination_details","diagnostic_coverage","callback_tool_failures")
            diagnostic_reports = await asyncio.gather(*(
                _read(_conversation_db,sql,request_id,limit=limit) for sql,limit in (
                    (TOOL_FAILURE_DETAILS,256),(CONTEXT_ATTRIBUTION,256),(RETRY_HISTORY,256),
                    (DEPLOYED_REVISIONS,256),(TERMINATION_DETAILS,256),(DIAGNOSTIC_COVERAGE,1),(CALLBACK_TOOL_FAILURES,512))))
            result["sources"].update(zip(diagnostic_names,diagnostic_reports))
            result["sources"]["gateway_context_sizes"]={"state":"unavailable","rows":[],"truncated":False}
            try:
                key = await _origin_key(_conversation_db, request_id)
                if key:
                    result["sources"]["gateway_context_sizes"] = await _read(
                        usage_db,GATEWAY_CONTEXT_SIZES,key,request_id)
                    async with asyncio.timeout(5):
                        result["inference"] = await ledger.observations(origin_key=key,request_id=request_id,limit=100)
                else:
                    result["inference"] = None
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them. "
                              "Selection counts describe the harness boundary, not verified provider acceptance. "
                              "Callback ancestry links only within each collector, not a complete distributed trace. "
                              "Termination codes are allowlisted observations, not inferred root causes; callback token totals are not per-source attribution or billing. Detailed diagnostics depend on producer receipt coverage; missing fields are unknown. Gateway context sizes partition normalized JSON bytes, not tokenizer counts or exact outbound provider wire bytes. User/assistant roles may include history. "
                              "Journal records are best-effort writer commits, not dispatch or external-effect receipts; "
                              "the most recent batch can be lost on a crash. Journal deployment identity is recorded by the process that observed the execution; missing identity is unknown.")
        else:
            # An absent or inaccessible application ledger must not hide
            # whether the gateway independently observed the origin UUID.
            # Return aggregate metadata only: no owner, trace or call IDs.
            if requests["state"] != "available":
                reason = "Application request lookup unavailable"
            elif not requests["rows"]:
                reason = "No persisted application request matched"
            else:
                reason = "Multiple persisted application requests matched"
            result["sources"]["uncorrelated_gateway_coverage"] = await _read(
                usage_db, """SELECT count(*) AS recorded_calls,
                    count(nullif(trace_id,'')) AS with_trace_id,
                    min(occurred_at) AS first_observed_at,
                    max(occurred_at) AS last_observed_at
                    FROM model_usage_events WHERE origin_request_id=$1""",
                request_id, limit=1)
            result["note"] = (reason + ". Gateway counts are independent evidence only; "
                              "owner-scoped call details remain withheld until exactly one "
                              "persisted application request is resolved.")
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["sources"]["managed_mcp_connection_history"]=await _read(_conversation_db,MCP_CONNECTION_HISTORY)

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
    elif view == "analytics":
        from admin_metrics import TOKEN_TOTALS,TOKEN_DAILY,attributed_tokens
        names=("retained_token_totals","daily_token_usage","engagement","daily_activity","attributed_daily_tokens")
        reports=await asyncio.gather(_read(usage_db,TOKEN_TOTALS,limit=1),_read(usage_db,TOKEN_DAILY,limit=90),
            _read(_conversation_db,PRODUCT_ACTIVITY,limit=1),_read(_conversation_db,PRODUCT_DAILY,limit=30),
            attributed_tokens(_conversation_db,usage_db))
        result["sources"].update(zip(names,reports))
        result["note"]=("UTC calendar days. Cumulative totals cover retained model usage records, not necessarily all historical consumption. "
            "Missing tokens are unknown, not zero. Daily average is known tokens per distinct owner of matched recent first-party chat origins; "
            "not a platform-wide average or a count of registered accounts. Scheduled and unlinked usage is not included in that average.")
    elif view == "errors":
        from admin_metrics import MODEL_ERRORS
        from admin_records import HTTP_ERRORS,HTTP_ERROR_GROUPS
        names=("recent_http_errors","http_error_groups","recent_model_failures","requests_needing_attention","workflow_attention","tool_failure_summary","client_daily_activity","stale_journal_attempts","recent_callback_failure_groups")
        reports=await asyncio.gather(_read(_conversation_db,HTTP_ERRORS),_read(_conversation_db,HTTP_ERROR_GROUPS),
            _read(usage_db,MODEL_ERRORS),_read(_conversation_db,REQUEST_ATTENTION),
            _read(_conversation_db,INCIDENT_WORKFLOWS),_read(_conversation_db,TOOL_SUMMARY),
            _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240),_read(_conversation_db,JOURNAL_ATTENTION),
            _read(_conversation_db,RECENT_CALLBACK_FAILURE_GROUPS))
        result["sources"].update(zip(names,reports))
        result["note"]=("Separate bounded sources for recent HTTP, model, request, workflow and tool failures. "
            "They can overlap; do not sum them into a unique incident count. HTTP history begins with journal deployment; "
            "handled logical failures may not have HTTP error status. Callback failure groups sample at most 1,000 recent chat receipts and 256 callbacks per receipt; workflow phases are excluded. Missing records do not establish success.")
    elif view == "mcp":
        from admin_metrics import mcp_inventory,mcp_accounts,mcp_observed_providers
        registry,connections,internal_history=await asyncio.gather(mcp_inventory(),
            mcp_accounts(request) if request is not None else asyncio.sleep(0,result={"state":"unavailable","rows":[],"truncated":False}),
            _read(_conversation_db,MCP_CONNECTION_HISTORY_INTERNAL))
        provider_operations=await mcp_observed_providers(request,internal_history,registry)
        history={**internal_history,"rows":[{**r,"connection_reference":r["connection_reference"][:20]}
                                            for r in internal_history["rows"]]}
        result["sources"].update({"reviewed_provider_catalog":registry,"connection_counts":connections,
            "recent_connection_operations":history,"observed_provider_operations":provider_operations})
        result["note"]=("Reviewed registry capabilities are not a live remote tool list or proof of account authorization. "
            "Connection state is persisted; an expired access token may be refreshable. Counts are grouped by provider and state; "
            "owners can appear in several groups. History is pseudonymous and bounded. Provider aggregates match retained describe/invoke observations to the current reviewed catalog and sampled connection inventory; describe may use a cache. Unmatched or omitted groups are unknown, not zero. No account secrets are returned.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["sources"]["client_daily_activity"]=await _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240)
        result["note"] = ("Client activity is authenticated, capped and best-effort; navigation counts are requests to open a conversation, not confirmed visits. Client error reports have no payload. UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups, workflow_attention = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS),
            _read(_conversation_db, INCIDENT_WORKFLOWS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups, "workflow_attention": workflow_attention}
        result["sources"]["stale_journal_attempts"] = await _read(_conversation_db, JOURNAL_ATTENTION)
        result["note"] = ("Journal attempts without a recent checkpoint or end marker require investigation, not automatic replay. "
                          "Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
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
    elif view == "capabilities":
        names = ("native_two_wake_canary", "execution_graph_states", "execution_graph_receipts",
                 "scheduled_mcp_goal_states", "scheduled_mcp_receipts")
        queries = (CANARY_RECENT, GRAPH_STATES, GRAPH_RECEIPTS, MCP_GOAL_STATES, MCP_WAKE_RECEIPTS)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("Historical persisted capability evidence only. The native canary contract checks two "
                          "stored arithmetic wake receipts and completion state, not live service availability or "
                          "receipt payload integrity. No canary is dispatched here. Graph/MCP receipt counts "
                          "are not general success rates. Empty history means no matching records, not a failed or passed test.")
    elif view == "live":
        names=("chat_activity","workflow_activity","inference_activity","client_receipts")
        reports=await asyncio.gather(_read(_conversation_db, ACTIVITY_CHAT),
            _read(_conversation_db, ACTIVITY_WORKFLOW), _read(usage_db, ACTIVITY_INFERENCE),
            _read(_conversation_db, ACTIVITY_DELIVERY))
        result["sources"].update(zip(names,reports))
        combined=sorted((row for report in reports for row in report["rows"]),
                        key=lambda row:row["observed_at"],reverse=True)
        result["sources"]["combined_recent_activity"]=_safe(combined,100)
        result["sources"]["combined_recent_activity"]["truncated"] |= any(r["truncated"] for r in reports)
        if not any(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["state"]="unavailable"
        if not all(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["partial_sources"]=True
        result["note"]=("24-hour polling view from persisted state and inference rows, not a lossless event bus. "
                        "Repeated state transitions can be overwritten. Per-source errors and truncation remain visible.")
    elif view == "delivery":
        a,b,voice=await asyncio.gather(_read(_conversation_db,DELIVERY_COVERAGE,limit=1),
            _read(_conversation_db,CLIENT_TIMING_COVERAGE,limit=1),
            _read(_conversation_db,VOICE_PLAYBACK_COVERAGE,limit=1))
        result["sources"]={"client_acknowledgments_24h":a,"browser_reported_timings_24h":b,
                           "voice_playback_receipts_24h":voice}
        result["note"]=( "First authenticated browser or Android acknowledgment after applying a completed native response. "
                        "Older, disconnected, voice-only or uninstrumented clients may not acknowledge. "
                         "Client timings are unverified elapsed measurements from the browser, not server spans. "
                        "Admission-to-ack includes execution and transport; first content is not provider TTFT or proof of human reading. "
                        "Missing acknowledgment is not proof of failed delivery.")
    elif view == "alerts":
        names=("requests","workflows","inference","outbox")
        reports=await asyncio.gather(_read(_conversation_db,ALERT_REQUESTS,limit=1),
            _read(_conversation_db,ALERT_WORKFLOWS,limit=1),_read(usage_db,ALERT_INFERENCE,limit=1),
            _read(_conversation_db,ALERT_OUTBOX,limit=1))
        result["sources"].update(zip(names,reports))
        result["sources"]["evaluated_rules"]=alert_rules(result["sources"])
        result["note"]=("Fixed initial attention thresholds: 20-minute stale records, uncertain records in the last hour, "
                        "outbox retries and at least 20 inference calls with 10% non-ok. "
                        "Warnings need investigation; they are not confirmed incidents. Unknown sources never clear a rule.")
    elif view == "invoices":
        result["sources"]["invoice_comparison"]=await invoice_report(usage_db)
        result["note"]=("Finalized USD provider invoice totals supplied by an operator via configuration, "
                        "not fetched or verified with the billing provider. Account scope must match the usage ledger. "
                        "Difference can reflect taxes, credits, unmetered usage, pricing changes or missing records. "
                        "No input means unavailable; no invoice total or zero spending is inferred. "
                        "Railway infrastructure invoices and other non-inference expenses are not covered.")
    elif view == "coverage":
        coverage, failures, receipts, voice, operations, origins, traces = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
            _read(usage_db, FAILURES),_read(_conversation_db, RECEIPT_INTEGRITY,limit=1),
            _read(usage_db, VOICE_CORRELATION,limit=1),_read(usage_db,ORIGIN_BY_OPERATION),
            origin_integrity(_conversation_db,usage_db),trace_readback(usage_db))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures,
                             "completed_request_receipt_integrity":receipts,"voice_origin_coverage":voice,
                             "origin_coverage_by_operation":operations,"owner_correlated_request_sample":origins,
                             "langfuse_trace_readback_sample":traces}
        result["sources"]["durable_journal_coverage"] = await _read(_conversation_db,JOURNAL_COVERAGE,limit=1)
        from observability import export_health
        result["sources"]["local_export_counters"]=_safe([export_health()],1)
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100. "
                          "Receipt-field coverage describes stored responses; flags reflect the collector’s local observations, "
                          "not proof that all operations were captured. Voice counts cover ledgered provider calls only. "
                          "Latest 100 completed request sample is independently matched to owner-derived usage origins. "
                          "A model callback without a chat meter may be rejected before dispatch or unmetered; "
                          "counts are not a billing discrepancy or proof of missing charges. "
                          "Langfuse readback samples up to five ledger traces aged at least 15 minutes; not found is "
                          "an investigation signal, not proof of loss, and found does not prove every span arrived. "
                          "Exporter counters are process-local; ended minus attempted includes queue backlog and loss.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
 THEN e.event->>'operation_id' END AS operation_id,
       e.event->>'kind' AS kind,
       CASE WHEN e.event->>'family' IN ('model','ls','read_file','write_file','edit_file','glob','grep',
           'write_todos','task','eval','web_search','web_fetch','check_quadratic_gradient_step',
           'check_trilinear_interpolation','search_tools','describe_tool','invoke_tool',
           'operly_search','operly_execute','artifact_capability','computer_capability',
           'mcp_capability','operly_capability','persistent_capability','select_capabilities','memory_search',
           'discover_workflow_tools','discover_mcp_actions','describe_mcp_action','prepare_mcp_action','discover_events','other')
            THEN e.event->>'family' ELSE 'other' END AS family,
       e.event->>'outcome' AS outcome,
       """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code,
       CASE WHEN e.event->>'started_offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'started_offset_ms')::double precision END AS started_offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'parent_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'parent_sequence')::integer END AS parent_sequence,
       CASE WHEN e.event->>'delegation_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'delegation_sequence')::integer END AS delegation_sequence,
       CASE WHEN e.event->>'ancestry_observed' IN ('true','false')
            THEN (e.event->>'ancestry_observed')::boolean END AS ancestry_observed,
       CASE WHEN e.event->>'exposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed_tool_count')::integer END AS callback_exposed_tool_count,
       CASE WHEN e.event->>'proposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'proposed_tool_count')::integer END AS model_proposed_tool_count
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'call_observations')='array'
         THEN r.telemetry->'call_observations' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'kind' IN ('model','tool')
AND e.event->>'outcome' IN ('returned','failed','unknown','approval_required','unfinished')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 513
"""

SELECTION_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'action' AS action,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'available' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'available')::integer END AS optional_catalog_count,
       CASE WHEN e.event->>'requested' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'requested')::integer END AS requested_count,
       CASE WHEN e.event->>'exposed' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed')::integer END AS selector_exposed_count,
       CASE WHEN e.event->>'capacity' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'capacity')::integer END AS optional_capacity
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'selection_events')='array'
         THEN r.telemetry->'selection_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'action' IN ('catalog','selection_accepted','selection_unknown',
    'selection_over_capacity','selection_out_of_bounds','exposure_all','exposure_selected',
    'exposure_reset','core_over_limit')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
"""

BOUNDARY_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'stage' AS stage,e.event->>'outcome' AS outcome,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'result_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'result_count')::integer END AS result_count,
       CASE WHEN e.event->>'score_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'score_count')::integer END AS score_count,
       CASE WHEN e.event->>'mean_backend_score' ~ '^-?[0-9]{1,7}([.][0-9]{1,6})?$'
            THEN (e.event->>'mean_backend_score')::double precision END AS mean_backend_score,
       CASE WHEN e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
            THEN left(e.event->>'connection_key',20) END AS connection_reference
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'boundary_events')='array'
         THEN r.telemetry->'boundary_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'stage' IN ('model_escalation','model_provider_fallback','model_provider_retry',
    'memory_retrieval','mcp_describe','mcp_invoke','mcp_discovery','computer_admission',
    'computer_allocate','computer_execute','computer_cleanup','computer_warm_claim',
    'memory_context_exposure','semantic_memory_retrieval','tool_dispatch','research_search','research_source_read',
    'research_evidence_persist','research_answer_review_persist','graph_node','retrieval')
AND e.event->>'outcome' IN ('attempted','returned','failed','cancelled','denied','unknown',
    'retained','confirmed','unconfirmed')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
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
FAILED_SELECTION_EVENTS = FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_BOUNDARY_EVENTS = FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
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
FAILED_WORKFLOW_SELECTION_EVENTS = WORKFLOW_FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_WORKFLOW_BOUNDARY_EVENTS = WORKFLOW_FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
# Additive producer contract: optional typed diagnostics on the existing
# execution_telemetry receipt. Do not read arbitrary JSON or raw provider text.
# Missing producer fields mean no recorded evidence, not an absence of failure.
_DIAGNOSTIC_RECEIPTS = "WITH combined AS (" + " UNION ALL ".join(
    "(" + prefix + " SELECT * FROM receipts)" for prefix in
    (RECEIPTS, FAILURE_RECEIPTS, WORKFLOW_FAILURE_RECEIPTS)
) + ") "

def _diagnostic_query(field, columns, limit=257):
    """Only fixed internal field names, SQL expressions and limits are used."""
    return _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
""" + columns + """
FROM combined r
CROSS JOIN LATERAL generate_series(0,
    CASE WHEN jsonb_typeof(r.telemetry->'""" + field + """')='array'
         THEN least(jsonb_array_length(r.telemetry->'""" + field + """'),257)-1
         ELSE -1 END) AS i(idx)
CROSS JOIN LATERAL (SELECT (r.telemetry->'""" + field + """')->i.idx AS event,
                          i.idx+1 AS ordinal) AS e
WHERE jsonb_typeof(e.event)='object'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,e.ordinal LIMIT """ + str(limit)

# All strings below are reviewed enums or fixed-format opaque identifiers.
# Unknown codes never leave the evidence API verbatim.
_DIAGNOSTIC_CODES = (
    "'timeout','deadline_exceeded','rate_limited','invalid_arguments','permission_denied',"
    "'authorization_required','approval_required','provider_rejected','provider_unavailable',"
    "'connection_required','not_found','transport_error','effect_unconfirmed','context_limit',"
    "'output_limit','cancelled','retry_exhausted','resource_exhausted','policy_denied',"
    "'computer_operation_unconfirmed','missing_receipt','internal_error','other',"
    + CALLBACK_ERROR_CODES
)
def _enum(key, allowed, alias):
    return ("CASE WHEN e.event->>'"+key+"' IN ("+allowed+") THEN e.event->>'"+key+
            "' WHEN e.event->>'"+key+"' IS NOT NULL THEN 'other' END AS "+alias)

def _number(key, alias=None):
    return ("CASE WHEN jsonb_typeof(e.event->'"+key+"')='number' AND e.event->>'"+key+
            "' ~ '^[0-9]{1,12}$' THEN (e.event->>'"+key+"')::bigint END AS "+(alias or key))

def _identifier(key, pattern, alias=None):
    return ("CASE WHEN e.event->>'"+key+"' ~ '"+pattern+"' THEN e.event->>'"+key+
            "' END AS "+(alias or key))

_SEQUENCE = _number("sequence")
_EFFECT = _enum("effect_certainty","'not_dispatched','confirmed','unconfirmed','not_applicable','unknown'","effect_certainty")
_REASON = _enum("reason_code",_DIAGNOSTIC_CODES,"reason_code")
TOOL_FAILURE_DETAILS = _diagnostic_query("tool_failure_details", ",\n".join((
    _SEQUENCE, _number("call_sequence"),
    _enum("stage","'admission','dispatch','provider','execution','verification','persistence','cleanup'","stage"),
    _REASON, _EFFECT,
    "CASE WHEN e.event->>'http_status' ~ '^[1-5][0-9]{2}$' THEN (e.event->>'http_status')::integer END AS http_status",
    _enum("tool_family","'native','mcp','computer','surface','workflow','inference','other'","tool_family"),
)))
CONTEXT_ATTRIBUTION = _diagnostic_query("context_attribution", ",\n".join((
    _SEQUENCE, _number("model_call_sequence"),
    _enum("component","'system','developer','current_request','history','summary','memory','tool_definitions','tool_results','attachments','multimodal','overhead','other'","component"),
    _number("bytes"), _number("tokens"), _number("context_limit"), _number("reserved_output_tokens"),
    _enum("measurement","'exact','estimated','unavailable'","measurement"),
)))
RETRY_HISTORY = _diagnostic_query("retry_history", ",\n".join((
    _SEQUENCE, _identifier("operation_id","^[0-9a-f]{32}$"), _number("attempt"),
    _number("parent_attempt"), _number("backoff_ms"), _number("offset_ms"),
    _enum("kind","'retry','fallback','continuation','reconciliation'","kind"),
    _enum("outcome","'attempted','returned','failed','cancelled','denied','unconfirmed','exhausted'","outcome"),
    _REASON, _EFFECT,
)))
DEPLOYED_REVISIONS = _diagnostic_query("deployed_revisions", ",\n".join((
    _SEQUENCE, _enum("service","'api','web','worker','runner','android','other'","service"),
    _identifier("commit_sha","^[0-9a-f]{40}$"),
    _identifier("image_digest","^sha256:[0-9a-f]{64}$"),
    _identifier("deployment_id","^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
    _enum("environment","'production','staging','development'","environment"),
)))
TERMINATION_DETAILS = _diagnostic_query("termination_details", ",\n".join((
    _SEQUENCE, _REASON,
    _enum("source","'harness','provider','policy','user','worker','scheduler','recovery'","stop_source"),
    _enum("phase","'admission','inference','tool_execution','verification','persistence','cleanup'","stop_phase"),
    _enum("limit","'model_calls','tool_calls','recursion','deadline_ms','context_tokens','output_tokens'","limit_kind"),
    _number("consumed"), _number("configured"), _number("outstanding_calls"), _EFFECT,
)))
# Expose receipt coverage explicitly even when producers are not yet emitting.
DIAGNOSTIC_COVERAGE = _DIAGNOSTIC_RECEIPTS + """
SELECT count(*) AS retained_receipts,
""" + ",\n".join(
    "count(*) FILTER (WHERE jsonb_typeof(telemetry->'"+field+"')='array') AS with_"+field+
    ",count(*) FILTER (WHERE CASE WHEN jsonb_typeof(telemetry->'"+field+"')='array' "
    "THEN jsonb_array_length(telemetry->'"+field+"')>256 ELSE false END) AS capped_"+field
    for field in ("tool_failure_details","context_attribution","retry_history","deployed_revisions","termination_details")
) + " FROM combined"

# Query only the already retained callback observations. A reported failure
# does not establish dispatch or effect certainty; old or unclassified codes
# stay null. Reuse the owner/phase fences of the existing callback queries.
# Numeric gateway attribution uses the existing owner-derived origin key and
# gateway invocation identity. No payload escrow decryption, guessed tokenizer
# split, or association based merely on time/model similarity.
GATEWAY_CONTEXT_SIZES = """
SELECT request_id AS model_call_id,occurred_at,workflow_phase,agent_role,requested_model,
       status,input_tokens AS provider_input_tokens,output_tokens AS provider_output_tokens,
       context_request_bytes AS normalized_request_bytes,
       context_instruction_bytes AS instruction_message_bytes,
       context_user_bytes AS user_role_message_bytes,
       context_assistant_bytes AS assistant_role_message_bytes,
       context_tool_result_bytes AS tool_result_message_bytes,
       context_other_message_bytes AS other_message_bytes,
       context_schema_bytes AS tool_definition_array_bytes,
       context_overhead_bytes AS envelope_other_bytes,
       context_reserved_output_tokens AS reserved_output_tokens,
       CASE WHEN context_request_bytes IS NOT NULL THEN 'gateway_normalized_json' END AS measurement,
       CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
       deployment_id
FROM model_usage_events
WHERE origin_key=$1 AND origin_request_id=$2
ORDER BY occurred_at DESC,request_id DESC LIMIT 101
"""

CALLBACK_TOOL_FAILURES = """
WITH calls AS (
""" + " UNION ALL ".join("(" + sql + ")" for sql in (
    CALLBACK_EVENTS, FAILED_CALLBACK_EVENTS, FAILED_WORKFLOW_CALLBACK_EVENTS
)) + """
)
SELECT source,goal_id,phase,recorded_at,sequence,family,outcome,error_code,
       started_offset_ms,duration_ms
FROM calls WHERE kind='tool' AND outcome IN ('failed','unknown','approval_required','unfinished')
ORDER BY recorded_at,source,goal_id,phase,sequence LIMIT 513
"""

# Recent, bounded chat-only sample; counts refer to callback observations,
# not unique incidents, provider dispatches, or an exhaustive failure history.
RECENT_CALLBACK_FAILURE_GROUPS = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id,request_id,updated_at,
           CASE WHEN status='uncertain' THEN failure_evidence->'execution_telemetry'
                ELSE response->'execution_telemetry' END AS telemetry
    FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '30 days'
      AND status IN ('completed','uncertain')
    ORDER BY updated_at DESC,owner_id,request_id LIMIT 1000
), failures AS (
    SELECT s.owner_id,s.request_id,s.updated_at,
           CASE WHEN e.event->>'family' IN ('prepare_mcp_action','describe_mcp_action','invoke_tool',
               'describe_tool','mcp_capability','computer_capability','artifact_capability',
               'operly_capability','persistent_capability','web_search','web_fetch','read_file',
               'write_file','edit_file','ls','glob','grep','task','eval')
               THEN e.event->>'family' ELSE 'other' END AS family,
           e.event->>'outcome' AS outcome,
           """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code
    FROM sampled s
    CROSS JOIN LATERAL generate_series(0,
       CASE WHEN jsonb_typeof(s.telemetry->'call_observations')='array'
            THEN least(jsonb_array_length(s.telemetry->'call_observations'),256)-1
            ELSE -1 END) AS i(idx)
    CROSS JOIN LATERAL (SELECT (s.telemetry->'call_observations')->i.idx AS event) AS e
    WHERE e.event->>'kind'='tool'
      AND e.event->>'outcome' IN ('failed','unknown','approval_required','unfinished')
)
SELECT family,outcome,error_code,count(*) AS observed_callbacks,
       count(DISTINCT (owner_id,request_id)) AS affected_requests,
       min(updated_at) AS first_receipt_at,max(updated_at) AS last_receipt_at
FROM failures GROUP BY family,outcome,error_code
ORDER BY observed_callbacks DESC,family,outcome,error_code LIMIT 101
"""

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
                 WHEN runtime_backend ~ '^namespace:[0-9a-f]{32}$' THEN 'namespace'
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

# Existing canary is a two-wake built-in arithmetic test, not general capability
# certification. Match the existing native canary status receipt contract.
CANARY_RECENT = """
WITH goals AS (
    SELECT goal_id,state,next_sequence,created_at,updated_at,blocked_reason
    FROM dz_native_canary_goals ORDER BY updated_at DESC,goal_id LIMIT 101
)
SELECT g.state,g.next_sequence,g.created_at,g.updated_at,
       g.blocked_reason IS NOT NULL AS has_blocked_reason,
       r.receipt_count,r.expected_receipts,r.latest_receipt_at,
       (g.state='completed' AND g.next_sequence=2 AND r.receipt_count=2
          AND r.expected_receipts=2 AND r.first_sequence=0 AND r.last_sequence=1)
           AS two_wake_receipt_contract_met
FROM goals g CROSS JOIN LATERAL (
    SELECT count(*) AS receipt_count,
           count(*) FILTER (WHERE tool_name='check_quadratic_gradient_step') AS expected_receipts,
           min(sequence) AS first_sequence,max(sequence) AS last_sequence,
           max(created_at) AS latest_receipt_at
    FROM dz_native_canary_receipts WHERE goal_id=g.goal_id
) r ORDER BY g.updated_at DESC,g.goal_id LIMIT 101
"""
GRAPH_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_execution_graphs
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
GRAPH_RECEIPTS = """
SELECT CASE WHEN kind IN ('tool','report') THEN kind ELSE 'other' END AS step_kind,
       count(*) AS step_records,count(DISTINCT goal_id) AS goals,max(executed_at) AS latest_receipt
FROM dz_execution_graph_steps WHERE executed_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""
MCP_GOAL_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_personal_mcp_goals
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain','paused_budget')
GROUP BY state ORDER BY state LIMIT 101
"""
MCP_WAKE_RECEIPTS = """
SELECT CASE WHEN status IN ('completed','success','failed','blocked','uncertain','cancelled','incomplete')
            THEN status ELSE 'other' END AS recorded_status,
       count(*) AS receipt_records,count(DISTINCT goal_id) AS goals,max(created_at) AS latest_receipt
FROM dz_personal_mcp_receipts WHERE created_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""

DELIVERY_REQUEST = """
SELECT request_id,created_at,updated_at AS ledger_finalized_at,client_received_at,
       extract(epoch FROM (client_received_at-created_at))::double precision*1000
           AS admission_to_ack_ms,
       extract(epoch FROM (client_received_at-updated_at))::double precision*1000
           AS last_ledger_update_to_ack_ms
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
DELIVERY_COVERAGE = """
SELECT count(*) AS stored_responses,
       count(client_received_at) AS client_acknowledgments,
       count(*) FILTER (WHERE client_received_at IS NULL) AS without_acknowledgment,
       round(percentile_cont(0.95) WITHIN GROUP
           (ORDER BY extract(epoch FROM (client_received_at-created_at))*1000))::bigint
           AS p95_admission_to_ack_ms
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '24 hours'
"""
# Each source retains only its latest durable state, not every state transition.
ACTIVITY_CHAT = """
SELECT updated_at AS observed_at,'chat_request' AS family,request_id,status AS state,
       created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,request_id LIMIT 101
"""
ACTIVITY_WORKFLOW = """
SELECT updated_at AS observed_at,'workflow' AS family,request_id,state,created_at,goal_id
FROM dz_native_workflows WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
ACTIVITY_INFERENCE = """
SELECT occurred_at AS observed_at,'inference' AS family,origin_request_id AS request_id,
       status AS state,occurred_at AS created_at,NULL::uuid AS goal_id
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
ORDER BY occurred_at DESC,request_id LIMIT 101
"""
ACTIVITY_DELIVERY = """
SELECT client_received_at AS observed_at,'client_ack' AS family,request_id,
       'acknowledged' AS state,created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE client_received_at>=now()-interval '24 hours'
ORDER BY client_received_at DESC,request_id LIMIT 101
"""
INCIDENT_WORKFLOWS = """
SELECT goal_id,request_id,state,next_sequence,created_at,updated_at,
       failure_report IS NOT NULL AS has_failure_report,
       blocked_reason IS NOT NULL AS has_blocked_reason
FROM dz_native_workflows
WHERE (state IN ('blocked','cancelled','uncertain') AND updated_at>=now()-interval '30 days')
OR (state='inflight' AND updated_at<now()-interval '20 minutes')
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
# Fixed default warning thresholds, not a statistical anomaly detector.
# Full aggregate denominators; never infer counts from the truncated feed.
ALERT_REQUESTS = """
SELECT count(*) FILTER (WHERE status='accepted' AND updated_at<now()-interval '20 minutes')
           AS stale_accepted,
       count(*) FILTER (WHERE status='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_first_party_chat_requests
"""
ALERT_INFERENCE = """
SELECT count(*) AS calls,count(*) FILTER (WHERE status<>'ok') AS non_ok,
       count(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '1 hour'
"""
ALERT_OUTBOX = """
SELECT count(*) FILTER (WHERE sent_at IS NULL AND created_at<now()-interval '20 minutes')
           AS old_pending,
       count(*) FILTER (WHERE sent_at IS NULL AND attempts>=20) AS retry_exhausted
FROM dz_event_outbox
"""
ALERT_WORKFLOWS = """
SELECT count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS stale_inflight,
       count(*) FILTER (WHERE state='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_native_workflows
"""


def alert_rules(sources):
    def count(source, key):
        report = sources.get(source, {})
        rows = report.get("rows", [])
        value = rows[0].get(key) if report.get("state")=="available" and rows else None
        return value if type(value) is int and value>=0 else None
    rules = (
        ("stale_chat", "requests", "stale_accepted", 1),
        ("uncertain_chat", "requests", "recent_uncertain", 1),
        ("stale_workflow", "workflows", "stale_inflight", 1),
        ("uncertain_workflow", "workflows", "recent_uncertain", 1),
        ("old_outbox", "outbox", "old_pending", 1),
        ("outbox_retry_exhausted", "outbox", "retry_exhausted", 1),
    )
    rows = []
    for rule,source,key,threshold in rules:
        value=count(source,key)
        rows.append({"rule":rule,"value":value,"threshold":threshold,
                     "status":"unknown" if value is None else "warning" if value>=threshold else "clear"})
    calls,failures=count("inference","calls"),count("inference","non_ok")
    rate=round(failures/calls*100,2) if calls and failures is not None else None
    status="unknown" if calls is None or failures is None else (
        "insufficient_sample" if calls<20 else "warning" if rate>=10 else "clear")
    rows.append({"rule":"inference_non_ok_percent","value":rate,"threshold":10,"status":status})
    return _safe(rows,100)

# Operator-provided finalized invoice summaries. The operator must establish that
# each provider total covers this ledger's account/scope and exact UTC period.
# No claim of a provider API/invoice fetch is made.
INVOICE_USAGE = """
SELECT count(*) AS recorded_calls,count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd
FROM model_usage_events
WHERE provider=$1 AND occurred_at >= $2 AND occurred_at < $3
"""


def invoice_inputs(raw):
    import json
    import re
    from datetime import date
    from decimal import Decimal
    if not raw or len(raw)>24000:
        return None
    rows=json.loads(raw)
    if not isinstance(rows,list) or not 1<=len(rows)<=6:
        raise ValueError("Invalid invoice summaries")
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"provider","period_start","period_end","amount_usd","scope_confirmed"}:
            raise ValueError("Invalid invoice summary")
        provider=row["provider"]
        if not isinstance(provider,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",provider):
            raise ValueError("Invalid provider")
        if row["scope_confirmed"] is not True:
            raise ValueError("Invoice scope not confirmed")
        start=date.fromisoformat(row["period_start"])
        end=date.fromisoformat(row["period_end"])
        if not 1<=(end-start).days<=366 or end>datetime.now(timezone.utc).date():
            raise ValueError("Invalid finalized period")
        amount=row["amount_usd"]
        if not isinstance(amount,str) or not re.fullmatch(r"[0-9]{1,12}([.][0-9]{1,8})?",amount):
            raise ValueError("Invalid USD total")
        if any(p==provider and start<e and end>s for p,s,e,_ in out):
            raise ValueError("Overlapping invoices")
        out.append((provider,start,end,Decimal(amount)))
    return out


async def invoice_report(connect):
    import os
    from datetime import time
    from decimal import Decimal
    try:
        inputs=invoice_inputs(os.getenv("DRAGONZPYDER_ADMIN_INVOICE_TOTALS_JSON",""))
    except (ValueError,TypeError,KeyError,OverflowError):
        return {"state":"unavailable","rows":[],"truncated":False}
    if inputs is None:
        return {"state":"unavailable","rows":[],"truncated":False}
    async def one(provider,start,end,amount):
        usage=await _read(connect,INVOICE_USAGE,provider,
            datetime.combine(start,time.min,tzinfo=timezone.utc),
            datetime.combine(end,time.min,tzinfo=timezone.utc),limit=1)
        row=usage["rows"][0] if usage["state"]=="available" and usage["rows"] else {}
        cost=row.get("reported_cost_usd")
        complete=(row.get("recorded_calls") is not None and
                  row["recorded_calls"]==row.get("calls_with_cost"))
        # Empty ledger means no recorded calls, not proof of zero spend.
        return {"provider":provider,"period_start":start.isoformat(),"period_end_exclusive":end.isoformat(),
                "operator_supplied_invoice_usd":str(amount),"recorded_cost_usd":cost,
                "recorded_calls":row.get("recorded_calls"),"calls_with_cost":row.get("calls_with_cost"),
                "ledger_cost_fields_complete":complete if row else None,
                "difference_usd":str(amount-Decimal(cost)) if cost is not None else None,
                "invoice_source":"operator_supplied_not_provider_verified",
                "usage_state":usage["state"]}
    # Bound connection fan-out and total read duration (at most six invoice periods).
    rows=[]
    for i in range(0,len(inputs),3):
        rows.extend(await asyncio.gather(*(one(*args) for args in inputs[i:i+3])))
    return _safe(rows,6)

# A denominator of persisted completed responses, not all incoming requests.
RECEIPT_INTEGRITY = """
WITH recent AS (
    SELECT response->'execution_telemetry' AS t
    FROM dz_first_party_chat_requests
    WHERE status='completed' AND created_at>=now()-interval '30 days'
)
SELECT count(*) AS stored_responses,
       count(*) FILTER (WHERE jsonb_typeof(t)='object') AS callback_receipts,
       count(*) FILTER (WHERE jsonb_typeof(t->'call_observations')='array') AS with_call_observations,
       count(*) FILTER (WHERE t->>'callback_observation_complete'='true') AS callback_complete_flag,
       count(*) FILTER (WHERE t->>'relationship_tracking_complete'='true') AS ancestry_complete_flag,
       count(*) FILTER (WHERE jsonb_typeof(t->'selection_events')='array') AS with_selection_field,
       count(*) FILTER (WHERE jsonb_typeof(t->'boundary_events')='array') AS with_boundary_field,
       count(*) FILTER (WHERE t->>'call_observations_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'call_observations_omitted' <> '0') AS with_omitted_calls,
       count(*) FILTER (WHERE t->>'selection_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'selection_events_omitted' <> '0') AS with_omitted_selections,
       count(*) FILTER (WHERE t->>'boundary_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'boundary_events_omitted' <> '0') AS with_omitted_boundaries
FROM recent
"""
VOICE_CORRELATION = """
SELECT count(*) AS recorded_audio_calls,
       count(origin_request_id) AS with_origin_request,
       count(origin_key) AS with_owner_origin_key,
       count(*) FILTER (WHERE operation='transcription') AS transcription_calls,
       count(*) FILTER (WHERE operation='speech') AS speech_calls,
       count(*) FILTER (WHERE status<>'ok') AS non_ok
FROM model_usage_events WHERE app_id='agent-voice'
AND occurred_at>=now()-interval '30 days'
"""

CLIENT_TIMINGS = """
SELECT request_id,client_received_at,
       CASE WHEN client_delivery_metrics->>'first_delta_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'first_delta_ms')::integer END AS first_content_ms,
       CASE WHEN client_delivery_metrics->>'applied_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'applied_ms')::integer END AS applied_ms,
       CASE WHEN client_delivery_metrics->>'visible_at_apply' IN ('true','false')
            THEN (client_delivery_metrics->>'visible_at_apply')::boolean END AS visible_at_apply
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
CLIENT_TIMING_COVERAGE = """
WITH recent AS (
    SELECT client_delivery_metrics AS m
    FROM dz_first_party_chat_requests WHERE status='completed'
      AND created_at>=now()-interval '24 hours'
), timings AS (
    SELECT CASE WHEN m->>'first_delta_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'first_delta_ms')::integer END AS first_content_ms,
           CASE WHEN m->>'applied_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'applied_ms')::integer END AS applied_ms,
           m->>'visible_at_apply'='true' AS visible
    FROM recent
)
SELECT count(*) AS stored_responses,count(first_content_ms) AS with_first_content,
       count(applied_ms) AS with_apply_timing,
       count(*) FILTER (WHERE applied_ms IS NOT NULL AND visible) AS visible_at_apply,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY first_content_ms))::bigint AS p95_first_content_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY applied_ms))::bigint AS p95_applied_ms
FROM timings
"""

# Independent cross-store correlation: use owner keys internally, never expose
# them. One sampled completed request is a denominator, not one model call.
ORIGIN_SAMPLE = """
SELECT owner_id,request_id,
       CASE WHEN response->'execution_telemetry'->>'model_started' ~ '^[0-9]{1,9}$'
       THEN (response->'execution_telemetry'->>'model_started')::integer END AS model_started
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '30 days'
ORDER BY created_at DESC,owner_id,request_id LIMIT 100
"""
ORIGIN_SAMPLE_USAGE = """
SELECT origin_key,count(*) AS recorded_calls,
       count(*) FILTER (WHERE operation='chat') AS chat_calls,
       count(*) FILTER (WHERE nullif(trace_id,'') IS NOT NULL) AS trace_id_calls
FROM model_usage_events WHERE origin_key=ANY($1::text[])
GROUP BY origin_key
"""
ORIGIN_BY_OPERATION = """
SELECT app_id,operation,count(*) AS recorded_calls,
       count(origin_request_id) AS with_request_id,
       count(origin_key) AS with_origin_key,
       count(nullif(trace_id,'')) AS with_trace_id,
       count(provider_cost_usd) AS with_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY app_id,operation ORDER BY recorded_calls DESC,app_id,operation LIMIT 101
"""


async def origin_integrity(application_db,usage_db):
    from agent_platform.inference_telemetry import origin_key
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    try:
        async with asyncio.timeout(8):
            async with application_db() as db:
                async with db.transaction(readonly=True):
                    sample=await db.fetch(ORIGIN_SAMPLE)
            if not sample:
                return _safe([{"sampled_completed_requests":0,
                    "with_any_metered_call":0,"with_observed_model_start":0,
                    "model_started_with_chat_meter":0,"model_started_without_chat_meter":0}],1)
            keys={origin_key(r["owner_id"],r["request_id"]):r["model_started"] for r in sample}
            async with usage_db() as db:
                async with db.transaction(readonly=True):
                    rows=await db.fetch(ORIGIN_SAMPLE_USAGE,list(keys))
            matched={r["origin_key"]:r for r in rows}
            started={key for key,count in keys.items() if count is not None and count>0}
            return _safe([{"sampled_completed_requests":len(keys),
                "with_any_metered_call":len(matched),
                "with_observed_model_start":len(started),
                "model_started_with_chat_meter":sum(key in matched and matched[key]["chat_calls"]>0 for key in started),
                "model_started_without_chat_meter":sum(key not in matched or matched[key]["chat_calls"]==0 for key in started)}],1)
    except Exception:
        return unavailable

# Monthly longitudinal evidence for pseudonymous selected connections. This
# samples retained bounded receipts, including uncertainty and failure.
MCP_CONNECTION_HISTORY = """
WITH receipts AS (
    SELECT response->'execution_telemetry' AS t,updated_at AS at
    FROM dz_first_party_chat_requests WHERE status='completed'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at
    FROM dz_first_party_chat_requests WHERE status='uncertain'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT report->'execution_telemetry',created_at FROM dz_native_workflow_phases
    WHERE created_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at FROM dz_native_workflows
    WHERE updated_at>=now()-interval '30 days' AND state IN ('blocked','uncertain','cancelled')
    AND failure_evidence->>'phase'=next_sequence::text
), events AS (
    SELECT at,e.event FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.t->'boundary_events')='array' THEN r.t->'boundary_events'
             ELSE '[]'::jsonb END) AS e(event)
    WHERE e.event->>'stage' IN ('mcp_describe','mcp_invoke')
    AND e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
    AND e.event->>'outcome' IN ('returned','failed','denied','cancelled','unknown','unconfirmed')
), timings AS (
    SELECT at,event->>'connection_key' AS connection_key,event->>'stage' AS stage,
           event->>'outcome' AS outcome,
           CASE WHEN event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
                THEN (event->>'duration_ms')::double precision END AS duration_ms
    FROM events
)
SELECT left(connection_key,20) AS connection_reference,stage,
       count(*) AS observed_operations,
       count(*) FILTER (WHERE outcome='returned') AS returned,
       count(*) FILTER (WHERE outcome='failed') AS failed,
       count(*) FILTER (WHERE outcome='denied') AS denied,
       count(*) FILTER (WHERE outcome NOT IN ('returned','failed','denied')) AS other_outcomes,
       count(duration_ms) AS timed_operations,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms))::bigint AS p95_ms,
       min(at) AS first_seen,max(at) AS last_seen
FROM timings GROUP BY connection_key,stage
ORDER BY observed_operations DESC,connection_reference,stage LIMIT 101
"""

# Full keys are internal only for provider matching. Public history continues
# to expose only the existing shortened pseudonymous connection reference.
MCP_CONNECTION_HISTORY_INTERNAL = MCP_CONNECTION_HISTORY.replace(
    "left(connection_key,20) AS connection_reference",
    "connection_key AS connection_reference"
)

TRACE_EXPORT_SAMPLE = """
SELECT trace_id,max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
AND occurred_at<now()-interval '15 minutes'
AND trace_id ~ '^[0-9a-f]{32}$'
AND trace_id<>replace(request_id::text,'-','')
GROUP BY trace_id ORDER BY latest_event DESC,trace_id LIMIT 5
"""


async def trace_readback(usage_db):
    import os
    import httpx
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    host=os.getenv("DRAGONZPYDER_LANGFUSE_HOST","").rstrip("/")
    public=os.getenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY","")
    secret=os.getenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY","")
    # Fixed allowlist; never send exporter credentials to an arbitrary host.
    if host not in {"https://cloud.langfuse.com","https://us.cloud.langfuse.com",
                    "https://jp.cloud.langfuse.com","https://hipaa.cloud.langfuse.com"} or not public or not secret:
        return unavailable
    sample=await _read(usage_db,TRACE_EXPORT_SAMPLE,limit=5)
    if sample["state"]!="available":
        return unavailable
    try:
        async with asyncio.timeout(6):
            async with httpx.AsyncClient(timeout=4,follow_redirects=False,trust_env=False) as http:
                async def check(row):
                    try:
                        r=await http.get(host+"/api/public/v2/observations",
                            params={"traceId":row["trace_id"],"fields":"core","limit":1},
                            auth=(public,secret))
                        if r.status_code!=200:
                            return "unknown"
                        data=r.json().get("data")
                        if not isinstance(data,list):
                            return "unknown"
                        if not data:
                            return "not_found"
                        if any(isinstance(x,dict) and x.get("traceId")==row["trace_id"] for x in data):
                            return "found"
                        return "unknown"
                    except Exception:
                        return "unknown"
                states=await asyncio.gather(*(check(row) for row in sample["rows"]))
        return _safe([{"sampled_traces":len(states),"found":states.count("found"),
                       "not_found":states.count("not_found"),"unknown":states.count("unknown")}],1)
    except Exception:
        return unavailable


VOICE_PLAYBACK_COVERAGE = """
SELECT count(*) AS attempted_segments,count(playback_ended_at) AS client_reported_ended,
       count(*) FILTER (WHERE playback_ended_at IS NULL) AS without_playback_receipt
FROM dz_openrouter_voice_speech WHERE created_at>=now()-interval '24 hours'
"""

CLIENT_ACTIVITY_DAILY = """
SELECT day::text AS day,surface,event,sum(event_count)::bigint AS reported_events,
       count(DISTINCT owner_id) AS reporting_owners,
       count(*) FILTER (WHERE event_count=1000) AS capped_owner_days
FROM dz_client_daily_activity
WHERE day>=((now() AT TIME ZONE 'UTC')::date-29)
GROUP BY day,surface,event ORDER BY day DESC,surface,event LIMIT 241
"""

# Append-only callback journal is independent of completion receipts.
JOURNAL_EVENTS = """
SELECT j.attempt_id,j.goal_id,j.phase,j.ordinal,j.event,j.kind,j.family,
       j.offset_ms,j.duration_ms,j.outcome,j.omitted,j.recorded_at,
       CASE WHEN to_jsonb(j)->>'deployed_sha' ~ '^[0-9a-f]{40}$'
            THEN to_jsonb(j)->>'deployed_sha' END AS deployed_sha,
       CASE WHEN to_jsonb(j)->>'deployment_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            THEN (to_jsonb(j)->>'deployment_id')::uuid END AS deployment_id
FROM dz_execution_journal j
JOIN dz_first_party_chat_requests r ON r.owner_id=j.owner_id AND r.request_id=j.request_id
WHERE j.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
ORDER BY j.recorded_at,j.attempt_id,j.ordinal LIMIT 1025
"""
JOURNAL_ATTENTION = """
WITH attempts AS (
    SELECT attempt_id,request_id,goal_id,phase,min(recorded_at) AS first_record,
           max(recorded_at) AS latest_record,
           bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal
    WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id,request_id,goal_id,phase
)
SELECT * FROM attempts WHERE NOT has_end AND latest_record<now()-interval '2 minutes'
ORDER BY latest_record DESC,attempt_id LIMIT 101
"""
JOURNAL_COVERAGE = """
WITH attempts AS (
    SELECT attempt_id,bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           max(recorded_at) AS latest_record,
           count(*) FILTER (WHERE event='writer_checkpoint') AS checkpoints,
           max(ordinal-1000) FILTER (WHERE event='writer_checkpoint') AS highest_checkpoint,
           max(omitted) AS max_reported_omissions,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id
)
SELECT count(*) AS observed_attempts,count(*) FILTER (WHERE has_start) AS with_start,
       count(*) FILTER (WHERE has_end) AS with_end,
       count(*) FILTER (WHERE NOT has_end AND latest_record<now()-interval '2 minutes') AS stale_without_end,
       count(*) FILTER (WHERE checkpoints<highest_checkpoint) AS with_checkpoint_gaps,
       count(*) FILTER (WHERE max_reported_omissions>0) AS with_reported_omissions,
       sum(callback_starts)::bigint AS callback_starts,
       sum(callback_finishes)::bigint AS callback_finishes
FROM attempts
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


async def evidence(ledger, view, request_id=None, *, filters=None, request=None):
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
        if filters is None:
            result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        else:
            start,end,conversation,offset = filters
            report = await _read(_conversation_db,FILTERED_RECENT,start,end,conversation,offset)
            result["sources"]["requests"] = report
            result["pagination"] = {"offset":offset,"next_offset":offset+100 if report["truncated"] and offset<100000 else None,
                                    "start":start.date().isoformat(),"end":(end-timedelta(days=1)).date().isoformat(),
                                    "conversation_id":str(conversation) if conversation else None}
        result["note"] = ("Up to 100 persisted requests per page; not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "conversation":
        if filters is None:raise ValueError("Conversation UUID required")
        conversation,cutoff,offset=filters
        report=await _read(_conversation_db,CONVERSATION_REQUESTS,conversation,cutoff,offset)
        result["sources"]["requests"]=report
        result["conversation_id"]=str(conversation)
        result["pagination"]={"offset":offset,"snapshot":cutoff.isoformat(),
            "next_offset":offset+100 if report["state"]=="available" and report["truncated"] and offset<100000 else None}
        result["note"]=("Exact conversation request inventory across retained history; no inference. "
            "Read each request by its UUID for detailed diagnostics. The cutoff excludes later creations; "
            "updates and retention may change between reads. Missing sources are unknown.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events", "browser_delivery",
                     "tool_selection", "failed_chat_tool_selection", "failed_workflow_tool_selection",
                     "subsystem_boundaries", "failed_chat_boundaries", "failed_workflow_boundaries", "browser_client_timings", "durable_execution_journal")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, DELIVERY_REQUEST, request_id, limit=20),
                _read(_conversation_db, SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, CLIENT_TIMINGS,request_id,limit=20),
                _read(_conversation_db, JOURNAL_EVENTS,request_id,limit=1024))
            result["sources"].update(zip(names, reports))
            diagnostic_names = ("tool_failure_details","context_attribution","retry_history",
                                "deployed_revisions","termination_details","diagnostic_coverage","callback_tool_failures")
            diagnostic_reports = await asyncio.gather(*(
                _read(_conversation_db,sql,request_id,limit=limit) for sql,limit in (
                    (TOOL_FAILURE_DETAILS,256),(CONTEXT_ATTRIBUTION,256),(RETRY_HISTORY,256),
                    (DEPLOYED_REVISIONS,256),(TERMINATION_DETAILS,256),(DIAGNOSTIC_COVERAGE,1),(CALLBACK_TOOL_FAILURES,512))))
            result["sources"].update(zip(diagnostic_names,diagnostic_reports))
            result["sources"]["gateway_context_sizes"]={"state":"unavailable","rows":[],"truncated":False}
            try:
                key = await _origin_key(_conversation_db, request_id)
                if key:
                    result["sources"]["gateway_context_sizes"] = await _read(
                        usage_db,GATEWAY_CONTEXT_SIZES,key,request_id)
                    async with asyncio.timeout(5):
                        result["inference"] = await ledger.observations(origin_key=key,request_id=request_id,limit=100)
                else:
                    result["inference"] = None
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them. "
                              "Selection counts describe the harness boundary, not verified provider acceptance. "
                              "Callback ancestry links only within each collector, not a complete distributed trace. "
                              "Termination codes are allowlisted observations, not inferred root causes; callback token totals are not per-source attribution or billing. Detailed diagnostics depend on producer receipt coverage; missing fields are unknown. Gateway context sizes partition normalized JSON bytes, not tokenizer counts or exact outbound provider wire bytes. User/assistant roles may include history. "
                              "Journal records are best-effort writer commits, not dispatch or external-effect receipts; "
                              "the most recent batch can be lost on a crash. Journal deployment identity is recorded by the process that observed the execution; missing identity is unknown.")
        else:
            # An absent or inaccessible application ledger must not hide
            # whether the gateway independently observed the origin UUID.
            # Return aggregate metadata only: no owner, trace or call IDs.
            if requests["state"] != "available":
                reason = "Application request lookup unavailable"
            elif not requests["rows"]:
                reason = "No persisted application request matched"
            else:
                reason = "Multiple persisted application requests matched"
            result["sources"]["uncorrelated_gateway_coverage"] = await _read(
                usage_db, """SELECT count(*) AS recorded_calls,
                    count(nullif(trace_id,'')) AS with_trace_id,
                    min(occurred_at) AS first_observed_at,
                    max(occurred_at) AS last_observed_at
                    FROM model_usage_events WHERE origin_request_id=$1""",
                request_id, limit=1)
            result["note"] = (reason + ". Gateway counts are independent evidence only; "
                              "owner-scoped call details remain withheld until exactly one "
                              "persisted application request is resolved.")
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["sources"]["managed_mcp_connection_history"]=await _read(_conversation_db,MCP_CONNECTION_HISTORY)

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
    elif view == "analytics":
        from admin_metrics import TOKEN_TOTALS,TOKEN_DAILY,attributed_tokens
        names=("retained_token_totals","daily_token_usage","engagement","daily_activity","attributed_daily_tokens")
        reports=await asyncio.gather(_read(usage_db,TOKEN_TOTALS,limit=1),_read(usage_db,TOKEN_DAILY,limit=90),
            _read(_conversation_db,PRODUCT_ACTIVITY,limit=1),_read(_conversation_db,PRODUCT_DAILY,limit=30),
            attributed_tokens(_conversation_db,usage_db))
        result["sources"].update(zip(names,reports))
        result["note"]=("UTC calendar days. Cumulative totals cover retained model usage records, not necessarily all historical consumption. "
            "Missing tokens are unknown, not zero. Daily average is known tokens per distinct owner of matched recent first-party chat origins; "
            "not a platform-wide average or a count of registered accounts. Scheduled and unlinked usage is not included in that average.")
    elif view == "errors":
        from admin_metrics import MODEL_ERRORS
        from admin_records import HTTP_ERRORS,HTTP_ERROR_GROUPS
        names=("recent_http_errors","http_error_groups","recent_model_failures","requests_needing_attention","workflow_attention","tool_failure_summary","client_daily_activity","stale_journal_attempts","recent_callback_failure_groups")
        reports=await asyncio.gather(_read(_conversation_db,HTTP_ERRORS),_read(_conversation_db,HTTP_ERROR_GROUPS),
            _read(usage_db,MODEL_ERRORS),_read(_conversation_db,REQUEST_ATTENTION),
            _read(_conversation_db,INCIDENT_WORKFLOWS),_read(_conversation_db,TOOL_SUMMARY),
            _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240),_read(_conversation_db,JOURNAL_ATTENTION),
            _read(_conversation_db,RECENT_CALLBACK_FAILURE_GROUPS))
        result["sources"].update(zip(names,reports))
        result["note"]=("Separate bounded sources for recent HTTP, model, request, workflow and tool failures. "
            "They can overlap; do not sum them into a unique incident count. HTTP history begins with journal deployment; "
            "handled logical failures may not have HTTP error status. Callback failure groups sample at most 1,000 recent chat receipts and 256 callbacks per receipt; workflow phases are excluded. Missing records do not establish success.")
    elif view == "mcp":
        from admin_metrics import mcp_inventory,mcp_accounts,mcp_observed_providers
        registry,connections,internal_history=await asyncio.gather(mcp_inventory(),
            mcp_accounts(request) if request is not None else asyncio.sleep(0,result={"state":"unavailable","rows":[],"truncated":False}),
            _read(_conversation_db,MCP_CONNECTION_HISTORY_INTERNAL))
        provider_operations=await mcp_observed_providers(request,internal_history,registry)
        history={**internal_history,"rows":[{**r,"connection_reference":r["connection_reference"][:20]}
                                            for r in internal_history["rows"]]}
        result["sources"].update({"reviewed_provider_catalog":registry,"connection_counts":connections,
            "recent_connection_operations":history,"observed_provider_operations":provider_operations})
        result["note"]=("Reviewed registry capabilities are not a live remote tool list or proof of account authorization. "
            "Connection state is persisted; an expired access token may be refreshable. Counts are grouped by provider and state; "
            "owners can appear in several groups. History is pseudonymous and bounded. Provider aggregates match retained describe/invoke observations to the current reviewed catalog and sampled connection inventory; describe may use a cache. Unmatched or omitted groups are unknown, not zero. No account secrets are returned.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["sources"]["client_daily_activity"]=await _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240)
        result["note"] = ("Client activity is authenticated, capped and best-effort; navigation counts are requests to open a conversation, not confirmed visits. Client error reports have no payload. UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups, workflow_attention = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS),
            _read(_conversation_db, INCIDENT_WORKFLOWS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups, "workflow_attention": workflow_attention}
        result["sources"]["stale_journal_attempts"] = await _read(_conversation_db, JOURNAL_ATTENTION)
        result["note"] = ("Journal attempts without a recent checkpoint or end marker require investigation, not automatic replay. "
                          "Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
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
    elif view == "capabilities":
        names = ("native_two_wake_canary", "execution_graph_states", "execution_graph_receipts",
                 "scheduled_mcp_goal_states", "scheduled_mcp_receipts")
        queries = (CANARY_RECENT, GRAPH_STATES, GRAPH_RECEIPTS, MCP_GOAL_STATES, MCP_WAKE_RECEIPTS)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("Historical persisted capability evidence only. The native canary contract checks two "
                          "stored arithmetic wake receipts and completion state, not live service availability or "
                          "receipt payload integrity. No canary is dispatched here. Graph/MCP receipt counts "
                          "are not general success rates. Empty history means no matching records, not a failed or passed test.")
    elif view == "live":
        names=("chat_activity","workflow_activity","inference_activity","client_receipts")
        reports=await asyncio.gather(_read(_conversation_db, ACTIVITY_CHAT),
            _read(_conversation_db, ACTIVITY_WORKFLOW), _read(usage_db, ACTIVITY_INFERENCE),
            _read(_conversation_db, ACTIVITY_DELIVERY))
        result["sources"].update(zip(names,reports))
        combined=sorted((row for report in reports for row in report["rows"]),
                        key=lambda row:row["observed_at"],reverse=True)
        result["sources"]["combined_recent_activity"]=_safe(combined,100)
        result["sources"]["combined_recent_activity"]["truncated"] |= any(r["truncated"] for r in reports)
        if not any(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["state"]="unavailable"
        if not all(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["partial_sources"]=True
        result["note"]=("24-hour polling view from persisted state and inference rows, not a lossless event bus. "
                        "Repeated state transitions can be overwritten. Per-source errors and truncation remain visible.")
    elif view == "delivery":
        a,b,voice=await asyncio.gather(_read(_conversation_db,DELIVERY_COVERAGE,limit=1),
            _read(_conversation_db,CLIENT_TIMING_COVERAGE,limit=1),
            _read(_conversation_db,VOICE_PLAYBACK_COVERAGE,limit=1))
        result["sources"]={"client_acknowledgments_24h":a,"browser_reported_timings_24h":b,
                           "voice_playback_receipts_24h":voice}
        result["note"]=( "First authenticated browser or Android acknowledgment after applying a completed native response. "
                        "Older, disconnected, voice-only or uninstrumented clients may not acknowledge. "
                         "Client timings are unverified elapsed measurements from the browser, not server spans. "
                        "Admission-to-ack includes execution and transport; first content is not provider TTFT or proof of human reading. "
                        "Missing acknowledgment is not proof of failed delivery.")
    elif view == "alerts":
        names=("requests","workflows","inference","outbox")
        reports=await asyncio.gather(_read(_conversation_db,ALERT_REQUESTS,limit=1),
            _read(_conversation_db,ALERT_WORKFLOWS,limit=1),_read(usage_db,ALERT_INFERENCE,limit=1),
            _read(_conversation_db,ALERT_OUTBOX,limit=1))
        result["sources"].update(zip(names,reports))
        result["sources"]["evaluated_rules"]=alert_rules(result["sources"])
        result["note"]=("Fixed initial attention thresholds: 20-minute stale records, uncertain records in the last hour, "
                        "outbox retries and at least 20 inference calls with 10% non-ok. "
                        "Warnings need investigation; they are not confirmed incidents. Unknown sources never clear a rule.")
    elif view == "invoices":
        result["sources"]["invoice_comparison"]=await invoice_report(usage_db)
        result["note"]=("Finalized USD provider invoice totals supplied by an operator via configuration, "
                        "not fetched or verified with the billing provider. Account scope must match the usage ledger. "
                        "Difference can reflect taxes, credits, unmetered usage, pricing changes or missing records. "
                        "No input means unavailable; no invoice total or zero spending is inferred. "
                        "Railway infrastructure invoices and other non-inference expenses are not covered.")
    elif view == "coverage":
        coverage, failures, receipts, voice, operations, origins, traces = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
            _read(usage_db, FAILURES),_read(_conversation_db, RECEIPT_INTEGRITY,limit=1),
            _read(usage_db, VOICE_CORRELATION,limit=1),_read(usage_db,ORIGIN_BY_OPERATION),
            origin_integrity(_conversation_db,usage_db),trace_readback(usage_db))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures,
                             "completed_request_receipt_integrity":receipts,"voice_origin_coverage":voice,
                             "origin_coverage_by_operation":operations,"owner_correlated_request_sample":origins,
                             "langfuse_trace_readback_sample":traces}
        result["sources"]["durable_journal_coverage"] = await _read(_conversation_db,JOURNAL_COVERAGE,limit=1)
        from observability import export_health
        result["sources"]["local_export_counters"]=_safe([export_health()],1)
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100. "
                          "Receipt-field coverage describes stored responses; flags reflect the collector’s local observations, "
                          "not proof that all operations were captured. Voice counts cover ledgered provider calls only. "
                          "Latest 100 completed request sample is independently matched to owner-derived usage origins. "
                          "A model callback without a chat meter may be rejected before dispatch or unmetered; "
                          "counts are not a billing discrepancy or proof of missing charges. "
                          "Langfuse readback samples up to five ledger traces aged at least 15 minutes; not found is "
                          "an investigation signal, not proof of loss, and found does not prove every span arrived. "
                          "Exporter counters are process-local; ended minus attempted includes queue backlog and loss.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
 THEN e.event->>'resource_id' END AS resource_id,
       e.event->>'stage' AS stage,e.event->>'outcome' AS outcome,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'result_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'result_count')::integer END AS result_count,
       CASE WHEN e.event->>'score_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'score_count')::integer END AS score_count,
       CASE WHEN e.event->>'mean_backend_score' ~ '^-?[0-9]{1,7}([.][0-9]{1,6})?$'
            THEN (e.event->>'mean_backend_score')::double precision END AS mean_backend_score,
       CASE WHEN e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
            THEN left(e.event->>'connection_key',20) END AS connection_reference
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'boundary_events')='array'
         THEN r.telemetry->'boundary_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'stage' IN ('model_escalation','model_provider_fallback','model_provider_retry',
    'memory_retrieval','mcp_describe','mcp_invoke','mcp_discovery','computer_admission',
    'computer_allocate','computer_execute','computer_cleanup','computer_warm_claim',
    'memory_context_exposure','semantic_memory_retrieval','tool_dispatch','research_search','research_source_read',
    'research_evidence_persist','research_answer_review_persist','graph_node','retrieval')
AND e.event->>'outcome' IN ('attempted','returned','failed','cancelled','denied','unknown',
    'retained','confirmed','unconfirmed')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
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
FAILED_SELECTION_EVENTS = FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_BOUNDARY_EVENTS = FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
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
FAILED_WORKFLOW_SELECTION_EVENTS = WORKFLOW_FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_WORKFLOW_BOUNDARY_EVENTS = WORKFLOW_FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
# Additive producer contract: optional typed diagnostics on the existing
# execution_telemetry receipt. Do not read arbitrary JSON or raw provider text.
# Missing producer fields mean no recorded evidence, not an absence of failure.
_DIAGNOSTIC_RECEIPTS = "WITH combined AS (" + " UNION ALL ".join(
    "(" + prefix + " SELECT * FROM receipts)" for prefix in
    (RECEIPTS, FAILURE_RECEIPTS, WORKFLOW_FAILURE_RECEIPTS)
) + ") "

def _diagnostic_query(field, columns, limit=257):
    """Only fixed internal field names, SQL expressions and limits are used."""
    return _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
""" + columns + """
FROM combined r
CROSS JOIN LATERAL generate_series(0,
    CASE WHEN jsonb_typeof(r.telemetry->'""" + field + """')='array'
         THEN least(jsonb_array_length(r.telemetry->'""" + field + """'),257)-1
         ELSE -1 END) AS i(idx)
CROSS JOIN LATERAL (SELECT (r.telemetry->'""" + field + """')->i.idx AS event,
                          i.idx+1 AS ordinal) AS e
WHERE jsonb_typeof(e.event)='object'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,e.ordinal LIMIT """ + str(limit)

# All strings below are reviewed enums or fixed-format opaque identifiers.
# Unknown codes never leave the evidence API verbatim.
_DIAGNOSTIC_CODES = (
    "'timeout','deadline_exceeded','rate_limited','invalid_arguments','permission_denied',"
    "'authorization_required','approval_required','provider_rejected','provider_unavailable',"
    "'connection_required','not_found','transport_error','effect_unconfirmed','context_limit',"
    "'output_limit','cancelled','retry_exhausted','resource_exhausted','policy_denied',"
    "'computer_operation_unconfirmed','missing_receipt','internal_error','other',"
    + CALLBACK_ERROR_CODES
)
def _enum(key, allowed, alias):
    return ("CASE WHEN e.event->>'"+key+"' IN ("+allowed+") THEN e.event->>'"+key+
            "' WHEN e.event->>'"+key+"' IS NOT NULL THEN 'other' END AS "+alias)

def _number(key, alias=None):
    return ("CASE WHEN jsonb_typeof(e.event->'"+key+"')='number' AND e.event->>'"+key+
            "' ~ '^[0-9]{1,12}$' THEN (e.event->>'"+key+"')::bigint END AS "+(alias or key))

def _identifier(key, pattern, alias=None):
    return ("CASE WHEN e.event->>'"+key+"' ~ '"+pattern+"' THEN e.event->>'"+key+
            "' END AS "+(alias or key))

_SEQUENCE = _number("sequence")
_EFFECT = _enum("effect_certainty","'not_dispatched','confirmed','unconfirmed','not_applicable','unknown'","effect_certainty")
_REASON = _enum("reason_code",_DIAGNOSTIC_CODES,"reason_code")
TOOL_FAILURE_DETAILS = _diagnostic_query("tool_failure_details", ",\n".join((
    _SEQUENCE, _number("call_sequence"),
    _enum("stage","'admission','dispatch','provider','execution','verification','persistence','cleanup'","stage"),
    _REASON, _EFFECT,
    "CASE WHEN e.event->>'http_status' ~ '^[1-5][0-9]{2}$' THEN (e.event->>'http_status')::integer END AS http_status",
    _enum("tool_family","'native','mcp','computer','surface','workflow','inference','other'","tool_family"),
)))
CONTEXT_ATTRIBUTION = _diagnostic_query("context_attribution", ",\n".join((
    _SEQUENCE, _number("model_call_sequence"),
    _enum("component","'system','developer','current_request','history','summary','memory','tool_definitions','tool_results','attachments','multimodal','overhead','other'","component"),
    _number("bytes"), _number("tokens"), _number("context_limit"), _number("reserved_output_tokens"),
    _enum("measurement","'exact','estimated','unavailable'","measurement"),
)))
RETRY_HISTORY = _diagnostic_query("retry_history", ",\n".join((
    _SEQUENCE, _identifier("operation_id","^[0-9a-f]{32}$"), _number("attempt"),
    _number("parent_attempt"), _number("backoff_ms"), _number("offset_ms"),
    _enum("kind","'retry','fallback','continuation','reconciliation'","kind"),
    _enum("outcome","'attempted','returned','failed','cancelled','denied','unconfirmed','exhausted'","outcome"),
    _REASON, _EFFECT,
)))
DEPLOYED_REVISIONS = _diagnostic_query("deployed_revisions", ",\n".join((
    _SEQUENCE, _enum("service","'api','web','worker','runner','android','other'","service"),
    _identifier("commit_sha","^[0-9a-f]{40}$"),
    _identifier("image_digest","^sha256:[0-9a-f]{64}$"),
    _identifier("deployment_id","^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
    _enum("environment","'production','staging','development'","environment"),
)))
TERMINATION_DETAILS = _diagnostic_query("termination_details", ",\n".join((
    _SEQUENCE, _REASON,
    _enum("source","'harness','provider','policy','user','worker','scheduler','recovery'","stop_source"),
    _enum("phase","'admission','inference','tool_execution','verification','persistence','cleanup'","stop_phase"),
    _enum("limit","'model_calls','tool_calls','recursion','deadline_ms','context_tokens','output_tokens'","limit_kind"),
    _number("consumed"), _number("configured"), _number("outstanding_calls"), _EFFECT,
)))
# Expose receipt coverage explicitly even when producers are not yet emitting.
DIAGNOSTIC_COVERAGE = _DIAGNOSTIC_RECEIPTS + """
SELECT count(*) AS retained_receipts,
""" + ",\n".join(
    "count(*) FILTER (WHERE jsonb_typeof(telemetry->'"+field+"')='array') AS with_"+field+
    ",count(*) FILTER (WHERE CASE WHEN jsonb_typeof(telemetry->'"+field+"')='array' "
    "THEN jsonb_array_length(telemetry->'"+field+"')>256 ELSE false END) AS capped_"+field
    for field in ("tool_failure_details","context_attribution","retry_history","deployed_revisions","termination_details")
) + " FROM combined"

# Query only the already retained callback observations. A reported failure
# does not establish dispatch or effect certainty; old or unclassified codes
# stay null. Reuse the owner/phase fences of the existing callback queries.
# Numeric gateway attribution uses the existing owner-derived origin key and
# gateway invocation identity. No payload escrow decryption, guessed tokenizer
# split, or association based merely on time/model similarity.
GATEWAY_CONTEXT_SIZES = """
SELECT request_id AS model_call_id,occurred_at,workflow_phase,agent_role,requested_model,
       status,input_tokens AS provider_input_tokens,output_tokens AS provider_output_tokens,
       context_request_bytes AS normalized_request_bytes,
       context_instruction_bytes AS instruction_message_bytes,
       context_user_bytes AS user_role_message_bytes,
       context_assistant_bytes AS assistant_role_message_bytes,
       context_tool_result_bytes AS tool_result_message_bytes,
       context_other_message_bytes AS other_message_bytes,
       context_schema_bytes AS tool_definition_array_bytes,
       context_overhead_bytes AS envelope_other_bytes,
       context_reserved_output_tokens AS reserved_output_tokens,
       CASE WHEN context_request_bytes IS NOT NULL THEN 'gateway_normalized_json' END AS measurement,
       CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
       deployment_id
FROM model_usage_events
WHERE origin_key=$1 AND origin_request_id=$2
ORDER BY occurred_at DESC,request_id DESC LIMIT 101
"""

CALLBACK_TOOL_FAILURES = """
WITH calls AS (
""" + " UNION ALL ".join("(" + sql + ")" for sql in (
    CALLBACK_EVENTS, FAILED_CALLBACK_EVENTS, FAILED_WORKFLOW_CALLBACK_EVENTS
)) + """
)
SELECT source,goal_id,phase,recorded_at,sequence,family,outcome,error_code,
       started_offset_ms,duration_ms
FROM calls WHERE kind='tool' AND outcome IN ('failed','unknown','approval_required','unfinished')
ORDER BY recorded_at,source,goal_id,phase,sequence LIMIT 513
"""

# Recent, bounded chat-only sample; counts refer to callback observations,
# not unique incidents, provider dispatches, or an exhaustive failure history.
RECENT_CALLBACK_FAILURE_GROUPS = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id,request_id,updated_at,
           CASE WHEN status='uncertain' THEN failure_evidence->'execution_telemetry'
                ELSE response->'execution_telemetry' END AS telemetry
    FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '30 days'
      AND status IN ('completed','uncertain')
    ORDER BY updated_at DESC,owner_id,request_id LIMIT 1000
), failures AS (
    SELECT s.owner_id,s.request_id,s.updated_at,
           CASE WHEN e.event->>'family' IN ('prepare_mcp_action','describe_mcp_action','invoke_tool',
               'describe_tool','mcp_capability','computer_capability','artifact_capability',
               'operly_capability','persistent_capability','web_search','web_fetch','read_file',
               'write_file','edit_file','ls','glob','grep','task','eval')
               THEN e.event->>'family' ELSE 'other' END AS family,
           e.event->>'outcome' AS outcome,
           """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code
    FROM sampled s
    CROSS JOIN LATERAL generate_series(0,
       CASE WHEN jsonb_typeof(s.telemetry->'call_observations')='array'
            THEN least(jsonb_array_length(s.telemetry->'call_observations'),256)-1
            ELSE -1 END) AS i(idx)
    CROSS JOIN LATERAL (SELECT (s.telemetry->'call_observations')->i.idx AS event) AS e
    WHERE e.event->>'kind'='tool'
      AND e.event->>'outcome' IN ('failed','unknown','approval_required','unfinished')
)
SELECT family,outcome,error_code,count(*) AS observed_callbacks,
       count(DISTINCT (owner_id,request_id)) AS affected_requests,
       min(updated_at) AS first_receipt_at,max(updated_at) AS last_receipt_at
FROM failures GROUP BY family,outcome,error_code
ORDER BY observed_callbacks DESC,family,outcome,error_code LIMIT 101
"""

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
                 WHEN runtime_backend ~ '^namespace:[0-9a-f]{32}$' THEN 'namespace'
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

# Existing canary is a two-wake built-in arithmetic test, not general capability
# certification. Match the existing native canary status receipt contract.
CANARY_RECENT = """
WITH goals AS (
    SELECT goal_id,state,next_sequence,created_at,updated_at,blocked_reason
    FROM dz_native_canary_goals ORDER BY updated_at DESC,goal_id LIMIT 101
)
SELECT g.state,g.next_sequence,g.created_at,g.updated_at,
       g.blocked_reason IS NOT NULL AS has_blocked_reason,
       r.receipt_count,r.expected_receipts,r.latest_receipt_at,
       (g.state='completed' AND g.next_sequence=2 AND r.receipt_count=2
          AND r.expected_receipts=2 AND r.first_sequence=0 AND r.last_sequence=1)
           AS two_wake_receipt_contract_met
FROM goals g CROSS JOIN LATERAL (
    SELECT count(*) AS receipt_count,
           count(*) FILTER (WHERE tool_name='check_quadratic_gradient_step') AS expected_receipts,
           min(sequence) AS first_sequence,max(sequence) AS last_sequence,
           max(created_at) AS latest_receipt_at
    FROM dz_native_canary_receipts WHERE goal_id=g.goal_id
) r ORDER BY g.updated_at DESC,g.goal_id LIMIT 101
"""
GRAPH_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_execution_graphs
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
GRAPH_RECEIPTS = """
SELECT CASE WHEN kind IN ('tool','report') THEN kind ELSE 'other' END AS step_kind,
       count(*) AS step_records,count(DISTINCT goal_id) AS goals,max(executed_at) AS latest_receipt
FROM dz_execution_graph_steps WHERE executed_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""
MCP_GOAL_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_personal_mcp_goals
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain','paused_budget')
GROUP BY state ORDER BY state LIMIT 101
"""
MCP_WAKE_RECEIPTS = """
SELECT CASE WHEN status IN ('completed','success','failed','blocked','uncertain','cancelled','incomplete')
            THEN status ELSE 'other' END AS recorded_status,
       count(*) AS receipt_records,count(DISTINCT goal_id) AS goals,max(created_at) AS latest_receipt
FROM dz_personal_mcp_receipts WHERE created_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""

DELIVERY_REQUEST = """
SELECT request_id,created_at,updated_at AS ledger_finalized_at,client_received_at,
       extract(epoch FROM (client_received_at-created_at))::double precision*1000
           AS admission_to_ack_ms,
       extract(epoch FROM (client_received_at-updated_at))::double precision*1000
           AS last_ledger_update_to_ack_ms
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
DELIVERY_COVERAGE = """
SELECT count(*) AS stored_responses,
       count(client_received_at) AS client_acknowledgments,
       count(*) FILTER (WHERE client_received_at IS NULL) AS without_acknowledgment,
       round(percentile_cont(0.95) WITHIN GROUP
           (ORDER BY extract(epoch FROM (client_received_at-created_at))*1000))::bigint
           AS p95_admission_to_ack_ms
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '24 hours'
"""
# Each source retains only its latest durable state, not every state transition.
ACTIVITY_CHAT = """
SELECT updated_at AS observed_at,'chat_request' AS family,request_id,status AS state,
       created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,request_id LIMIT 101
"""
ACTIVITY_WORKFLOW = """
SELECT updated_at AS observed_at,'workflow' AS family,request_id,state,created_at,goal_id
FROM dz_native_workflows WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
ACTIVITY_INFERENCE = """
SELECT occurred_at AS observed_at,'inference' AS family,origin_request_id AS request_id,
       status AS state,occurred_at AS created_at,NULL::uuid AS goal_id
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
ORDER BY occurred_at DESC,request_id LIMIT 101
"""
ACTIVITY_DELIVERY = """
SELECT client_received_at AS observed_at,'client_ack' AS family,request_id,
       'acknowledged' AS state,created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE client_received_at>=now()-interval '24 hours'
ORDER BY client_received_at DESC,request_id LIMIT 101
"""
INCIDENT_WORKFLOWS = """
SELECT goal_id,request_id,state,next_sequence,created_at,updated_at,
       failure_report IS NOT NULL AS has_failure_report,
       blocked_reason IS NOT NULL AS has_blocked_reason
FROM dz_native_workflows
WHERE (state IN ('blocked','cancelled','uncertain') AND updated_at>=now()-interval '30 days')
OR (state='inflight' AND updated_at<now()-interval '20 minutes')
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
# Fixed default warning thresholds, not a statistical anomaly detector.
# Full aggregate denominators; never infer counts from the truncated feed.
ALERT_REQUESTS = """
SELECT count(*) FILTER (WHERE status='accepted' AND updated_at<now()-interval '20 minutes')
           AS stale_accepted,
       count(*) FILTER (WHERE status='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_first_party_chat_requests
"""
ALERT_INFERENCE = """
SELECT count(*) AS calls,count(*) FILTER (WHERE status<>'ok') AS non_ok,
       count(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '1 hour'
"""
ALERT_OUTBOX = """
SELECT count(*) FILTER (WHERE sent_at IS NULL AND created_at<now()-interval '20 minutes')
           AS old_pending,
       count(*) FILTER (WHERE sent_at IS NULL AND attempts>=20) AS retry_exhausted
FROM dz_event_outbox
"""
ALERT_WORKFLOWS = """
SELECT count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS stale_inflight,
       count(*) FILTER (WHERE state='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_native_workflows
"""


def alert_rules(sources):
    def count(source, key):
        report = sources.get(source, {})
        rows = report.get("rows", [])
        value = rows[0].get(key) if report.get("state")=="available" and rows else None
        return value if type(value) is int and value>=0 else None
    rules = (
        ("stale_chat", "requests", "stale_accepted", 1),
        ("uncertain_chat", "requests", "recent_uncertain", 1),
        ("stale_workflow", "workflows", "stale_inflight", 1),
        ("uncertain_workflow", "workflows", "recent_uncertain", 1),
        ("old_outbox", "outbox", "old_pending", 1),
        ("outbox_retry_exhausted", "outbox", "retry_exhausted", 1),
    )
    rows = []
    for rule,source,key,threshold in rules:
        value=count(source,key)
        rows.append({"rule":rule,"value":value,"threshold":threshold,
                     "status":"unknown" if value is None else "warning" if value>=threshold else "clear"})
    calls,failures=count("inference","calls"),count("inference","non_ok")
    rate=round(failures/calls*100,2) if calls and failures is not None else None
    status="unknown" if calls is None or failures is None else (
        "insufficient_sample" if calls<20 else "warning" if rate>=10 else "clear")
    rows.append({"rule":"inference_non_ok_percent","value":rate,"threshold":10,"status":status})
    return _safe(rows,100)

# Operator-provided finalized invoice summaries. The operator must establish that
# each provider total covers this ledger's account/scope and exact UTC period.
# No claim of a provider API/invoice fetch is made.
INVOICE_USAGE = """
SELECT count(*) AS recorded_calls,count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd
FROM model_usage_events
WHERE provider=$1 AND occurred_at >= $2 AND occurred_at < $3
"""


def invoice_inputs(raw):
    import json
    import re
    from datetime import date
    from decimal import Decimal
    if not raw or len(raw)>24000:
        return None
    rows=json.loads(raw)
    if not isinstance(rows,list) or not 1<=len(rows)<=6:
        raise ValueError("Invalid invoice summaries")
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"provider","period_start","period_end","amount_usd","scope_confirmed"}:
            raise ValueError("Invalid invoice summary")
        provider=row["provider"]
        if not isinstance(provider,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",provider):
            raise ValueError("Invalid provider")
        if row["scope_confirmed"] is not True:
            raise ValueError("Invoice scope not confirmed")
        start=date.fromisoformat(row["period_start"])
        end=date.fromisoformat(row["period_end"])
        if not 1<=(end-start).days<=366 or end>datetime.now(timezone.utc).date():
            raise ValueError("Invalid finalized period")
        amount=row["amount_usd"]
        if not isinstance(amount,str) or not re.fullmatch(r"[0-9]{1,12}([.][0-9]{1,8})?",amount):
            raise ValueError("Invalid USD total")
        if any(p==provider and start<e and end>s for p,s,e,_ in out):
            raise ValueError("Overlapping invoices")
        out.append((provider,start,end,Decimal(amount)))
    return out


async def invoice_report(connect):
    import os
    from datetime import time
    from decimal import Decimal
    try:
        inputs=invoice_inputs(os.getenv("DRAGONZPYDER_ADMIN_INVOICE_TOTALS_JSON",""))
    except (ValueError,TypeError,KeyError,OverflowError):
        return {"state":"unavailable","rows":[],"truncated":False}
    if inputs is None:
        return {"state":"unavailable","rows":[],"truncated":False}
    async def one(provider,start,end,amount):
        usage=await _read(connect,INVOICE_USAGE,provider,
            datetime.combine(start,time.min,tzinfo=timezone.utc),
            datetime.combine(end,time.min,tzinfo=timezone.utc),limit=1)
        row=usage["rows"][0] if usage["state"]=="available" and usage["rows"] else {}
        cost=row.get("reported_cost_usd")
        complete=(row.get("recorded_calls") is not None and
                  row["recorded_calls"]==row.get("calls_with_cost"))
        # Empty ledger means no recorded calls, not proof of zero spend.
        return {"provider":provider,"period_start":start.isoformat(),"period_end_exclusive":end.isoformat(),
                "operator_supplied_invoice_usd":str(amount),"recorded_cost_usd":cost,
                "recorded_calls":row.get("recorded_calls"),"calls_with_cost":row.get("calls_with_cost"),
                "ledger_cost_fields_complete":complete if row else None,
                "difference_usd":str(amount-Decimal(cost)) if cost is not None else None,
                "invoice_source":"operator_supplied_not_provider_verified",
                "usage_state":usage["state"]}
    # Bound connection fan-out and total read duration (at most six invoice periods).
    rows=[]
    for i in range(0,len(inputs),3):
        rows.extend(await asyncio.gather(*(one(*args) for args in inputs[i:i+3])))
    return _safe(rows,6)

# A denominator of persisted completed responses, not all incoming requests.
RECEIPT_INTEGRITY = """
WITH recent AS (
    SELECT response->'execution_telemetry' AS t
    FROM dz_first_party_chat_requests
    WHERE status='completed' AND created_at>=now()-interval '30 days'
)
SELECT count(*) AS stored_responses,
       count(*) FILTER (WHERE jsonb_typeof(t)='object') AS callback_receipts,
       count(*) FILTER (WHERE jsonb_typeof(t->'call_observations')='array') AS with_call_observations,
       count(*) FILTER (WHERE t->>'callback_observation_complete'='true') AS callback_complete_flag,
       count(*) FILTER (WHERE t->>'relationship_tracking_complete'='true') AS ancestry_complete_flag,
       count(*) FILTER (WHERE jsonb_typeof(t->'selection_events')='array') AS with_selection_field,
       count(*) FILTER (WHERE jsonb_typeof(t->'boundary_events')='array') AS with_boundary_field,
       count(*) FILTER (WHERE t->>'call_observations_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'call_observations_omitted' <> '0') AS with_omitted_calls,
       count(*) FILTER (WHERE t->>'selection_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'selection_events_omitted' <> '0') AS with_omitted_selections,
       count(*) FILTER (WHERE t->>'boundary_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'boundary_events_omitted' <> '0') AS with_omitted_boundaries
FROM recent
"""
VOICE_CORRELATION = """
SELECT count(*) AS recorded_audio_calls,
       count(origin_request_id) AS with_origin_request,
       count(origin_key) AS with_owner_origin_key,
       count(*) FILTER (WHERE operation='transcription') AS transcription_calls,
       count(*) FILTER (WHERE operation='speech') AS speech_calls,
       count(*) FILTER (WHERE status<>'ok') AS non_ok
FROM model_usage_events WHERE app_id='agent-voice'
AND occurred_at>=now()-interval '30 days'
"""

CLIENT_TIMINGS = """
SELECT request_id,client_received_at,
       CASE WHEN client_delivery_metrics->>'first_delta_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'first_delta_ms')::integer END AS first_content_ms,
       CASE WHEN client_delivery_metrics->>'applied_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'applied_ms')::integer END AS applied_ms,
       CASE WHEN client_delivery_metrics->>'visible_at_apply' IN ('true','false')
            THEN (client_delivery_metrics->>'visible_at_apply')::boolean END AS visible_at_apply
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
CLIENT_TIMING_COVERAGE = """
WITH recent AS (
    SELECT client_delivery_metrics AS m
    FROM dz_first_party_chat_requests WHERE status='completed'
      AND created_at>=now()-interval '24 hours'
), timings AS (
    SELECT CASE WHEN m->>'first_delta_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'first_delta_ms')::integer END AS first_content_ms,
           CASE WHEN m->>'applied_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'applied_ms')::integer END AS applied_ms,
           m->>'visible_at_apply'='true' AS visible
    FROM recent
)
SELECT count(*) AS stored_responses,count(first_content_ms) AS with_first_content,
       count(applied_ms) AS with_apply_timing,
       count(*) FILTER (WHERE applied_ms IS NOT NULL AND visible) AS visible_at_apply,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY first_content_ms))::bigint AS p95_first_content_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY applied_ms))::bigint AS p95_applied_ms
FROM timings
"""

# Independent cross-store correlation: use owner keys internally, never expose
# them. One sampled completed request is a denominator, not one model call.
ORIGIN_SAMPLE = """
SELECT owner_id,request_id,
       CASE WHEN response->'execution_telemetry'->>'model_started' ~ '^[0-9]{1,9}$'
       THEN (response->'execution_telemetry'->>'model_started')::integer END AS model_started
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '30 days'
ORDER BY created_at DESC,owner_id,request_id LIMIT 100
"""
ORIGIN_SAMPLE_USAGE = """
SELECT origin_key,count(*) AS recorded_calls,
       count(*) FILTER (WHERE operation='chat') AS chat_calls,
       count(*) FILTER (WHERE nullif(trace_id,'') IS NOT NULL) AS trace_id_calls
FROM model_usage_events WHERE origin_key=ANY($1::text[])
GROUP BY origin_key
"""
ORIGIN_BY_OPERATION = """
SELECT app_id,operation,count(*) AS recorded_calls,
       count(origin_request_id) AS with_request_id,
       count(origin_key) AS with_origin_key,
       count(nullif(trace_id,'')) AS with_trace_id,
       count(provider_cost_usd) AS with_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY app_id,operation ORDER BY recorded_calls DESC,app_id,operation LIMIT 101
"""


async def origin_integrity(application_db,usage_db):
    from agent_platform.inference_telemetry import origin_key
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    try:
        async with asyncio.timeout(8):
            async with application_db() as db:
                async with db.transaction(readonly=True):
                    sample=await db.fetch(ORIGIN_SAMPLE)
            if not sample:
                return _safe([{"sampled_completed_requests":0,
                    "with_any_metered_call":0,"with_observed_model_start":0,
                    "model_started_with_chat_meter":0,"model_started_without_chat_meter":0}],1)
            keys={origin_key(r["owner_id"],r["request_id"]):r["model_started"] for r in sample}
            async with usage_db() as db:
                async with db.transaction(readonly=True):
                    rows=await db.fetch(ORIGIN_SAMPLE_USAGE,list(keys))
            matched={r["origin_key"]:r for r in rows}
            started={key for key,count in keys.items() if count is not None and count>0}
            return _safe([{"sampled_completed_requests":len(keys),
                "with_any_metered_call":len(matched),
                "with_observed_model_start":len(started),
                "model_started_with_chat_meter":sum(key in matched and matched[key]["chat_calls"]>0 for key in started),
                "model_started_without_chat_meter":sum(key not in matched or matched[key]["chat_calls"]==0 for key in started)}],1)
    except Exception:
        return unavailable

# Monthly longitudinal evidence for pseudonymous selected connections. This
# samples retained bounded receipts, including uncertainty and failure.
MCP_CONNECTION_HISTORY = """
WITH receipts AS (
    SELECT response->'execution_telemetry' AS t,updated_at AS at
    FROM dz_first_party_chat_requests WHERE status='completed'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at
    FROM dz_first_party_chat_requests WHERE status='uncertain'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT report->'execution_telemetry',created_at FROM dz_native_workflow_phases
    WHERE created_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at FROM dz_native_workflows
    WHERE updated_at>=now()-interval '30 days' AND state IN ('blocked','uncertain','cancelled')
    AND failure_evidence->>'phase'=next_sequence::text
), events AS (
    SELECT at,e.event FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.t->'boundary_events')='array' THEN r.t->'boundary_events'
             ELSE '[]'::jsonb END) AS e(event)
    WHERE e.event->>'stage' IN ('mcp_describe','mcp_invoke')
    AND e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
    AND e.event->>'outcome' IN ('returned','failed','denied','cancelled','unknown','unconfirmed')
), timings AS (
    SELECT at,event->>'connection_key' AS connection_key,event->>'stage' AS stage,
           event->>'outcome' AS outcome,
           CASE WHEN event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
                THEN (event->>'duration_ms')::double precision END AS duration_ms
    FROM events
)
SELECT left(connection_key,20) AS connection_reference,stage,
       count(*) AS observed_operations,
       count(*) FILTER (WHERE outcome='returned') AS returned,
       count(*) FILTER (WHERE outcome='failed') AS failed,
       count(*) FILTER (WHERE outcome='denied') AS denied,
       count(*) FILTER (WHERE outcome NOT IN ('returned','failed','denied')) AS other_outcomes,
       count(duration_ms) AS timed_operations,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms))::bigint AS p95_ms,
       min(at) AS first_seen,max(at) AS last_seen
FROM timings GROUP BY connection_key,stage
ORDER BY observed_operations DESC,connection_reference,stage LIMIT 101
"""

# Full keys are internal only for provider matching. Public history continues
# to expose only the existing shortened pseudonymous connection reference.
MCP_CONNECTION_HISTORY_INTERNAL = MCP_CONNECTION_HISTORY.replace(
    "left(connection_key,20) AS connection_reference",
    "connection_key AS connection_reference"
)

TRACE_EXPORT_SAMPLE = """
SELECT trace_id,max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
AND occurred_at<now()-interval '15 minutes'
AND trace_id ~ '^[0-9a-f]{32}$'
AND trace_id<>replace(request_id::text,'-','')
GROUP BY trace_id ORDER BY latest_event DESC,trace_id LIMIT 5
"""


async def trace_readback(usage_db):
    import os
    import httpx
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    host=os.getenv("DRAGONZPYDER_LANGFUSE_HOST","").rstrip("/")
    public=os.getenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY","")
    secret=os.getenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY","")
    # Fixed allowlist; never send exporter credentials to an arbitrary host.
    if host not in {"https://cloud.langfuse.com","https://us.cloud.langfuse.com",
                    "https://jp.cloud.langfuse.com","https://hipaa.cloud.langfuse.com"} or not public or not secret:
        return unavailable
    sample=await _read(usage_db,TRACE_EXPORT_SAMPLE,limit=5)
    if sample["state"]!="available":
        return unavailable
    try:
        async with asyncio.timeout(6):
            async with httpx.AsyncClient(timeout=4,follow_redirects=False,trust_env=False) as http:
                async def check(row):
                    try:
                        r=await http.get(host+"/api/public/v2/observations",
                            params={"traceId":row["trace_id"],"fields":"core","limit":1},
                            auth=(public,secret))
                        if r.status_code!=200:
                            return "unknown"
                        data=r.json().get("data")
                        if not isinstance(data,list):
                            return "unknown"
                        if not data:
                            return "not_found"
                        if any(isinstance(x,dict) and x.get("traceId")==row["trace_id"] for x in data):
                            return "found"
                        return "unknown"
                    except Exception:
                        return "unknown"
                states=await asyncio.gather(*(check(row) for row in sample["rows"]))
        return _safe([{"sampled_traces":len(states),"found":states.count("found"),
                       "not_found":states.count("not_found"),"unknown":states.count("unknown")}],1)
    except Exception:
        return unavailable


VOICE_PLAYBACK_COVERAGE = """
SELECT count(*) AS attempted_segments,count(playback_ended_at) AS client_reported_ended,
       count(*) FILTER (WHERE playback_ended_at IS NULL) AS without_playback_receipt
FROM dz_openrouter_voice_speech WHERE created_at>=now()-interval '24 hours'
"""

CLIENT_ACTIVITY_DAILY = """
SELECT day::text AS day,surface,event,sum(event_count)::bigint AS reported_events,
       count(DISTINCT owner_id) AS reporting_owners,
       count(*) FILTER (WHERE event_count=1000) AS capped_owner_days
FROM dz_client_daily_activity
WHERE day>=((now() AT TIME ZONE 'UTC')::date-29)
GROUP BY day,surface,event ORDER BY day DESC,surface,event LIMIT 241
"""

# Append-only callback journal is independent of completion receipts.
JOURNAL_EVENTS = """
SELECT j.attempt_id,j.goal_id,j.phase,j.ordinal,j.event,j.kind,j.family,
       j.offset_ms,j.duration_ms,j.outcome,j.omitted,j.recorded_at,
       CASE WHEN to_jsonb(j)->>'deployed_sha' ~ '^[0-9a-f]{40}$'
            THEN to_jsonb(j)->>'deployed_sha' END AS deployed_sha,
       CASE WHEN to_jsonb(j)->>'deployment_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            THEN (to_jsonb(j)->>'deployment_id')::uuid END AS deployment_id
FROM dz_execution_journal j
JOIN dz_first_party_chat_requests r ON r.owner_id=j.owner_id AND r.request_id=j.request_id
WHERE j.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
ORDER BY j.recorded_at,j.attempt_id,j.ordinal LIMIT 1025
"""
JOURNAL_ATTENTION = """
WITH attempts AS (
    SELECT attempt_id,request_id,goal_id,phase,min(recorded_at) AS first_record,
           max(recorded_at) AS latest_record,
           bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal
    WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id,request_id,goal_id,phase
)
SELECT * FROM attempts WHERE NOT has_end AND latest_record<now()-interval '2 minutes'
ORDER BY latest_record DESC,attempt_id LIMIT 101
"""
JOURNAL_COVERAGE = """
WITH attempts AS (
    SELECT attempt_id,bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           max(recorded_at) AS latest_record,
           count(*) FILTER (WHERE event='writer_checkpoint') AS checkpoints,
           max(ordinal-1000) FILTER (WHERE event='writer_checkpoint') AS highest_checkpoint,
           max(omitted) AS max_reported_omissions,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id
)
SELECT count(*) AS observed_attempts,count(*) FILTER (WHERE has_start) AS with_start,
       count(*) FILTER (WHERE has_end) AS with_end,
       count(*) FILTER (WHERE NOT has_end AND latest_record<now()-interval '2 minutes') AS stale_without_end,
       count(*) FILTER (WHERE checkpoints<highest_checkpoint) AS with_checkpoint_gaps,
       count(*) FILTER (WHERE max_reported_omissions>0) AS with_reported_omissions,
       sum(callback_starts)::bigint AS callback_starts,
       sum(callback_finishes)::bigint AS callback_finishes
FROM attempts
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


async def evidence(ledger, view, request_id=None, *, filters=None, request=None):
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
        if filters is None:
            result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        else:
            start,end,conversation,offset = filters
            report = await _read(_conversation_db,FILTERED_RECENT,start,end,conversation,offset)
            result["sources"]["requests"] = report
            result["pagination"] = {"offset":offset,"next_offset":offset+100 if report["truncated"] and offset<100000 else None,
                                    "start":start.date().isoformat(),"end":(end-timedelta(days=1)).date().isoformat(),
                                    "conversation_id":str(conversation) if conversation else None}
        result["note"] = ("Up to 100 persisted requests per page; not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "conversation":
        if filters is None:raise ValueError("Conversation UUID required")
        conversation,cutoff,offset=filters
        report=await _read(_conversation_db,CONVERSATION_REQUESTS,conversation,cutoff,offset)
        result["sources"]["requests"]=report
        result["conversation_id"]=str(conversation)
        result["pagination"]={"offset":offset,"snapshot":cutoff.isoformat(),
            "next_offset":offset+100 if report["state"]=="available" and report["truncated"] and offset<100000 else None}
        result["note"]=("Exact conversation request inventory across retained history; no inference. "
            "Read each request by its UUID for detailed diagnostics. The cutoff excludes later creations; "
            "updates and retention may change between reads. Missing sources are unknown.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events", "browser_delivery",
                     "tool_selection", "failed_chat_tool_selection", "failed_workflow_tool_selection",
                     "subsystem_boundaries", "failed_chat_boundaries", "failed_workflow_boundaries", "browser_client_timings", "durable_execution_journal")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, DELIVERY_REQUEST, request_id, limit=20),
                _read(_conversation_db, SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, CLIENT_TIMINGS,request_id,limit=20),
                _read(_conversation_db, JOURNAL_EVENTS,request_id,limit=1024))
            result["sources"].update(zip(names, reports))
            diagnostic_names = ("tool_failure_details","context_attribution","retry_history",
                                "deployed_revisions","termination_details","diagnostic_coverage","callback_tool_failures")
            diagnostic_reports = await asyncio.gather(*(
                _read(_conversation_db,sql,request_id,limit=limit) for sql,limit in (
                    (TOOL_FAILURE_DETAILS,256),(CONTEXT_ATTRIBUTION,256),(RETRY_HISTORY,256),
                    (DEPLOYED_REVISIONS,256),(TERMINATION_DETAILS,256),(DIAGNOSTIC_COVERAGE,1),(CALLBACK_TOOL_FAILURES,512))))
            result["sources"].update(zip(diagnostic_names,diagnostic_reports))
            result["sources"]["gateway_context_sizes"]={"state":"unavailable","rows":[],"truncated":False}
            try:
                key = await _origin_key(_conversation_db, request_id)
                if key:
                    result["sources"]["gateway_context_sizes"] = await _read(
                        usage_db,GATEWAY_CONTEXT_SIZES,key,request_id)
                    async with asyncio.timeout(5):
                        result["inference"] = await ledger.observations(origin_key=key,request_id=request_id,limit=100)
                else:
                    result["inference"] = None
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them. "
                              "Selection counts describe the harness boundary, not verified provider acceptance. "
                              "Callback ancestry links only within each collector, not a complete distributed trace. "
                              "Termination codes are allowlisted observations, not inferred root causes; callback token totals are not per-source attribution or billing. Detailed diagnostics depend on producer receipt coverage; missing fields are unknown. Gateway context sizes partition normalized JSON bytes, not tokenizer counts or exact outbound provider wire bytes. User/assistant roles may include history. "
                              "Journal records are best-effort writer commits, not dispatch or external-effect receipts; "
                              "the most recent batch can be lost on a crash. Journal deployment identity is recorded by the process that observed the execution; missing identity is unknown.")
        else:
            # An absent or inaccessible application ledger must not hide
            # whether the gateway independently observed the origin UUID.
            # Return aggregate metadata only: no owner, trace or call IDs.
            if requests["state"] != "available":
                reason = "Application request lookup unavailable"
            elif not requests["rows"]:
                reason = "No persisted application request matched"
            else:
                reason = "Multiple persisted application requests matched"
            result["sources"]["uncorrelated_gateway_coverage"] = await _read(
                usage_db, """SELECT count(*) AS recorded_calls,
                    count(nullif(trace_id,'')) AS with_trace_id,
                    min(occurred_at) AS first_observed_at,
                    max(occurred_at) AS last_observed_at
                    FROM model_usage_events WHERE origin_request_id=$1""",
                request_id, limit=1)
            result["note"] = (reason + ". Gateway counts are independent evidence only; "
                              "owner-scoped call details remain withheld until exactly one "
                              "persisted application request is resolved.")
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["sources"]["managed_mcp_connection_history"]=await _read(_conversation_db,MCP_CONNECTION_HISTORY)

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
    elif view == "analytics":
        from admin_metrics import TOKEN_TOTALS,TOKEN_DAILY,attributed_tokens
        names=("retained_token_totals","daily_token_usage","engagement","daily_activity","attributed_daily_tokens")
        reports=await asyncio.gather(_read(usage_db,TOKEN_TOTALS,limit=1),_read(usage_db,TOKEN_DAILY,limit=90),
            _read(_conversation_db,PRODUCT_ACTIVITY,limit=1),_read(_conversation_db,PRODUCT_DAILY,limit=30),
            attributed_tokens(_conversation_db,usage_db))
        result["sources"].update(zip(names,reports))
        result["note"]=("UTC calendar days. Cumulative totals cover retained model usage records, not necessarily all historical consumption. "
            "Missing tokens are unknown, not zero. Daily average is known tokens per distinct owner of matched recent first-party chat origins; "
            "not a platform-wide average or a count of registered accounts. Scheduled and unlinked usage is not included in that average.")
    elif view == "errors":
        from admin_metrics import MODEL_ERRORS
        from admin_records import HTTP_ERRORS,HTTP_ERROR_GROUPS
        names=("recent_http_errors","http_error_groups","recent_model_failures","requests_needing_attention","workflow_attention","tool_failure_summary","client_daily_activity","stale_journal_attempts","recent_callback_failure_groups")
        reports=await asyncio.gather(_read(_conversation_db,HTTP_ERRORS),_read(_conversation_db,HTTP_ERROR_GROUPS),
            _read(usage_db,MODEL_ERRORS),_read(_conversation_db,REQUEST_ATTENTION),
            _read(_conversation_db,INCIDENT_WORKFLOWS),_read(_conversation_db,TOOL_SUMMARY),
            _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240),_read(_conversation_db,JOURNAL_ATTENTION),
            _read(_conversation_db,RECENT_CALLBACK_FAILURE_GROUPS))
        result["sources"].update(zip(names,reports))
        result["note"]=("Separate bounded sources for recent HTTP, model, request, workflow and tool failures. "
            "They can overlap; do not sum them into a unique incident count. HTTP history begins with journal deployment; "
            "handled logical failures may not have HTTP error status. Callback failure groups sample at most 1,000 recent chat receipts and 256 callbacks per receipt; workflow phases are excluded. Missing records do not establish success.")
    elif view == "mcp":
        from admin_metrics import mcp_inventory,mcp_accounts,mcp_observed_providers
        registry,connections,internal_history=await asyncio.gather(mcp_inventory(),
            mcp_accounts(request) if request is not None else asyncio.sleep(0,result={"state":"unavailable","rows":[],"truncated":False}),
            _read(_conversation_db,MCP_CONNECTION_HISTORY_INTERNAL))
        provider_operations=await mcp_observed_providers(request,internal_history,registry)
        history={**internal_history,"rows":[{**r,"connection_reference":r["connection_reference"][:20]}
                                            for r in internal_history["rows"]]}
        result["sources"].update({"reviewed_provider_catalog":registry,"connection_counts":connections,
            "recent_connection_operations":history,"observed_provider_operations":provider_operations})
        result["note"]=("Reviewed registry capabilities are not a live remote tool list or proof of account authorization. "
            "Connection state is persisted; an expired access token may be refreshable. Counts are grouped by provider and state; "
            "owners can appear in several groups. History is pseudonymous and bounded. Provider aggregates match retained describe/invoke observations to the current reviewed catalog and sampled connection inventory; describe may use a cache. Unmatched or omitted groups are unknown, not zero. No account secrets are returned.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["sources"]["client_daily_activity"]=await _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240)
        result["note"] = ("Client activity is authenticated, capped and best-effort; navigation counts are requests to open a conversation, not confirmed visits. Client error reports have no payload. UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups, workflow_attention = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS),
            _read(_conversation_db, INCIDENT_WORKFLOWS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups, "workflow_attention": workflow_attention}
        result["sources"]["stale_journal_attempts"] = await _read(_conversation_db, JOURNAL_ATTENTION)
        result["note"] = ("Journal attempts without a recent checkpoint or end marker require investigation, not automatic replay. "
                          "Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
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
    elif view == "capabilities":
        names = ("native_two_wake_canary", "execution_graph_states", "execution_graph_receipts",
                 "scheduled_mcp_goal_states", "scheduled_mcp_receipts")
        queries = (CANARY_RECENT, GRAPH_STATES, GRAPH_RECEIPTS, MCP_GOAL_STATES, MCP_WAKE_RECEIPTS)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("Historical persisted capability evidence only. The native canary contract checks two "
                          "stored arithmetic wake receipts and completion state, not live service availability or "
                          "receipt payload integrity. No canary is dispatched here. Graph/MCP receipt counts "
                          "are not general success rates. Empty history means no matching records, not a failed or passed test.")
    elif view == "live":
        names=("chat_activity","workflow_activity","inference_activity","client_receipts")
        reports=await asyncio.gather(_read(_conversation_db, ACTIVITY_CHAT),
            _read(_conversation_db, ACTIVITY_WORKFLOW), _read(usage_db, ACTIVITY_INFERENCE),
            _read(_conversation_db, ACTIVITY_DELIVERY))
        result["sources"].update(zip(names,reports))
        combined=sorted((row for report in reports for row in report["rows"]),
                        key=lambda row:row["observed_at"],reverse=True)
        result["sources"]["combined_recent_activity"]=_safe(combined,100)
        result["sources"]["combined_recent_activity"]["truncated"] |= any(r["truncated"] for r in reports)
        if not any(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["state"]="unavailable"
        if not all(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["partial_sources"]=True
        result["note"]=("24-hour polling view from persisted state and inference rows, not a lossless event bus. "
                        "Repeated state transitions can be overwritten. Per-source errors and truncation remain visible.")
    elif view == "delivery":
        a,b,voice=await asyncio.gather(_read(_conversation_db,DELIVERY_COVERAGE,limit=1),
            _read(_conversation_db,CLIENT_TIMING_COVERAGE,limit=1),
            _read(_conversation_db,VOICE_PLAYBACK_COVERAGE,limit=1))
        result["sources"]={"client_acknowledgments_24h":a,"browser_reported_timings_24h":b,
                           "voice_playback_receipts_24h":voice}
        result["note"]=( "First authenticated browser or Android acknowledgment after applying a completed native response. "
                        "Older, disconnected, voice-only or uninstrumented clients may not acknowledge. "
                         "Client timings are unverified elapsed measurements from the browser, not server spans. "
                        "Admission-to-ack includes execution and transport; first content is not provider TTFT or proof of human reading. "
                        "Missing acknowledgment is not proof of failed delivery.")
    elif view == "alerts":
        names=("requests","workflows","inference","outbox")
        reports=await asyncio.gather(_read(_conversation_db,ALERT_REQUESTS,limit=1),
            _read(_conversation_db,ALERT_WORKFLOWS,limit=1),_read(usage_db,ALERT_INFERENCE,limit=1),
            _read(_conversation_db,ALERT_OUTBOX,limit=1))
        result["sources"].update(zip(names,reports))
        result["sources"]["evaluated_rules"]=alert_rules(result["sources"])
        result["note"]=("Fixed initial attention thresholds: 20-minute stale records, uncertain records in the last hour, "
                        "outbox retries and at least 20 inference calls with 10% non-ok. "
                        "Warnings need investigation; they are not confirmed incidents. Unknown sources never clear a rule.")
    elif view == "invoices":
        result["sources"]["invoice_comparison"]=await invoice_report(usage_db)
        result["note"]=("Finalized USD provider invoice totals supplied by an operator via configuration, "
                        "not fetched or verified with the billing provider. Account scope must match the usage ledger. "
                        "Difference can reflect taxes, credits, unmetered usage, pricing changes or missing records. "
                        "No input means unavailable; no invoice total or zero spending is inferred. "
                        "Railway infrastructure invoices and other non-inference expenses are not covered.")
    elif view == "coverage":
        coverage, failures, receipts, voice, operations, origins, traces = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
            _read(usage_db, FAILURES),_read(_conversation_db, RECEIPT_INTEGRITY,limit=1),
            _read(usage_db, VOICE_CORRELATION,limit=1),_read(usage_db,ORIGIN_BY_OPERATION),
            origin_integrity(_conversation_db,usage_db),trace_readback(usage_db))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures,
                             "completed_request_receipt_integrity":receipts,"voice_origin_coverage":voice,
                             "origin_coverage_by_operation":operations,"owner_correlated_request_sample":origins,
                             "langfuse_trace_readback_sample":traces}
        result["sources"]["durable_journal_coverage"] = await _read(_conversation_db,JOURNAL_COVERAGE,limit=1)
        from observability import export_health
        result["sources"]["local_export_counters"]=_safe([export_health()],1)
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100. "
                          "Receipt-field coverage describes stored responses; flags reflect the collector’s local observations, "
                          "not proof that all operations were captured. Voice counts cover ledgered provider calls only. "
                          "Latest 100 completed request sample is independently matched to owner-derived usage origins. "
                          "A model callback without a chat meter may be rejected before dispatch or unmetered; "
                          "counts are not a billing discrepancy or proof of missing charges. "
                          "Langfuse readback samples up to five ledger traces aged at least 15 minutes; not found is "
                          "an investigation signal, not proof of loss, and found does not prove every span arrived. "
                          "Exporter counters are process-local; ended minus attempted includes queue backlog and loss.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
 THEN e.event->>'operation_id' END AS operation_id,
       e.event->>'kind' AS kind,
       CASE WHEN e.event->>'family' IN ('model','ls','read_file','write_file','edit_file','glob','grep',
           'write_todos','task','eval','web_search','web_fetch','check_quadratic_gradient_step',
           'check_trilinear_interpolation','search_tools','describe_tool','invoke_tool',
           'operly_search','operly_execute','artifact_capability','computer_capability',
           'mcp_capability','operly_capability','persistent_capability','select_capabilities','memory_search',
           'discover_workflow_tools','discover_mcp_actions','describe_mcp_action','prepare_mcp_action','discover_events','other')
            THEN e.event->>'family' ELSE 'other' END AS family,
       e.event->>'outcome' AS outcome,
       """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code,
       CASE WHEN e.event->>'started_offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'started_offset_ms')::double precision END AS started_offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'parent_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'parent_sequence')::integer END AS parent_sequence,
       CASE WHEN e.event->>'delegation_sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'delegation_sequence')::integer END AS delegation_sequence,
       CASE WHEN e.event->>'ancestry_observed' IN ('true','false')
            THEN (e.event->>'ancestry_observed')::boolean END AS ancestry_observed,
       CASE WHEN e.event->>'exposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed_tool_count')::integer END AS callback_exposed_tool_count,
       CASE WHEN e.event->>'proposed_tool_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'proposed_tool_count')::integer END AS model_proposed_tool_count
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'call_observations')='array'
         THEN r.telemetry->'call_observations' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'kind' IN ('model','tool')
AND e.event->>'outcome' IN ('returned','failed','unknown','approval_required','unfinished')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 513
"""

SELECTION_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'action' AS action,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'available' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'available')::integer END AS optional_catalog_count,
       CASE WHEN e.event->>'requested' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'requested')::integer END AS requested_count,
       CASE WHEN e.event->>'exposed' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'exposed')::integer END AS selector_exposed_count,
       CASE WHEN e.event->>'capacity' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'capacity')::integer END AS optional_capacity
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'selection_events')='array'
         THEN r.telemetry->'selection_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'action' IN ('catalog','selection_accepted','selection_unknown',
    'selection_over_capacity','selection_out_of_bounds','exposure_all','exposure_selected',
    'exposure_reset','core_over_limit')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
"""

BOUNDARY_EVENTS = RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       CASE WHEN e.event->>'sequence' ~ '^[0-9]{1,3}$'
            THEN (e.event->>'sequence')::integer END AS sequence,
       e.event->>'stage' AS stage,e.event->>'outcome' AS outcome,
       CASE WHEN e.event->>'offset_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'offset_ms')::double precision END AS offset_ms,
       CASE WHEN e.event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
            THEN (e.event->>'duration_ms')::double precision END AS duration_ms,
       CASE WHEN e.event->>'result_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'result_count')::integer END AS result_count,
       CASE WHEN e.event->>'score_count' ~ '^[0-9]{1,6}$'
            THEN (e.event->>'score_count')::integer END AS score_count,
       CASE WHEN e.event->>'mean_backend_score' ~ '^-?[0-9]{1,7}([.][0-9]{1,6})?$'
            THEN (e.event->>'mean_backend_score')::double precision END AS mean_backend_score,
       CASE WHEN e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
            THEN left(e.event->>'connection_key',20) END AS connection_reference
FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(r.telemetry->'boundary_events')='array'
         THEN r.telemetry->'boundary_events' ELSE '[]'::jsonb END) AS e(event)
WHERE e.event->>'stage' IN ('model_escalation','model_provider_fallback','model_provider_retry',
    'memory_retrieval','mcp_describe','mcp_invoke','mcp_discovery','computer_admission',
    'computer_allocate','computer_execute','computer_cleanup','computer_warm_claim',
    'memory_context_exposure','semantic_memory_retrieval','tool_dispatch','research_search','research_source_read',
    'research_evidence_persist','research_answer_review_persist','graph_node','retrieval')
AND e.event->>'outcome' IN ('attempted','returned','failed','cancelled','denied','unknown',
    'retained','confirmed','unconfirmed')
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,sequence LIMIT 257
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
FAILED_SELECTION_EVENTS = FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_BOUNDARY_EVENTS = FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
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
FAILED_WORKFLOW_SELECTION_EVENTS = WORKFLOW_FAILURE_RECEIPTS + SELECTION_EVENTS.removeprefix(RECEIPTS)
FAILED_WORKFLOW_BOUNDARY_EVENTS = WORKFLOW_FAILURE_RECEIPTS + BOUNDARY_EVENTS.removeprefix(RECEIPTS)
# Additive producer contract: optional typed diagnostics on the existing
# execution_telemetry receipt. Do not read arbitrary JSON or raw provider text.
# Missing producer fields mean no recorded evidence, not an absence of failure.
_DIAGNOSTIC_RECEIPTS = "WITH combined AS (" + " UNION ALL ".join(
    "(" + prefix + " SELECT * FROM receipts)" for prefix in
    (RECEIPTS, FAILURE_RECEIPTS, WORKFLOW_FAILURE_RECEIPTS)
) + ") "

def _diagnostic_query(field, columns, limit=257):
    """Only fixed internal field names, SQL expressions and limits are used."""
    return _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
""" + columns + """
FROM combined r
CROSS JOIN LATERAL generate_series(0,
    CASE WHEN jsonb_typeof(r.telemetry->'""" + field + """')='array'
         THEN least(jsonb_array_length(r.telemetry->'""" + field + """'),257)-1
         ELSE -1 END) AS i(idx)
CROSS JOIN LATERAL (SELECT (r.telemetry->'""" + field + """')->i.idx AS event,
                          i.idx+1 AS ordinal) AS e
WHERE jsonb_typeof(e.event)='object'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,e.ordinal LIMIT """ + str(limit)

# All strings below are reviewed enums or fixed-format opaque identifiers.
# Unknown codes never leave the evidence API verbatim.
_DIAGNOSTIC_CODES = (
    "'timeout','deadline_exceeded','rate_limited','invalid_arguments','permission_denied',"
    "'authorization_required','approval_required','provider_rejected','provider_unavailable',"
    "'connection_required','not_found','transport_error','effect_unconfirmed','context_limit',"
    "'output_limit','cancelled','retry_exhausted','resource_exhausted','policy_denied',"
    "'computer_operation_unconfirmed','missing_receipt','internal_error','other',"
    + CALLBACK_ERROR_CODES
)
def _enum(key, allowed, alias):
    return ("CASE WHEN e.event->>'"+key+"' IN ("+allowed+") THEN e.event->>'"+key+
            "' WHEN e.event->>'"+key+"' IS NOT NULL THEN 'other' END AS "+alias)

def _number(key, alias=None):
    return ("CASE WHEN jsonb_typeof(e.event->'"+key+"')='number' AND e.event->>'"+key+
            "' ~ '^[0-9]{1,12}$' THEN (e.event->>'"+key+"')::bigint END AS "+(alias or key))

def _identifier(key, pattern, alias=None):
    return ("CASE WHEN e.event->>'"+key+"' ~ '"+pattern+"' THEN e.event->>'"+key+
            "' END AS "+(alias or key))

_SEQUENCE = _number("sequence")
_EFFECT = _enum("effect_certainty","'not_dispatched','confirmed','unconfirmed','not_applicable','unknown'","effect_certainty")
_REASON = _enum("reason_code",_DIAGNOSTIC_CODES,"reason_code")
TOOL_FAILURE_DETAILS = _diagnostic_query("tool_failure_details", ",\n".join((
    _SEQUENCE, _number("call_sequence"),
    _enum("stage","'admission','dispatch','provider','execution','verification','persistence','cleanup'","stage"),
    _REASON, _EFFECT,
    "CASE WHEN e.event->>'http_status' ~ '^[1-5][0-9]{2}$' THEN (e.event->>'http_status')::integer END AS http_status",
    _enum("tool_family","'native','mcp','computer','surface','workflow','inference','other'","tool_family"),
)))
CONTEXT_ATTRIBUTION = _diagnostic_query("context_attribution", ",\n".join((
    _SEQUENCE, _number("model_call_sequence"),
    _enum("component","'system','developer','current_request','history','summary','memory','tool_definitions','tool_results','attachments','multimodal','overhead','other'","component"),
    _number("bytes"), _number("tokens"), _number("context_limit"), _number("reserved_output_tokens"),
    _enum("measurement","'exact','estimated','unavailable'","measurement"),
)))
RETRY_HISTORY = _diagnostic_query("retry_history", ",\n".join((
    _SEQUENCE, _identifier("operation_id","^[0-9a-f]{32}$"), _number("attempt"),
    _number("parent_attempt"), _number("backoff_ms"), _number("offset_ms"),
    _enum("kind","'retry','fallback','continuation','reconciliation'","kind"),
    _enum("outcome","'attempted','returned','failed','cancelled','denied','unconfirmed','exhausted'","outcome"),
    _REASON, _EFFECT,
)))
DEPLOYED_REVISIONS = _diagnostic_query("deployed_revisions", ",\n".join((
    _SEQUENCE, _enum("service","'api','web','worker','runner','android','other'","service"),
    _identifier("commit_sha","^[0-9a-f]{40}$"),
    _identifier("image_digest","^sha256:[0-9a-f]{64}$"),
    _identifier("deployment_id","^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
    _enum("environment","'production','staging','development'","environment"),
)))
TERMINATION_DETAILS = _diagnostic_query("termination_details", ",\n".join((
    _SEQUENCE, _REASON,
    _enum("source","'harness','provider','policy','user','worker','scheduler','recovery'","stop_source"),
    _enum("phase","'admission','inference','tool_execution','verification','persistence','cleanup'","stop_phase"),
    _enum("limit","'model_calls','tool_calls','recursion','deadline_ms','context_tokens','output_tokens'","limit_kind"),
    _number("consumed"), _number("configured"), _number("outstanding_calls"), _EFFECT,
)))
SCOPED_EXECUTION_LIMITS = _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,s.scope AS limit_scope,k.key AS limit_kind,
       CASE WHEN jsonb_typeof(k.value)='number' AND k.value::text ~ '^[0-9]{1,12}$'
            THEN k.value::text::bigint END AS configured,
       CASE WHEN s.scope<>'global' AND jsonb_typeof(r.telemetry->'observed_scoped_consumption'->s.scope->k.key)='number'
            AND (r.telemetry->'observed_scoped_consumption'->s.scope->>k.key) ~ '^[0-9]{1,12}$'
            THEN (r.telemetry->'observed_scoped_consumption'->s.scope->>k.key)::bigint END AS observed_consumed,
       CASE WHEN s.scope IN ('supervisor','analyst','verifier','builder','researcher')
            THEN 'middleware_invocation_high_water'
            WHEN s.scope IN ('computer','shared_research') THEN 'producer_grant_counter' END AS measurement
FROM combined r
CROSS JOIN LATERAL jsonb_each(
    (CASE WHEN jsonb_typeof(r.telemetry->'configured_scoped_limits')='object'
          THEN r.telemetry->'configured_scoped_limits' ELSE '{}'::jsonb END)
    || jsonb_build_object('global',CASE WHEN jsonb_typeof(r.telemetry->'configured_execution_limits')='object'
          THEN r.telemetry->'configured_execution_limits' ELSE '{}'::jsonb END)
) AS s(scope,limits)
CROSS JOIN LATERAL jsonb_each(CASE WHEN jsonb_typeof(s.limits)='object' THEN s.limits ELSE '{}'::jsonb END) AS k(key,value)
WHERE s.scope IN ('global','supervisor','analyst','verifier','builder','researcher','computer','shared_research')
AND k.key IN ('deadline_ms','recursion','model_calls','delegations','web_search_calls','source_reads',
    'eval_calls','memory_search_calls','user_history_search_calls','appearance_update_calls',
    'user_context_get_calls','user_chats_search_calls','computer_calls')
AND jsonb_typeof(k.value)='number' AND k.value::text ~ '^[0-9]{1,12}$'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,s.scope,k.key LIMIT 257
"""
INVOCATION_LIMITS = _DIAGNOSTIC_RECEIPTS + """
SELECT r.source,r.goal_id,r.phase,r.recorded_at,
       e.event->>'scope' AS limit_scope,e.event->>'metric' AS limit_kind,
       e.event->>'invocation_id' AS invocation_id,
       CASE WHEN e.event->>'configured' ~ '^[0-9]{1,7}$' THEN (e.event->>'configured')::bigint END AS configured,
       CASE WHEN e.event->>'consumed' ~ '^[0-9]{1,7}$' THEN (e.event->>'consumed')::bigint END AS observed_consumed,
       CASE WHEN e.event->>'observations' ~ '^[0-9]{1,9}$' THEN (e.event->>'observations')::bigint END AS observations,
       CASE WHEN e.event->>'hit_count' ~ '^[0-9]{1,9}$' THEN (e.event->>'hit_count')::bigint END AS hit_count,
       CASE WHEN jsonb_typeof(e.event->'terminating')='boolean' THEN (e.event->>'terminating')::boolean END AS terminating,
       CASE WHEN jsonb_typeof(e.event->'configuration_conflict')='boolean' THEN (e.event->>'configuration_conflict')::boolean END AS configuration_conflict,
       CASE WHEN r.telemetry->>'observed_invocation_limits_omitted' ~ '^[0-9]{1,9}$'
            THEN (r.telemetry->>'observed_invocation_limits_omitted')::bigint END AS observations_omitted
FROM combined r
CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(r.telemetry->'observed_invocation_limits')='array'
    THEN r.telemetry->'observed_invocation_limits' ELSE '[]'::jsonb END) e(event)
WHERE e.event->>'scope' IN ('supervisor','analyst','verifier','builder','researcher')
AND e.event->>'metric' IN ('model_calls','delegations','web_search_calls','eval_calls','memory_search_calls',
    'user_history_search_calls','appearance_update_calls','user_context_get_calls','user_chats_search_calls')
AND e.event->>'invocation_id' ~ '^[0-9a-f]{32}$'
ORDER BY r.recorded_at,r.source,r.goal_id,r.phase,e.event->>'scope',e.event->>'invocation_id',e.event->>'metric'
LIMIT 257
"""
# Expose receipt coverage explicitly even when producers are not yet emitting.
DIAGNOSTIC_COVERAGE = _DIAGNOSTIC_RECEIPTS + """
SELECT count(*) AS retained_receipts,
""" + ",\n".join(
    "count(*) FILTER (WHERE jsonb_typeof(telemetry->'"+field+"')='array') AS with_"+field+
    ",count(*) FILTER (WHERE CASE WHEN jsonb_typeof(telemetry->'"+field+"')='array' "
    "THEN jsonb_array_length(telemetry->'"+field+"')>256 ELSE false END) AS capped_"+field
    for field in ("tool_failure_details","context_attribution","retry_history","deployed_revisions","termination_details","observed_invocation_limits")
) + """,count(*) FILTER (WHERE jsonb_typeof(telemetry->'configured_scoped_limits')='object' OR jsonb_typeof(telemetry->'configured_execution_limits')='object') AS with_configured_scoped_limits FROM combined"""

# Query only the already retained callback observations. A reported failure
# does not establish dispatch or effect certainty; old or unclassified codes
# stay null. Reuse the owner/phase fences of the existing callback queries.
# Numeric gateway attribution uses the existing owner-derived origin key and
# gateway invocation identity. No payload escrow decryption, guessed tokenizer
# split, or association based merely on time/model similarity.
GATEWAY_CONTEXT_SIZES = """
SELECT request_id AS model_call_id,occurred_at,workflow_phase,agent_role,requested_model,
       status,input_tokens AS provider_input_tokens,output_tokens AS provider_output_tokens,
       context_request_bytes AS normalized_request_bytes,
       context_instruction_bytes AS instruction_message_bytes,
       context_user_bytes AS user_role_message_bytes,
       context_assistant_bytes AS assistant_role_message_bytes,
       context_tool_result_bytes AS tool_result_message_bytes,
       context_other_message_bytes AS other_message_bytes,
       context_schema_bytes AS tool_definition_array_bytes,
       context_overhead_bytes AS envelope_other_bytes,
       context_reserved_output_tokens AS reserved_output_tokens,
       CASE WHEN context_request_bytes IS NOT NULL THEN 'gateway_normalized_json' END AS measurement,
       CASE WHEN deployed_sha ~ '^[0-9a-f]{40}$' THEN deployed_sha END AS deployed_sha,
       deployment_id
FROM model_usage_events
WHERE origin_key=$1 AND origin_request_id=$2
ORDER BY occurred_at DESC,request_id DESC LIMIT 101
"""

CALLBACK_TOOL_FAILURES = """
WITH calls AS (
""" + " UNION ALL ".join("(" + sql + ")" for sql in (
    CALLBACK_EVENTS, FAILED_CALLBACK_EVENTS, FAILED_WORKFLOW_CALLBACK_EVENTS
)) + """
)
SELECT source,goal_id,phase,recorded_at,sequence,family,outcome,error_code,
       started_offset_ms,duration_ms
FROM calls WHERE kind='tool' AND outcome IN ('failed','unknown','approval_required','unfinished')
ORDER BY recorded_at,source,goal_id,phase,sequence LIMIT 513
"""

# Recent, bounded chat-only sample; counts refer to callback observations,
# not unique incidents, provider dispatches, or an exhaustive failure history.
RECENT_CALLBACK_FAILURE_GROUPS = """
WITH sampled AS MATERIALIZED (
    SELECT owner_id,request_id,updated_at,
           CASE WHEN status='uncertain' THEN failure_evidence->'execution_telemetry'
                ELSE response->'execution_telemetry' END AS telemetry
    FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '30 days'
      AND status IN ('completed','uncertain')
    ORDER BY updated_at DESC,owner_id,request_id LIMIT 1000
), failures AS (
    SELECT s.owner_id,s.request_id,s.updated_at,
           CASE WHEN e.event->>'family' IN ('prepare_mcp_action','describe_mcp_action','invoke_tool',
               'describe_tool','mcp_capability','computer_capability','artifact_capability',
               'operly_capability','persistent_capability','web_search','web_fetch','read_file',
               'write_file','edit_file','ls','glob','grep','task','eval')
               THEN e.event->>'family' ELSE 'other' END AS family,
           e.event->>'outcome' AS outcome,
           """ + CALLBACK_ERROR_EXPRESSION + """ AS error_code
    FROM sampled s
    CROSS JOIN LATERAL generate_series(0,
       CASE WHEN jsonb_typeof(s.telemetry->'call_observations')='array'
            THEN least(jsonb_array_length(s.telemetry->'call_observations'),256)-1
            ELSE -1 END) AS i(idx)
    CROSS JOIN LATERAL (SELECT (s.telemetry->'call_observations')->i.idx AS event) AS e
    WHERE e.event->>'kind'='tool'
      AND e.event->>'outcome' IN ('failed','unknown','approval_required','unfinished')
)
SELECT family,outcome,error_code,count(*) AS observed_callbacks,
       count(DISTINCT (owner_id,request_id)) AS affected_requests,
       min(updated_at) AS first_receipt_at,max(updated_at) AS last_receipt_at
FROM failures GROUP BY family,outcome,error_code
ORDER BY observed_callbacks DESC,family,outcome,error_code LIMIT 101
"""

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
                 WHEN runtime_backend ~ '^namespace:[0-9a-f]{32}$' THEN 'namespace'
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

# Existing canary is a two-wake built-in arithmetic test, not general capability
# certification. Match the existing native canary status receipt contract.
CANARY_RECENT = """
WITH goals AS (
    SELECT goal_id,state,next_sequence,created_at,updated_at,blocked_reason
    FROM dz_native_canary_goals ORDER BY updated_at DESC,goal_id LIMIT 101
)
SELECT g.state,g.next_sequence,g.created_at,g.updated_at,
       g.blocked_reason IS NOT NULL AS has_blocked_reason,
       r.receipt_count,r.expected_receipts,r.latest_receipt_at,
       (g.state='completed' AND g.next_sequence=2 AND r.receipt_count=2
          AND r.expected_receipts=2 AND r.first_sequence=0 AND r.last_sequence=1)
           AS two_wake_receipt_contract_met
FROM goals g CROSS JOIN LATERAL (
    SELECT count(*) AS receipt_count,
           count(*) FILTER (WHERE tool_name='check_quadratic_gradient_step') AS expected_receipts,
           min(sequence) AS first_sequence,max(sequence) AS last_sequence,
           max(created_at) AS latest_receipt_at
    FROM dz_native_canary_receipts WHERE goal_id=g.goal_id
) r ORDER BY g.updated_at DESC,g.goal_id LIMIT 101
"""
GRAPH_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_execution_graphs
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain')
GROUP BY state ORDER BY state LIMIT 101
"""
GRAPH_RECEIPTS = """
SELECT CASE WHEN kind IN ('tool','report') THEN kind ELSE 'other' END AS step_kind,
       count(*) AS step_records,count(DISTINCT goal_id) AS goals,max(executed_at) AS latest_receipt
FROM dz_execution_graph_steps WHERE executed_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""
MCP_GOAL_STATES = """
SELECT state,count(*) AS goal_records,
       count(*) FILTER (WHERE blocked_reason IS NOT NULL) AS with_blocked_reason,
       count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS inflight_last_update_over_20m,
       max(updated_at) AS latest_update
FROM dz_personal_mcp_goals
WHERE created_at>=now()-interval '30 days' OR state IN ('preparing','active','inflight','uncertain','paused_budget')
GROUP BY state ORDER BY state LIMIT 101
"""
MCP_WAKE_RECEIPTS = """
SELECT CASE WHEN status IN ('completed','success','failed','blocked','uncertain','cancelled','incomplete')
            THEN status ELSE 'other' END AS recorded_status,
       count(*) AS receipt_records,count(DISTINCT goal_id) AS goals,max(created_at) AS latest_receipt
FROM dz_personal_mcp_receipts WHERE created_at>=now()-interval '30 days'
GROUP BY 1 ORDER BY 1 LIMIT 101
"""

DELIVERY_REQUEST = """
SELECT request_id,created_at,updated_at AS ledger_finalized_at,client_received_at,
       extract(epoch FROM (client_received_at-created_at))::double precision*1000
           AS admission_to_ack_ms,
       extract(epoch FROM (client_received_at-updated_at))::double precision*1000
           AS last_ledger_update_to_ack_ms
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
DELIVERY_COVERAGE = """
SELECT count(*) AS stored_responses,
       count(client_received_at) AS client_acknowledgments,
       count(*) FILTER (WHERE client_received_at IS NULL) AS without_acknowledgment,
       round(percentile_cont(0.95) WITHIN GROUP
           (ORDER BY extract(epoch FROM (client_received_at-created_at))*1000))::bigint
           AS p95_admission_to_ack_ms
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '24 hours'
"""
# Each source retains only its latest durable state, not every state transition.
ACTIVITY_CHAT = """
SELECT updated_at AS observed_at,'chat_request' AS family,request_id,status AS state,
       created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,request_id LIMIT 101
"""
ACTIVITY_WORKFLOW = """
SELECT updated_at AS observed_at,'workflow' AS family,request_id,state,created_at,goal_id
FROM dz_native_workflows WHERE updated_at>=now()-interval '24 hours'
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
ACTIVITY_INFERENCE = """
SELECT occurred_at AS observed_at,'inference' AS family,origin_request_id AS request_id,
       status AS state,occurred_at AS created_at,NULL::uuid AS goal_id
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
ORDER BY occurred_at DESC,request_id LIMIT 101
"""
ACTIVITY_DELIVERY = """
SELECT client_received_at AS observed_at,'client_ack' AS family,request_id,
       'acknowledged' AS state,created_at,NULL::uuid AS goal_id
FROM dz_first_party_chat_requests WHERE client_received_at>=now()-interval '24 hours'
ORDER BY client_received_at DESC,request_id LIMIT 101
"""
INCIDENT_WORKFLOWS = """
SELECT goal_id,request_id,state,next_sequence,created_at,updated_at,
       failure_report IS NOT NULL AS has_failure_report,
       blocked_reason IS NOT NULL AS has_blocked_reason
FROM dz_native_workflows
WHERE (state IN ('blocked','cancelled','uncertain') AND updated_at>=now()-interval '30 days')
OR (state='inflight' AND updated_at<now()-interval '20 minutes')
ORDER BY updated_at DESC,goal_id LIMIT 101
"""
# Fixed default warning thresholds, not a statistical anomaly detector.
# Full aggregate denominators; never infer counts from the truncated feed.
ALERT_REQUESTS = """
SELECT count(*) FILTER (WHERE status='accepted' AND updated_at<now()-interval '20 minutes')
           AS stale_accepted,
       count(*) FILTER (WHERE status='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_first_party_chat_requests
"""
ALERT_INFERENCE = """
SELECT count(*) AS calls,count(*) FILTER (WHERE status<>'ok') AS non_ok,
       count(*) FILTER (WHERE provider_cost_usd IS NULL) AS missing_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '1 hour'
"""
ALERT_OUTBOX = """
SELECT count(*) FILTER (WHERE sent_at IS NULL AND created_at<now()-interval '20 minutes')
           AS old_pending,
       count(*) FILTER (WHERE sent_at IS NULL AND attempts>=20) AS retry_exhausted
FROM dz_event_outbox
"""
ALERT_WORKFLOWS = """
SELECT count(*) FILTER (WHERE state='inflight' AND updated_at<now()-interval '20 minutes')
           AS stale_inflight,
       count(*) FILTER (WHERE state='uncertain' AND updated_at>=now()-interval '1 hour')
           AS recent_uncertain
FROM dz_native_workflows
"""


def alert_rules(sources):
    def count(source, key):
        report = sources.get(source, {})
        rows = report.get("rows", [])
        value = rows[0].get(key) if report.get("state")=="available" and rows else None
        return value if type(value) is int and value>=0 else None
    rules = (
        ("stale_chat", "requests", "stale_accepted", 1),
        ("uncertain_chat", "requests", "recent_uncertain", 1),
        ("stale_workflow", "workflows", "stale_inflight", 1),
        ("uncertain_workflow", "workflows", "recent_uncertain", 1),
        ("old_outbox", "outbox", "old_pending", 1),
        ("outbox_retry_exhausted", "outbox", "retry_exhausted", 1),
    )
    rows = []
    for rule,source,key,threshold in rules:
        value=count(source,key)
        rows.append({"rule":rule,"value":value,"threshold":threshold,
                     "status":"unknown" if value is None else "warning" if value>=threshold else "clear"})
    calls,failures=count("inference","calls"),count("inference","non_ok")
    rate=round(failures/calls*100,2) if calls and failures is not None else None
    status="unknown" if calls is None or failures is None else (
        "insufficient_sample" if calls<20 else "warning" if rate>=10 else "clear")
    rows.append({"rule":"inference_non_ok_percent","value":rate,"threshold":10,"status":status})
    return _safe(rows,100)

# Operator-provided finalized invoice summaries. The operator must establish that
# each provider total covers this ledger's account/scope and exact UTC period.
# No claim of a provider API/invoice fetch is made.
INVOICE_USAGE = """
SELECT count(*) AS recorded_calls,count(provider_cost_usd) AS calls_with_cost,
       sum(provider_cost_usd)::text AS reported_cost_usd
FROM model_usage_events
WHERE provider=$1 AND occurred_at >= $2 AND occurred_at < $3
"""


def invoice_inputs(raw):
    import json
    import re
    from datetime import date
    from decimal import Decimal
    if not raw or len(raw)>24000:
        return None
    rows=json.loads(raw)
    if not isinstance(rows,list) or not 1<=len(rows)<=6:
        raise ValueError("Invalid invoice summaries")
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"provider","period_start","period_end","amount_usd","scope_confirmed"}:
            raise ValueError("Invalid invoice summary")
        provider=row["provider"]
        if not isinstance(provider,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",provider):
            raise ValueError("Invalid provider")
        if row["scope_confirmed"] is not True:
            raise ValueError("Invoice scope not confirmed")
        start=date.fromisoformat(row["period_start"])
        end=date.fromisoformat(row["period_end"])
        if not 1<=(end-start).days<=366 or end>datetime.now(timezone.utc).date():
            raise ValueError("Invalid finalized period")
        amount=row["amount_usd"]
        if not isinstance(amount,str) or not re.fullmatch(r"[0-9]{1,12}([.][0-9]{1,8})?",amount):
            raise ValueError("Invalid USD total")
        if any(p==provider and start<e and end>s for p,s,e,_ in out):
            raise ValueError("Overlapping invoices")
        out.append((provider,start,end,Decimal(amount)))
    return out


async def invoice_report(connect):
    import os
    from datetime import time
    from decimal import Decimal
    try:
        inputs=invoice_inputs(os.getenv("DRAGONZPYDER_ADMIN_INVOICE_TOTALS_JSON",""))
    except (ValueError,TypeError,KeyError,OverflowError):
        return {"state":"unavailable","rows":[],"truncated":False}
    if inputs is None:
        return {"state":"unavailable","rows":[],"truncated":False}
    async def one(provider,start,end,amount):
        usage=await _read(connect,INVOICE_USAGE,provider,
            datetime.combine(start,time.min,tzinfo=timezone.utc),
            datetime.combine(end,time.min,tzinfo=timezone.utc),limit=1)
        row=usage["rows"][0] if usage["state"]=="available" and usage["rows"] else {}
        cost=row.get("reported_cost_usd")
        complete=(row.get("recorded_calls") is not None and
                  row["recorded_calls"]==row.get("calls_with_cost"))
        # Empty ledger means no recorded calls, not proof of zero spend.
        return {"provider":provider,"period_start":start.isoformat(),"period_end_exclusive":end.isoformat(),
                "operator_supplied_invoice_usd":str(amount),"recorded_cost_usd":cost,
                "recorded_calls":row.get("recorded_calls"),"calls_with_cost":row.get("calls_with_cost"),
                "ledger_cost_fields_complete":complete if row else None,
                "difference_usd":str(amount-Decimal(cost)) if cost is not None else None,
                "invoice_source":"operator_supplied_not_provider_verified",
                "usage_state":usage["state"]}
    # Bound connection fan-out and total read duration (at most six invoice periods).
    rows=[]
    for i in range(0,len(inputs),3):
        rows.extend(await asyncio.gather(*(one(*args) for args in inputs[i:i+3])))
    return _safe(rows,6)

# A denominator of persisted completed responses, not all incoming requests.
RECEIPT_INTEGRITY = """
WITH recent AS (
    SELECT response->'execution_telemetry' AS t
    FROM dz_first_party_chat_requests
    WHERE status='completed' AND created_at>=now()-interval '30 days'
)
SELECT count(*) AS stored_responses,
       count(*) FILTER (WHERE jsonb_typeof(t)='object') AS callback_receipts,
       count(*) FILTER (WHERE jsonb_typeof(t->'call_observations')='array') AS with_call_observations,
       count(*) FILTER (WHERE t->>'callback_observation_complete'='true') AS callback_complete_flag,
       count(*) FILTER (WHERE t->>'relationship_tracking_complete'='true') AS ancestry_complete_flag,
       count(*) FILTER (WHERE jsonb_typeof(t->'selection_events')='array') AS with_selection_field,
       count(*) FILTER (WHERE jsonb_typeof(t->'boundary_events')='array') AS with_boundary_field,
       count(*) FILTER (WHERE t->>'call_observations_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'call_observations_omitted' <> '0') AS with_omitted_calls,
       count(*) FILTER (WHERE t->>'selection_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'selection_events_omitted' <> '0') AS with_omitted_selections,
       count(*) FILTER (WHERE t->>'boundary_events_omitted' ~ '^[0-9]{1,9}$'
                          AND t->>'boundary_events_omitted' <> '0') AS with_omitted_boundaries
FROM recent
"""
VOICE_CORRELATION = """
SELECT count(*) AS recorded_audio_calls,
       count(origin_request_id) AS with_origin_request,
       count(origin_key) AS with_owner_origin_key,
       count(*) FILTER (WHERE operation='transcription') AS transcription_calls,
       count(*) FILTER (WHERE operation='speech') AS speech_calls,
       count(*) FILTER (WHERE status<>'ok') AS non_ok
FROM model_usage_events WHERE app_id='agent-voice'
AND occurred_at>=now()-interval '30 days'
"""

CLIENT_TIMINGS = """
SELECT request_id,client_received_at,
       CASE WHEN client_delivery_metrics->>'first_delta_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'first_delta_ms')::integer END AS first_content_ms,
       CASE WHEN client_delivery_metrics->>'applied_ms' ~ '^[0-9]{1,7}$'
            THEN (client_delivery_metrics->>'applied_ms')::integer END AS applied_ms,
       CASE WHEN client_delivery_metrics->>'visible_at_apply' IN ('true','false')
            THEN (client_delivery_metrics->>'visible_at_apply')::boolean END AS visible_at_apply
FROM dz_first_party_chat_requests WHERE request_id=$1 AND status='completed'
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
LIMIT 21
"""
CLIENT_TIMING_COVERAGE = """
WITH recent AS (
    SELECT client_delivery_metrics AS m
    FROM dz_first_party_chat_requests WHERE status='completed'
      AND created_at>=now()-interval '24 hours'
), timings AS (
    SELECT CASE WHEN m->>'first_delta_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'first_delta_ms')::integer END AS first_content_ms,
           CASE WHEN m->>'applied_ms' ~ '^[0-9]{1,7}$'
                THEN (m->>'applied_ms')::integer END AS applied_ms,
           m->>'visible_at_apply'='true' AS visible
    FROM recent
)
SELECT count(*) AS stored_responses,count(first_content_ms) AS with_first_content,
       count(applied_ms) AS with_apply_timing,
       count(*) FILTER (WHERE applied_ms IS NOT NULL AND visible) AS visible_at_apply,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY first_content_ms))::bigint AS p95_first_content_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY applied_ms))::bigint AS p95_applied_ms
FROM timings
"""

# Independent cross-store correlation: use owner keys internally, never expose
# them. One sampled completed request is a denominator, not one model call.
ORIGIN_SAMPLE = """
SELECT owner_id,request_id,
       CASE WHEN response->'execution_telemetry'->>'model_started' ~ '^[0-9]{1,9}$'
       THEN (response->'execution_telemetry'->>'model_started')::integer END AS model_started
FROM dz_first_party_chat_requests
WHERE status='completed' AND created_at>=now()-interval '30 days'
ORDER BY created_at DESC,owner_id,request_id LIMIT 100
"""
ORIGIN_SAMPLE_USAGE = """
SELECT origin_key,count(*) AS recorded_calls,
       count(*) FILTER (WHERE operation='chat') AS chat_calls,
       count(*) FILTER (WHERE nullif(trace_id,'') IS NOT NULL) AS trace_id_calls
FROM model_usage_events WHERE origin_key=ANY($1::text[])
GROUP BY origin_key
"""
ORIGIN_BY_OPERATION = """
SELECT app_id,operation,count(*) AS recorded_calls,
       count(origin_request_id) AS with_request_id,
       count(origin_key) AS with_origin_key,
       count(nullif(trace_id,'')) AS with_trace_id,
       count(provider_cost_usd) AS with_cost
FROM model_usage_events WHERE occurred_at>=now()-interval '30 days'
GROUP BY app_id,operation ORDER BY recorded_calls DESC,app_id,operation LIMIT 101
"""


async def origin_integrity(application_db,usage_db):
    from agent_platform.inference_telemetry import origin_key
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    try:
        async with asyncio.timeout(8):
            async with application_db() as db:
                async with db.transaction(readonly=True):
                    sample=await db.fetch(ORIGIN_SAMPLE)
            if not sample:
                return _safe([{"sampled_completed_requests":0,
                    "with_any_metered_call":0,"with_observed_model_start":0,
                    "model_started_with_chat_meter":0,"model_started_without_chat_meter":0}],1)
            keys={origin_key(r["owner_id"],r["request_id"]):r["model_started"] for r in sample}
            async with usage_db() as db:
                async with db.transaction(readonly=True):
                    rows=await db.fetch(ORIGIN_SAMPLE_USAGE,list(keys))
            matched={r["origin_key"]:r for r in rows}
            started={key for key,count in keys.items() if count is not None and count>0}
            return _safe([{"sampled_completed_requests":len(keys),
                "with_any_metered_call":len(matched),
                "with_observed_model_start":len(started),
                "model_started_with_chat_meter":sum(key in matched and matched[key]["chat_calls"]>0 for key in started),
                "model_started_without_chat_meter":sum(key not in matched or matched[key]["chat_calls"]==0 for key in started)}],1)
    except Exception:
        return unavailable

# Monthly longitudinal evidence for pseudonymous selected connections. This
# samples retained bounded receipts, including uncertainty and failure.
MCP_CONNECTION_HISTORY = """
WITH receipts AS (
    SELECT response->'execution_telemetry' AS t,updated_at AS at
    FROM dz_first_party_chat_requests WHERE status='completed'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at
    FROM dz_first_party_chat_requests WHERE status='uncertain'
    AND updated_at>=now()-interval '30 days'
    UNION ALL
    SELECT report->'execution_telemetry',created_at FROM dz_native_workflow_phases
    WHERE created_at>=now()-interval '30 days'
    UNION ALL
    SELECT failure_evidence->'execution_telemetry',updated_at FROM dz_native_workflows
    WHERE updated_at>=now()-interval '30 days' AND state IN ('blocked','uncertain','cancelled')
    AND failure_evidence->>'phase'=next_sequence::text
), events AS (
    SELECT at,e.event FROM receipts r CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(r.t->'boundary_events')='array' THEN r.t->'boundary_events'
             ELSE '[]'::jsonb END) AS e(event)
    WHERE e.event->>'stage' IN ('mcp_describe','mcp_invoke')
    AND e.event->>'connection_key' ~ '^[0-9a-f]{64}$'
    AND e.event->>'outcome' IN ('returned','failed','denied','cancelled','unknown','unconfirmed')
), timings AS (
    SELECT at,event->>'connection_key' AS connection_key,event->>'stage' AS stage,
           event->>'outcome' AS outcome,
           CASE WHEN event->>'duration_ms' ~ '^[0-9]{1,10}([.][0-9]{1,3})?$'
                THEN (event->>'duration_ms')::double precision END AS duration_ms
    FROM events
)
SELECT left(connection_key,20) AS connection_reference,stage,
       count(*) AS observed_operations,
       count(*) FILTER (WHERE outcome='returned') AS returned,
       count(*) FILTER (WHERE outcome='failed') AS failed,
       count(*) FILTER (WHERE outcome='denied') AS denied,
       count(*) FILTER (WHERE outcome NOT IN ('returned','failed','denied')) AS other_outcomes,
       count(duration_ms) AS timed_operations,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms))::bigint AS p95_ms,
       min(at) AS first_seen,max(at) AS last_seen
FROM timings GROUP BY connection_key,stage
ORDER BY observed_operations DESC,connection_reference,stage LIMIT 101
"""

# Full keys are internal only for provider matching. Public history continues
# to expose only the existing shortened pseudonymous connection reference.
MCP_CONNECTION_HISTORY_INTERNAL = MCP_CONNECTION_HISTORY.replace(
    "left(connection_key,20) AS connection_reference",
    "connection_key AS connection_reference"
)

TRACE_EXPORT_SAMPLE = """
SELECT trace_id,max(occurred_at) AS latest_event
FROM model_usage_events WHERE occurred_at>=now()-interval '24 hours'
AND occurred_at<now()-interval '15 minutes'
AND trace_id ~ '^[0-9a-f]{32}$'
AND trace_id<>replace(request_id::text,'-','')
GROUP BY trace_id ORDER BY latest_event DESC,trace_id LIMIT 5
"""


async def trace_readback(usage_db):
    import os
    import httpx
    unavailable={"state":"unavailable","rows":[],"truncated":False}
    host=os.getenv("DRAGONZPYDER_LANGFUSE_HOST","").rstrip("/")
    public=os.getenv("DRAGONZPYDER_LANGFUSE_PUBLIC_KEY","")
    secret=os.getenv("DRAGONZPYDER_LANGFUSE_SECRET_KEY","")
    # Fixed allowlist; never send exporter credentials to an arbitrary host.
    if host not in {"https://cloud.langfuse.com","https://us.cloud.langfuse.com",
                    "https://jp.cloud.langfuse.com","https://hipaa.cloud.langfuse.com"} or not public or not secret:
        return unavailable
    sample=await _read(usage_db,TRACE_EXPORT_SAMPLE,limit=5)
    if sample["state"]!="available":
        return unavailable
    try:
        async with asyncio.timeout(6):
            async with httpx.AsyncClient(timeout=4,follow_redirects=False,trust_env=False) as http:
                async def check(row):
                    try:
                        r=await http.get(host+"/api/public/v2/observations",
                            params={"traceId":row["trace_id"],"fields":"core","limit":1},
                            auth=(public,secret))
                        if r.status_code!=200:
                            return "unknown"
                        data=r.json().get("data")
                        if not isinstance(data,list):
                            return "unknown"
                        if not data:
                            return "not_found"
                        if any(isinstance(x,dict) and x.get("traceId")==row["trace_id"] for x in data):
                            return "found"
                        return "unknown"
                    except Exception:
                        return "unknown"
                states=await asyncio.gather(*(check(row) for row in sample["rows"]))
        return _safe([{"sampled_traces":len(states),"found":states.count("found"),
                       "not_found":states.count("not_found"),"unknown":states.count("unknown")}],1)
    except Exception:
        return unavailable


VOICE_PLAYBACK_COVERAGE = """
SELECT count(*) AS attempted_segments,count(playback_ended_at) AS client_reported_ended,
       count(*) FILTER (WHERE playback_ended_at IS NULL) AS without_playback_receipt
FROM dz_openrouter_voice_speech WHERE created_at>=now()-interval '24 hours'
"""

CLIENT_ACTIVITY_DAILY = """
SELECT day::text AS day,surface,event,sum(event_count)::bigint AS reported_events,
       count(DISTINCT owner_id) AS reporting_owners,
       count(*) FILTER (WHERE event_count=1000) AS capped_owner_days
FROM dz_client_daily_activity
WHERE day>=((now() AT TIME ZONE 'UTC')::date-29)
GROUP BY day,surface,event ORDER BY day DESC,surface,event LIMIT 241
"""

# Append-only callback journal is independent of completion receipts.
JOURNAL_EVENTS = """
SELECT j.attempt_id,j.goal_id,j.phase,j.ordinal,j.event,j.kind,j.family,
       j.offset_ms,j.duration_ms,j.outcome,j.omitted,j.recorded_at,
       CASE WHEN to_jsonb(j)->>'deployed_sha' ~ '^[0-9a-f]{40}$'
            THEN to_jsonb(j)->>'deployed_sha' END AS deployed_sha,
       CASE WHEN to_jsonb(j)->>'deployment_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            THEN (to_jsonb(j)->>'deployment_id')::uuid END AS deployment_id
FROM dz_execution_journal j
JOIN dz_first_party_chat_requests r ON r.owner_id=j.owner_id AND r.request_id=j.request_id
WHERE j.request_id=$1
AND (SELECT count(*) FROM dz_first_party_chat_requests WHERE request_id=$1)=1
ORDER BY j.recorded_at,j.attempt_id,j.ordinal LIMIT 1025
"""
JOURNAL_ATTENTION = """
WITH attempts AS (
    SELECT attempt_id,request_id,goal_id,phase,min(recorded_at) AS first_record,
           max(recorded_at) AS latest_record,
           bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal
    WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id,request_id,goal_id,phase
)
SELECT * FROM attempts WHERE NOT has_end AND latest_record<now()-interval '2 minutes'
ORDER BY latest_record DESC,attempt_id LIMIT 101
"""
JOURNAL_COVERAGE = """
WITH attempts AS (
    SELECT attempt_id,bool_or(event='scope_started') AS has_start,
           bool_or(event='scope_ended') AS has_end,
           max(recorded_at) AS latest_record,
           count(*) FILTER (WHERE event='writer_checkpoint') AS checkpoints,
           max(ordinal-1000) FILTER (WHERE event='writer_checkpoint') AS highest_checkpoint,
           max(omitted) AS max_reported_omissions,
           count(*) FILTER (WHERE event='callback_started') AS callback_starts,
           count(*) FILTER (WHERE event='callback_finished') AS callback_finishes
    FROM dz_execution_journal WHERE recorded_at>=now()-interval '30 days'
    GROUP BY attempt_id
)
SELECT count(*) AS observed_attempts,count(*) FILTER (WHERE has_start) AS with_start,
       count(*) FILTER (WHERE has_end) AS with_end,
       count(*) FILTER (WHERE NOT has_end AND latest_record<now()-interval '2 minutes') AS stale_without_end,
       count(*) FILTER (WHERE checkpoints<highest_checkpoint) AS with_checkpoint_gaps,
       count(*) FILTER (WHERE max_reported_omissions>0) AS with_reported_omissions,
       sum(callback_starts)::bigint AS callback_starts,
       sum(callback_finishes)::bigint AS callback_finishes
FROM attempts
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


async def evidence(ledger, view, request_id=None, *, filters=None, request=None):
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
        if filters is None:
            result["sources"]["requests"] = await _read(_conversation_db, RECENT)
        else:
            start,end,conversation,offset = filters
            report = await _read(_conversation_db,FILTERED_RECENT,start,end,conversation,offset)
            result["sources"]["requests"] = report
            result["pagination"] = {"offset":offset,"next_offset":offset+100 if report["truncated"] and offset<100000 else None,
                                    "start":start.date().isoformat(),"end":(end-timedelta(days=1)).date().isoformat(),
                                    "conversation_id":str(conversation) if conversation else None}
        result["note"] = ("Up to 100 persisted requests per page; not a live request census. "
                          "Ledger completed means a response was stored, not that its objective succeeded. "
                          "Ledger elapsed time is creation to last update, not end-user latency.")
    elif view == "conversation":
        if filters is None:raise ValueError("Conversation UUID required")
        conversation,cutoff,offset=filters
        report=await _read(_conversation_db,CONVERSATION_REQUESTS,conversation,cutoff,offset)
        result["sources"]["requests"]=report
        result["conversation_id"]=str(conversation)
        result["pagination"]={"offset":offset,"snapshot":cutoff.isoformat(),
            "next_offset":offset+100 if report["state"]=="available" and report["truncated"] and offset<100000 else None}
        result["note"]=("Exact conversation request inventory across retained history; no inference. "
            "Read each request by its UUID for detailed diagnostics. The cutoff excludes later creations; "
            "updates and retention may change between reads. Missing sources are unknown.")
    elif view == "request":
        requests = await _read(_conversation_db, REQUEST, request_id, limit=20)
        result["sources"]["requests"] = requests
        if requests["state"] == "available" and len(requests["rows"]) == 1:
            names = ("workflows", "tool_events", "callback_receipts", "callback_events",
                     "failure_diagnostic", "failed_callback_receipts", "failed_callback_events",
                     "failed_workflow_callback_receipts", "failed_workflow_callback_events", "browser_delivery",
                     "tool_selection", "failed_chat_tool_selection", "failed_workflow_tool_selection",
                     "subsystem_boundaries", "failed_chat_boundaries", "failed_workflow_boundaries", "browser_client_timings", "durable_execution_journal")
            reports = await asyncio.gather(
                _read(_conversation_db, WORKFLOWS, request_id),
                _read(_conversation_db, TOOL_EVENTS, request_id, limit=512),
                _read(_conversation_db, CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_CHAT, request_id, limit=20),
                _read(_conversation_db, FAILED_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_RECEIPTS, request_id),
                _read(_conversation_db, FAILED_WORKFLOW_CALLBACK_EVENTS, request_id, limit=512),
                _read(_conversation_db, DELIVERY_REQUEST, request_id, limit=20),
                _read(_conversation_db, SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_SELECTION_EVENTS, request_id, limit=256),
                _read(_conversation_db, BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, FAILED_WORKFLOW_BOUNDARY_EVENTS, request_id, limit=256),
                _read(_conversation_db, CLIENT_TIMINGS,request_id,limit=20),
                _read(_conversation_db, JOURNAL_EVENTS,request_id,limit=1024))
            result["sources"].update(zip(names, reports))
            diagnostic_names = ("tool_failure_details","context_attribution","retry_history",
                                "deployed_revisions","termination_details","diagnostic_coverage","callback_tool_failures","configured_scoped_limits","observed_invocation_limits")
            diagnostic_reports = await asyncio.gather(*(
                _read(_conversation_db,sql,request_id,limit=limit) for sql,limit in (
                    (TOOL_FAILURE_DETAILS,256),(CONTEXT_ATTRIBUTION,256),(RETRY_HISTORY,256),
                    (DEPLOYED_REVISIONS,256),(TERMINATION_DETAILS,256),(DIAGNOSTIC_COVERAGE,1),(CALLBACK_TOOL_FAILURES,512),(SCOPED_EXECUTION_LIMITS,256),(INVOCATION_LIMITS,256))))
            result["sources"].update(zip(diagnostic_names,diagnostic_reports))
            result["sources"]["gateway_context_sizes"]={"state":"unavailable","rows":[],"truncated":False}
            try:
                key = await _origin_key(_conversation_db, request_id)
                if key:
                    result["sources"]["gateway_context_sizes"] = await _read(
                        usage_db,GATEWAY_CONTEXT_SIZES,key,request_id)
                    async with asyncio.timeout(5):
                        result["inference"] = await ledger.observations(origin_key=key,request_id=request_id,limit=100)
                else:
                    result["inference"] = None
            except Exception:
                result["inference"] = None
            result["note"] = ("Inference correlation is owner-derived; older unlinked calls are excluded. "
                              "Callback receipts exist only when persisted; older receipts may lack per-call "
                              "observations. Offsets and durations are relative to each collector, "
                              "not wall-clock spans or proof of complete execution. "
                              "Root stream tool events overlap callback observations; do not sum them. "
                              "Selection counts describe the harness boundary, not verified provider acceptance. "
                              "Callback ancestry links only within each collector, not a complete distributed trace. "
                              "Termination codes are allowlisted observations, not inferred root causes; callback token totals are not per-source attribution or billing. Detailed diagnostics depend on producer receipt coverage; missing fields are unknown. Gateway context sizes partition normalized JSON bytes, not tokenizer counts or exact outbound provider wire bytes. User/assistant roles may include history. "
                              "Journal records are best-effort writer commits, not dispatch or external-effect receipts; "
                              "the most recent batch can be lost on a crash. Journal deployment identity is recorded by the process that observed the execution; missing identity is unknown.")
        else:
            # An absent or inaccessible application ledger must not hide
            # whether the gateway independently observed the origin UUID.
            # Return aggregate metadata only: no owner, trace or call IDs.
            if requests["state"] != "available":
                reason = "Application request lookup unavailable"
            elif not requests["rows"]:
                reason = "No persisted application request matched"
            else:
                reason = "Multiple persisted application requests matched"
            result["sources"]["uncorrelated_gateway_coverage"] = await _read(
                usage_db, """SELECT count(*) AS recorded_calls,
                    count(nullif(trace_id,'')) AS with_trace_id,
                    min(occurred_at) AS first_observed_at,
                    max(occurred_at) AS last_observed_at
                    FROM model_usage_events WHERE origin_request_id=$1""",
                request_id, limit=1)
            result["note"] = (reason + ". Gateway counts are independent evidence only; "
                              "owner-scoped call details remain withheld until exactly one "
                              "persisted application request is resolved.")
        result["request_id"] = str(request_id)
    elif view == "tools":
        summary, coverage = await asyncio.gather(_read(_conversation_db, TOOL_SUMMARY),
                                                  _read(_conversation_db, TOOL_COVERAGE, limit=1))
        result["sources"] = {"tool_summary": summary, "snapshot_coverage": coverage}
        result["sources"]["managed_mcp_connection_history"]=await _read(_conversation_db,MCP_CONNECTION_HISTORY)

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
    elif view == "analytics":
        from admin_metrics import TOKEN_TOTALS,TOKEN_DAILY,attributed_tokens
        names=("retained_token_totals","daily_token_usage","engagement","daily_activity","attributed_daily_tokens")
        reports=await asyncio.gather(_read(usage_db,TOKEN_TOTALS,limit=1),_read(usage_db,TOKEN_DAILY,limit=90),
            _read(_conversation_db,PRODUCT_ACTIVITY,limit=1),_read(_conversation_db,PRODUCT_DAILY,limit=30),
            attributed_tokens(_conversation_db,usage_db))
        result["sources"].update(zip(names,reports))
        result["note"]=("UTC calendar days. Cumulative totals cover retained model usage records, not necessarily all historical consumption. "
            "Missing tokens are unknown, not zero. Daily average is known tokens per distinct owner of matched recent first-party chat origins; "
            "not a platform-wide average or a count of registered accounts. Scheduled and unlinked usage is not included in that average.")
    elif view == "errors":
        from admin_metrics import MODEL_ERRORS
        from admin_records import HTTP_ERRORS,HTTP_ERROR_GROUPS
        names=("recent_http_errors","http_error_groups","recent_model_failures","requests_needing_attention","workflow_attention","tool_failure_summary","client_daily_activity","stale_journal_attempts","recent_callback_failure_groups")
        reports=await asyncio.gather(_read(_conversation_db,HTTP_ERRORS),_read(_conversation_db,HTTP_ERROR_GROUPS),
            _read(usage_db,MODEL_ERRORS),_read(_conversation_db,REQUEST_ATTENTION),
            _read(_conversation_db,INCIDENT_WORKFLOWS),_read(_conversation_db,TOOL_SUMMARY),
            _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240),_read(_conversation_db,JOURNAL_ATTENTION),
            _read(_conversation_db,RECENT_CALLBACK_FAILURE_GROUPS))
        result["sources"].update(zip(names,reports))
        result["note"]=("Separate bounded sources for recent HTTP, model, request, workflow and tool failures. "
            "They can overlap; do not sum them into a unique incident count. HTTP history begins with journal deployment; "
            "handled logical failures may not have HTTP error status. Callback failure groups sample at most 1,000 recent chat receipts and 256 callbacks per receipt; workflow phases are excluded. Missing records do not establish success.")
    elif view == "mcp":
        from admin_metrics import mcp_inventory,mcp_accounts,mcp_observed_providers
        registry,connections,internal_history=await asyncio.gather(mcp_inventory(),
            mcp_accounts(request) if request is not None else asyncio.sleep(0,result={"state":"unavailable","rows":[],"truncated":False}),
            _read(_conversation_db,MCP_CONNECTION_HISTORY_INTERNAL))
        provider_operations=await mcp_observed_providers(request,internal_history,registry)
        history={**internal_history,"rows":[{**r,"connection_reference":r["connection_reference"][:20]}
                                            for r in internal_history["rows"]]}
        result["sources"].update({"reviewed_provider_catalog":registry,"connection_counts":connections,
            "recent_connection_operations":history,"observed_provider_operations":provider_operations})
        result["note"]=("Reviewed registry capabilities are not a live remote tool list or proof of account authorization. "
            "Connection state is persisted; an expired access token may be refreshable. Counts are grouped by provider and state; "
            "owners can appear in several groups. History is pseudonymous and bounded. Provider aggregates match retained describe/invoke observations to the current reviewed catalog and sampled connection inventory; describe may use a cache. Unmatched or omitted groups are unknown, not zero. No account secrets are returned.")
    elif view == "product":
        names = ("engagement", "daily_activity", "first_observed_retention")
        queries = ((PRODUCT_ACTIVITY, 1), (PRODUCT_DAILY, 30), (PRODUCT_RETENTION, 60))
        reports = await asyncio.gather(*(_read(_conversation_db, sql, limit=limit) for sql, limit in queries))
        result["sources"].update(zip(names, reports))
        result["sources"]["client_daily_activity"]=await _read(_conversation_db,CLIENT_ACTIVITY_DAILY,limit=240)
        result["note"] = ("Client activity is authenticated, capped and best-effort; navigation counts are requests to open a conversation, not confirmed visits. Client error reports have no payload. UTC calendar days; distinct persisted request owners, including possible test or imported "
                          "identities. First observed means first in retained request history, not registration. "
                          "D1/D7/D30 measure requests on the exact return day, only fully elapsed eligible days. "
                          "Reported task completion is not objective verification; absent dates are not inferred as zero.")
    elif view == "incidents":
        attention, failures, failure_coverage, failure_groups, workflow_attention = await asyncio.gather(
            _read(_conversation_db, REQUEST_ATTENTION), _read(usage_db, FAILURES),
            _read(_conversation_db, FAILURE_COVERAGE, limit=1), _read(_conversation_db, FAILURE_GROUPS),
            _read(_conversation_db, INCIDENT_WORKFLOWS))
        result["sources"] = {"requests_needing_attention": attention, "inference_failure_groups": failures,
                             "uncertain_request_diagnostic_coverage": failure_coverage,
                             "uncertain_request_failure_groups": failure_groups, "workflow_attention": workflow_attention}
        result["sources"]["stale_journal_attempts"] = await _read(_conversation_db, JOURNAL_ATTENTION)
        result["note"] = ("Journal attempts without a recent checkpoint or end marker require investigation, not automatic replay. "
                          "Recorded request uncertainty, reported incomplete/failed/cancelled tasks and accepted "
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
    elif view == "capabilities":
        names = ("native_two_wake_canary", "execution_graph_states", "execution_graph_receipts",
                 "scheduled_mcp_goal_states", "scheduled_mcp_receipts")
        queries = (CANARY_RECENT, GRAPH_STATES, GRAPH_RECEIPTS, MCP_GOAL_STATES, MCP_WAKE_RECEIPTS)
        reports = await asyncio.gather(*(_read(_conversation_db, sql) for sql in queries))
        result["sources"].update(zip(names, reports))
        result["note"] = ("Historical persisted capability evidence only. The native canary contract checks two "
                          "stored arithmetic wake receipts and completion state, not live service availability or "
                          "receipt payload integrity. No canary is dispatched here. Graph/MCP receipt counts "
                          "are not general success rates. Empty history means no matching records, not a failed or passed test.")
    elif view == "live":
        names=("chat_activity","workflow_activity","inference_activity","client_receipts")
        reports=await asyncio.gather(_read(_conversation_db, ACTIVITY_CHAT),
            _read(_conversation_db, ACTIVITY_WORKFLOW), _read(usage_db, ACTIVITY_INFERENCE),
            _read(_conversation_db, ACTIVITY_DELIVERY))
        result["sources"].update(zip(names,reports))
        combined=sorted((row for report in reports for row in report["rows"]),
                        key=lambda row:row["observed_at"],reverse=True)
        result["sources"]["combined_recent_activity"]=_safe(combined,100)
        result["sources"]["combined_recent_activity"]["truncated"] |= any(r["truncated"] for r in reports)
        if not any(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["state"]="unavailable"
        if not all(r["state"]=="available" for r in reports):
            result["sources"]["combined_recent_activity"]["partial_sources"]=True
        result["note"]=("24-hour polling view from persisted state and inference rows, not a lossless event bus. "
                        "Repeated state transitions can be overwritten. Per-source errors and truncation remain visible.")
    elif view == "delivery":
        a,b,voice=await asyncio.gather(_read(_conversation_db,DELIVERY_COVERAGE,limit=1),
            _read(_conversation_db,CLIENT_TIMING_COVERAGE,limit=1),
            _read(_conversation_db,VOICE_PLAYBACK_COVERAGE,limit=1))
        result["sources"]={"client_acknowledgments_24h":a,"browser_reported_timings_24h":b,
                           "voice_playback_receipts_24h":voice}
        result["note"]=( "First authenticated browser or Android acknowledgment after applying a completed native response. "
                        "Older, disconnected, voice-only or uninstrumented clients may not acknowledge. "
                         "Client timings are unverified elapsed measurements from the browser, not server spans. "
                        "Admission-to-ack includes execution and transport; first content is not provider TTFT or proof of human reading. "
                        "Missing acknowledgment is not proof of failed delivery.")
    elif view == "alerts":
        names=("requests","workflows","inference","outbox")
        reports=await asyncio.gather(_read(_conversation_db,ALERT_REQUESTS,limit=1),
            _read(_conversation_db,ALERT_WORKFLOWS,limit=1),_read(usage_db,ALERT_INFERENCE,limit=1),
            _read(_conversation_db,ALERT_OUTBOX,limit=1))
        result["sources"].update(zip(names,reports))
        result["sources"]["evaluated_rules"]=alert_rules(result["sources"])
        result["note"]=("Fixed initial attention thresholds: 20-minute stale records, uncertain records in the last hour, "
                        "outbox retries and at least 20 inference calls with 10% non-ok. "
                        "Warnings need investigation; they are not confirmed incidents. Unknown sources never clear a rule.")
    elif view == "invoices":
        result["sources"]["invoice_comparison"]=await invoice_report(usage_db)
        result["note"]=("Finalized USD provider invoice totals supplied by an operator via configuration, "
                        "not fetched or verified with the billing provider. Account scope must match the usage ledger. "
                        "Difference can reflect taxes, credits, unmetered usage, pricing changes or missing records. "
                        "No input means unavailable; no invoice total or zero spending is inferred. "
                        "Railway infrastructure invoices and other non-inference expenses are not covered.")
    elif view == "coverage":
        coverage, failures, receipts, voice, operations, origins, traces = await asyncio.gather(_read(usage_db, COVERAGE, limit=1),
            _read(usage_db, FAILURES),_read(_conversation_db, RECEIPT_INTEGRITY,limit=1),
            _read(usage_db, VOICE_CORRELATION,limit=1),_read(usage_db,ORIGIN_BY_OPERATION),
            origin_integrity(_conversation_db,usage_db),trace_readback(usage_db))
        result["sources"] = {"inference_coverage": coverage, "inference_failures": failures,
                             "completed_request_receipt_integrity":receipts,"voice_origin_coverage":voice,
                             "origin_coverage_by_operation":operations,"owner_correlated_request_sample":origins,
                             "langfuse_trace_readback_sample":traces}
        result["sources"]["durable_journal_coverage"] = await _read(_conversation_db,JOURNAL_COVERAGE,limit=1)
        from observability import export_health
        result["sources"]["local_export_counters"]=_safe([export_health()],1)
        result["note"] = ("30-day ledger field coverage only, not the percentage of real traffic captured. "
                          "A trace ID does not prove export or retention. Failure groups limited to 100. "
                          "Receipt-field coverage describes stored responses; flags reflect the collector’s local observations, "
                          "not proof that all operations were captured. Voice counts cover ledgered provider calls only. "
                          "Latest 100 completed request sample is independently matched to owner-derived usage origins. "
                          "A model callback without a chat meter may be rejected before dispatch or unmetered; "
                          "counts are not a billing discrepancy or proof of missing charges. "
                          "Langfuse readback samples up to five ledger traces aged at least 15 minutes; not found is "
                          "an investigation signal, not proof of loss, and found does not prove every span arrived. "
                          "Exporter counters are process-local; ended minus attempted includes queue backlog and loss.")
    else:
        raise ValueError("Unsupported evidence view")
    return result
