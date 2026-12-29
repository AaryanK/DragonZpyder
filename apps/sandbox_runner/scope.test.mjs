import test from "node:test";
import assert from "node:assert/strict";
import {parseScope,verifyScope,parseCreate,parseToolArguments,bootstrapFailure,confirmProviderAbsence} from "./scope.mjs";
const alice={scopeKind:"personal",principalId:"alice-123",clientSessionId:"run-123"};
const bob={...alice,principalId:"bob-123"};
const expiresAt="2030-01-01T00:00:00Z";
test("personal and workspace scopes never inherit each other's identity",()=>{
  assert.deepEqual(parseScope(alice),{...alice,workspaceId:null});
  assert.throws(()=>parseScope({...alice,workspaceId:"work-123"}));
  assert.throws(()=>parseScope({...alice,scopeKind:"workspace"}));
  assert.throws(()=>parseScope({...alice,unknown:"x"}));
  assert.throws(()=>verifyScope({scope:alice,expiresAt},bob,{now:0}));
  assert.throws(()=>verifyScope({scope:alice,expiresAt},{...alice,clientSessionId:"run-456"},{now:0}));
  assert.throws(()=>verifyScope({scope:alice,expiresAt},{...alice,scopeKind:"workspace",workspaceId:"work-123"},{now:0}));
});
test("expiry fails closed; only authorized cleanup may allow expiry",()=>{
  assert.throws(()=>verifyScope({scope:alice,expiresAt},alice,{now:Date.parse(expiresAt)}));
  assert.throws(()=>verifyScope({scope:alice,expiresAt:"invalid"},alice,{allowExpired:true}));
  assert.throws(()=>verifyScope({scope:alice,expiresAt},bob,{allowExpired:true}));
  assert.equal(verifyScope({scope:alice,expiresAt},alice,{allowExpired:true}).principalId,"alice-123");
});
test("network, deadlines, and unsupported operations fail closed",()=>{
  assert.equal(parseCreate({scope:alice}).networkPolicy,"off");
  assert.equal(parseCreate({scope:alice}).personalFiles,undefined);
  assert.equal(parseCreate({scope:alice,personalFiles:false}).personalFiles,false);
  assert.equal(parseCreate({scope:alice,personalFiles:true}).personalFiles,true);
  assert.throws(()=>parseCreate({scope:alice,personalFiles:"false"}));
  assert.throws(()=>parseCreate({scope:alice,networkPolicy:"web"}));
  assert.throws(()=>parseCreate({scope:alice,ttlSeconds:NaN}));
  assert.throws(()=>parseToolArguments("web.fetch",{url:"https://example.org"}));
  assert.throws(()=>parseToolArguments("terminal.exec",{command:"echo ok",background:true}));
  assert.throws(()=>parseToolArguments("terminal.exec",{command:"echo ok",timeout_seconds:900}));
  assert.equal(parseToolArguments("terminal.exec",{command:"echo ok"}).timeout_seconds,30);
});

test("bootstrap diagnostics are fixed and do not log private error details",()=>{
  assert.deepEqual(bootstrapFailure("network-verify",{statusCode:503,bootstrapExitCode:1,message:"secret"}, "confirmed"),{stage:"network-verify",status:503,exit_code:1,cleanup:"confirmed"});
  assert.deepEqual(bootstrapFailure("private-token",{statusCode:"not-a-status",bootstrapExitCode:"secret"},"private-id"),{stage:"session-bootstrap",status:503,exit_code:null,cleanup:"unconfirmed"});
});


test("shared coordination rejects replay and conflicting operations across clients", {
  skip: !process.env.DZ_RUNNER_TEST_DSN, timeout:30000,
}, async()=>{
  const {openCoordination,coordinationScopeHash}=await import("./coordination.mjs");
  const {randomUUID}=await import("node:crypto");
  const dsn=process.env.DZ_RUNNER_TEST_DSN;
  let a=openCoordination(dsn);
  const b=openCoordination(dsn);
  const nonce=randomUUID();
  const key="test:"+randomUUID();
  const scope=coordinationScopeHash(parseScope(alice));
  const other=coordinationScopeHash(parseScope(bob));
  try {
    await Promise.all([a.init(),b.init()]);
    const results=await Promise.allSettled([a.claimNonce(nonce,300000),b.claimNonce(nonce,300000)]);
    assert.equal(results.filter(x=>x.status==="fulfilled").length,1);
    assert.equal(results.filter(x=>x.status==="rejected"&&x.reason.statusCode===409).length,1);
    const token=await a.claim(key,scope,"tool");
    await assert.rejects(b.claim(key,scope,"tool"),{statusCode:409});
    await assert.rejects(b.claim(key,other,"destroy"),{statusCode:409});
    await a.close();
    a=openCoordination(dsn);
    await a.init();
    await assert.rejects(a.claimNonce(nonce,300000),{statusCode:409});
    await assert.rejects(a.claim(key,scope,"tool"),{statusCode:409});
    await a.finish(key,token,"tool",false);
    await assert.rejects(b.claim(key,scope,"tool"),{statusCode:409});
    const cleanup=await b.claim(key,scope,"destroy");
    await assert.rejects(a.finish(key,token,"tool",true),{statusCode:409});
    await b.finish(key,cleanup,"destroy",true);
    assert.equal(await a.destroyed(key,scope),true);
    assert.equal(await a.destroyed(key,other),false);
    await assert.rejects(a.claim(key,scope,"tool"),{statusCode:409});
    const createKey="test-create:"+randomUUID();
    const createToken=await a.claim(createKey,scope,"create");
    await a.finish(createKey,createToken,"create",false);
    await assert.rejects(b.claim(createKey,scope,"create"),{statusCode:409});
  } finally { await Promise.all([a.close(),b.close()]); }
});

