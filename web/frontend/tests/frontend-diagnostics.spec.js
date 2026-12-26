import {test,expect} from "@playwright/test";
const id="11111111-1111-4111-8111-111111111111",requestId="22222222-2222-4222-8222-222222222222";
const available=rows=>({state:"available",rows,truncated:false});
async function setup(page,consent){
 const sessions=[],batches=[];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"fixture-csrf",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/**",async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith("/frontend-diagnostics/consent")){
   if(route.request().method()==="PUT"){
    const body=route.request().postDataJSON();(consent.writes??=[]).push(body);
    if(body.enabled&&consent.available===false)return route.fulfill({status:404,json:{detail:"Unavailable"}});
    consent.enabled=body.enabled;
   }
   if(consent.fail)return route.fulfill({status:503,json:{detail:"Unavailable"}});
   if(consent.malformed)return route.fulfill({json:{available:"true",enabled:"true"}});
   return route.fulfill({json:{available:consent.available!==false,enabled:consent.enabled}});
  }
  if(path.endsWith("/frontend-diagnostics/session")){
   const session="11111111-1111-4111-8111-"+String(sessions.length+1).padStart(12,"0");sessions.push(session);
   return route.fulfill({json:{session_id:session,expires_after_seconds:86400,max_events:240}});
  }
  if(path.endsWith("/frontend-diagnostics/events")){batches.push(route.request().postDataJSON());return route.fulfill({json:{accepted:16,received:16,limit_reached:false}});}
  if(path==="/dz/status")return route.fulfill({json:{web_cutover_enabled:true}});
  if(path==="/dz/v2/personal/status")return route.fulfill({json:{frontend_diagnostics_enabled:true,request_ledger_enabled:false}});
  if(path==="/dz/v2/personal/session")return route.fulfill({json:{authenticated:true,native_chat_enabled:true}});
  if(path==="/dz/identity/v1/me")return route.fulfill({json:{id,display_name:"FIXTURE PRIVATE NAME"}});
  if(path==="/dz/v2/personal/conversations")return route.fulfill({json:{conversations:[]}});
  if(path==="/dz/v2/personal/projects")return route.fulfill({json:{projects:[]}});
  if(path==="/dz/v2/personal/workflows")return route.fulfill({status:503,json:{detail:"PRIVATE database failure text"}});
  if(path==="/dz/v2/personal/goals")return route.fulfill({json:{goals:[]}});
  if(path==="/dz/v2/personal/chat")return route.fulfill({status:422,json:{detail:"PRIVATE bad request"}});
  return route.fulfill({json:{approvals:[],connections:[],providers:[]}});
 });
 return {sessions,batches};
}
test("consent enables bounded render/navigation/error observations and reload creates new session",async({page})=>{
 const {sessions,batches}=await setup(page,{enabled:true});
 await page.goto("/app");
 await expect.poll(()=>sessions.length).toBe(1);
 await expect.poll(()=>batches.flatMap(b=>b.events).some(e=>e.stage==="render")).toBe(true);
 const more=page.locator(".v4-more-tools");
 if(await more.getAttribute("aria-expanded")!=="true")await more.click();
 await page.getByRole("button",{name:"Activity",exact:true}).click();
 await expect.poll(()=>batches.flatMap(b=>b.events).some(e=>e.stage==="navigation"&&e.surface==="activity")).toBe(true);
 await expect.poll(()=>batches.flatMap(b=>b.events).some(e=>e.stage==="http"&&e.endpoint==="workflows"&&e.status_code===503&&e.outcome==="failed")).toBe(true);
 await page.evaluate(()=>window.dispatchEvent(new ErrorEvent("error",{message:"PRIVATE error and URL",filename:"https://secret.invalid/"})));
 await expect.poll(()=>batches.flatMap(b=>b.events).some(e=>e.stage==="runtime_error"&&e.category==="javascript_error")).toBe(true);
 await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent("pagehide")));
 await expect.poll(()=>batches.flatMap(b=>b.events).some(e=>e.stage==="pagehide")).toBe(true);
 const rows=batches.flatMap(b=>b.events);
 expect(rows.every(e=>Number.isInteger(e.ordinal)&&Number.isInteger(e.elapsed_ms))).toBe(true);
 expect(batches.every(b=>b.events.length<=16)).toBe(true);
 expect(JSON.stringify(batches)).not.toMatch(/PRIVATE|secret\.invalid|fixture-csrf|FIXTURE PRIVATE NAME/);
 expect(new Set(rows.map(e=>e.ordinal)).size).toBe(rows.length);
 await page.reload();
 await expect.poll(()=>sessions.length).toBe(2);
 expect(sessions[0]).not.toBe(sessions[1]);
});
test("declined consent never opens or submits a diagnostic session",async({page})=>{
 const {sessions,batches}=await setup(page,{enabled:false});
 const checked=page.waitForResponse(r=>r.url().includes("/frontend-diagnostics/consent"));
 await page.goto("/app");
 await checked;
 await page.evaluate(()=>window.dispatchEvent(new ErrorEvent("error",{message:"PRIVATE error"})));
 await page.waitForTimeout(2200);
 expect(sessions).toHaveLength(0);expect(batches).toHaveLength(0);
});

for(const width of [1440,390]){
 test("Settings privacy consent remains accessible and explicit at "+width,async({page},testInfo)=>{
  const consent={enabled:false,available:true,writes:[]};
  const {sessions,batches}=await setup(page,consent);
  await page.setViewportSize({width,height:width===390?844:960});
  await page.goto("/account");
  const checkbox=page.getByRole("checkbox",{name:"Share browser diagnostics"});
  await expect(checkbox).toBeVisible();
  await expect(checkbox).not.toBeChecked();
  await expect(page.getByText(/No messages, typing, full URLs, screenshots or error text/)).toBeVisible();
  expect(consent.writes).toEqual([]);expect(sessions).toHaveLength(0);expect(batches).toHaveLength(0);
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await checkbox.scrollIntoViewIfNeeded();
  await page.screenshot({path:testInfo.outputPath("diagnostics-consent-"+width+".png"),animations:"disabled"});
  await checkbox.click();
  await expect(checkbox).toBeChecked();
  await expect(page.getByText("Enabled. The next workspace load can send diagnostic observations.")).toBeVisible();
  expect(consent.writes).toEqual([{enabled:true}]);
  await checkbox.click();
  await expect(checkbox).not.toBeChecked();
  await expect(page.getByText("Disabled. Stored browser diagnostic sessions were removed.")).toBeVisible();
  expect(consent.writes).toEqual([{enabled:true},{enabled:false}]);
 });
}
test("Disabled platform shows compact status, but revocation remains available to an opted-in user",async({page})=>{
 const consent={enabled:true,available:false,writes:[]};
 const {sessions,batches}=await setup(page,consent);
 await page.goto("/account");
 const checkbox=page.getByRole("checkbox",{name:"Share browser diagnostics"});
 await expect(checkbox).toBeChecked();
 await expect(page.getByText(/You can still withdraw consent and remove stored sessions/)).toBeVisible();
 expect(sessions).toHaveLength(0);expect(batches).toHaveLength(0);expect(consent.writes).toEqual([]);
 await checkbox.click();
 await expect(page.getByLabel("Browser diagnostics availability")).toContainText("Diagnostics N/A");
 await expect(page.getByLabel("Browser diagnostics availability")).toHaveAttribute("title","Diagnostics unavailable");
 await expect(page.getByText("Disabled. Stored browser diagnostic sessions were removed.")).toBeVisible();
 await expect(checkbox).toHaveCount(0);
 expect(consent.writes).toEqual([{enabled:false}]);
 expect(sessions).toHaveLength(0);
});
for(const mode of ["unavailable","malformed"]){
 test("Unconfirmed diagnostics "+mode+" cannot open a consent session or request a write",async({page})=>{
 const consent={enabled:false,available:false,fail:mode==="unavailable",malformed:mode==="malformed",writes:[]};
 const {sessions,batches}=await setup(page,consent);
 await page.goto("/account");
 await expect(page.getByLabel("Browser diagnostics availability")).toContainText("Diagnostics N/A");
 await expect(page.getByLabel("Browser diagnostics availability")).toHaveAttribute("title","Diagnostics unavailable");
 await expect(page.getByRole("link",{name:"Privacy notice",exact:true})).toBeVisible();
 await expect(page.getByRole("checkbox",{name:"Share browser diagnostics"})).toHaveCount(0);
 expect(consent.writes).toEqual([]);expect(sessions).toHaveLength(0);expect(batches).toHaveLength(0);
 });
}
test("Admin mobile session timeline indicates redacted issue and request correlation",async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const row={session_id:id,owner_reference:"a".repeat(24),created_at:"2026-12-26T19:44:00Z",observed_events:3,issue_observed:true,pagehide_observed:false};
 await page.route("**/admin/api/evidence?**",route=>{
  const q=new URL(route.request().url()).searchParams,view=q.get("view");
  return route.fulfill({json:{
   view,session_id:view==="frontend_session"?id:undefined,
   request_id:q.get("request_id"),capture_enabled:true,observed_at:"2026-12-26T19:45:00Z",
   sources:view==="frontend_session"?{frontend_sessions:available([row]),frontend_events:available([
    {session_id:id,ordinal:1,stage:"boot",elapsed_ms:0,surface:"chat"},
    {session_id:id,ordinal:2,stage:"http",elapsed_ms:50,endpoint:"chat_stream",outcome:"failed",status_code:503,request_id:requestId},
   ])}:view==="frontend_sessions"?{frontend_sessions:available([row])}:{requests:available([])}
  }});
 });
 await page.goto("/admin.html#evidence/frontend_sessions");
 await expect(page.getByRole("heading",{name:"Recent consented browser sessions"})).toBeVisible();
 await page.getByRole("button",{name:"Inspect browser session →"}).click();
 await expect(page.getByRole("heading",{name:"Recorded browser timeline"})).toBeVisible();
 await expect(page.getByRole("heading",{name:"First observed issue (not necessarily root cause)"})).toBeVisible();
 await expect(page.getByText(/No pagehide observed; closure unknown/)).toBeVisible();
 await expect(page.getByText(/HTTP 503/)).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
 await page.getByRole("button",{name:"Inspect request →"}).click();
 await expect(page).toHaveURL(new RegExp("#evidence/request/"+requestId+"$"));
});
