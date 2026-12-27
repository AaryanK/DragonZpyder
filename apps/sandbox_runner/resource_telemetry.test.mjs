import {test} from "node:test";
import assert from "node:assert/strict";
import {parseMemoryStat,sampleResources,startupObservation} from "./resource_telemetry.mjs";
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
