import {test} from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import {parseMemoryStat,sampleResources,startupObservation,ownerProcessGroups,parseProcessStat,makeIdleCacheReclaimer,measureMemory,resourceCounters,observeNamespaceWorkload,adviseImageCache} from "./resource_telemetry.mjs";
test("cgroup cache vs anonymous bytes remain distinct; missing metrics remain unknown",()=>{
  assert.deepEqual(parseMemoryStat("anon 10\nfile 20\ninactive_file 15\n"),{
    anon:10,file:20,inactive_file:15,active_file:null,slab:null,kernel:null,shmem:null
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

test("image advice is idle-only, single-flight, bounded to one retained target per idle epoch",async()=>{
  let idle=false,writes=[],release,epoch=1;
  const snapshot=async()=>({inactive_file:512*1024**2,file:600*1024**2,memory_current:640*1024**2});
  const reclaimer=makeIdleCacheReclaimer({enabled:true,isIdle:()=>idle,idleEpoch:()=>epoch,snapshot,
    advise:async app=>{writes.push(app);if(writes.length===1)await new Promise(resolve=>release=resolve);return 64*1024**2;},emit:()=>{}});
  assert.equal(await reclaimer(),null);idle=true;
  const first=reclaimer();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(await reclaimer(),null);release();
  assert.equal((await first).requested_bytes,64*1024**2);
  assert.equal(await reclaimer(),null);
  assert.deepEqual(writes,["chromium"]);
  epoch++;
  assert.equal((await reclaimer()).app,"chromium");
  assert.equal(await makeIdleCacheReclaimer({isIdle:()=>true,advise:()=>assert.fail()})(),null);
  await assert.rejects(adviseImageCache("/workspace/private"),/Unknown cache target/);
  await assert.rejects(adviseImageCache("blender"),/Unknown cache target/);
});
test("cache advice rechecks activity, idle epoch and minimum inactive file cache before dispatch",async()=>{
  let idle=true,epoch=1;
  const opts={enabled:true,isIdle:()=>idle,idleEpoch:()=>epoch,advise:()=>assert.fail(),emit:()=>{}};
  assert.equal(await makeIdleCacheReclaimer({...opts,snapshot:async()=>({inactive_file:1})})(),null);
  assert.equal(await makeIdleCacheReclaimer({...opts,snapshot:async()=>{idle=false;return {inactive_file:512*1024**2};}})(),null);
  idle=true;
  assert.equal(await makeIdleCacheReclaimer({...opts,snapshot:async()=>{epoch++;return {inactive_file:512*1024**2};}})(),null);
});
test("unsupported advice fails safely, never retries in same idle epoch",async()=>{
  let calls=0;
  const reclaim=makeIdleCacheReclaimer({enabled:true,isIdle:()=>true,snapshot:async()=>({inactive_file:512*1024**2}),
    advise:async()=>{calls++;throw Error("private failure");},emit:r=>{assert.equal(r.outcome,"failed");assert.equal(r.requested_bytes,null);assert.ok(!JSON.stringify(r).includes("private failure"));}});
  await reclaim();await reclaim();assert.equal(await reclaim(),null);assert.equal(calls,1);
});
test("resource counter snapshots preserve unknown fields and sum device I/O",async()=>{
  const dir=await fs.mkdtemp(path.join(os.tmpdir(),"dz-cgroup-fixture-"));
  try{
    await fs.writeFile(path.join(dir,"memory.current"),"100");
    await fs.writeFile(path.join(dir,"memory.stat"),"anon 20\nfile 50\nactive_file 9\n");
    await fs.writeFile(path.join(dir,"cpu.stat"),"usage_usec 123\nuser_usec 100\n");
    await fs.writeFile(path.join(dir,"io.stat"),"8:0 rbytes=6 wbytes=3\n8:1 rbytes=4 wbytes=2\n");
    const row=await resourceCounters(dir);
    assert.equal(row.memory_current,100);assert.equal(row.active_file,9);
    assert.equal(row.cpu_usec,123);assert.equal(row.io_read_bytes,10);assert.equal(row.io_write_bytes,5);
    await fs.unlink(path.join(dir,"io.stat"));assert.equal((await resourceCounters(dir)).io_read_bytes,null);
  }finally{await fs.rm(dir,{recursive:true,force:true});}
});
test("workload profile preserves receipts and logs only bounded numeric observations",async()=>{
  let calls=0,profile;
  const snapshot=async()=>({memory_current:100+calls*10,file:50-calls,anon:10,cpu_usec:100+calls++,io_read_bytes:50,io_write_bytes:0});
  const receipt={cleanup:true,packet:{ok:true,result:{exit_code:0,stdout:"private output"}}};
  const result=await observeNamespaceWorkload("python.exec",async root=>{
    root({pid:123,start:456});await new Promise(r=>setTimeout(r,15));return receipt;
  },{enabled:true,snapshot,intervalMs:2,processSnapshot:async root=>root?{rss_sum:200,processes:3}:null,emit:r=>profile=r});
  assert.equal(result,receipt);assert.equal(profile.ok,true);assert.equal(profile.cleanup,true);
  assert.equal(profile.peak_rss_sum_bytes,200);assert.equal(profile.peak_processes,3);
  assert.ok(profile.file_delta_bytes<0);assert.ok(profile.cpu_usec>0);
  assert.ok(!JSON.stringify(profile).includes("private output"));
  await assert.rejects(observeNamespaceWorkload("terminal.exec",async()=>{throw Error("original error");},{enabled:true,snapshot:async()=>{throw Error("unavailable");},emit:r=>assert.equal(r.ok,false)}),/original error/);
  assert.equal(await observeNamespaceWorkload("python.exec",async()=>receipt,{snapshot:()=>assert.fail()}),receipt);
});
test("memory measurement separates baseline, observed peak, exit and settled memory",async()=>{
  let value=10;
  const measured=await measureMemory(async()=>{value=20;return "ok";},{snapshot:async()=>({memory_current:value}),settleMs:0});
  assert.equal(measured.result,"ok");assert.equal(measured.failed,false);
  assert.equal(measured.measurement.before.memory_current,10);
  assert.equal(measured.measurement.peak.memory_current,20);
  assert.equal(measured.measurement.settled.memory_current,20);
});
