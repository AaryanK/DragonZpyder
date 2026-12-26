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

test("workflow review reflects server second-precision precedence and rejects conflicting delay fields",async()=>{
 const {validWorkflowReview,workflowRelativeTiming,workflowPhaseTiming,workflowTimingLabel}=await import("../src/transcript-store.js");
 const cid="00000000-0000-4000-8000-000000000221",rid="00000000-0000-4000-8000-000000000222";
 const record={kind:"finite",digest:"a".repeat(64),expires_at:new Date().toISOString(),plan:{request_id:rid,conversation_id:cid,objective:"Synthetic QA",start_after_minutes:1,start_after_seconds:10,start_at:null,attachment_ids:[],mcp_connection_ids:[],allow_computer:false,phases:[{id:"calculate",objective:"Calculate"},{id:"publish",objective:"Publish",wait_after_previous_minutes:0,wait_after_previous_seconds:10}]}};
 assert.equal(validWorkflowReview(record,rid,cid),true);
 assert.equal(workflowTimingLabel(workflowRelativeTiming(record.plan)),"10 seconds");
 assert.equal(workflowTimingLabel(workflowPhaseTiming(record.plan.phases[1])),"10 seconds");
 assert.equal(workflowTimingLabel(workflowRelativeTiming({start_after_minutes:1})),"1 minute");
 assert.equal(workflowTimingLabel(workflowRelativeTiming({start_after_minutes:5})),"5 minutes");
 for(const fields of [{start_after_minutes:2},{start_after_seconds:0},{start_after_seconds:86401},{start_after_seconds:"10"},{start_at:"2027-01-01T09:00:00Z"}]){
  assert.equal(validWorkflowReview({...record,plan:{...record.plan,...fields}},rid,cid),false);
 }
 for(const fields of [{wait_after_previous_minutes:1},{wait_after_previous_seconds:604801},{wait_after_previous_seconds:-1},{wait_after_previous_seconds:1.5}]){
  const phases=[record.plan.phases[0],{...record.plan.phases[1],...fields}];
  assert.equal(validWorkflowReview({...record,plan:{...record.plan,phases}},rid,cid),false);
 }
 assert.equal(validWorkflowReview({...record,plan:{...record.plan,start_after_seconds:null,start_after_minutes:5,phases:[{id:"one",objective:"A legacy minute proposal"}]}},rid,cid),true);
 assert.equal(validWorkflowReview({...record,plan:{...record.plan,start_after_seconds:null,start_at:"2027-01-01T09:00:00Z"}},rid,cid),true);
 assert.equal(validWorkflowReview({...record,plan:{...record.plan,phases:[{id:"one",objective:"Invalid first wait",wait_after_previous_seconds:1}]}},rid,cid),false);
});

test("DAG workflow review accepts exact finite topology and rejects inconsistent conditions",async()=>{
 const {validWorkflowReview}=await import("../src/transcript-store.js");
 const cid="00000000-0000-4000-8000-000000000251",rid="00000000-0000-4000-8000-000000000252";
 const tool_chain={steps:[{id:"calculate",tool:"workflow_compare",arguments:{left:1,right:1}}],result:{source:"calculate",path:["result","value"]}};
 const root={id:"root",objective:"Compare",depends_on:[],tool_chain,required_artifact_names:[]};
 const branch={id:"branch",objective:"Follow result",depends_on:["root"],run_if:{phase_id:"root",path:[],equals:true},wait_after_dependencies_seconds:3,tool_chain,required_artifact_names:[]};
 const plan={request_id:rid,conversation_id:cid,objective:"Synthetic DAG",execution_mode:"dag_v1",start_after_minutes:1,attachment_ids:[],mcp_connection_ids:[],allow_computer:false,phases:[root,branch]};
 const record={kind:"finite",digest:"a".repeat(64),expires_at:new Date().toISOString(),plan};
 assert.equal(validWorkflowReview(record,rid,cid),true);
 for(const phases of [[branch,root],[root,{...branch,depends_on:[]}],[root,{...branch,run_if:{phase_id:"root",path:[],equals:"true"}}],[root,{...branch,wait_after_previous_seconds:3}],[root,{...branch,required_artifact_names:["file.txt"]}]])assert.equal(validWorkflowReview({...record,plan:{...plan,phases}},rid,cid),false);
 assert.equal(validWorkflowReview({...record,plan:{...plan,allow_computer:true}},rid,cid),false);
 assert.equal(validWorkflowReview({...record,plan:{...plan,execution_mode:"unknown"}},rid,cid),false);
});

test("mixed DAG review accepts server-pinned selected scope and rejects unpinned or substituted accounts",async()=>{
 const {validWorkflowReview}=await import("../src/transcript-store.js");
 const cid="00000000-0000-4000-8000-000000000255",rid="00000000-0000-4000-8000-000000000256",alias="c"+"1".repeat(30);
 const phases=[{id:"mail",objective:"Read mail",depends_on:[],required_artifact_names:[],
   tool_chain:{steps:[{id:"read",tool:"invoke_tool",arguments:{provider_id:alias,tool_name:"list",schema_sha256:"b".repeat(64),arguments:{}}}],result:{source:"read",path:["result"]}}},
  {id:"compute",objective:"Analyse it",depends_on:["mail"],required_artifact_names:[],
   tool_chain:{steps:[{id:"python",tool:"computer_python",arguments:{code:"print(1)"}}],result:{source:"python",path:["result"]}}}];
 const plan={request_id:rid,conversation_id:cid,objective:"Mixed DAG",execution_mode:"dag_v1",start_after_minutes:1,
   attachment_ids:[],mcp_connection_ids:[alias],allow_computer:true,phases,capability_contracts:{invoke_tool:"c".repeat(64),computer_python:"d".repeat(64)}};
 const record={kind:"finite",digest:"a".repeat(64),expires_at:new Date().toISOString(),plan};
 assert.equal(validWorkflowReview(record,rid,cid),true);
 for(const patch of [{capability_contracts:{}},{mcp_connection_ids:["c"+"2".repeat(30)]},{allow_computer:false},{allow_media:true}]){
   assert.equal(validWorkflowReview({...record,plan:{...plan,...patch}},rid,cid),false);
 }
});

test("metered mixed media review accepts exact declared speech artifact and rejects mismatched scope",async()=>{
 const {validWorkflowReview}=await import("../src/transcript-store.js");
 const cid="00000000-0000-4000-8000-000000000257",rid="00000000-0000-4000-8000-000000000258";
 const phase={id:"speech",objective:"Create audio",depends_on:[],required_artifact_names:["generated-speech.mp3"],
   tool_chain:{steps:[{id:"speech",tool:"generate_speech",arguments:{text:"Fixture"}}],result:{source:"speech",path:["result","artifact"]}}};
 const plan={request_id:rid,conversation_id:cid,objective:"Produce speech audio",execution_mode:"dag_v1",start_after_minutes:1,
   attachment_ids:[],mcp_connection_ids:[],allow_computer:false,allow_media:true,phases:[phase],
   capability_contracts:{generate_speech:"a".repeat(64)}};
 const record={kind:"finite",digest:"a".repeat(64),expires_at:new Date().toISOString(),plan};
 assert.equal(validWorkflowReview(record,rid,cid),true);
 assert.equal(validWorkflowReview({...record,plan:{...plan,allow_media:false}},rid,cid),false);
});
