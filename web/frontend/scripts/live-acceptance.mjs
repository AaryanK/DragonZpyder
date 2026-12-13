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
  check(["auth","computer","voice","frontend","workspace"].includes(caseName),"Unsupported acceptance case");
  const u=new URL(env.DZ_ACCEPTANCE_ORIGIN||"");
  check(u.protocol==="https:"&&!u.username&&!u.password&&u.pathname==="/"&&!u.search&&!u.hash&&/(^|[.-])staging([.-]|$)/i.test(u.hostname),"Explicit HTTPS staging origin required");
  const credentials=[["A",env.DZ_ACCEPTANCE_EMAIL_A,env.DZ_ACCEPTANCE_PASSWORD_A],["B",env.DZ_ACCEPTANCE_EMAIL_B,env.DZ_ACCEPTANCE_PASSWORD_B]];
  check(credentials.every(([,email,password])=>identity.test(email||"")&&typeof password==="string"&&password.length>=32),"Two expiring operator-test principals required");
  check(credentials[0][1]!==credentials[1][1],"Distinct principals required");
  if(caseName==="voice")check(env.DZ_ACCEPTANCE_WAV&&typeof env.DZ_ACCEPTANCE_EXPECTED_TRANSCRIPT==="string"&&env.DZ_ACCEPTANCE_EXPECTED_TRANSCRIPT.trim().length>=4,"Voice requires an operator-supplied non-sensitive WAV and expected transcript");
  if(caseName==="workspace")check(uuid(env.DZ_ACCEPTANCE_CONVERSATION_ID),"Dedicated unassigned staging fixture conversation required");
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
  check(!owner.legacy.length&&!other.legacy.length,"Legacy route used during live acceptance");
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
