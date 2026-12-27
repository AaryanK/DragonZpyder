import test from "node:test";
import assert from "node:assert/strict";
import {EventEmitter} from "node:events";
import {encodeMcpOperation,decodeMcpReceipt,createMcpAdmission,createMcpStartupGate} from "./mcp_runner.mjs";

test("MCP operation contract excludes arbitrary commands and limits input",()=>{
  assert.equal(encodeMcpOperation({op:"check"}).toString(),'{"op":"check"}');
  assert.equal(encodeMcpOperation({op:"catalog"}).toString(),'{"op":"catalog"}');
  for(const op of [null,[],{op:"shell",command:"id"},{op:"invoke",args:"x".repeat(128001)}])
    assert.throws(()=>encodeMcpOperation(op));
});
test("MCP response requires bounded successful receipt",()=>{
  assert.deepEqual(decodeMcpReceipt(Buffer.from('{"ok":true,"value":{"ready":true}}')),{ok:true,value:{ready:true}});
  assert.deepEqual(decodeMcpReceipt(Buffer.from('{"ok":false,"error_code":"calendar_events_not_returned"}')),
    {ok:false,error_code:"calendar_events_not_returned"});
  for(const raw of ['{"ok":false,"error_code":"provider private message"}','{"ok":false,"error_code":"calendar_events_not_returned","detail":"private"}','{"ok":false,"value":1}','{"ok":true}',"x".repeat(256001)])
    assert.throws(()=>decodeMcpReceipt(Buffer.from(raw)));
});


test("MCP admission supports two concurrent operations and bounded FIFO backpressure",async()=>{
  const admit=createMcpAdmission({capacity:2,maxWaiting:2,waitMs:1000});
  const first=await admit();
  const second=await admit();
  const order=[];
  const third=admit().then(release=>{order.push(3);return release;});
  const fourth=admit().then(release=>{order.push(4);return release;});
  await assert.rejects(admit(),/queue full/);
  assert.deepEqual(order,[]);
  first();
  const releaseThird=await third;
  assert.deepEqual(order,[3]);
  first();
  assert.deepEqual(order,[3]);
  second();
  const releaseFourth=await fourth;
  assert.deepEqual(order,[3,4]);
  releaseThird();
  releaseFourth();
});

test("queued MCP cancellation and timeout do not execute or consume a slot",async()=>{
  const admit=createMcpAdmission({capacity:1,maxWaiting:2,waitMs:25});
  const release=await admit();
  const response=new EventEmitter();
  const cancelled=admit(response);
  response.destroyed=true;
  response.emit("close");
  await assert.rejects(cancelled,/cancelled/);
  await assert.rejects(admit(),/queue timeout/);
  release();
  const next=await admit();
  next();
});

test("restricted MCP preflight only opens its independent gate on a verified receipt",async()=>{
  let finish;
  const gate=createMcpStartupGate({check:()=>new Promise(resolve=>finish=resolve),waitMs:1000,maxWaiting:1});
  assert.equal(gate.ready,false);
  assert.equal(await gate.wait(),false);
  gate.start();
  const waiter=gate.wait();
  assert.equal(await gate.wait(),false); // limit pending authenticated callers
  assert.equal(gate.ready,false);
  finish({ok:true,value:{ready:true}});
  assert.equal(await waiter,true);
  assert.equal(gate.ready,true);
  assert.equal(await gate.wait(),true);
});
test("MCP startup timeout, invalid receipt and abort do not admit provider execution",async()=>{
  let finish;
  const gate=createMcpStartupGate({check:()=>new Promise(resolve=>finish=resolve),waitMs:10,maxWaiting:2});
  gate.start();
  const response=new EventEmitter();
  const cancelled=gate.wait(response);
  response.destroyed=true;response.emit("close");
  assert.equal(await cancelled,false);
  assert.equal(await gate.wait(),false);
  finish({ok:false,value:{ready:true}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(gate.ready,false);
  assert.equal(await gate.wait(),false);
});
