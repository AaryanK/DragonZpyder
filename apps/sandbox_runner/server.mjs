import crypto from "node:crypto";
import { sampleResources, makeIdleCacheReclaimer } from "./resource_telemetry.mjs";
let resourceSnapshot=null, resourceSampling=false;
import { makeTraceExporter } from "./trace_export.mjs";
const traceExporter=makeTraceExporter();
import fs from "node:fs/promises";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Sandbox, SandboxNotFoundError } from "railway";
import { NamespaceComputerBackend, qualifyStage } from "./namespace_backend.mjs";
import { runMcpOperation, MAX_ARTIFACT_INPUT, createMcpStartupGate } from "./mcp_runner.mjs";
import { openCoordination, coordinationScopeHash } from "./coordination.mjs";
import { SCOPED_TOOLS, parseCreate, parseScope, verifyScope, parseToolArguments, bootstrapFailure, confirmProviderAbsence } from "./scope.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const TOOL_HELPER = await fs.readFile(path.join(here, "computer_tool.py"));
const PORT = Math.max(1, Math.min(Number(process.env.PORT || 3000), 65535));
const RUNNER_TOKEN = String(process.env.DRAGONZPYDER_RUNNER_TOKEN || "").trim();
const RUNNER_SIGNING_KEY = String(process.env.DRAGONZPYDER_RUNNER_SIGNING_KEY || "").trim();
const ENVIRONMENT_ID = String(process.env.RAILWAY_ENVIRONMENT_ID || "").trim();
const MAX_REQUEST_BYTES = 30 * 1024 * 1024;
const MAX_RESPONSE_BYTES = 25 * 1024 * 1024;
const MAX_CLOCK_SKEW_MS = Math.max(10000, Math.min(Number(process.env.DRAGONZPYDER_RUNNER_MAX_CLOCK_SKEW_MS || 120000), 300000));
const REPLAY_TTL_MS = MAX_CLOCK_SKEW_MS * 2;
const SESSION_RE = /^[A-Za-z0-9_-]{4,200}$/;
const TOOL_RE = /^[a-z][a-z0-9_.-]{1,120}$/;
const NONCE_RE = /^[A-Za-z0-9_-]{16,200}$/;
const WORKSPACE = "/workspace/work";
const REQUESTS = "/opt/dz-computer-requests";
const SCOPE_META = "/opt/dz-computer-scope.json";
const PUBLIC_META = "/opt/dz-computer-public.json";
const EXEC_PROXY_NOT_READY = "tcp-proxy exec WebSocket connection failed.";

const TOOL_IDS = SCOPED_TOOLS;
const TOOL_SET = new Set(TOOL_IDS);
const replayNonces = new Map();
const coordinationDsn = String(process.env.DRAGONZPYDER_RUNNER_COORDINATION_DSN || "").trim();
const coordination = coordinationDsn ? openCoordination(coordinationDsn) : null;
const runnerMode=process.env.DRAGONZPYDER_RUNNER_BACKEND||"railway_vm";
if(!["railway_vm","namespace"].includes(runnerMode))throw new Error("Invalid runner backend");
const mcpStartup=createMcpStartupGate({check:()=>runMcpOperation({op:"check"})});
const personalFilesEnabled=process.env.DRAGONZPYDER_COMPUTER_PERSISTENT_FILES_ENABLED==="1";
const personalFilesKey=process.env.DRAGONZPYDER_COMPUTER_WORKSPACE_KEY||"";
if(personalFilesEnabled&&(runnerMode!=="namespace"||!/^[0-9a-fA-F]{64}$/.test(personalFilesKey)))throw new Error("Personal filesystem configuration invalid");
const namespaceRuntime=runnerMode==="namespace"?new NamespaceComputerBackend({
  host:process.env.DRAGONZPYDER_NAMESPACE_HOST_ID,coordination,maxSessions:Number(process.env.DRAGONZPYDER_NAMESPACE_MAX_SESSIONS??"1"),personalFilesKey:personalFilesEnabled?Buffer.from(personalFilesKey,"hex"):null,
  ownerUids:process.env.DRAGONZPYDER_COMPUTER_OWNER_UIDS_ENABLED==="1"}):null;

let cachedTemplate = null;
let templateWarmPromise = null;
let templateWarmState = "idle";
let templateWarmStartedAt = null;
let templateWarmedAt = null;
let templateWarmLastError = null;

function computerTemplate() {
  if (cachedTemplate) return cachedTemplate;
  cachedTemplate = Sandbox.template()
    .withPackages(
      "bash", "build-essential", "ca-certificates", "chromium", "curl", "ffmpeg", "file", "git",
      "libseccomp2", "jq", "nodejs", "npm", "poppler-utils", "procps", "python3", "python3-pip",
      "python3-venv", "ripgrep", "tesseract-ocr", "tesseract-ocr-eng", "unzip", "wget", "zip",
    )
    .run("/usr/bin/python3 -m venv --copies /opt/operly-py")
    .run(
      "/opt/operly-py/bin/pip install --no-cache-dir " +
      "beautifulsoup4 duckdb httpx imageio lxml matplotlib numpy odfpy openpyxl pandas Pillow " +
      "playwright polars pyarrow PyMuPDF pypdf python-docx python-pptx PyYAML reportlab requests scipy soundfile",
    )
    .run("id -u operly >/dev/null 2>&1 || useradd -m -u 10001 -s /bin/bash operly")
    .run("mkdir -p /workspace/work /workspace/.operly/requests /workspace/.operly/processes && chown -R operly:operly /workspace");
  return cachedTemplate;
}

