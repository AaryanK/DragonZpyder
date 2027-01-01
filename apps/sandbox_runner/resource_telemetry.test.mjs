import {test} from "node:test";
import assert from "node:assert/strict";
import {parseMemoryStat,sampleResources,startupObservation,ownerProcessGroups,parseProcessStat,makeIdleCacheReclaimer,measureMemory} from "./resource_telemetry.mjs";
test("cgroup cache vs anonymous bytes remain distinct; missing metrics remain unknown",()=>{
  assert.deepEqual(parseMemoryStat("anon 10\nfile 20\ninactive_file 15\n"),{
    anon:10,file:20,inactive_file:15,slab:null,kernel:null,shmem:null
  });
});
test("bounded safe process snapshot and fixed startup stage",async()=>{
  startupObservation("namespace_network","pass",30);
  startupObservation("user supplied text","pass",1);
  const row=await sampleResources({sessions:new Map([["secret-id",{}]]),busy:new Set(),creating:new Set()},
    {health:()=>({configured:false,pending:0,inflight:false,queued:0,accepted:0,failed:0,dropped:0})},"/nonexistent");
  assert.equal(row.metrics.memory_current,null);
  assert.equal(row.metrics.local_idle,1);
  assert.deepEqual(row.metrics.startup,{namespace_network:{ok:true,ms:30}});
  assert.ok(row.metrics.runner_rss>0);
  assert.ok(row.metrics.largest_visible_processes.length<=8);
  assert.ok(!JSON.stringify(row).includes("secret-id"));
});

test("grouped owner RSS is advisory and fences PID reuse without exposing identities",()=>{
  const processes=[{pid:10,start:100,parent:1,cpu:5,rss:10},{pid:11,start:101,parent:10,cpu:6,rss:20},{pid:12,start:200,parent:1,cpu:7,rss:50}];
  const roots=[{pid:10,start:100,owner:"private-a"},{pid:12,start:199,owner:"stale-owner"}];
  assert.deepEqual(ownerProcessGroups(processes,roots),{active_roots_observed:1,owner_groups_observed:1,largest_owner_rss_sum:30,largest_owner_process_count:2,largest_owner_cpu_ticks:11});
  const fields=["S","1",...Array(9).fill("0"),"5","6",...Array(6).fill("0"),"100"];
  assert.deepEqual(parseProcessStat("10 (shell with ) paren) "+fields.join(" ")),{parent:1,cpu:11,start:100});
});

test("cache reclaim is idle-only, bounded, single-flight and fails safely",async()=>{
  let idle=false,writes=0,release;
  const snapshot=async()=>({inactive_file:512*1024**2,memory_current:600*1024**2});
  const reclaimer=makeIdleCacheReclaimer({enabled:true,isIdle:()=>idle,snapshot,ownsCgroup:async()=>true,
    write:async bytes=>{writes++;assert.equal(bytes,64*1024**2);await new Promise(resolve=>release=resolve);throw Object.assign(Error(),{code:"EAGAIN"});},emit:()=>{}});
  assert.equal(await reclaimer(),null);idle=true;
  const first=reclaimer();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(await reclaimer(),null);release();
  assert.equal((await first).outcome,"partial");assert.equal(writes,1);
  const disabled=makeIdleCacheReclaimer({isIdle:()=>true,write:()=>assert.fail()});
  assert.equal(await disabled(),null);
  const unsupported=makeIdleCacheReclaimer({enabled:true,isIdle:()=>true,snapshot,ownsCgroup:async()=>true,
    write:async()=>{writes++;throw Object.assign(Error(),{code:"EROFS"});},emit:()=>{}});
  assert.equal((await unsupported()).outcome,"unsupported");assert.equal(await unsupported(),null);assert.equal(writes,2);
});
test("cache reclaim rechecks activity and minimum file cache after starting",async()=>{
  let idle=true;
  const opts={enabled:true,isIdle:()=>idle,write:()=>assert.fail(),emit:()=>{}};
  assert.equal(await makeIdleCacheReclaimer({...opts,snapshot:async()=>({inactive_file:1})})(),null);
  assert.equal(await makeIdleCacheReclaimer({...opts,snapshot:async()=>({inactive_file:512*1024**2}),ownsCgroup:async()=>{idle=false;return true;}})(),null);
});
test("memory measurement separates baseline, observed peak, exit and settled memory",async()=>{
  let value=10;
  const measured=await measureMemory(async()=>{value=20;return "ok";},{snapshot:async()=>({memory_current:value}),settleMs:0});
  assert.equal(measured.result,"ok");assert.equal(measured.failed,false);
  assert.equal(measured.measurement.before.memory_current,10);
  assert.equal(measured.measurement.peak.memory_current,20);
  assert.equal(measured.measurement.settled.memory_current,20);
});
