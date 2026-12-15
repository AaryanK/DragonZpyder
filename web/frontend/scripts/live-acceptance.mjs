// Opt-in, non-mocked acceptance of one exact isolated staging deployment.
// No credential/body logging, automatic retries of mutations, or production use.
import { chromium } from "@playwright/test";
import { createHash, randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { setTimeout as delay } from "node:timers/promises";

const env=process.env;
const check=(condition,label)=>{if(!condition)throw new Error(label);};
const report=(step,fields={})=>console.log(JSON.stringify({step,...fields}));
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");
const uuid=value=>typeof value==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
const identity=/^acceptance-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}@dragonzpyder\.invalid$/;
let browser,stage="configuration";
const contexts=[],ownedFiles=[];
let owner,other,secondDevice,voiceId=null,voiceClosed=false;
const caseName=env.DZ_ACCEPTANCE_CASE||"auth";
const expected=env.DZ_ACCEPTANCE_SHA||"";
const config=async()=>{
  check(env.DZ_ACCEPTANCE_ENVIRONMENT==="staging","Explicit isolated staging required");
  check(/^[a-f0-9]{40}$/.test(expected),"Exact candidate SHA required");
  check(["auth","computer","voice","frontend","workspace","adaptive","collaboration","personalization","native-mcp","personal-memory"].includes(caseName),"Unsupported acceptance case");
  const u=new URL(env.DZ_ACCEPTANCE_ORIGIN||"");
  check(u.protocol==="https:"&&!u.username&&!u.password&&u.pathname==="/"&&!u.search&&!u.hash&&/(^|[.-])staging([.-]|$)/i.test(u.hostname),"Explicit HTTPS staging origin required");
  const credentials=[["A",env.DZ_ACCEPTANCE_EMAIL_A,env.DZ_ACCEPTANCE_PASSWORD_A],["B",env.DZ_ACCEPTANCE_EMAIL_B,env.DZ_ACCEPTANCE_PASSWORD_B]];
  check(credentials.every(([,email,password])=>identity.test(email||"")&&typeof password==="string"&&password.length>=32),"Two expiring operator-test principals required");
  check(credentials[0][1]!==credentials[1][1],"Distinct principals required");
  if(caseName==="voice")check(env.DZ_ACCEPTANCE_WAV&&typeof env.DZ_ACCEPTANCE_EXPECTED_TRANSCRIPT==="string"&&env.DZ_ACCEPTANCE_EXPECTED_TRANSCRIPT.trim().length>=4,"Voice requires an operator-supplied non-sensitive WAV and expected transcript");
  if(caseName==="workspace"||caseName==="adaptive")check(uuid(env.DZ_ACCEPTANCE_CONVERSATION_ID),"Dedicated unassigned staging fixture conversation required");
  if(caseName==="adaptive")check(uuid(env.DZ_ACCEPTANCE_REQUEST_ID),"Exact completed adaptive fixture response required");
  if(caseName==="native-mcp"){
    check(/^c[a-f0-9]{30}$/.test(env.DZ_ACCEPTANCE_MCP_ACCOUNT||""),"Disposable connected account alias required");
    check(/^[A-Za-z0-9_.:-]{1,160}$/.test(env.DZ_ACCEPTANCE_MCP_READ||""),"Exact reviewed read tool required");
    check(typeof env.DZ_ACCEPTANCE_MCP_ARGUMENTS==="string"&&env.DZ_ACCEPTANCE_MCP_ARGUMENTS.length<=16000,"Explicit bounded non-sensitive fixture arguments required");
  }
  return {origin:u.origin,credentials};
};
let origin;
async function req(ctx,path,{method="GET",data,contentType="application/json",csrf=true}={}){
  check(path.startsWith("/dz/")&&!path.startsWith("//"),"Unexpected request path");
  const headers={Accept:"application/json"};
  if(method!=="GET"){
    headers.Origin=origin;headers["Content-Type"]=contentType;
    if(csrf){
      const token=(await ctx.cookies(origin)).find(x=>x.name==="__Host-dz_csrf");
      check(token?.value,"CSRF cookie unavailable");headers["X-DZ-CSRF"]=decodeURIComponent(token.value);
    }else headers["X-DZ-CSRF"]="invalid-acceptance-csrf";
  }
  return await ctx.request.fetch(origin+path,{method,headers,data,maxRedirects:0,timeout:240000});
}
async function json(res,label){check(res.ok(),label+" HTTP "+res.status());return await res.json();}
async function login([name,email,password],options={}){
  stage="browser_login_"+name;
  const ctx=await browser.newContext({acceptDownloads:true,...options});
  contexts.push(ctx);
  const page=await ctx.newPage();
  const legacy=[];
  page.on("request",request=>{
    const u=new URL(request.url());
    if(u.origin===origin&&(/^\/(?:api|mesh)\//.test(u.pathname)||u.pathname==="/companion/realtime"))legacy.push(u.pathname);
  });
  await page.goto(origin+"/login",{waitUntil:"domcontentloaded"});
  await page.locator("#login-email").fill(email);
  await page.locator("#login-password").fill(password);
  await Promise.all([page.waitForURL(u=>u.origin===origin&&u.pathname==="/app",{timeout:60000}),page.locator("#login-form button[type=submit]").click()]);
  const me=await json(await req(ctx,"/dz/identity/v1/me"),"Identity receipt");
  check(me.email===email&&me.identity_origin==="operator_test"&&typeof me.id==="string","Unexpected identity origin");
  const session=await json(await req(ctx,"/dz/v2/personal/session"),"Native session");
  check(session.authenticated===true&&session.native_chat_enabled===true,"Native session not ready");
  const sidebar=page.getByRole("button",{name:"Open sidebar",exact:true});
  if(await sidebar.isVisible())await sidebar.click();
  await page.getByRole("navigation",{name:"Main navigation"}).waitFor({state:"visible"});
  check(!legacy.length,"Native browser called a legacy route");
  report("browser_login",{principal:name,verified:true});
  return {ctx,page,me,legacy};
}
async function readFileAs(person,id,bytes){
  const res=await req(person.ctx,"/dz/v2/personal/files/"+id);
  check(res.ok(),"Owner file read failed");
  const actual=await res.body();
  check(actual.equals(bytes),"Owner file bytes differ");
  return actual;
}
async function deny(person,path){
  const response=await req(person.ctx,path);
  check(response.status()===404||response.status()===403||response.status()===401,"Cross-owner read not denied");
}
async function authCase(){
  stage="isolated_artifact_auth";
  const anonymous=await browser.newContext();contexts.push(anonymous);
  const unauth=await req(anonymous,"/dz/v2/personal/conversations");
  check(unauth.status()===401||unauth.status()===403,"Anonymous read not denied");
  const denied=await req(owner.ctx,"/dz/v2/personal/memory",{method:"POST",csrf:false,data:{id:randomUUID(),content:"acceptance invalid CSRF test",consent:true,recall_in_chat:false}});
  check(denied.status()===401||denied.status()===403,"Invalid CSRF not denied");
  const bytes=Buffer.from("DZ_ISOLATION_"+randomUUID()+"\n");
  const name="acceptance-"+randomUUID()+".txt";
  const file=await json(await req(owner.ctx,"/dz/v2/personal/files?filename="+encodeURIComponent(name),{method:"POST",data:bytes,contentType:"text/plain"}),"Artifact upload");
  check(uuid(file.id)&&file.filename===name&&file.sha256===hash(bytes)&&file.size===bytes.length,"Artifact publication mismatch");
  ownedFiles.push(file.id);
  await readFileAs(owner,file.id,bytes);
  await deny(other,"/dz/v2/personal/files/"+file.id);
  const listing=await json(await req(other.ctx,"/dz/v2/personal/files"),"Second owner file list");
  check(Array.isArray(listing.files)&&!listing.files.some(f=>f.id===file.id),"Other owner file listed");
  report("auth_isolation",{anonymous_denied:true,csrf_denied:true,owner_bytes_verified:true,other_owner_denied:true});
}
async function computerCase(cap){
  stage="live_computer";
  check(cap.computer_enabled&&cap.artifacts_enabled&&cap.agent_stream_enabled&&cap.request_ledger_enabled&&cap.automatic_tools_enabled,"Computer/ledger capabilities not ready");
  const name="acceptance-"+randomUUID()+".txt",numbers=[13,29,47,61],answer=numbers.reduce((v,x)=>v+x*x,0);
  const prompt="Use the isolated computer tools and execute Python to compute sum(x*x for x in [13,29,47,61]). Write the integer and a newline to "+name+", read it back, and publish it as a downloadable artifact. Report actual execution and fail explicitly if blocked. Do not call any other external services.";
  const posted=owner.page.waitForRequest(r=>new URL(r.url()).origin===origin&&new URL(r.url()).pathname==="/dz/v2/personal/chat/stream"&&r.method()==="POST",{timeout:30000});
  await owner.page.locator("#message-input").fill(prompt);
  await owner.page.locator("#message-input").press("Enter");
  const request=await posted,requestId=request.postDataJSON()?.request_id;
  check(uuid(requestId),"Missing durable request identity");
  let ledger;
  const end=Date.now()+240000;
  while(Date.now()<end){
    ledger=await json(await req(owner.ctx,"/dz/v2/personal/requests/"+requestId),"Computer request readback");
    if(ledger.status==="completed")break;
    check(ledger.status==="accepted","Unexpected request outcome");
    await delay(2500);
  }
  check(ledger?.status==="completed"&&ledger.response?.status==="completed"&&!ledger.response.error_code,"Computer request incomplete");
  const result=ledger.response,artifact=result.artifacts?.find(x=>x.filename===name);
  check(result.execution_receipts?.tool_names?.some(t=>typeof t==="string"&&/^computer_/.test(t)),"Computer tool receipt missing");
  check(uuid(artifact?.id)&&artifact.integrity_verified===true,"Verified artifact receipt missing");
  ownedFiles.push(artifact.id);
  const bytes=await readFileAs(owner,artifact.id,Buffer.from(String(answer)+"\n"));
  check(artifact.sha256===hash(bytes),"Computer artifact digest mismatch");
  await deny(other,"/dz/v2/personal/requests/"+requestId);
  check(uuid(result.conversation_id),"Missing committed conversation identity");
  await deny(other,"/dz/v2/personal/conversations/"+result.conversation_id+"/messages");
  await deny(other,"/dz/v2/personal/files/"+artifact.id);
  await owner.page.locator("a[download='"+name+"']").first().waitFor({state:"visible",timeout:30000});
  report("computer",{request_id:requestId,tool_receipt:true,expected_result:answer,artifact_bytes_verified:true,other_owner_denied:true,browser_artifact_visible:true});
}
async function voiceCase(cap){
  stage="live_voice";
  check(cap.openrouter_voice_enabled===true&&cap.request_ledger_enabled===true,"Canonical voice not ready");
  const wav=await readFile(env.DZ_ACCEPTANCE_WAV);
  check(wav.length>=60&&wav.length<=5*1024*1024&&wav.subarray(0,4).toString()==="RIFF"&&wav.subarray(8,12).toString()==="WAVE","Invalid bounded WAV fixture");
  voiceId=randomUUID();const eventId=randomUUID(),root="/dz/v2/personal/voice/sessions/"+voiceId;
  const grant=await json(await req(owner.ctx,"/dz/v2/personal/voice/sessions",{method:"POST",data:{session_id:voiceId,conversation_id:null,mcp_connection_ids:[]}}),"Voice admission");
  check(grant.session_id===voiceId&&grant.transport==="openrouter"&&grant.contract_version===1,"Canonical voice grant mismatch");
  await deny(other,root+"/turn/"+eventId);
  const result=await json(await req(owner.ctx,root+"/turn",{method:"POST",data:{event_id:eventId,audio:wav.toString("base64"),format:"wav"}}),"Voice turn");
  check(result.event_id===eventId&&uuid(result.conversation_id)&&typeof result.transcript==="string"&&result.transcript.toLowerCase().includes(env.DZ_ACCEPTANCE_EXPECTED_TRANSCRIPT.trim().toLowerCase())&&typeof result.message==="string"&&result.message.length>0&&!result.error_code&&Number.isInteger(result.speech_segments)&&result.speech_segments>0,"STT/agent receipt mismatch");
  const read=await json(await req(owner.ctx,root+"/turn/"+eventId),"Voice turn readback");
  check(read.event_id===eventId&&read.conversation_id===result.conversation_id&&read.message===result.message,"Voice receipt mismatch");
  const speech=await req(owner.ctx,root+"/speech/"+eventId+"/0",{method:"POST",data:{}});
  check(speech.ok()&&speech.headers()["content-type"]?.startsWith("audio/"),"TTS provider failed");
  const audio=await speech.body();
  check(audio.length>=16&&audio.length<=5*1024*1024,"Invalid TTS bytes");
  const duration=await owner.page.evaluate(async encoded=>{
    const ctx=new AudioContext();
    try{const bytes=Uint8Array.from(atob(encoded),x=>x.charCodeAt(0));const decoded=await ctx.decodeAudioData(bytes.buffer);return decoded.duration;}
    finally{await ctx.close();}
  },audio.toString("base64"));
  check(Number.isFinite(duration)&&duration>0,"Browser could not decode actual provider audio");
  const end=await json(await req(owner.ctx,root+"/end",{method:"POST"}),"Voice hangup");
  check(end.session_id===voiceId&&end.state==="closed","Voice hangup not confirmed");
  voiceClosed=true;
  report("voice",{session_id:voiceId,transcription_verified:true,committed_answer_verified:true,tts_bytes:audio.length,browser_decoded_seconds:duration,other_owner_denied:true,hangup_verified:true,physical_playback_verified:false});
}
async function frontendCase(){
  stage="returning_login";
  await owner.page.goto(origin+"/login",{waitUntil:"domcontentloaded"});
  await owner.page.waitForURL(u=>u.origin===origin&&u.pathname==="/app",{timeout:60000});
  stage="draft_reload";
  const marker="Unsent acceptance draft "+randomUUID();
  await owner.page.locator("#message-input").fill(marker);
  await owner.page.reload();
  await owner.page.waitForFunction(value=>document.querySelector("#message-input")?.value===value,marker,{timeout:30000});
  await owner.page.locator("#message-input").fill("");
  stage="appearance_revision";
  const route="/dz/v2/personal/appearance";
  const prior=await json(await req(owner.ctx,route),"Owner appearance");
  const otherPrior=await json(await req(other.ctx,route),"Other appearance");
  check(Number.isSafeInteger(prior.revision)&&prior.preferences,"Appearance snapshot invalid");
  const target=prior.preferences.accent==="#008000"?"#6096ef":"#008000";
  let changed;
  try{
    await owner.page.getByRole("button",{name:"Customize",exact:true}).click();
    const editor=owner.page.locator("#dz-appearance");
    const color=editor.locator('input[type="color"]').first();
    await color.waitFor({state:"visible"});
    await color.fill(target);
    const unsaved=await json(await req(owner.ctx,route),"Unsaved appearance readback");
    check(unsaved.revision===prior.revision,"Preview wrote account settings");
    const response=owner.page.waitForResponse(r=>new URL(r.url()).pathname===route&&r.request().method()==="PATCH",{timeout:30000});
    await editor.getByRole("button",{name:"Save appearance"}).click();
    check((await response).ok(),"Appearance save not confirmed");
    changed=await json(await req(owner.ctx,route),"Saved appearance readback");
    check(changed.revision>prior.revision&&changed.preferences.accent===target,"Appearance save mismatch");
    await owner.page.waitForFunction(value=>document.documentElement.style.getPropertyValue("--v4-pref-accent")===value,target,{timeout:30000});
    const otherAfter=await json(await req(other.ctx,route),"Other appearance readback");
    check(JSON.stringify(otherAfter)===JSON.stringify(otherPrior),"Other account appearance changed");
    report("frontend",{returning_login_verified:true,draft_reload_verified:true,preview_local_verified:true,appearance_revision_verified:true,other_owner_unchanged:true});
  }finally{
    if(changed){
      stage="appearance_cleanup";
      const restored=await json(await req(owner.ctx,route,{method:"PATCH",data:{expected_revision:changed.revision,patch:{accent:prior.preferences.accent??null}}}),"Restore appearance");
      check(restored.preferences.accent===(prior.preferences.accent??null),"Appearance cleanup mismatch");
      report("appearance_cleanup",{verified:true});
    }
  }
}
async function workspaceCase(cfg){
  stage="workspace_fixture";
  const root="/dz/v2/personal",cid=env.DZ_ACCEPTANCE_CONVERSATION_ID,pid=randomUUID(),name="Acceptance "+pid;
  const inventory=await json(await req(owner.ctx,root+"/conversations"),"Fixture inventory");
  const fixture=inventory.conversations?.find(c=>c.id===cid);
  check(fixture&&typeof fixture.title==="string"&&fixture.title.startsWith("Acceptance "), "Dedicated fixture title required");
  const projects=await json(await req(owner.ctx,root+"/projects"),"Existing projects");
  check(Array.isArray(projects.projects)&&projects.projects.every(p=>Array.isArray(p.conversations)&&!p.conversations.some(c=>c.id===cid)),"Fixture already assigned");
  const project=root+"/projects/"+pid,layout=project+"/layout";
  const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  let attempted=false;
  try{
    attempted=true;
    const made=await json(await req(owner.ctx,root+"/projects",{method:"POST",data:{id:pid,name}}),"Create test project");
    check(made.id===pid&&made.name===name,"Project receipt mismatch");
    await json(await req(owner.ctx,project+"/conversations/"+cid,{method:"PUT"}),"Assign fixture");
    secondDevice=await login(["A-mobile",...cfg.credentials[0].slice(1)],{viewport:{width:390,height:844},isMobile:true,hasTouch:true,deviceScaleFactor:2});
    check(secondDevice.me.id===owner.me.id,"Second session owner mismatch");
    const mobile=secondDevice,desktop=owner;
    stage="workspace_browser";
    for(const person of [desktop,mobile]){
      await person.page.reload({waitUntil:"domcontentloaded"});
      const sidebar=person.page.getByRole("button",{name:"Open sidebar",exact:true});
      if(await sidebar.isVisible())await sidebar.click();
      const folder=person.page.locator(".v4-sidebar-folder").filter({hasText:name});
      await folder.locator("summary").click({timeout:30000});
      await folder.getByRole("button",{name:fixture.title,exact:true}).click({timeout:30000});
      await person.page.getByRole("button",{name:"Preview research desk",exact:true}).waitFor({state:"visible",timeout:30000});
    }
    const prior=await json(await req(mobile.ctx,layout),"Mobile initial layout");
    check(prior.revision===0&&prior.layout===null,"New project initial revision mismatch");
    await desktop.page.getByRole("button",{name:"Preview research desk",exact:true}).click();
    const controls=desktop.page.getByRole("region",{name:"Workspace layout controls"});
    await controls.getByRole("button",{name:"Refresh project"}).click();
    const rebase=controls.getByRole("button",{name:"Use latest revision for this draft"});
    if(await rebase.isVisible())await rebase.click();
    const save=controls.getByRole("button",{name:"Save to this project"});
    // Wait for receipt before deciding whether a stale preview needs rebasing.
    await desktop.page.waitForFunction(()=>Array.from(document.querySelectorAll(".dz-desk-controls button")).some(b=>b.textContent==="Use latest revision for this draft"&&!b.disabled||b.textContent==="Save to this project"&&!b.disabled),null,{timeout:30000});
    if(await rebase.isVisible())await rebase.click();
    const response=desktop.page.waitForResponse(r=>new URL(r.url()).pathname===layout&&r.request().method()==="PATCH",{timeout:30000});
    await save.click();
    check((await response).ok(),"Desktop layout save failed");
    const first=await json(await req(mobile.ctx,layout),"Mobile shared layout readback");
    check(first.revision===1&&first.layout?.panels?.map(p=>p.id).join(",")==="chat,work,sources","Desktop save not visible to mobile");
    const mobileLayout={panels:[{id:"chat",size:2},{id:"files",size:3},{id:"activity",size:2}]};
    const stale=await req(mobile.ctx,layout,{method:"PATCH",data:{expected_revision:0,layout:mobileLayout,conversation_id:cid}});
    check(stale.status()===409,"Stale layout write was not rejected");
    check(same(await json(await req(desktop.ctx,layout),"Post-conflict readback"),first),"Stale write modified layout");
    await deny(other,layout);
    const denied=await req(other.ctx,layout,{method:"PATCH",data:{expected_revision:1,layout:mobileLayout,conversation_id:cid}});
    check([401,403,404].includes(denied.status()),"Cross-owner layout write not denied");
    const changed=await json(await req(mobile.ctx,layout,{method:"PATCH",data:{expected_revision:1,layout:mobileLayout,conversation_id:cid}}),"Mobile revision save");
    check(changed.revision===2&&same(changed.layout,mobileLayout)&&same(changed.previous_layout,first.layout),"Mobile revision receipt mismatch");
    await controls.getByRole("button",{name:"Refresh project"}).click();
    await desktop.page.getByRole("region",{name:"Files",exact:true}).waitFor({state:"visible",timeout:30000});
    await desktop.page.getByRole("region",{name:"Work Area",exact:true}).waitFor({state:"hidden",timeout:30000});
    check(same(await json(await req(desktop.ctx,layout),"Desktop latest layout"),changed),"Desktop revision did not converge");
    check(!secondDevice.legacy.length,"Mobile session used legacy route");
    report("workspace",{independent_same_owner_sessions:true,mobile_emulated:true,desktop_ui_save:true,mobile_api_save:true,stale_write_denied:true,other_owner_read_write_denied:true,desktop_ui_converged:true,physical_device_verified:false});
  }finally{
    if(attempted){
      stage="workspace_cleanup";
      const result=await req(owner.ctx,project,{method:"DELETE"});
      check(result.ok()||result.status()===404,"Test project cleanup failed");
      const after=await json(await req(owner.ctx,root+"/projects"),"Cleanup inventory");
      check(!after.projects.some(p=>p.id===pid||p.conversations.some(c=>c.id===cid)),"Test project cleanup not confirmed");
      report("workspace_cleanup",{verified:true});
    }
  }
}


async function adaptiveCase(cfg){
  // Only a dedicated operator-test conversation with a known completed
  // application response. No mocking, generated replacement, provider action
  // or mutation of an ordinary user's conversation.
  stage="adaptive_fixture";
  const root="/dz/v2/personal",cid=env.DZ_ACCEPTANCE_CONVERSATION_ID,rid=env.DZ_ACCEPTANCE_REQUEST_ID;
  const inventory=await json(await req(owner.ctx,root+"/conversations"),"Fixture inventory");
  const fixture=inventory.conversations?.find(c=>c.id===cid);
  check(fixture?.title?.startsWith("Acceptance "), "Dedicated fixture title required");
  const route=root+"/conversations/"+cid,layoutRoute=route+"/layout";
  const prior=await json(await req(owner.ctx,layoutRoute),"Initial conversation layout");
  check(prior.layout===null,"Adaptive fixture must start without a saved layout");
  const messages=await json(await req(owner.ctx,route+"/messages"),"Recorded fixture response");
  const records=messages.messages?.filter(r=>r.role==="assistant"&&r.widget_request_id===rid)||[];
  check(records.length===1,"Exact completed application response not available");
  const block=String(records[0].content).match(/(?:^|\n)\x60{3}dz-ui[ \t]*\n([\s\S]*?)\n\x60{3}(?:\n|$)/g);
  check(block?.length===1,"Exactly one native application block required");
  const spec=JSON.parse(block[0].replace(/^\n?\x60{3}dz-ui[ \t]*\n/,"").replace(/\n\x60{3}\n?$/,""));
  check(spec.version===7&&["workspace_application","workspace_application_auto"].includes(spec.type)&&spec.title==="Acceptance analysis","Unexpected fixture application");
  const a=spec.datasets?.[0],b=spec.datasets?.[1];
  check(spec.datasets.length===2&&a?.title==="Revenue"&&b?.title==="Expenses"&&a.kind==="numeric"&&b.kind==="numeric","Fixture datasets mismatch");
  check(JSON.stringify(a.items)===JSON.stringify([{label:"January",value:100},{label:"February",value:300}])&&JSON.stringify(b.items)===JSON.stringify([{label:"January",value:80},{label:"February",value:150}]),"Fixture sample data mismatch");
  const analysis=spec.components?.find(c=>c.view==="analysis"&&c.operation==="profit_margin"&&c.title==="Acceptance margin");
  check(analysis&&analysis.datasets?.[0]===a.id&&analysis.datasets?.[1]===b.id,"Fixture analysis binding mismatch");
  const schemas=[a,b].map(d=>JSON.stringify({version:7,type:"workspace_sheet",title:d.title,items:d.items}));
  const targets=schemas.map((raw,i)=>({request_id:rid,path:"0."+i,digest:hash(Buffer.from(raw)),schema_json:raw}));
  const endpoint=t=>route+"/widgets/"+t.request_id+"/"+t.path+"/"+t.digest;
  const original=await Promise.all(targets.map(t=>req(owner.ctx,endpoint(t)).then(r=>json(r,"Initial dataset"))));
  check(original.every(r=>r.revision===0&&r.values===null),"Use a fresh disposable adaptive fixture");
  let layoutAttempted=false,goal=null,goalRequest=null;
  try{
    stage="adaptive_browser";
    await owner.page.locator("#sidebar").getByRole("button",{name:fixture.title,exact:true}).click({timeout:30000});
    await owner.page.getByRole("region",{name:"Acceptance analysis",exact:true}).getByRole("button",{name:"Preview workspace layout",exact:true}).click({timeout:30000});
    const pane=owner.page.getByRole("region",{name:"Acceptance margin",exact:true});
    const revenue=pane.getByRole("spinbutton",{name:"January Revenue"});
    await revenue.waitFor({state:"visible",timeout:30000});
    check(await pane.getByLabel("Margin aggregate").textContent()==="42.5%","Initial margin mismatch");
    await revenue.fill("200");
    await owner.page.waitForFunction(()=>Array.from(document.querySelectorAll('output[aria-label="Margin aggregate"]')).some(n=>n.textContent==="54%"),null,{timeout:30000});
    const saved=owner.page.waitForResponse(r=>new URL(r.url()).pathname===route+"/workspace-values/batch"&&r.request().method()==="PATCH",{timeout:30000});
    await pane.getByRole("button",{name:"Save all changes",exact:true}).click();
    check((await saved).ok(),"Atomic dataset save failed");
    const receipts=await Promise.all(targets.map(t=>req(owner.ctx,endpoint(t)).then(r=>json(r,"Saved dataset"))));
    check(receipts[0].revision===1&&JSON.stringify(receipts[0].values)===JSON.stringify(["200","300"])&&receipts[1].revision===1&&JSON.stringify(receipts[1].values)===JSON.stringify(["80","150"]),"Atomic readback mismatch");
    const layoutSaved=owner.page.waitForResponse(r=>new URL(r.url()).pathname===layoutRoute&&r.request().method()==="PATCH",{timeout:30000});
    layoutAttempted=true;
    await owner.page.getByRole("button",{name:"Keep for this chat",exact:true}).click();
    check((await layoutSaved).ok(),"Conversation layout save failed");
    const canonical=await json(await req(owner.ctx,layoutRoute),"Saved conversation layout");
    check(canonical.layout?.application?.request_id===rid,"Saved layout source mismatch");
    stage="adaptive_reload";
    await owner.page.reload({waitUntil:"domcontentloaded"});
    await owner.page.locator("#sidebar").getByRole("button",{name:fixture.title,exact:true}).click({timeout:30000});
    const restoredPane=owner.page.getByRole("region",{name:"Acceptance margin",exact:true});
    await restoredPane.waitFor({state:"visible",timeout:30000});
    await owner.page.waitForFunction(()=>Array.from(document.querySelectorAll('output[aria-label="Margin aggregate"]')).some(n=>n.textContent==="54%"),null,{timeout:30000});
    check(await restoredPane.getByRole("spinbutton",{name:"January Revenue"}).inputValue()==="200","Reloaded dataset input mismatch");
    const afterReload=await Promise.all(targets.map(t=>req(owner.ctx,endpoint(t)).then(r=>json(r,"Reload dataset readback"))));
    check(afterReload.every((r,i)=>r.revision===receipts[i].revision&&JSON.stringify(r.values)===JSON.stringify(receipts[i].values)),"Reload changed the saved datasets");
    const reloadedLayout=await json(await req(owner.ctx,layoutRoute),"Reload layout readback");
    check(reloadedLayout.revision===canonical.revision&&JSON.stringify(reloadedLayout.layout)===JSON.stringify(canonical.layout),"Reload changed the saved layout");
    stage="adaptive_conflict_and_isolation";
    await deny(other,endpoint(targets[0]));await deny(other,layoutRoute);
    const rejected=await req(other.ctx,endpoint(targets[0]),{method:"PATCH",data:{expected_revision:1,values:["999","999"]}});
    check([401,403,404].includes(rejected.status()),"Cross-owner dataset mutation not denied");
    const rejectedBatch=await req(other.ctx,route+"/workspace-values/batch",{method:"PATCH",data:{datasets:targets.map((t,i)=>({...t,expected_revision:1,values:i===0?["999","999"]:["80","150"]}))}});
    check([401,403,404].includes(rejectedBatch.status()),"Cross-owner atomic dataset mutation not denied");
    const rejectedLayout=await req(other.ctx,layoutRoute,{method:"PATCH",data:{expected_revision:canonical.revision,layout:null}});
    check([401,403,404].includes(rejectedLayout.status()),"Cross-owner layout mutation not denied");
    const isolatedLayout=await json(await req(owner.ctx,layoutRoute),"Owner layout after denied writes");
    check(isolatedLayout.revision===canonical.revision&&JSON.stringify(isolatedLayout.layout)===JSON.stringify(canonical.layout),"Denied mutation changed owner layout");
    const stale=await req(owner.ctx,route+"/workspace-values/batch",{method:"PATCH",data:{datasets:[
       {...targets[0],expected_revision:1,values:["201","300"]},
       {...targets[1],expected_revision:0,values:["80","150"]}]}});
    check(stale.status()===409,"Stale batch not rejected");
    const unchanged=await Promise.all(targets.map(t=>req(owner.ctx,endpoint(t)).then(r=>json(r,"Rollback readback"))));
    check(unchanged.every((r,i)=>r.revision===receipts[i].revision&&JSON.stringify(r.values)===JSON.stringify(receipts[i].values)),"Stale or denied batch partially committed");
    stage="adaptive_second_session";
    secondDevice=await login(["A-mobile",...cfg.credentials[0].slice(1)],{viewport:{width:390,height:844},isMobile:true,hasTouch:true,deviceScaleFactor:2});
    check(secondDevice.me.id===owner.me.id,"Second session owner mismatch");
    await secondDevice.page.locator("#sidebar").getByRole("button",{name:fixture.title,exact:true}).click({timeout:30000});
    const mobile=secondDevice.page.getByRole("region",{name:"Acceptance margin",exact:true});
    await mobile.waitFor({state:"visible",timeout:30000});
    await secondDevice.page.waitForFunction(()=>Array.from(document.querySelectorAll('output[aria-label="Margin aggregate"]')).some(n=>n.textContent==="54%"),null,{timeout:30000});
    check(await secondDevice.page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Mobile workspace overflow");
    const mobileRevenue=mobile.getByRole("spinbutton",{name:"January Revenue"});
    check(await mobileRevenue.inputValue()==="200","Mobile did not restore committed worksheet input");
    const mobileLayout=await json(await req(secondDevice.ctx,layoutRoute),"Mobile layout receipt");
    check(mobileLayout.revision===canonical.revision&&JSON.stringify(mobileLayout.layout)===JSON.stringify(canonical.layout),"Mobile layout differs from canonical layout");
    // A local draft is private to the browser tab and must not appear in the
    // separately authenticated desktop session or advance the server revision.
    await mobileRevenue.fill("225");
    await secondDevice.page.reload({waitUntil:"domcontentloaded"});
    const mobileSidebar=secondDevice.page.getByRole("button",{name:"Open sidebar",exact:true});
    if(await mobileSidebar.isVisible())await mobileSidebar.click();
    await secondDevice.page.locator("#sidebar").getByRole("button",{name:fixture.title,exact:true}).click({timeout:30000});
    await mobileRevenue.waitFor({state:"visible",timeout:30000});
    await secondDevice.page.waitForFunction(()=>Array.from(document.querySelectorAll('input[aria-label="January Revenue"]')).some(n=>n.value==="225"),null,{timeout:30000});
    check(await restoredPane.getByRole("spinbutton",{name:"January Revenue"}).inputValue()==="200","Unsaved mobile draft leaked to desktop");
    const beforeMobileSave=await Promise.all(targets.map(t=>req(owner.ctx,endpoint(t)).then(r=>json(r,"Pre-mobile-save readback"))));
    check(beforeMobileSave.every((r,i)=>r.revision===receipts[i].revision&&JSON.stringify(r.values)===JSON.stringify(receipts[i].values)),"Mobile draft modified committed state");
    const mobileSaved=secondDevice.page.waitForResponse(r=>new URL(r.url()).pathname===endpoint(targets[0])&&r.request().method()==="PATCH",{timeout:30000});
    await mobile.getByRole("button",{name:"Save all changes",exact:true}).click();
    check((await mobileSaved).ok(),"Mobile explicit save failed");
    const afterMobile=await Promise.all(targets.map(t=>req(owner.ctx,endpoint(t)).then(r=>json(r,"Mobile write readback"))));
    check(afterMobile[0].revision===2&&JSON.stringify(afterMobile[0].values)===JSON.stringify(["225","300"])&&afterMobile[1].revision===1&&JSON.stringify(afterMobile[1].values)===JSON.stringify(["80","150"]),"Mobile save did not update exactly one dataset");
    await owner.page.reload({waitUntil:"domcontentloaded"});
    await owner.page.locator("#sidebar").getByRole("button",{name:fixture.title,exact:true}).click({timeout:30000});
    await owner.page.waitForFunction(()=>Array.from(document.querySelectorAll('input[aria-label="January Revenue"]')).some(n=>n.value==="225"),null,{timeout:30000});
    await deny(other,endpoint(targets[0]));await deny(other,endpoint(targets[1]));
    const anonymous=await browser.newContext();contexts.push(anonymous);
    await deny({ctx:anonymous},endpoint(targets[0]));
    await deny({ctx:anonymous},layoutRoute);
    report("adaptive_workspace",{native_model_response:true,atomic_save:true,full_browser_reload:true,reload_did_not_mutate:true,stale_rollback:true,other_owner_denied:true,other_owner_batch_and_layout_write_denied:true,anonymous_denied:true,second_session:true,tab_draft_isolation:true,mobile_draft_reload:true,mobile_to_desktop_commit:true,mobile_emulated:true,physical_device_verified:false});
    if(env.DZ_ACCEPTANCE_DURABLE==="1"){
      stage="adaptive_durable";
      // An explicitly enabled operator test submits a finite reviewed-equivalent
      // deterministic chain using the authenticated schedule API. No model/provider.
      goalRequest=randomUUID();
      const target={request_id:rid,path:targets[0].path,digest:targets[0].digest};
      const chain={steps:[{id:"read",tool:"workspace_values_get",arguments:target},
        {id:"write",tool:"workspace_values_update",arguments:{...target,values:["250","300"]},bindings:{expected_revision:{source:"read",path:["result","revision"]}}}],
        result:{source:"write",path:["result","values"]}};
      const plan={objective:"Acceptance adaptive saved dataset update",conversation_id:cid,request_id:goalRequest,start_after_minutes:1,
        phases:[{id:"update",objective:"Update acceptance dataset",tool_chain:chain,required_tool_steps:["write"]}]};
      const scheduled=await json(await req(owner.ctx,root+"/workflows",{method:"POST",data:plan}),"Schedule acceptance workflow");
      check(uuid(scheduled.goal_id),"Workflow goal identity missing");goal=scheduled.goal_id;
      await owner.page.close();await secondDevice.page.close();
      const deadline=Date.now()+240000;let status;
      while(Date.now()<deadline){
        status=await json(await req(owner.ctx,root+"/workflows/"+goal),"Workflow receipt");
        if(["completed","blocked","failed","cancelled","uncertain"].includes(status.state))break;
        await delay(5000);
      }
      check(status?.state==="completed"&&status.completed_phases===1,"Actual durable workflow not completed");
      const after=await json(await req(owner.ctx,endpoint(targets[0])),"Durable dataset readback");
      check(after.revision>1&&after.values[0]==="250","Durable update not observed");
      report("adaptive_durable",{actual_workflow_wake:true,closed_browser_pages:true,revision_readback:true});
    }else report("adaptive_durable",{executed:false,reason:"explicit_operator_opt_in_required"});
  }finally{
    stage="adaptive_cleanup";
    if(goalRequest&&!goal){
      const q=await req(owner.ctx,root+"/workflows/by-request/"+goalRequest);
      if(q.ok()){const state=await q.json();if(uuid(state.goal_id))goal=state.goal_id;}
    }
    if(goal){const q=await req(owner.ctx,root+"/workflows/"+goal+"/cancel",{method:"POST"});check(q.ok(),"Workflow cancellation request not confirmed");}
    // Restore sample values if written. Revisions cannot be reset; this is
    // a disposable fixture, not a reusable clean account.
    for(let i=0;i<targets.length;i++){
      const t=targets[i],r=await json(await req(owner.ctx,endpoint(t)),"Dataset cleanup state");
      if(r.revision>0)await json(await req(owner.ctx,endpoint(t),{method:"PATCH",data:{expected_revision:r.revision,values:(i===0?a:b).items.map(x=>String(x.value)),schema_json:t.schema_json}}),"Restore sample values");
    }
    if(layoutAttempted){
      const latest=await json(await req(owner.ctx,layoutRoute),"Layout cleanup state");
      if(latest.layout!==null){
        check(latest.layout?.application?.request_id===rid,"Unexpected layout during cleanup; no overwrite");
        await json(await req(owner.ctx,layoutRoute,{method:"PATCH",data:{expected_revision:latest.revision,layout:null}}),"Restore conversation layout");
      }
      const restored=await json(await req(owner.ctx,layoutRoute),"Layout cleanup readback");
      check(restored.layout===null,"Layout cleanup not confirmed");
    }
    report("adaptive_cleanup",{sample_values_restored:true,disposable_fixture:true});
  }
}

async function collaborationCase(cap){
  check(cap.shared_applications_enabled&&cap.extensions_enabled,"Shared data or extensions unavailable");
  const root="/dz/v2/personal",appId=randomUUID(),app=root+"/applications/"+appId;
  const extId="acceptance."+randomUUID().replaceAll("-",""),ext=root+"/extensions/"+extId;
  const data={columns:[{label:"Item",kind:"text"},{label:"Value",kind:"number"}],rows:[["Fixture","1"]]};
  const changed={...data,rows:[["Fixture","2"]]};
  const html="<p>Disposable acceptance extension</p>";
  const manifest={sdk_version:1,identifier:extId,version:"1.0.0",title:"Acceptance extension",description:"Temporary local fixture",capabilities:["shared_table_read","shared_table_stage"],html};
  let created=false,installed=false,goal=null,requestId=null;
  try{
    stage="collaboration_create";
    const start=Date.now();
    const first=await json(await req(owner.ctx,root+"/applications",{method:"POST",data:{id:appId,title:"Acceptance "+appId,data}}),"Create independent app");
    created=true;check(first.id===appId&&first.role==="owner"&&first.revision===1,"Invalid app receipt");
    await deny(other,app);
    const denied=await req(other.ctx,app,{method:"PATCH",data:{expected_revision:1,data:changed}});
    check([401,403,404].includes(denied.status()),"Cross-owner write accepted");
    stage="collaboration_grant";
    const invite=await json(await req(owner.ctx,app+"/invites",{method:"POST",data:{role:"editor"}}),"Create editor invitation");
    const joined=await json(await req(other.ctx,root+"/applications/join",{method:"POST",data:{token:invite.token,label:"Acceptance editor"}}),"Redeem invitation");
    check(joined.id===appId&&joined.role==="editor","Editor grant mismatch");
    check((await req(other.ctx,root+"/applications/join",{method:"POST",data:{token:invite.token,label:"Replay"}})).status()===404,"Invitation replay accepted");
    const edit=await json(await req(other.ctx,app,{method:"PATCH",data:{expected_revision:1,data:changed}}),"Editor write");
    check(edit.revision===2,"Editor revision mismatch");
    check((await req(owner.ctx,app,{method:"PATCH",data:{expected_revision:1,data}})).status()===409,"Stale update accepted");
    const observed=await json(await req(owner.ctx,app),"Owner readback");
    check(JSON.stringify(observed.data)===JSON.stringify(changed),"Owner did not see shared change");
    const members=await json(await req(owner.ctx,app+"/members"),"Member inventory");
    const member=members.members.find(m=>m.label==="Acceptance editor");
    check(member?.principal_id,"Member identity missing");
    await json(await req(owner.ctx,app+"/members/"+encodeURIComponent(member.principal_id),{method:"DELETE"}),"Revoke editor");
    await deny(other,app);
    check([401,403,404].includes((await req(other.ctx,app,{method:"PATCH",data:{expected_revision:2,data}})).status()),"Revoked writer retained access");
    report("collaboration",{owner_isolation:true,editor_write:true,stale_rejected:true,invitation_replay_rejected:true,revocation:true,elapsed_ms:Date.now()-start});
    stage="extension_lifecycle";
    const saved=await json(await req(owner.ctx,root+"/extensions",{method:"POST",data:{manifest,expected_revision:0,expected_sha256:hash(Buffer.from(html))}}),"Install extension");
    installed=true;check(saved.enabled===false,"Extension installed enabled");
    check((await req(owner.ctx,ext)).status()===409,"Disabled code was served");
    const enabled=await json(await req(owner.ctx,ext,{method:"PATCH",data:{expected_revision:saved.revision,enabled:true}}),"Enable extension");
    await deny(other,ext);
    const read=await json(await req(owner.ctx,ext+"/read",{method:"POST",data:{extension_revision:enabled.revision,app_id:appId}}),"Bound app read");
    check(read.revision===2,"Extension readback mismatch");
    const applied=await json(await req(owner.ctx,ext+"/apply",{method:"POST",data:{extension_revision:enabled.revision,app_id:appId,expected_revision:2,data}}),"Reviewed host write");
    check(applied.revision===3&&JSON.stringify(applied.data)===JSON.stringify(data),"Extension write mismatch");
    const disabled=await json(await req(owner.ctx,ext,{method:"PATCH",data:{expected_revision:enabled.revision,enabled:false}}),"Disable extension");
    check((await req(owner.ctx,ext+"/read",{method:"POST",data:{extension_revision:enabled.revision,app_id:appId}})).status()===409,"Disabled capability still accessible");
    check(disabled.enabled===false,"Disable not confirmed");
    report("extension_lifecycle",{disabled_by_default:true,owner_isolation:true,verified_readback:true,revoked_revision:true});
    stage="collaboration_performance";
    const samples=[];
    for(let i=0;i<10;i++){const t=Date.now();await json(await req(owner.ctx,app),"Application latency read");samples.push(Date.now()-t);}
    samples.sort((a,b)=>a-b);
    const p95=samples[Math.ceil(samples.length*.95)-1],budget=Number(env.DZ_ACCEPTANCE_READ_P95_MS||3000);
    check(Number.isFinite(budget)&&budget>0&&p95<=budget,"Staging app read latency budget exceeded");
    report("collaboration_performance",{samples:samples.length,p95_ms:p95,budget_ms:budget});
    if(env.DZ_ACCEPTANCE_DURABLE==="1"){
      stage="collaboration_durable";
      const cid=env.DZ_ACCEPTANCE_CONVERSATION_ID;
      check(uuid(cid),"Dedicated fixture conversation required for durable test");
      requestId=randomUUID();
      const chain={steps:[{id:"read",tool:"shared_application_get",arguments:{app_id:appId}},
        {id:"write",tool:"shared_application_update",arguments:{app_id:appId,data:changed},bindings:{expected_revision:{source:"read",path:["result","revision"]}}}],
        result:{source:"write",path:["result","data"]}};
      // An optional operator-provided disposable read-only provider fixture
      // verifies the actual connector → deterministic projection → shared app path.
      let expectedData=changed,connectionIds=[],required=["write"];
      if(env.DZ_ACCEPTANCE_MCP_FIXTURE){
        const fixture=JSON.parse(env.DZ_ACCEPTANCE_MCP_FIXTURE);
        check(/^c[a-f0-9]{30}$/.test(fixture.provider_id||"")&&typeof fixture.tool_name==="string"&&fixture.tool_name.length<=100,"Exact staging MCP alias and tool required");
        check(fixture.arguments&&typeof fixture.arguments==="object"&&!Array.isArray(fixture.arguments)&&Array.isArray(fixture.records_path)&&fixture.records_path.length<=8&&fixture.records_path.every(x=>typeof x==="string"||Number.isInteger(x))&&Array.isArray(fixture.columns)&&fixture.expected_table,"Invalid staged read fixture");
        const target={provider_id:fixture.provider_id,tool_name:fixture.tool_name};
        connectionIds=[fixture.provider_id];expectedData=fixture.expected_table;
        check(JSON.stringify(expectedData)!==JSON.stringify(data),"MCP fixture must change the disposable table");
        chain.steps.splice(1,0,
          {id:"describe",tool:"describe_tool",arguments:target},
          {id:"mcp_read",tool:"invoke_tool",arguments:{...target,arguments:fixture.arguments},bindings:{schema_sha256:{source:"describe",path:["result","schema_sha256"]}}},
          {id:"project",tool:"workflow_table",arguments:{columns:fixture.columns},bindings:{records:{source:"mcp_read",path:["result","result",...fixture.records_path]}}});
        const write=chain.steps.at(-1);delete write.arguments.data;
        write.bindings.data={source:"project",path:["result","data"]};
        required=["mcp_read","write"];
      }
      const plan={objective:"Disposable shared application acceptance",conversation_id:cid,request_id:requestId,start_after_minutes:1,mcp_connection_ids:connectionIds,phases:[{id:"update",objective:"Update disposable shared table",tool_chain:chain,required_tool_steps:required}]};
      const scheduled=await json(await req(owner.ctx,root+"/workflows",{method:"POST",data:plan}),"Schedule shared application workflow");
      check(uuid(scheduled.goal_id),"Missing goal");goal=scheduled.goal_id;
      await owner.page.close();await other.page.close();
      const deadline=Date.now()+240000;let status;
      while(Date.now()<deadline){status=await json(await req(owner.ctx,root+"/workflows/"+goal),"Workflow state");if(["completed","blocked","failed","cancelled","uncertain"].includes(status.state))break;await delay(5000);}
      check(status?.state==="completed"&&status.completed_phases===1,"Actual shared app workflow did not complete");
      const latest=await json(await req(owner.ctx,app),"Durable app readback");
      check(latest.revision===4&&JSON.stringify(latest.data)===JSON.stringify(expectedData),"Durable app mutation mismatch");
      report("collaboration_durable",{actual_workflow_wake:true,browser_pages_closed:true,revision_readback:true,live_mcp_read:connectionIds.length===1});
    }else report("collaboration_durable",{executed:false,reason:"explicit_operator_opt_in_required"});
  }finally{
    if(requestId&&!goal){const q=await req(owner.ctx,root+"/workflows/by-request/"+requestId);if(q.ok()){const row=await q.json();if(uuid(row.goal_id))goal=row.goal_id;}}
    if(goal)await req(owner.ctx,root+"/workflows/"+goal+"/cancel",{method:"POST"});
    if(installed){const list=await json(await req(owner.ctx,root+"/extensions"),"Extension cleanup inventory");const item=list.extensions.find(x=>x.manifest.identifier===extId);if(item)await json(await req(owner.ctx,ext+"?expected_revision="+item.revision,{method:"DELETE"}),"Delete acceptance extension");}
    if(created){const latest=await json(await req(owner.ctx,app),"App cleanup revision");await json(await req(owner.ctx,app+"?expected_revision="+latest.revision,{method:"DELETE"}),"Delete acceptance app");}
    report("collaboration_cleanup",{temporary_objects_removed:true});
  }
}

// Real owner-scoped preference persistence in two isolated browser contexts.
// Only disposable operator identities may reach this case; never overwrite an
// existing personal profile or retry an ambiguous mutation.
async function personalizationCase(cfg){
  stage="personalization_baseline";
  const route="/dz/v2/personal/appearance";
  const read=async person=>json(await req(person.ctx,route),"Account preference readback");
  const canonical=value=>Array.isArray(value)?value.map(canonical):value&&typeof value==="object"?Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])])):value;
  const equal=(a,b)=>JSON.stringify(canonical(a))===JSON.stringify(canonical(b));
  const prior=await read(owner),otherPrior=await read(other);
  check(Number.isSafeInteger(prior.revision)&&equal(prior.preferences.taskWorkspaceProfiles,{}),"Clean disposable profile required");
  check(equal(otherPrior.preferences.taskWorkspaceProfiles,{}),"Clean second disposable profile required");
  check(prior.preferences.locale==="en","English acceptance fixture required");
  const analysis={panels:[{id:"chat",size:1},{id:"work",size:4},{id:"files",size:1}]};
  const spatial={panels:[{id:"chat",size:1},{id:"files",size:4}]};
  const profiles={analysis,spatial},patch={taskWorkspaceProfiles:profiles};
  let mutationAttempted=false,committed=null;
  const assertOther=async()=>check(equal(await read(other),otherPrior),"Other owner preferences changed");
  try{
    stage="personalization_security";
    const anonymous=await browser.newContext();contexts.push(anonymous);
    await deny({ctx:anonymous},route);
    const badCsrf=await req(owner.ctx,route,{method:"PATCH",csrf:false,data:{expected_revision:prior.revision,patch}});
    check([401,403].includes(badCsrf.status()),"Invalid CSRF accepted");
    const forbidden=await req(owner.ctx,route,{method:"PATCH",data:{expected_revision:prior.revision,patch:{taskWorkspaceProfiles:{analysis:{...analysis,application:{request_id:randomUUID(),widget_index:0}}}}}});
    check(forbidden.status()===422,"Response-bound account template not rejected");
    check(equal(await read(owner),prior),"Rejected write modified preferences");
    await assertOther();
    stage="personalization_commit";
    mutationAttempted=true;
    committed=await json(await req(owner.ctx,route,{method:"PATCH",data:{expected_revision:prior.revision,patch}}),"Save task profiles");
    check(committed.revision===prior.revision+1&&equal(committed.preferences.taskWorkspaceProfiles,profiles),"Exact profile successor not confirmed");
    check(equal(await read(owner),committed),"Owner readback differs");
    await assertOther();
    stage="personalization_second_session";
    secondDevice=await login(cfg.credentials[0],{viewport:{width:390,height:844},isMobile:true,hasTouch:true});
    check(secondDevice.me.id===owner.me.id&&equal(await read(secondDevice),committed),"Mobile independent session did not restore preferences");
    const nextProfiles={analysis:{...analysis,panels:[...analysis.panels,{id:"activity",size:1}]},spatial};
    const stale=await req(secondDevice.ctx,route,{method:"PATCH",data:{expected_revision:prior.revision,patch:{taskWorkspaceProfiles:nextProfiles}}});
    check(stale.status()===409&&equal(await read(owner),committed),"Stale mobile write changed saved preferences");
    const current=await json(await req(secondDevice.ctx,route,{method:"PATCH",data:{expected_revision:committed.revision,patch:{taskWorkspaceProfiles:nextProfiles}}}),"Mobile task preference save");
    check(current.revision===committed.revision+1&&equal(current.preferences.taskWorkspaceProfiles,nextProfiles),"Mobile profile successor not confirmed");
    committed=current;
    await owner.page.reload({waitUntil:"domcontentloaded"});
    check(equal(await read(owner),committed),"Desktop reload did not see mobile preferences");
    await assertOther();
    const removal=await json(await req(secondDevice.ctx,route,{method:"PATCH",data:{expected_revision:committed.revision,patch:{taskWorkspaceProfiles:{analysis:nextProfiles.analysis}}}}),"Remove one task profile");
    check(removal.revision===committed.revision+1&&equal(removal.preferences.taskWorkspaceProfiles,{analysis:nextProfiles.analysis}),"Selective removal failed");
    committed=removal;
    check(equal(await read(owner),committed),"Selective removal readback failed");
    await assertOther();
    report("personalization",{owner_isolation:true,anonymous_denied:true,invalid_csrf_denied:true,response_binding_denied:true,stale_write_denied:true,independent_mobile_session:true,desktop_reload_readback:true,selective_removal:true,physical_device_verified:false,rendered_task_layout_verified:false});
  }finally{
    if(mutationAttempted){
      stage="personalization_cleanup";
      const latest=await read(owner);
      if(equal(latest.preferences.taskWorkspaceProfiles,prior.preferences.taskWorkspaceProfiles))report("personalization_cleanup",{verified:true});
      else{
        check(committed&&equal(latest,committed),"Unconfirmed or concurrent profile mutation; manual fixture cleanup required");
        const restored=await json(await req(owner.ctx,route,{method:"PATCH",data:{expected_revision:latest.revision,patch:{taskWorkspaceProfiles:prior.preferences.taskWorkspaceProfiles}}}),"Restore task profiles");
        check(restored.revision===latest.revision+1&&equal(restored.preferences,prior.preferences),"Profile cleanup mismatch");
        check(equal(await read(owner),restored),"Profile cleanup readback mismatch");
        report("personalization_cleanup",{verified:true});
      }
    }
  }
}
async function nativeMcpCase(){
  stage="native_mcp_owner_and_schema";
  const alias=env.DZ_ACCEPTANCE_MCP_ACCOUNT,tool=env.DZ_ACCEPTANCE_MCP_READ;
  const args=JSON.parse(env.DZ_ACCEPTANCE_MCP_ARGUMENTS);
  check(args&&typeof args==="object"&&!Array.isArray(args),"Fixture arguments must be an object");
  const base="/dz/internal/mcp/connections/"+alias+"/native-tools";
  const inventory=await json(await req(owner.ctx,base),"Native tool inventory");
  check(inventory.tools.some(t=>t.tool_name===tool&&t.permission==="read"),"Exact reviewed read unavailable");
  await deny(other,base);
  const anonymous=await browser.newContext();contexts.push(anonymous);await deny({ctx:anonymous},base);
  const describe=await json(await req(owner.ctx,base+"/describe",{method:"POST",data:{tool_name:tool}}),"Native live schema");
  check(describe.account_id===alias&&describe.tool_name===tool&&describe.permission==="read"&&/^[a-f0-9]{64}$/.test(describe.schema_sha256),"Exact live schema receipt unavailable");
  const payload={tool_name:tool,permission:"read",schema_sha256:describe.schema_sha256,arguments:args};
  const bad=await req(owner.ctx,base+"/submit",{method:"POST",csrf:false,data:payload});
  check([401,403].includes(bad.status()),"Invalid CSRF not denied");
  const cross=await req(other.ctx,base+"/submit",{method:"POST",data:payload});
  check([401,403,404].includes(cross.status()),"Cross-owner tool not denied");
  const stale=await req(owner.ctx,base+"/submit",{method:"POST",data:{...payload,schema_sha256:"0".repeat(64)}});
  check(stale.status()===409,"Stale schema was not rejected");
  stage="native_mcp_actual_provider_read";
  const started=performance.now(),result=await json(await req(owner.ctx,base+"/submit",{method:"POST",data:payload}),"Actual provider read");
  const receipt=result.receipt;
  check(result.kind==="read"&&receipt?.status==="completed"&&receipt.provider_id===alias&&receipt.capability_id===tool&&receipt.schema_sha256===describe.schema_sha256&&/^[a-f0-9]{64}$/.test(receipt.result_sha256),"Actual provider read receipt mismatch");
  report("native_mcp",{read_receipt_verified:true,owner_isolation:true,invalid_csrf_denied:true,stale_schema_denied:true,elapsed_ms:Math.round(performance.now()-started),result_truncated:result.result_truncated,mutation_executed:false,rendered_interface_verified:false});
}
async function personalMemoryCase(cfg){
  stage="personal_memory_clean_fixtures";
  const base="/dz/v2/personal/memory";
  const settings=async person=>json(await req(person.ctx,base+"/settings"),"Memory settings");
  const list=async person=>(await json(await req(person.ctx,base),"Memory list")).memories;
  const profile=async person=>(await json(await req(person.ctx,base+"/profile"),"Memory profile")).preferences;
  const prior=await settings(owner),priorOther=await settings(other);
  check((await list(owner)).length===0&&(await list(other)).length===0,"Clean disposable memory fixtures required");
  check(prior.recall_enabled===true&&prior.suggestions_enabled===false&&prior.history_enabled===false,"Default owner memory settings required");
  check(priorOther.recall_enabled===true&&priorOther.suggestions_enabled===false&&priorOther.history_enabled===false,"Default second-owner memory settings required");
  const ownerId=randomUUID(),otherId=randomUUID(),a="I prefer concise answers.",b="I prefer detailed answers.";
  let current=prior,attempted=false;
  const saveSettings=async(before,values)=>{
    const r=await json(await req(owner.ctx,base+"/settings",{method:"PATCH",data:{expected_revision:before.revision,...values}}),"Memory settings save");
    check(r.revision===before.revision+1&&r.recall_enabled===values.recall_enabled&&r.suggestions_enabled===values.suggestions_enabled&&r.history_enabled===values.history_enabled,"Memory settings successor mismatch");
    return r;
  };
  try{
    stage="personal_memory_consent";
    const noConsent=await json(await req(owner.ctx,base+"/suggest",{method:"POST",data:{content:a}}),"Opt-out suggestion");
    check(noConsent.candidate===null&&(await list(owner)).length===0,"Opted-out suggestion created data");
    const invalid=await req(owner.ctx,base+"/settings",{method:"PATCH",csrf:false,data:{expected_revision:prior.revision,recall_enabled:true,suggestions_enabled:true,history_enabled:true}});
    check([401,403].includes(invalid.status()),"Invalid memory CSRF accepted");
    attempted=true;
    current=await saveSettings(prior,{recall_enabled:true,suggestions_enabled:true,history_enabled:true});
    const proposal=await json(await req(owner.ctx,base+"/suggest",{method:"POST",data:{content:a}}),"Memory proposal");
    check(proposal.candidate?.content===a&&proposal.settings_revision===current.revision&&proposal.candidate.requires_confirmation===true,"Reviewed proposal unavailable");
    check((await list(owner)).length===0,"Proposal unexpectedly saved a memory");
    const confirmation={id:ownerId,expected_revision:current.revision,content:a,recall_in_chat:true,consent:true};
    const saved=(await json(await req(owner.ctx,base+"/confirm-preference",{method:"POST",data:confirmation}),"Confirmed preference")).memory;
    check(saved.id===ownerId&&saved.content===a&&/^[a-f0-9]{64}$/.test(saved.sha256),"Confirmed owner memory mismatch");
    const repeat=await json(await req(owner.ctx,base+"/confirm-preference",{method:"POST",data:confirmation}),"Memory deduplication");
    check(repeat.already_saved===true&&(await list(owner)).length===1,"Duplicate confirmation added memory");
    await json(await req(other.ctx,base,{method:"POST",data:{id:otherId,content:b,recall_in_chat:true,consent:true}}),"Second owner preference");
    check((await profile(owner)).answer_detail?.value==="concise"&&(await profile(other)).answer_detail?.value==="detailed","Two-user preference separation failed");
    stage="personal_memory_second_device";
    secondDevice=await login(cfg.credentials[0],{viewport:{width:390,height:844},isMobile:true,hasTouch:true});
    check(secondDevice.me.id===owner.me.id&&(await list(secondDevice)).some(m=>m.id===ownerId&&m.sha256===saved.sha256),"Independent mobile session did not restore memory");
    const edit={expected_sha256:saved.sha256,content:b,recall_in_chat:true,consent:true};
    const denied=await req(other.ctx,base+"/"+ownerId,{method:"PATCH",data:edit});
    check([401,403,404].includes(denied.status()),"Cross-owner memory correction accepted");
    const changed=await json(await req(secondDevice.ctx,base+"/"+ownerId,{method:"PATCH",data:edit}),"Mobile memory correction");
    check(changed.id===ownerId&&changed.content===b&&changed.sha256!==saved.sha256,"Memory correction receipt mismatch");
    check((await list(owner)).some(m=>m.id===ownerId&&m.sha256===changed.sha256)&&(await profile(owner)).answer_detail?.value==="detailed","Correction not reflected in desktop profile");
    const stale=await req(owner.ctx,base+"/"+ownerId,{method:"PATCH",data:edit});check(stale.status()===409,"Stale correction accepted");
    stage="personal_memory_pause";
    current=await saveSettings(current,{recall_enabled:false,suggestions_enabled:false,history_enabled:false});
    check(Object.keys(await profile(owner)).length===0&&(await list(owner)).length===1,"Recall pause did not suppress profile or removed memory");
    check((await profile(other)).answer_detail?.value==="detailed","Other owner affected");
    report("personal_memory",{two_distinct_profiles:true,explicit_confirmation:true,duplicate_suppressed:true,mobile_session_readback:true,stale_write_denied:true,owner_isolation:true,recall_pause:true,physical_device_verified:false,model_response_tailoring_verified:false,history_tool_live_verified:false});
  }finally{
    stage="personal_memory_cleanup";
    for(const [person,id] of [[owner,ownerId],[other,otherId]]){
      const items=await list(person);
      if(items.some(m=>m.id===id)){
        await json(await req(person.ctx,base+"/"+id,{method:"DELETE"}),"Memory fixture removal");
        check(!(await list(person)).some(m=>m.id===id),"Memory fixture removal unconfirmed");
      }
    }
    if(attempted){
      const actual=await settings(owner);
      const same=(x,y)=>x.revision===y.revision&&x.recall_enabled===y.recall_enabled&&x.suggestions_enabled===y.suggestions_enabled&&x.history_enabled===y.history_enabled;
      if(!same(actual,prior)){
        check(same(actual,current),"Unconfirmed concurrent settings mutation; manual fixture cleanup required");
        if(actual.recall_enabled!==prior.recall_enabled||actual.suggestions_enabled!==prior.suggestions_enabled||actual.history_enabled!==prior.history_enabled)
          await saveSettings(actual,{recall_enabled:prior.recall_enabled,suggestions_enabled:prior.suggestions_enabled,history_enabled:prior.history_enabled});
      }
    }
    check((await list(owner)).length===0&&(await list(other)).length===0,"Unexpected residual fixture memory");
    report("personal_memory_cleanup",{verified:true});
  }
}
async function main(){
  const cfg=await config();origin=cfg.origin;
  stage="release_attestation";
  const fetchStatus=async path=>{
    const r=await fetch(origin+path,{redirect:"error",signal:AbortSignal.timeout(15000)});
    check(r.ok,"Staging status unavailable");return r.json();
  };
  const web=await fetchStatus("/dz/status");
  check(web.web_cutover_enabled===true&&web.staging_release?.environment==="staging"&&web.staging_release.commit_sha===expected&&web.staging_release.private_api_route===true,"Staging Web release or private API route mismatch");
  const cap=await fetchStatus("/dz/v2/personal/status");
  check(cap.staging_release?.environment==="staging"&&cap.staging_release.commit_sha===expected&&cap.native_chat_enabled===true,"Staging API release mismatch");
  report("release",{commit_sha:expected,web_and_api_match:true,case:caseName});
  browser=await chromium.launch({headless:true});
  owner=await login(cfg.credentials[0]);other=await login(cfg.credentials[1]);
  check(owner.me.id!==other.me.id,"Principals not distinct");
  await authCase();
  if(caseName==="computer")await computerCase(cap);
  if(caseName==="voice")await voiceCase(cap);
  if(caseName==="frontend")await frontendCase();
  if(caseName==="workspace")await workspaceCase(cfg);
  if(caseName==="adaptive")await adaptiveCase(cfg);
  if(caseName==="collaboration")await collaborationCase(cap);
  if(caseName==="personalization")await personalizationCase(cfg);
  if(caseName==="native-mcp")await nativeMcpCase();
  if(caseName==="personal-memory")await personalMemoryCase(cfg);
  check(!owner.legacy.length&&!other.legacy.length&&(!secondDevice||!secondDevice.legacy.length),"Legacy route used during live acceptance");
  report("acceptance",{case:caseName,passed:true});
}
try{await main();}
catch(e){report("acceptance",{case:caseName,passed:false,stage,error_type:e?.name||"Error"});process.exitCode=1;}
finally{
  if(owner){
    if(voiceId&&!voiceClosed){try{const r=await req(owner.ctx,"/dz/v2/personal/voice/sessions/"+voiceId+"/end",{method:"POST"});report("voice_cleanup",{status:r.status()});}catch{report("voice_cleanup",{unconfirmed:true});}}
    for(const id of ownedFiles){try{const r=await req(owner.ctx,"/dz/v2/personal/files/"+id,{method:"DELETE"});report("artifact_cleanup",{status:r.status()});if(!r.ok())process.exitCode=1;}catch{report("artifact_cleanup",{unconfirmed:true});process.exitCode=1;}}
  }
  for(const person of [owner,other,secondDevice].filter(Boolean)){try{const r=await req(person.ctx,"/dz/identity/v1/logout",{method:"POST",data:{}});report("logout",{status:r.status()});if(!r.ok())process.exitCode=1;}catch{report("logout",{unconfirmed:true});process.exitCode=1;}}
  for(const ctx of contexts)await ctx.close().catch(()=>{});
  await browser?.close();
}