function templateWarmStatus() {
  return {
    state: templateWarmState,
    ready: templateWarmState === "ready",
    started_at: templateWarmStartedAt,
    warmed_at: templateWarmedAt,
    last_error: templateWarmLastError ? "template build failed" : null,
  };
}

function ensureComputerTemplateWarm() {
  if (templateWarmState === "ready") return Promise.resolve();
  if (templateWarmPromise) return templateWarmPromise;

  templateWarmState = "warming";
  templateWarmStartedAt = new Date().toISOString();
  templateWarmLastError = null;
  const started = Date.now();
  console.log("Agent Computer template warm started");

  templateWarmPromise = computerTemplate()
    .build({ environmentId: ENVIRONMENT_ID })
    .then(() => {
      templateWarmState = "ready";
      templateWarmedAt = new Date().toISOString();
      templateWarmLastError = null;
      console.log(`Agent Computer template ready in ${Date.now() - started}ms`);
    })
    .catch((error) => {
      templateWarmState = "failed";
      templateWarmLastError = String(error?.message || error).slice(0, 1000);
      console.error(`Agent Computer template warm failed after ${Date.now() - started}ms: ${templateWarmLastError}`);
      throw error;
    })
    .finally(() => {
      templateWarmPromise = null;
    });

  return templateWarmPromise;
}

function hmac(value) {
  return crypto.createHmac("sha256", RUNNER_SIGNING_KEY).update(value).digest("hex");
}

