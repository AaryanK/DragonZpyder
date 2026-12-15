# Opt-in DragonZpyder Personal memory storage consolidation

Reuse the existing agent PostgreSQL service only when the operator independently
sets DRAGONZPYDER_MEM0_USE_AGENT_DATABASE=1 and
DRAGONZPYDER_MEM0_AGENT_DB_APPROVED=1, and does not also set a dedicated
memory DB URL. Provision pgvector, dedicated schema/role and tested backups
before activating. Existing explicit memory write consent remains mandatory.

This feature does NOT migrate Operly memories, conversation histories,
connected-provider credentials or artifacts, nor does it grant the LLM any
memory tools automatically. A separate per-user migration with canonical
IDs, scope consent, provenance, deletion and digest verification is still
required. The Operly computer runner remains workspace-scoped: a Personal
computer capability requires its own reviewed authorization policy.
No production database setting is changed by this commit.


## Native personal intelligence

The existing native owner-scoped memory table remains authoritative. One
additive settings table stores account recall, preference suggestion and
prior-history switches with an exact revision. Existing per-record recall
is preserved; suggestions and earlier-conversation retrieval default off.
Disabling account recall suppresses both native search and history search,
without deleting user-owned records. The optional Mem0 database and
embedding transport are unchanged; no native records are exported there.

Native retrieval ranks at most 200 permitted memories using exact phrase,
token and reviewed concept matches; up to five distinct recall groups are returned.
Equivalent complete saved preference statements and normalized exact copies
are consolidated on read, with the best matching source returned per group.
Original records and contradiction/provenance inspection remain intact;
no automatic deletion or background memory write occurs.
This is not embedding-based semantic search. The lazy user-context memory
section exposes a bounded explicit preference profile and contradictory
statements instead of inferring a single preference. Current task
instructions override the profile, and it never grants execution authority.
Corrections use the exact current content/recall SHA-256 fence and readback;
they do not create another memory. The digest is a content comparison,
not a chronological revision or immutable history. Existing deletion
removes only the saved record, not the original conversation.

Web preference suggestions use short explicit user statements (four
allowlisted interaction preference categories). The user opts in, reviews
and explicitly confirms each candidate. Already-saved exact statements are
suppressed; conflicting memories remain user-editable. No general automatic
extraction, inferred traits or unattended proactive execution is implied.
Web and Android use the same authenticated memory settings and CRUD service.
Android currently supports account settings and saved-memory management,
not the inline chat suggestion UI.

When separately opted in, the existing interactive user context facade
may search bounded prior native user messages through the existing
owner-bound checkpointer. It checks live consent and ownership before
reading and before returning, excludes current conversation, synthetic
and known server-augmented turns, and returns only relevant excerpts.
No new index of transcripts or background authority; search is partial
(eight prior conversations, 60 messages each, six-second checkpoint-read
budget). Archived histories and assistant/tool turns are excluded.

Authenticated staging: run the existing live acceptance runner with
`DZ_ACCEPTANCE_CASE=personal-memory` and its exact release, isolated HTTPS
staging and two clean disposable principals requirements. It verifies two
different explicit profiles, explicit confirmation, deduplication, mobile
browser-session readback, owner/CSRF/stale correction fences, recall pause
and cleanup. It is not a model response-tailoring benchmark, physical
Android test or live semantic/history-recall qualification.

### Project continuity

The existing user context can return the current assigned project's conversation titles and bounded native durable workflow objective/phase progress. It uses canonical project membership and workflow records, not a new memory store. It does not read plan arguments, receipts or other projects; blocked or uncertain recorded work may suggest review but never replay or activate a workflow. No general goal graph or background recommendation engine is claimed.

Explicit execution preferences may now express economy, speed or quality-first trade-offs and visible-progress or final-result updates. They remain user-reviewed, conflict-aware advisory context, not changes to gateway routes, budgets, verification or execution authority. Opt-in prior history search also uses the existing reviewed concept vocabulary; this is not general embedding retrieval.

The Web memory review and profile display recognize both execution preference categories, validate the category/value pair and retain explicit save/correction controls. Android's existing saved-memory editing can manage these records; a native structured profile/inline suggestion interface is not yet implemented.

Android also reads the existing confirmed-preference projection with source/choice validation and a consent revision recheck. It displays explicit values and conflicts in the existing account memory screen; it does not infer preferences locally or render the Web workspace.

## Optional offline semantic retrieval

The native foreground memory tool can now use a local, operator-provisioned SentenceTransformer model while preserving the authoritative saved memory table and account/per-record recall controls. Enable only after reviewing model weights and runtime resource usage: build with `INSTALL_LOCAL_SEMANTIC_MEMORY=1`, mount an approved local model directory read-only, set `DRAGONZPYDER_LOCAL_SEMANTIC_MEMORY_ENABLED=1` and `DRAGONZPYDER_LOCAL_SEMANTIC_MEMORY_MODEL` to its absolute path. The loader is local-files-only, disables remote code and requires safetensors; no text or vectors are sent to another service or persisted. One inference at a time, 64 distinct candidate groups, 48,000 characters, five-second response deadline; unavailable or invalid results fall back to lexical retrieval. Durable workflow memory remains unchanged. Recheck exact sources and authorization before returning. This is not general automatic knowledge extraction or a production-qualified model deployment; live resource and relevance evaluation is required.

The memory profile now includes a derived, non-destructive consolidated knowledge projection with exact source IDs. Only exact text and explicitly recognized equivalent preferences share groups. Contradictory or merely embedding-near facts do not merge. Equivalent preference suggestions are suppressed; a concurrent equivalent confirmation is rejected without creating a duplicate. The Web account shows the distinct-group count and reviewable equivalent records. No implicit historical learning, source deletion or new storage is introduced.

CI model qualification uses the immutable `sentence-transformers/all-MiniLM-L6-v2` revision `c9745ed1d9f207416be6d2e6f8de32d1f16199bf` with safetensors only. Its measured synthetic lexical-versus-hybrid retrieval comparison is distinct from paid generative-agent acceptance. No model weights are downloaded by the production inference path.

The first actual MiniLM comparison at `12534dc` retrieved 4/8 labeled targets in both arms and failed the quality gate. The next reviewed candidate is retrieval-trained `intfloat/e5-small-v2`, immutable revision `93da57dece4e396a19773b2658fe3ffdd358e5eb`, using explicit query/passage prefixes (`DRAGONZPYDER_LOCAL_SEMANTIC_MEMORY_PROFILE=e5-retrieval`). Its separate similarity threshold and ambiguity margin reflect the E5 score scale; unrelated-query negatives and per-case score evidence are required. Original sentence-similarity mode is preserved. No qualification result claimed until CI returns.

### Optional local episodic recall

The separately opted-in interactive history tool may reuse the existing local semantic worker when its operator-approved model is enabled. At most 24 recent eligible excerpts per conversation are sampled across the existing eight-conversation checkpoint scan, interleaved before the unchanged 64-group/48,000-character local model limit. The checkpoint read budget remains six seconds; optional local inference retains its independent five-second deadline and one-worker capacity. Exact lexical evidence is preserved, and source ownership and live account/history consent are rechecked before semantic processing and final disclosure. No new transcript store, embeddings persistence, external provider call, background authority, or automatic knowledge write. Exact-text grouping also preserves distinct case-sensitive free-text facts; only reviewed complete preference statements consolidate semantically. This is still bounded native history, not an exhaustive archive index.
