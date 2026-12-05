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
    async createStillClaimed(key,scopeHash,token) {
      const rows=await sql`SELECT 1 FROM dz_runner_operation
        WHERE operation_key=${key} AND scope_hash=${scopeHash} AND token=${token}
          AND kind='create' AND state='inflight'`;
      return rows.length===1;
    },
    async retireCreate(key,scopeHash) {
      // Fence a delayed/retried allocation before authoritative absence is
      // reported. Never take over a recent in-flight creation. The runner
      // uses bounded local Docker calls and the normal 30+ minute ledger age.
      const rows=await sql`INSERT INTO dz_runner_operation(operation_key,scope_hash,token,kind,state)
        VALUES(${key},${scopeHash},${crypto.randomUUID()},'create','done')
        ON CONFLICT(operation_key) DO UPDATE SET token=excluded.token,state='done',updated_at=clock_timestamp()
        WHERE dz_runner_operation.scope_hash=excluded.scope_hash
          AND dz_runner_operation.kind='create'
          AND (dz_runner_operation.state IN ('done','uncertain')
            OR dz_runner_operation.updated_at<clock_timestamp()-interval '35 minutes')
        RETURNING operation_key`;
      return rows.length===1;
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