function safeEqual(left, right) {
  const a = Buffer.from(String(left || ""));
  const b = Buffer.from(String(right || ""));
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function canonical(method, pathname, timestamp, nonce, raw) {
  return Buffer.concat([
    Buffer.from(`${method.toUpperCase()}\n${pathname}\n${timestamp}\n${nonce}\n`, "utf8"),
    raw,
  ]);
}

function pruneReplayNonces(now = Date.now()) {
  for (const [nonce, expiresAt] of replayNonces) {
    if (expiresAt <= now) replayNonces.delete(nonce);
  }
  // Never evict a still-valid nonce: fail closed on capacity instead.
}

async function readBody(req, limit = MAX_REQUEST_BYTES) {
  const chunks = [];
  let total = 0;
  for await (const chunk of req) {
    total += chunk.length;
    if (total > limit) throw Object.assign(new Error("request body too large"), { statusCode: 413 });
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

async function authenticate(req, pathname, raw) {
  if (!RUNNER_TOKEN || !RUNNER_SIGNING_KEY) throw Object.assign(new Error("runner authentication is not configured"), { statusCode: 503 });
  const auth = String(req.headers.authorization || "");
  if (!safeEqual(auth, `Bearer ${RUNNER_TOKEN}`)) throw Object.assign(new Error("invalid runner authorization"), { statusCode: 401 });

  const timestamp = String(req.headers["x-operly-timestamp"] || "").trim();
  const nonce = String(req.headers["x-operly-nonce"] || "").trim();
  if (!/^\d{10,16}$/.test(timestamp) || !NONCE_RE.test(nonce)) {
    throw Object.assign(new Error("runner freshness proof is missing or invalid"), { statusCode: 401 });
  }
  const requestTime = Number(timestamp);
  const now = Date.now();
  if (!Number.isFinite(requestTime) || Math.abs(now - requestTime) > MAX_CLOCK_SKEW_MS) {
    throw Object.assign(new Error("runner request timestamp is outside the allowed window"), { statusCode: 401 });
  }

  const supplied = String(req.headers["x-operly-signature"] || "");
  const expected = hmac(canonical(req.method || "GET", pathname, timestamp, nonce, raw));
  if (!supplied || !safeEqual(supplied, expected)) throw Object.assign(new Error("invalid runner request signature"), { statusCode: 401 });

  if (coordination) {
    await coordination.claimNonce(nonce, REPLAY_TTL_MS + 10000);
    return;
  }
  pruneReplayNonces(now);
  if (replayNonces.has(nonce)) {
    throw Object.assign(new Error("runner request replay detected"), { statusCode: 409 });
  }
  if (replayNonces.size >= 50000) throw Object.assign(new Error("Runner replay capacity exhausted"), { statusCode: 503 });
  replayNonces.set(nonce, now + REPLAY_TTL_MS);
}

function sendJson(res, status, value, { signed = true } = {}) {
  const body = Buffer.from(JSON.stringify(value));
  if (body.length > MAX_RESPONSE_BYTES) return sendJson(res, 500, { detail: "runner response exceeded policy" }, { signed });
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.setHeader("Content-Length", String(body.length));
  res.setHeader("Cache-Control", "no-store");
  if (signed && RUNNER_SIGNING_KEY && res.dzNonce) {
    // Bind the response to the authenticated request, including HTTP status.
    const signedBody = Buffer.concat([Buffer.from(res.dzNonce + "\n" + status + "\n"), body]);
    res.setHeader("X-Operly-Signature", hmac(signedBody));
  }
  // Separate nonce/status/parent-bound metadata receipt. It proves only that
  // the authenticated runner prepared this response; actual socket finish is
  // observed independently by the trace exporter below.
  if(signed && res.dzNonce && res.dzTrace){
    const t=res.dzTrace;
    const elapsed=Math.round(Number(process.hrtime.bigint()-t.started)/1e6);
    const sha=/^[0-9a-f]{40}$/.test(process.env.RAILWAY_GIT_COMMIT_SHA||"")?process.env.RAILWAY_GIT_COMMIT_SHA:"";
    const deployment=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(process.env.RAILWAY_DEPLOYMENT_ID||"")?process.env.RAILWAY_DEPLOYMENT_ID:"";
    const receipt=[t.traceId,t.parentSpanId,t.spanId,t.kind,String(elapsed),sha,deployment].join(".");
    res.setHeader("X-DZ-Runner-Trace",receipt);
    res.setHeader("X-DZ-Runner-Trace-Proof",hmac(Buffer.from("dz-runner-trace-v1\n"+res.dzNonce+"\n"+status+"\n"+receipt)));
    if(resourceSnapshot){
      let encoded=Buffer.from(JSON.stringify(resourceSnapshot)).toString("base64url");
      if(encoded.length>4096){
        const {latest_workloads,latest_cache_advice,...metrics}=resourceSnapshot.metrics;
        encoded=Buffer.from(JSON.stringify({...resourceSnapshot,metrics:{...metrics,latest_workloads:{},latest_cache_advice:null}})).toString("base64url");
      }
      if(encoded.length<=4096){
        res.setHeader("X-DZ-Runner-Resources",encoded);
        res.setHeader("X-DZ-Runner-Resources-Proof",hmac(Buffer.from("dz-runner-resources-v1\n"+res.dzNonce+"\n"+status+"\n"+receipt+"\n"+encoded)));
      }
    }
  }
  res.end(body);
}

function cleanId(value) {
  const clean = String(value || "").trim();
  if (!SESSION_RE.test(clean)) throw Object.assign(new Error("invalid Computer runtime id"), { statusCode: 422 });
  return clean;
}

function cleanTool(value) {
  const clean = String(value || "").trim();
  if (!TOOL_RE.test(clean) || !TOOL_SET.has(clean)) throw Object.assign(new Error("unknown Computer tool"), { statusCode: 404 });
  return clean;
}

async function connect(runtimeId) {
  if (!ENVIRONMENT_ID) throw Object.assign(new Error("RAILWAY_ENVIRONMENT_ID is required"), { statusCode: 503 });
  const box = await Sandbox.connect(cleanId(runtimeId), { environmentId: ENVIRONMENT_ID });
  await box.refresh();
  return box;
}

function isExecProxyNotReady(error) {
  return String(error?.message || error) === EXEC_PROXY_NOT_READY;
}

async function bootstrapOperation(label, operation) {
  for (let attempt = 1; attempt <= 5; attempt += 1) {
    try {
      return await operation();
    } catch (error) {
      if (!isExecProxyNotReady(error) || attempt >= 5) throw error;
      const delayMs = 400 * attempt;
      console.warn(`Agent Computer bootstrap ${label} waiting for exec proxy (attempt ${attempt}/5, ${delayMs}ms)`);
      await new Promise((resolve) => setTimeout(resolve, delayMs));
    }
  }
  throw new Error(`Agent Computer bootstrap ${label} retries exhausted`);
}

async function writeHelper(box) {
  await bootstrapOperation("write-helper", () => box.files.write("/opt/operly-computer-tool.py", TOOL_HELPER, { mode: 0o555 }));
  await requiredBootstrapExec(box, "prepare-workspace", "mkdir -p /workspace/work /workspace/.operly/processes && chown -R operly:operly /workspace && install -d -m 0711 -o root -g root /opt/dz-computer-requests && chown root:root /opt/operly-computer-tool.py && chmod 0555 /opt/operly-computer-tool.py");
  // Venv and helper are trusted, root-owned template assets, not workspace data.
  // Check for an absent template interpreter separately from inaccessible files.
  await requiredBootstrapExec(box, "template-interpreter", "test -x /usr/bin/python3 || exit 75; test -d /opt/operly-py/lib || exit 78; test -r /opt/operly-computer-tool.py || exit 76; chmod a+x,go-w /opt; chown -R root:root /opt/operly-py && chmod -R a+rX,go-w /opt/operly-py");
}

function requireExecSuccess(result, label) {
  const rawCode = result?.exitCode ?? result?.exit_code ?? result?.code;
  if (rawCode === undefined || rawCode === null) throw Object.assign(new Error("Computer bootstrap returned no exit status"), { statusCode: 503 });
  const exitCode = Number(rawCode);
  if (!Number.isFinite(exitCode) || exitCode !== 0) {
    throw Object.assign(
      new Error(`Agent Computer ${label} failed closed (exit ${String(rawCode)})`),
      { statusCode: 503, bootstrapExitCode: exitCode },
    );
  }
  return result;
}

async function requiredBootstrapExec(box, label, command) {
  try {
    const result = await bootstrapOperation(label, () => box.exec(command, { timeoutSec: 20 }));
    return requireExecSuccess(result, label);
  } catch (error) {
    console.warn("DZ_VM_BOOTSTRAP_FAILURE "+JSON.stringify(bootstrapFailure(label,error)));
    throw error;
  }
}

// The Railway guest rejects NET_ADMIN/iptables (live exit 4). Keep the
// provider's isolated VM, but enforce a stricter off policy in the kernel
// for every trusted helper invocation and every descendant process.
// Never fall back to an unfiltered command if the kernel probe fails.
const OFFLINE_LAUNCHER = "# Trusted system interpreter, independent of third-party venv startup.\nimport os,sys\nif os.getuid()!=0 or os.geteuid()!=0:\n    raise SystemExit(71)\ntry:\n    os.setgroups([])\n    os.setgid(10001)\n    os.setuid(10001)\n    if os.getresuid()!=(10001,10001,10001) or os.getresgid()!=(10001,10001,10001):\n        raise SystemExit(72)\nexcept Exception:\n    raise SystemExit(72)\ntry:\n    os.chdir(\"/workspace/work\")\n    executable=\"/usr/bin/python3\"\n    helper=\"/opt/operly-computer-tool.py\"\n    for i,path in enumerate((\"/\", \"/opt\", \"/opt/operly-py\", \"/opt/operly-py/lib\")):\n        if not os.access(path,os.X_OK):\n            raise SystemExit(81+i)\n    if not os.access(executable,os.X_OK):\n        raise SystemExit(73)\n    if not os.access(helper,os.R_OK):\n        raise SystemExit(77)\n    # Both helper and application use the system interpreter; installed packages are loaded explicitly after isolation.\n    # Avoid sitecustomize and venv startup before the irreversible syscall filter.\n    os.environ[\"HOME\"]=\"/workspace/work\"\n    import runpy\n    sys.argv=[helper,*sys.argv[1:]]\n    try:\n        runpy.run_path(helper,run_name=\"__main__\")\n    except SystemExit:\n        raise\n    except (ImportError,ModuleNotFoundError):\n        raise SystemExit(85)\n    except SyntaxError:\n        raise SystemExit(86)\n    except BaseException:\n        raise SystemExit(87)\nexcept OSError:\n    raise SystemExit(74)";

function offlineInvocation(args) {
  // Fixed system interpreter; clean environment; irreversible UID/GID drop.
  // No su/PAM or login shell, no user-writable interpreter search path.
  return "/usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 /usr/bin/python3 -I -B -S -c " +
    shellQuote(OFFLINE_LAUNCHER) + " " + args.map(shellQuote).join(" ");
}

async function harden(box, networkPolicy) {
  if (networkPolicy !== "off") throw Object.assign(new Error("Offline policy required"),{statusCode:403});
  await requiredBootstrapExec(box, "network-verify",
    offlineInvocation(["--offline-probe"]) + " </dev/null");
}

async function createSession(payload) {
  if (!ENVIRONMENT_ID) throw Object.assign(new Error("RAILWAY_ENVIRONMENT_ID is required"), { statusCode: 503 });
  const request = parseCreate(payload);
  const started = Date.now();

  // Build the content-addressed base image once and let all later Computer
  // sessions fork the Railway-cached template instead of building it in the
  // user's request path.
  try { await ensureComputerTemplateWarm(); }
  catch (error) {
    console.warn("DZ_VM_BOOTSTRAP_FAILURE "+JSON.stringify(bootstrapFailure("template",error)));
    throw error;
  }

  const options = {
    environmentId: ENVIRONMENT_ID,
    idleTimeoutMinutes: Math.max(1, Math.min(Math.ceil(request.ttlSeconds / 60), 360)),
    networkIsolation: "ISOLATED",
  };
  const box = await Sandbox.create(computerTemplate(), options);
  let stage = "write-helper";
  try {
    await writeHelper(box);
    const expiresAt = new Date(Date.now() + request.ttlSeconds * 1000).toISOString();
    const meta = Buffer.from(JSON.stringify({scope: request.scope, expiresAt,
      profile: request.profile, networkPolicy: request.networkPolicy}));
    const publicMeta = Buffer.from(JSON.stringify({profile: request.profile, networkPolicy: request.networkPolicy}));
    stage = "write-scope-meta";
    await bootstrapOperation("write-scope-meta", () => box.files.write(SCOPE_META, meta, { mode: 0o600 }));
    stage = "write-public-meta";
    await bootstrapOperation("write-public-meta", () => box.files.write(PUBLIC_META, publicMeta, { mode: 0o444 }));
    stage = "protect-session-meta";
    await requiredBootstrapExec(box, "protect-session-meta",
      "chown root:root /opt/dz-computer-scope.json /opt/dz-computer-public.json && chmod 0600 /opt/dz-computer-scope.json && chmod 0444 /opt/dz-computer-public.json");
    stage = "network-harden";
    await harden(box, request.networkPolicy);
    console.log(`Agent Computer session ${String(box.id || "").slice(0, 24)} ready in ${Date.now() - started}ms`);
    return {
      id: String(box.id || ""), session_id: String(box.id || ""), state: "active",
      isolation: "railway_sandbox_vm_v2", provider: "railway-sandbox",
      profile: request.profile, network_policy: request.networkPolicy, private_network: false, tools: TOOL_IDS, expires_at: expiresAt,
    };
  } catch (error) {
    let cleanup="unconfirmed";
    try { await box.destroy(); cleanup="confirmed"; } catch {}
    console.warn("DZ_VM_BOOTSTRAP_FAILURE "+JSON.stringify(bootstrapFailure(stage,error,cleanup)));
    // Only the authenticated allocation endpoint may attest confirmed destruction.
    if (cleanup === "confirmed") throw Object.assign(new Error("Sandbox bootstrap failed; VM destroyed"), {statusCode:503, allocationCleanupConfirmed:true,bootstrapExitCode:error?.bootstrapExitCode});
    // The caller can persist the actual VM identifier for later scoped cleanup.
    // This is returned only on the nonce-authenticated allocation endpoint.
    throw Object.assign(new Error("Sandbox bootstrap cleanup unconfirmed"), {statusCode:503,allocationId:String(box.id||""),bootstrapExitCode:error?.bootstrapExitCode});
  }
}

async function scopedBox(runtimeId, scope, allowExpired = false) {
  const box = await connect(runtimeId);
  let meta;
  try {
    const bytes = Buffer.from(await box.files.read(SCOPE_META, { format: "bytes" }));
    meta = JSON.parse(bytes.toString("utf8"));
  } catch {
    console.warn("DZ_RUNNER_SCOPE_METADATA_UNAVAILABLE");
    throw Object.assign(new Error("Computer scope unavailable"), { statusCode: 403 });
  }
  try { verifyScope(meta, scope, {allowExpired}); }
  catch (error) { console.warn("DZ_RUNNER_SCOPE_VALIDATION_FAILED status="+Number(error?.statusCode||503)); throw error; }
  return {box, meta};
}

// Recovery is control-plane-only. Never guess an owner from an inventory ID.
// No match is NOT proof that a lost allocation never existed.
async function findScopedAllocation(rawScope) {
  const scope=parseScope(rawScope);
  const boxes=await Sandbox.list({environmentId:ENVIRONMENT_ID});
  if (!Array.isArray(boxes)) throw Object.assign(new Error("Sandbox inventory unavailable"),{statusCode:503});
  const found=[];
  for (const item of boxes.slice(0,100)) {
    const id=String(item?.id||"");
    if (!SESSION_RE.test(id)) continue;
    try {
      const {box}=await scopedBox(id,scope,true);
      found.push({id:cleanId(id),state:String(box.status||"UNKNOWN")});
    } catch {}
  }
  return {matches:found,inventory_truncated:boxes.length>100};
}

async function statusSession(runtimeId, scope) {
  const {box, meta} = await scopedBox(runtimeId, scope, true);
  const rawStatus = String(box.status || "UNKNOWN");
  const expired = Date.now() >= Date.parse(meta.expiresAt);
  return {
    id: cleanId(runtimeId), state: expired ? "expired" : rawStatus === "RUNNING" ? "active" : rawStatus.toLowerCase(),
    expired, expires_at: meta.expiresAt, isolation: "railway_sandbox_vm_v2",
    provider: "railway-sandbox", private_network: false,
    profile: meta.profile, network_policy: meta.networkPolicy, tools: TOOL_IDS,
  };
}

async function destroySession(runtimeId, scope) {
  const id = cleanId(runtimeId);
  if (activeSessions.has(id)) throw Object.assign(new Error("Computer session is busy"), {statusCode:409});
  activeSessions.add(id);
  try {
    const {box} = await scopedBox(id, scope, true);
    try { await box.destroy(); }
    catch { throw Object.assign(new Error("Computer destruction outcome unconfirmed"), {statusCode:503}); }
    return {id,state:"stopped",destroyed:true};
  } finally {
    activeSessions.delete(id);
  }
}

function shellQuote(value) { return `'${String(value).replaceAll("'", `'"'"'`)}'`; }

const activeSessions = new Set();

async function executeTool(runtimeId, toolId, scope, rawArgs) {
  const id = cleanId(runtimeId);
  if (activeSessions.has(id)) throw Object.assign(new Error("Computer session is busy"), {statusCode:409});
  activeSessions.add(id);
  let box, requestPath, outputPath;
  try {
    ({box} = await scopedBox(id, scope));
    if (String(box.status || "") !== "RUNNING") throw Object.assign(new Error("Computer runtime is not running"), { statusCode: 409 });
    const tool = cleanTool(toolId);
    const args = parseToolArguments(tool, rawArgs);
    const requestId = crypto.randomUUID();
    requestPath = `${REQUESTS}/${requestId}.json`;
    outputPath = `${REQUESTS}/${requestId}.out`;
    const raw = Buffer.from(JSON.stringify(args));
    if (raw.length > MAX_REQUEST_BYTES) throw Object.assign(new Error("tool arguments exceed policy"), { statusCode: 413 });
    await box.files.write(requestPath, raw, { mode: 0o440 });
    await requiredBootstrapExec(box, "protect-tool-request", `chown root:operly ${shellQuote(requestPath)} && chmod 0440 ${shellQuote(requestPath)}`);
    const requestedTimeout = Number(args?.timeout_seconds || 30);
    const timeoutSec = Math.max(20, Math.min(requestedTimeout + 15, 75));
    // Use the files API for the bounded JSON packet. The pinned SDK's exec
    // stream is not a binary/artifact transport. Root opens the output file;
    // the child only inherits stdout, not permission to replace the file.
    const invocation = offlineInvocation([tool, requestPath]);
    const result = await box.exec(
      `umask 077; ${invocation} </dev/null > ${shellQuote(outputPath)}`,
      { cwd: WORKSPACE, timeoutSec },
    );
    // A lost/terminated exec cannot be treated as a valid completion.
    if (result?.timedOut || result?.exitCode == null || ![0,1].includes(result.exitCode)) {
      throw Object.assign(new Error("Computer tool outcome unconfirmed"), {statusCode:503});
    }
    // No lingering agent-owned processes may race subsequent file operations.
    await requiredBootstrapExec(box,"cleanup-tool-processes",
      'pkill -KILL -u 10001; code=$?; test "$code" = 0 || test "$code" = 1');
    const bytes = Buffer.from(await box.files.read(outputPath, {
      format:"bytes",length:MAX_RESPONSE_BYTES+1,
    }));
    if (bytes.length>MAX_RESPONSE_BYTES) throw Object.assign(new Error("Computer result exceeds policy"), {statusCode:413});
    let packet;
    try { packet=JSON.parse(bytes.toString("utf8")); }
    catch { throw Object.assign(new Error("Computer sandbox returned invalid tool output"), {statusCode:502}); }
    if (!packet || typeof packet !== "object" || Array.isArray(packet)
        || typeof packet.ok !== "boolean" || (packet.ok && result.exitCode!==0)
        || (!packet.ok && result.exitCode!==1)) {
      throw Object.assign(new Error("Invalid computer tool response"), {statusCode:502});
    }
    if (!packet.ok) {
      return {runtime_state:"active",ok:false,
        error:String(packet.error || "Computer tool failed").slice(0,2000),
        error_type:String(packet.error_type || "ToolError").slice(0,100)};
    }
    if (!packet.result || typeof packet.result !== "object" || Array.isArray(packet.result)) {
      throw Object.assign(new Error("Invalid computer result"), {statusCode:502});
    }
    return {...packet.result,runtime_state:"active",ok:true};
  } finally {
    try {
      if (box && requestPath && outputPath) {
        await box.exec(`rm -f ${shellQuote(requestPath)} ${shellQuote(outputPath)}`,{timeoutSec:5});
      }
    } finally {
      activeSessions.delete(id);
    }
  }
}

// Coordinate only after signed authentication and original VM scope verification.
async function coordinatedCreate(payload) {
  if (!coordination) return createSession(payload);
  const scopeHash = coordinationScopeHash(parseCreate(payload).scope);
  const key = "create:" + scopeHash;
  const token = await coordination.claim(key, scopeHash, "create");
  let result;
  try {
    result = await createSession(payload);
    await coordination.finish(key, token, "create", true);
    return result;
  } catch (error) {
    try { await coordination.finish(key, token, "create", error?.allocationCleanupConfirmed === true); }
    catch { console.warn("DZ_RUNNER_CREATE_CLAIM_UNCONFIRMED"); }
    if (result?.id && SESSION_RE.test(result.id)) {
      throw Object.assign(new Error("Allocation coordination outcome unconfirmed"), {statusCode:503,allocationId:result.id});
    }
    throw error;
  }
}

async function coordinatedSession(id, rawScope, kind, action) {
  if (!coordination) return action();
  id = cleanId(id);
  const scope = parseScope(rawScope);
  const scopeHash = coordinationScopeHash(scope);
  const key = "vm:" + id;
  // Receipt readback is allowed only for the exact original scope.
  if (kind === "destroy" && await coordination.destroyed(key, scopeHash)) {
    return {id,state:"stopped",destroyed:true};
  }
  // Never allow a request for another principal to reserve a VM lock.
  await scopedBox(id, scope, kind === "destroy");
  const token = await coordination.claim(key, scopeHash, kind);
  try {
    const result = await action();
    await coordination.finish(key, token, kind, kind !== "destroy" || result?.destroyed === true);
    return result;
  } catch (error) {
    try { await coordination.finish(key, token, kind, false); }
    catch { console.warn("DZ_RUNNER_SESSION_CLAIM_UNCONFIRMED"); }
    throw error;
  }
}

function parseJson(raw) {
  if (!raw.length) return {};
  try {
    const value = JSON.parse(raw.toString("utf8"));
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  } catch {
    throw Object.assign(new Error("invalid JSON"), { statusCode: 400 });
  }
}

let activeRunnerRequests=0,lastRunnerActivity=performance.now();
const reclaimIdleCache=makeIdleCacheReclaimer({
  enabled:process.env.DRAGONZPYDER_COMPUTER_CACHE_RECLAIM_ENABLED==="1",
  idleEpoch:()=>lastRunnerActivity,
  isIdle:()=>!!namespaceRuntime && activeRunnerRequests===0 &&
    performance.now()-lastRunnerActivity>=90000 &&
    [namespaceRuntime.sessions,namespaceRuntime.busy,namespaceRuntime.creating,
      namespaceRuntime.activeRoots,namespaceRuntime.activeCommands].every(group=>group.size===0) &&
    namespaceRuntime.browserGate?.state!=="starting" &&
    (process.env.DRAGONZPYDER_MCP_EXECUTION_HOST_ENABLED!=="1"||mcpStartup.ready)
});
const server = http.createServer(async (req, res) => {
  const received=process.hrtime.bigint();
  let pathname = "/";
  try { pathname = new URL(req.url || "/", "http://runner.invalid").pathname; } catch {}
  if (pathname === "/health" && req.method === "GET") {
    try { if (coordination) await coordination.ping(); }
    catch { return sendJson(res,503,{ok:false,coordination:"unavailable"},{signed:false}); }
    return sendJson(res, 200, {
      ok: true,
      service: "dragonzpyder-sandbox-runner",
      protocol: "scoped-v2",
      computer_runtime: true,
      mcp_execution_ready: mcpStartup.ready,
      legacy_vm_create_enabled: !namespaceRuntime && process.env.DRAGONZPYDER_RUNNER_VM_CREATE_ENABLED === "1",
      isolation: namespaceRuntime?"railway-linux-namespace":"railway-sandbox",
      ...(namespaceRuntime?{namespace_host_id:namespaceRuntime.host,max_active_sessions:namespaceRuntime.maxSessions,personal_files:personalFilesEnabled,browser_qualification:namespaceRuntime.browserGate?.state??"ready"}:{}),
      private_network_default: false,
      replay_protection: true,
      coordination: coordination ? "postgres" : "single-process",
      split_authentication_secrets: true,
      tools: TOOL_IDS.length,
      trace_export: {configured:traceExporter.health().configured},
      computer_template: namespaceRuntime?{state:"ready",ready:true}:templateWarmStatus(),
    }, { signed: false });
  }
  if (!pathname.startsWith("/v2/computer/")) return sendJson(res, 404, { detail: "Not found" }, { signed: false });
  activeRunnerRequests++;lastRunnerActivity=performance.now();
  try {
    const mcpArtifactRoute = pathname === "/v2/computer/mcp-artifact-operation";
    const mcpRoute = pathname === "/v2/computer/mcp-operation" || mcpArtifactRoute;
    const raw = await readBody(req, mcpArtifactRoute ? MAX_ARTIFACT_INPUT : mcpRoute ? 128000 : MAX_REQUEST_BYTES);
    await authenticate(req, pathname, raw);
    res.dzNonce = String(req.headers["x-operly-nonce"]).trim();
    // Optional trace metadata is authenticated separately; it can never
    // authorize a request or alter the signed body/replay protocol.
    const traceparent=String(req.headers.traceparent||"");
    const traceSignature=String(req.headers["x-dz-trace-signature"]||"");
    if(/^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$/.test(traceparent)
       && !/^00-0{32}-/.test(traceparent) && !/-0{16}-[0-9a-f]{2}$/.test(traceparent)
       && /^[0-9a-f]{64}$/.test(traceSignature)
       && safeEqual(traceSignature,hmac(Buffer.from("dz-trace-v1\n"+res.dzNonce+"\n"+traceparent)))){
      const [,traceId,parentSpanId,flags]=traceparent.split("-");
      const spanId=crypto.randomBytes(8).toString("hex");
      const started=process.hrtime.bigint();
      const startNs=BigInt(Date.now())*1000000n;
      const kind=mcpRoute?"mcp":pathname==="/v2/computer/process"?"operation":pathname==="/v2/computer/sessions"?"allocation":
        pathname.endsWith("/cancel-shell")?"cancel":pathname.endsWith("/destroy")?"cleanup":pathname.endsWith("/status")?"status":
        pathname.includes("/tools/")?"operation":"reconciliation";
      res.dzTrace={traceId,parentSpanId,spanId,kind,started:received};
      let emitted=false;
      const observe=outcome=>{
        if(emitted)return;emitted=true;
        const elapsed=process.hrtime.bigint()-started;
        traceExporter.enqueue({traceId,parentSpanId,spanId,flags,kind,outcome,status:res.statusCode,
          startNs,endNs:startNs+elapsed});
        console.info("DZ_RUNNER_TRACE "+JSON.stringify({trace_id:traceId,parent_span_id:parentSpanId,
          span_id:spanId,trace_flags:flags,operation:kind,outcome,status:res.statusCode,
          duration_ms:Number(elapsed)/1e6}));
      };
      res.once("finish",()=>observe("response_finished"));
      res.once("close",()=>observe("connection_closed"));
    }
    const payload = parseJson(raw);
    if (mcpRoute) {
      if(mcpArtifactRoute!==Object.hasOwn(payload??{},"artifact_bound"))
        return sendJson(res,422,{detail:"Invalid MCP artifact route"});
      // Same authenticated private control plane, independent of user sessions.
      if (req.method !== "POST" || !namespaceRuntime || !coordination || process.env.DRAGONZPYDER_MCP_EXECUTION_HOST_ENABLED !== "1")
        return sendJson(res,503,{detail:"Restricted MCP execution host disabled"});
      if(!await mcpStartup.wait(res)){
        if(res.destroyed)return;
        return sendJson(res,503,{detail:"Restricted MCP execution host not ready"});
      }
      return sendJson(res,200,await runMcpOperation(payload,res));
    }
    if (pathname === "/v2/computer/process" && req.method === "POST") {
      if(!namespaceRuntime||!personalFilesEnabled)return sendJson(res,503,{detail:"Personal Computer unavailable"});
      return sendJson(res,200,await namespaceRuntime.runPersonalProcess(payload));
    }
    if (pathname === "/v2/computer/sessions" && req.method === "POST") {
      if(namespaceRuntime)return sendJson(res,201,await namespaceRuntime.create(payload));
      // Legacy VM retirement: new allocations explicitly disabled by default.
      // Keep signed status/destruction/reconciliation available for old holds.
      if (process.env.DRAGONZPYDER_RUNNER_VM_CREATE_ENABLED !== "1") {
        return sendJson(res,503,{detail:"Legacy VM allocations retired",allocation_cleanup_confirmed:true});
      }
      return sendJson(res,201,await coordinatedCreate(payload));
    }
    // Signed internal-only readback; no VM access or destructive action.
    // Only a known ledger ID may be submitted by the API reconciliation path.
    if (pathname === "/v2/computer/reconcile-absence" && req.method === "POST") {
      parseScope(payload.scope);
      const id=cleanId(payload.sandboxId);
      if(namespaceRuntime)return sendJson(res,200,{id,absent:await namespaceRuntime.absent(id,payload.scope)});
      if (!ENVIRONMENT_ID) throw Object.assign(new Error("Runner environment unavailable"), {statusCode:503});
      const absent=await confirmProviderAbsence({id,environmentId:ENVIRONMENT_ID,
        connect,NotFoundError:SandboxNotFoundError});
      if (absent) console.info("DZ_RUNNER_PROVIDER_ABSENCE_CONFIRMED");
      return sendJson(res,200,{id,absent});
    }
    if (pathname === "/v2/computer/reconcile" && req.method === "POST") return sendJson(res,200,await (namespaceRuntime?namespaceRuntime.find(payload.scope):findScopedAllocation(payload.scope)));
    const statusMatch = pathname.match(/^\/v2\/computer\/sessions\/([^/]+)\/status$/);
    if (statusMatch && req.method === "POST") return sendJson(res, 200, await (namespaceRuntime?namespaceRuntime.status(statusMatch[1],payload.scope):statusSession(statusMatch[1], payload.scope)));
    const cancelMatch = pathname.match(/^\/v2\/computer\/sessions\/([^/]+)\/cancel-shell$/);
    if(cancelMatch&&req.method==="POST"){
      if(!namespaceRuntime||!personalFilesEnabled)return sendJson(res,503,{detail:"Scoped shell cancellation unavailable"});
      if(Object.keys(payload).some(k=>!["scope","shell_id"].includes(k)))return sendJson(res,422,{detail:"Invalid shell cancellation"});
      return sendJson(res,200,await namespaceRuntime.cancelShell(cleanId(cancelMatch[1]),payload.scope,payload.shell_id));
    }
    const destroyMatch = pathname.match(/^\/v2\/computer\/sessions\/([^/]+)\/destroy$/);
    if (destroyMatch && req.method === "POST") return sendJson(res, 200, await (namespaceRuntime?namespaceRuntime.destroy(destroyMatch[1],payload.scope):coordinatedSession(destroyMatch[1], payload.scope, "destroy", () => destroySession(destroyMatch[1], payload.scope))));
    const toolMatch = pathname.match(/^\/v2\/computer\/sessions\/([^/]+)\/tools\/([^/]+)$/);
    if (toolMatch && req.method === "POST") return sendJson(res, 200, await (namespaceRuntime?namespaceRuntime.execute(toolMatch[1],payload.scope,decodeURIComponent(toolMatch[2]),payload.arguments):coordinatedSession(toolMatch[1], payload.scope, "tool", () => executeTool(toolMatch[1], decodeURIComponent(toolMatch[2]), payload.scope, payload.arguments))));
    return sendJson(res, 404, { detail: "Computer endpoint not found" });
  } catch (error) {
    const suppliedStatus = Number(error?.statusCode || 503);
    const status = Number.isInteger(suppliedStatus) && suppliedStatus >= 400 && suppliedStatus <= 599
      ? suppliedStatus : 503;
    const safeMessage = status === 403 ? "Computer scope rejected" :
      status === 410 ? "Computer session expired" :
      status === 409 ? "Computer request conflict or replay" :
      status === 422 ? "Computer request rejected" : "Sandbox runner operation failed";
    console.error(`Scoped sandbox request failed status=${status}`);
    return sendJson(res, status, { detail: safeMessage, ...(res.dzNonce && pathname === "/v2/computer/sessions" && error?.allocationCleanupConfirmed === true ? {allocation_cleanup_confirmed:true} : {}), ...(res.dzNonce && pathname === "/v2/computer/sessions" && SESSION_RE.test(error?.allocationId||"") ? {allocation_id:error.allocationId} : {}), ...(res.dzNonce && pathname === "/v2/computer/sessions" && Number.isInteger(error?.bootstrapExitCode) && error.bootstrapExitCode>=0 && error.bootstrapExitCode<=255 ? {bootstrap_exit_code:error.bootstrapExitCode} : {}) });
  } finally {activeRunnerRequests--;lastRunnerActivity=performance.now();}
});

if (!RUNNER_TOKEN) { console.error("DRAGONZPYDER_RUNNER_TOKEN is required"); process.exit(1); }
if (!RUNNER_SIGNING_KEY) { console.error("DRAGONZPYDER_RUNNER_SIGNING_KEY is required"); process.exit(1); }
if (safeEqual(RUNNER_TOKEN, RUNNER_SIGNING_KEY)) { console.error("DRAGONZPYDER_RUNNER_TOKEN and DRAGONZPYDER_RUNNER_SIGNING_KEY must be different"); process.exit(1); }
if (!namespaceRuntime && !ENVIRONMENT_ID) { console.error("RAILWAY_ENVIRONMENT_ID is required"); process.exit(1); }
if (coordination) {
  try { await qualifyStage("coordination",()=>coordination.init()); }
  catch { console.error("Runner shared coordination initialization failed"); process.exit(1); }
} else { console.warn("Runner uses process-local coordination: keep exactly one replica"); }
if(namespaceRuntime){
  try{await qualifyStage("namespace_coordination",()=>coordination.initNamespace());await qualifyStage("computer_qualification",()=>namespaceRuntime.init());}
  catch{console.error("DZ_NAMESPACE_QUALIFICATION_FAILED");process.exit(1);}
  // Computer serving still requires successful namespace qualification. The
  // independent MCP preflight no longer postpones the qualified Computer's
  // listen callback, and its own signed route stays fail closed until ready.
  if(process.env.DRAGONZPYDER_MCP_EXECUTION_HOST_ENABLED==="1")mcpStartup.start();
  setInterval(()=>void namespaceRuntime.reap().catch(()=>console.warn("DZ_NAMESPACE_REAPER_UNAVAILABLE")),15000).unref();
}
async function sampleLocalResources(){
  if(resourceSampling)return;resourceSampling=true;
  try{resourceSnapshot=await sampleResources(namespaceRuntime,traceExporter);
    console.info("DZ_COMPUTER_RESOURCE_SAMPLE "+JSON.stringify(resourceSnapshot));
    await reclaimIdleCache();
  }catch{}finally{resourceSampling=false;}
}
server.listen(PORT, "0.0.0.0", () => {
  void sampleLocalResources();
  setInterval(()=>void sampleLocalResources(),30000).unref();
  console.log(`DragonZpyder Sandbox Runner listening on :${PORT}`);
  if (!namespaceRuntime && process.env.DRAGONZPYDER_RUNNER_VM_CREATE_ENABLED === "1") void ensureComputerTemplateWarm().catch(() => {});
});