test("provider absence is exact-ID and environment-bound; uncertainty fails closed", async()=>{
  class NotFound extends Error {
    constructor(id,environmentId) { super("not found"); this.id=id; this.environmentId=environmentId; }
  }
  const probe=connect=>confirmProviderAbsence({id:"sandbox-123",environmentId:"environment-123",connect,NotFoundError:NotFound});
  assert.equal(await probe(async id=>({id,status:"DESTROYED"})),true);
  for (const status of ["RUNNING","FAILED","DESTROYING","CREATING","UNKNOWN"]) {
    assert.equal(await probe(async id=>({id,status})),false);
  }
  assert.equal(await probe(async()=>({id:"other-vm",status:"DESTROYED"})),false);
  assert.equal(await probe(async id=>{throw new NotFound(id,"environment-123")}),true);
  await assert.rejects(probe(async id=>{throw new NotFound(id,"other-environment")}));
  await assert.rejects(probe(async()=>{throw Object.assign(new Error("403"),{statusCode:403})}));
  await assert.rejects(probe(async()=>{throw new Error("DNS unavailable")}));
});


test("runner trace export preserves authenticated ancestry, bounds and privacy",async()=>{
  const {spanEnvelope,makeTraceExporter}=await import("./trace_export.mjs");
  const event={traceId:"a".repeat(32),parentSpanId:"b".repeat(16),spanId:"c".repeat(16),
    flags:"01",kind:"operation",outcome:"response_finished",status:200,
    startNs:1000n,endNs:2000n,arguments:"private",scope:"private"};
  const span=spanEnvelope(event);
  assert.equal(span.parentSpanId,event.parentSpanId);
  assert.equal(span.traceId,event.traceId);
  assert.equal(span.name,"runner.computer.operation");
  assert.equal(spanEnvelope({...event,kind:"cancel"}).name,"runner.computer.cancel");
  assert(!JSON.stringify(span).includes("private"));
  assert.equal(spanEnvelope({...event,flags:"00"}),null);
  assert.equal(spanEnvelope({...event,kind:"arbitrary"}),null);
  assert.equal(spanEnvelope({...event,traceId:"0".repeat(32)}),null);
  const env={DRAGONZPYDER_LANGFUSE_HOST:"https://cloud.langfuse.com",
    DRAGONZPYDER_LANGFUSE_PUBLIC_KEY:"test",DRAGONZPYDER_LANGFUSE_SECRET_KEY:"test-secret"};
  let sent=0;
  const exporter=makeTraceExporter(env,async(url,opts)=>{
    assert.equal(url,"https://cloud.langfuse.com/api/public/otel/v1/traces");
    assert.equal(opts.redirect,"error");
    const spans=JSON.parse(opts.body).resourceSpans[0].scopeSpans[0].spans;
    assert(spans.length<=32);
    sent+=spans.length;
    return {ok:true,json:async()=>({partialSuccess:{rejectedSpans:"1"}})};
  });
  try{
    for(let i=0;i<257;i++)exporter.enqueue(event);
    assert.equal(exporter.health().dropped,1);
    await exporter.flush();
    assert.equal(sent,32);
    assert.equal(exporter.health().accepted,31);
    assert.equal(exporter.health().failed,1);
  }finally{exporter.close();}
  const disabled=makeTraceExporter({...env,DRAGONZPYDER_LANGFUSE_HOST:"http://unsafe.invalid"});
  try{assert.equal(disabled.health().configured,false);assert.equal(disabled.enqueue(event),false);}
  finally{disabled.close();}
});


test("long compute is trusted opt-in, bounded and remains offline",()=>{
  assert.throws(()=>parseToolArguments("terminal.exec",{command:"echo ok",timeout_seconds:480}));
  assert.throws(()=>parseToolArguments("terminal.exec",{command:"echo ok",timeout_seconds:480},120));
  assert.equal(parseToolArguments("terminal.exec",{command:"echo ok",timeout_seconds:480},480).timeout_seconds,480);
  assert.throws(()=>parseToolArguments("terminal.exec",{timeout_seconds:481},480));
  assert.throws(()=>parseToolArguments("terminal.exec",{background:true},480));
  assert.throws(()=>parseToolArguments("web.fetch",{url:"https://example.org"},480));
});


test("long compute allocation is explicit, personal, and disabled by default",()=>{
  const request={scope:alice,ttlSeconds:720,longCommands:true};
  assert.throws(()=>parseCreate(request));
  assert.throws(()=>parseCreate({...request,ttlSeconds:180},true));
  assert.throws(()=>parseCreate({...request,scope:{...alice,scopeKind:"workspace",workspaceId:"work-123"}},true));
  assert.equal(parseCreate(request,true).longCommands,true);
  assert.equal(parseCreate({scope:alice},true).longCommands,undefined);
});

test("shell label is a UUID, never scope authority or a background process",()=>{
  const shell_id="00000000-0000-4000-8000-000000000001";
  assert.equal(parseToolArguments("terminal.exec",{command:"printf ok",shell_id}).shell_id,shell_id);
  assert.throws(()=>parseToolArguments("terminal.exec",{command:"printf ok",shell_id:"alice"}));
  assert.throws(()=>parseToolArguments("files.read",{path:"x",shell_id}));
  assert.throws(()=>parseToolArguments("terminal.exec",{command:"printf ok",shell_id,background:true}));
});
