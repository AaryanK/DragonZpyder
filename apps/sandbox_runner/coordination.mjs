// Shared PostgreSQL coordination for authenticated runner operations.
// Use a dedicated database/role; never pass application DB credentials to a VM.
// Persistent uncertain claims are intentionally not reclaimed for execution.
import crypto from "node:crypto";
import postgres from "postgres";

const conflict = () => Object.assign(new Error("Computer operation conflict"), {statusCode:409});
const unavailable = () => Object.assign(new Error("Runner coordination unavailable"), {statusCode:503});
const digest = value => crypto.createHash("sha256").update(value).digest("hex");

export function openCoordination(dsn) {
  const sql = postgres(dsn, {max:8, connect_timeout:5, idle_timeout:20,
    connection:{statement_timeout:5000,lock_timeout:3000}});
  return {
    async init() {
      // Transaction-scoped DDL lock makes simultaneous replica initialization safe.
      await sql.begin(async tx => {
        await tx`SELECT pg_advisory_xact_lock(739184521::bigint)`;
        await tx`CREATE TABLE IF NOT EXISTS dz_runner_nonce (
          nonce_hash text PRIMARY KEY, expires_at timestamptz NOT NULL)`;
        await tx`CREATE INDEX IF NOT EXISTS dz_runner_nonce_expiry ON dz_runner_nonce(expires_at)`;
        await tx`CREATE TABLE IF NOT EXISTS dz_runner_operation (
          operation_key text PRIMARY KEY, scope_hash text NOT NULL, token text NOT NULL,
          kind text NOT NULL CHECK(kind IN ('create','tool','destroy')),
          state text NOT NULL CHECK(state IN ('inflight','uncertain','done')),
          updated_at timestamptz NOT NULL DEFAULT clock_timestamp())`;
      });
    },
    async initNamespace() {
      await sql.begin(async tx=>{
        await tx`SELECT pg_advisory_xact_lock(739184523::bigint)`;
        await tx`CREATE TABLE IF NOT EXISTS dz_namespace_session (
          id text PRIMARY KEY, scope_hash text NOT NULL, boot_id uuid NOT NULL,
          profile text NOT NULL CHECK(profile IN ('general','coding','data')),
          state text NOT NULL CHECK(state IN ('idle','running','destroyed')),
          expires_at timestamptz NOT NULL, operation_token uuid,
          updated_at timestamptz NOT NULL DEFAULT clock_timestamp())`;
      });
    },
    async initOwnerIdentities() {
      // Optional v2 identity allocator. Never recycle an assigned UID: a
      // dormant owner disk still contains files with that physical identity.
      await sql.begin(async tx=>{
        await tx`SELECT pg_advisory_xact_lock(739184524::bigint)`;
        await tx`CREATE SEQUENCE IF NOT EXISTS dz_computer_owner_uid_seq
          AS integer START 2000000000 MINVALUE 2000000000 MAXVALUE 2000999999 NO CYCLE`;
        await tx`CREATE TABLE IF NOT EXISTS dz_computer_owner_uid (
          owner_key text PRIMARY KEY CHECK(owner_key ~ '^[0-9a-f]{64}$'),
          physical_uid integer UNIQUE NOT NULL CHECK(physical_uid BETWEEN 2000000000 AND 2000999999))`;
      });
    },
    async ownerIdentity(ownerKey) {
      if(typeof ownerKey!=="string"||!(/^[0-9a-f]{64}$/).test(ownerKey))throw unavailable();
      return sql.begin(async tx=>{
        await tx`SELECT pg_advisory_xact_lock(hashtextextended(${ownerKey},739184524))`;
        const [existing]=await tx`SELECT physical_uid FROM dz_computer_owner_uid WHERE owner_key=${ownerKey}`;
        if(existing)return existing.physical_uid;
        const [allocated]=await tx`INSERT INTO dz_computer_owner_uid(owner_key,physical_uid)
          VALUES(${ownerKey},nextval('dz_computer_owner_uid_seq')::int) RETURNING physical_uid`;
        if(!allocated)throw unavailable();
        return allocated.physical_uid;
      });
    },
    async createNamespace(id,scopeHash,boot,profile,ttl,maxSessions=1) {
      // Shared host capacity across overlapping boots. Idle expired sessions
      // have no guest processes. Never reclaim running or uncertain work.
      if(!Number.isInteger(maxSessions)||maxSessions<1||maxSessions>8)throw unavailable();
      const hostPrefix=id.slice(0,36)+"%";
      return sql.begin(async tx=>{
        await tx`SELECT pg_advisory_xact_lock(hashtextextended(${hostPrefix},0))`;
        await tx`UPDATE dz_namespace_session SET state='destroyed',updated_at=clock_timestamp()
          WHERE id LIKE ${hostPrefix} AND state='idle' AND expires_at<=clock_timestamp()`;
        const [capacity]=await tx`SELECT count(*)::int AS count FROM dz_namespace_session
          WHERE id LIKE ${hostPrefix} AND state<>'destroyed'`;
        if(capacity.count>=maxSessions)throw conflict();
        const rows=await tx`INSERT INTO dz_namespace_session(id,scope_hash,boot_id,profile,state,expires_at)
          VALUES(${id},${scopeHash},${boot},${profile},'idle',clock_timestamp()+${ttl}*interval '1 second')
          ON CONFLICT DO NOTHING RETURNING *`;
        if(rows.length!==1)throw conflict();
        return rows[0];
      });
    },
    async namespaceStatus(id,scopeHash) {
      const rows=await sql`SELECT * FROM dz_namespace_session WHERE id=${id} AND scope_hash=${scopeHash}`;
      return rows[0]||null;
    },
    async namespaceAbsent(id,scopeHash,boot) {
      // Exact absent identity is retired before issuing a signed receipt.
      // A delayed create cannot resurrect this ID. Never retire running work.
      const rows=await sql`INSERT INTO dz_namespace_session(id,scope_hash,boot_id,profile,state,expires_at)
        VALUES(${id},${scopeHash},${boot},'general','destroyed',clock_timestamp())
        ON CONFLICT(id) DO UPDATE SET updated_at=clock_timestamp()
        WHERE dz_namespace_session.scope_hash=excluded.scope_hash AND dz_namespace_session.state='destroyed'
        RETURNING id`;
      return rows.length===1;
    },
    async destroyNamespace(id,scopeHash,boot) {
      // An idle row is committed only when the namespace process has exited.
      // Atomically fence the next tool; uncertain in-flight work stays held.
      const rows=await sql`INSERT INTO dz_namespace_session(id,scope_hash,boot_id,profile,state,expires_at)
        VALUES(${id},${scopeHash},${boot},'general','destroyed',clock_timestamp())
        ON CONFLICT(id) DO UPDATE SET state='destroyed',operation_token=NULL,updated_at=clock_timestamp()
        WHERE dz_namespace_session.scope_hash=excluded.scope_hash AND dz_namespace_session.state IN ('idle','destroyed')
        RETURNING id`;
      return rows.length===1;
    },
    async beginNamespaceTool(id,scopeHash,boot) {
      const token=crypto.randomUUID();
      const rows=await sql`UPDATE dz_namespace_session SET state='running',operation_token=${token},updated_at=clock_timestamp()
        WHERE id=${id} AND scope_hash=${scopeHash} AND boot_id=${boot}
          AND state='idle' AND expires_at>clock_timestamp() RETURNING operation_token`;
      if(rows.length!==1)throw conflict();
      return token;
    },
    async finishNamespaceTool(id,scopeHash,boot,token,reusable) {
      const rows=await sql`UPDATE dz_namespace_session SET state=${reusable?"idle":"destroyed"},
        operation_token=NULL,updated_at=clock_timestamp()
        WHERE id=${id} AND scope_hash=${scopeHash} AND boot_id=${boot}
          AND state='running' AND operation_token=${token} RETURNING id`;
      if(rows.length!==1)throw conflict();
    },
    async claimNonce(nonce, ttlMs) {
      // Never evict a still-valid nonce, even under pressure.
      await sql.begin(async tx => {
        await tx`SELECT pg_advisory_xact_lock(739184522::bigint)`;
        await tx`DELETE FROM dz_runner_nonce WHERE expires_at <= clock_timestamp()`;
        const [row] = await tx`SELECT count(*)::int AS count FROM dz_runner_nonce`;
        if (row.count >= 50000) throw unavailable();
        const inserted = await tx`INSERT INTO dz_runner_nonce(nonce_hash,expires_at)
          VALUES(${digest(nonce)},clock_timestamp()+${ttlMs} * interval '1 millisecond')
          ON CONFLICT DO NOTHING RETURNING nonce_hash`;
        if (inserted.length !== 1) throw conflict();
      });
    },
    async destroyed(key, scopeHash) {
      const rows = await sql`SELECT 1 FROM dz_runner_operation
        WHERE operation_key=${key} AND scope_hash=${scopeHash}
          AND kind='destroy' AND state='done'`;
      return rows.length === 1;
    },
    async claim(key, scopeHash, kind) {
      const token = crypto.randomUUID();
      // A stale or failed operation is never taken over to execute a tool
      // or allocate again. Only scoped destruction may cancel old work.
      const rows = await sql`INSERT INTO dz_runner_operation(operation_key,scope_hash,token,kind,state)
        VALUES(${key},${scopeHash},${token},${kind},'inflight')
        ON CONFLICT(operation_key) DO UPDATE SET token=excluded.token,kind=excluded.kind,
          state='inflight',updated_at=clock_timestamp()
        WHERE dz_runner_operation.scope_hash=excluded.scope_hash
          AND excluded.kind='destroy' AND dz_runner_operation.kind IN ('tool','destroy')
          AND ((dz_runner_operation.kind='tool' AND dz_runner_operation.state='uncertain')
            OR (dz_runner_operation.kind='destroy' AND dz_runner_operation.state='uncertain'
                AND dz_runner_operation.updated_at < clock_timestamp()-interval '2 minutes')
            OR (dz_runner_operation.state='inflight'
                AND dz_runner_operation.updated_at < clock_timestamp()-interval '35 minutes'))
        RETURNING token`;
      if (rows.length !== 1) throw conflict();
      return token;
    },
    async finish(key, token, kind, confirmed) {
      // A late worker must never clear a replacement claim.
      const rows = confirmed && kind === "tool"
        ? await sql`DELETE FROM dz_runner_operation WHERE operation_key=${key} AND token=${token} RETURNING token`
        : await sql`UPDATE dz_runner_operation SET state=${confirmed?"done":"uncertain"},updated_at=clock_timestamp()
          WHERE operation_key=${key} AND token=${token} RETURNING token`;
      if (rows.length !== 1) throw conflict();
    },
    async ping() { await sql`SELECT 1`; },
    async close() { await sql.end({timeout:5}); },
  };
}

export const coordinationScopeHash = scope => digest(JSON.stringify(scope));
