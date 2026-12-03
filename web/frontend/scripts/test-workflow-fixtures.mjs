import test from "node:test";
import assert from "node:assert/strict";
import {orderedToolEvidence,autonomousWorkflow,autonomousEdit,autonomousComputer,autonomousDurable} from "../src/workflow-fixtures.js";
const meta={queue_dropped:0};
const events=(names,states=names.map(()=>"returned"))=>names.flatMap((name,i)=>[{type:"tool_status",name,id:"id"+i,status:"dispatched",sequence:i*2+1},{type:"tool_status",name,id:"id"+i,status:states[i],sequence:i*2+2}]);
test("ordered calls require distinct dispatch and successful terminal receipts",()=>{
 const steps=["write_file","read_file","edit_file","read_file"],good=events(steps);
 assert.deepEqual(orderedToolEvidence(good,meta,0,steps),{toolOrderEvidence:true,toolOrder:true});
 assert.equal(orderedToolEvidence(events(["read_file","write_file","edit_file","read_file"]),meta,0,steps).toolOrder,false);
 assert.equal(orderedToolEvidence(good.slice(0,-1),meta,0,steps).toolOrder,false);
 const overlap=events(steps);overlap[1].sequence=4;
 assert.equal(orderedToolEvidence(overlap,meta,0,steps).toolOrder,false);
 assert.equal(orderedToolEvidence(good,meta,1,steps).toolOrderEvidence,false);
 assert.equal(orderedToolEvidence(good,null,0,steps).toolOrderEvidence,false);
});
test("failure followed by independent successful recovery is required",()=>{
 const steps=[{name:"computer_python",status:"failed"},"computer_python"];
 assert.equal(orderedToolEvidence(events(["computer_python","computer_python"],["failed","returned"]),meta,0,steps).toolOrder,true);
 assert.equal(orderedToolEvidence(events(["computer_python","computer_python"]),meta,0,steps).toolOrder,false);
});
test("natural-language cases hide exact result and tool function names",()=>{
 for(const i of [1,17,200]){
   for(const make of [autonomousWorkflow,autonomousEdit,autonomousComputer,autonomousDurable]){
     const fixture=make(i);
     for(const tool of fixture.requiredTools)assert.ok(!fixture.message.includes(tool));
   }
   const f=autonomousDurable(i);assert.equal(f.frontierPlan.phases.length,4);
   assert.equal(f.frontierPlan.artifacts["wf-total-"+i+".txt"],String(i*32+18));
 }
});
