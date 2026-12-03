// Synthetic workflow acceptance fixtures. Oracle data never enters the chat payload.
// Evidence is limited to the observed root public event stream, not tool arguments or subgraphs.
export function orderedToolEvidence(events,metadata,dropped,steps){
  const evidence=Array.isArray(events)&&metadata?.queue_dropped===0&&dropped===0;
  if(!evidence)return {toolOrderEvidence:false,toolOrder:false};
  const expected=steps.map(s=>typeof s==="string"?{name:s,status:"returned"}:s);
  const relevant=new Set(expected.map(s=>s.name));
  const observed=events.filter(e=>e.type==="tool_status"&&relevant.has(e.name));
  const dispatch=observed.filter(e=>e.status==="dispatched");
  let last=-1;
  const ids=new Set();
  let order=dispatch.length===expected.length&&observed.length===expected.length*2;
  for(let i=0;order&&i<expected.length;i++){
    const d=dispatch[i],x=expected[i];
    const terminal=observed.filter(e=>e.id===d.id&&e.status!=="dispatched");
    const t=terminal[0];
    order=typeof d.id==="string"&&d.id.length>0&&!ids.has(d.id)&&d.name===x.name&&Number.isInteger(d.sequence)&&d.sequence>last&&terminal.length===1&&t.name===x.name&&t.status===x.status&&Number.isInteger(t.sequence)&&t.sequence>d.sequence;
    ids.add(d.id);
    if(order)last=t.sequence;
  }
  return {toolOrderEvidence:true,toolOrder:order};
}

export function autonomousWorkflow(i){
 const a=i*17+3,b=i*23+9,n=a+b,name="autoflow-"+i+".txt";
 return {message:"Save the integers "+a+" and "+b+" in a new virtual workspace file /workspace/input-"+i+".txt. Read the saved file back, calculate the sum using JavaScript execution, then publish a downloadable text file named "+name+" containing only the sum as decimal digits, with no newline. Only after publishing, reply FINAL=<sum>.",automatic_tools:true,expected:"FINAL="+n,artifactText:String(n),expectedFilename:name,requiredTools:["write_file","read_file","eval","create_text_artifact"],orderedTools:["write_file","read_file","eval","create_text_artifact"]};
}

export function autonomousEdit(i){
 const name="revision-"+i+".txt",first="DRAFT-"+i,final="APPROVED-"+i;
 return {message:"In the virtual workspace, save a new draft /workspace/"+name+" containing exactly "+first+". Read it back, edit that existing file to replace DRAFT with APPROVED, then read the corrected file back. Publish the corrected text as a downloadable "+name+" with no newline. Reply with the final exact text.",automatic_tools:true,expected:final,artifactText:final,expectedFilename:name,requiredTools:["write_file","read_file","edit_file","create_text_artifact"],orderedTools:["write_file","read_file","edit_file","read_file","create_text_artifact"]};
}

export function autonomousComputer(i){
 const a=i+7,b=i+19,n=a*b,name="compute-flow-"+i+".txt";
 return {message:"On your isolated computer, first use its file-writing operation to save "+a+" and "+b+" as two lines in input.txt. Next run actual Python to read input.txt, multiply the two integers and write only the decimal result to "+name+". Then use the computer file-reading operation to inspect that output, and publish the existing computer file as a downloadable artifact. Return FINAL=<integer> only after publication. No mental arithmetic or virtual filesystem substitution.",allow_computer:true,expected:"FINAL="+n,artifactText:String(n),expectedFilename:name,requiredTools:["computer_write_file","computer_python","computer_read_file","computer_publish_file"],orderedTools:["computer_write_file","computer_python","computer_read_file","computer_publish_file"]};
}

export function autonomousDurable(i){
 const a=i*13+7,b=i*19+11,n=a+b;
 const left="wf-left-"+i+".txt",right="wf-right-"+i+".txt",total="wf-total-"+i+".txt",audit="wf-audit-"+i+".txt";
 const phases=[
 {id:"left",required_artifact_names:[left],expected_answer:null},
 {id:"right",required_artifact_names:[right],expected_answer:null},
 {id:"combine",required_artifact_names:[total],expected_answer:null},
 {id:"verify",required_artifact_names:[audit],expected_answer:null}
 ];
 return {message:"Schedule a real persistent workflow to start one minute from now. Do not execute the work now. Use four phases named left, right, combine, and verify. Left publishes "+left+" containing only "+a+"; right independently publishes "+right+" containing only "+b+". Combine depends on both left and right: read both actual dependency files, add their integer contents, publish "+total+" containing only the decimal sum. Verify depends on combine: read the actual total file and publish "+audit+" containing VERIFIED= followed by the exact contents. All outputs are plain text with no newline. Each phase must require its own exact output filename, declare the required input files where relevant, and only run after its dependencies. Return the persisted scheduling acknowledgment, not a claim of completion.",allow_durable:true,requiredTools:["schedule_workflow"],orderedTools:["schedule_workflow"],workflowFixture:i,frontierPlan:{phases,start:1,artifacts:{[left]:String(a),[right]:String(b),[total]:String(n),[audit]:"VERIFIED="+n},phaseTools:[["create_text_artifact"],["create_text_artifact"],["inspect_attachment","create_text_artifact"],["inspect_attachment","create_text_artifact"]]}};
}
