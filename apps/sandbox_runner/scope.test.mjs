import test from "node:test";
import assert from "node:assert/strict";
import {parseScope,verifyScope,parseCreate,parseToolArguments,bootstrapFailure} from "./scope.mjs";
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

test("provider capacity uses actual limit and complete paginated inventory", async()=>{
  const {createProviderCapacity}=await import("./provider_capacity.mjs");
  let calls=0;
  const capacity=createProviderCapacity({projectId:"p",environmentId:"e",token:"secret",fetchImpl:async(_url,options)=>{
    calls++;
    assert.equal(options.headers["Project-Access-Token"],"secret");
    const vars=JSON.parse(options.body).variables;
    assert.equal(vars.environment,"e");
    return {ok:true,json:async()=>({data:{project:{subscriptionType:"hobby",subscriptionPlanLimit:{sandboxes:{maxRunningPerEnvironment:50}}},
      sandboxes:{edges:[{node:{id:"vm"+calls,status:"FAILED"}}],pageInfo:{hasNextPage:calls===1,endCursor:"next"}}}})};
  }});
  const [a,b]=await Promise.all([capacity(),capacity()]);
  assert.equal(a.state,"verified");assert.equal(a.limit,50);assert.equal(a.allocated,2);assert.deepEqual(a,b);assert.equal(calls,2);
  assert.equal(JSON.stringify(a).includes("vm1"),false);
  await capacity();assert.equal(calls,2);
});

test("provider capacity does not invent quota or treat truncated inventory as empty",async()=>{
  const {createProviderCapacity}=await import("./provider_capacity.mjs");
  const unknown=await createProviderCapacity({})();
  assert.equal(unknown.state,"unknown");assert.equal(unknown.limit,null);
  const cap=createProviderCapacity({projectId:"p",environmentId:"e",token:"t",fetchImpl:async()=>({ok:true,json:async()=>({data:{
    project:{subscriptionPlanLimit:{sandboxes:{maxRunningPerEnvironment:50}}},
    sandboxes:{edges:[],pageInfo:{hasNextPage:true,endCursor:"repeated"}}}})})});
  const value=await cap();
  assert.equal(value.state,"quota_only");assert.equal(value.limit,50);assert.equal(value.allocated,null);
});
