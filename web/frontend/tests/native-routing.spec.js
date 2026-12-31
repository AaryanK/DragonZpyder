import { test, expect } from "@playwright/test";
import { createHash } from "node:crypto";

// The first-run rail intentionally hides advanced destinations until the
// user expands it. Explicitly open it before testing those destinations.
async function showAdvancedRail(page){
  const toggle=page.locator(".v4-more-tools");
  await expect(toggle).toBeVisible();
  if(await toggle.getAttribute("aria-expanded")!=="true")await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded","true");
}

test("native Agent mode never calls the Operly proxy and scopes MCP aliases", async ({ page }) => {
  const oldRoutes = [];
  const chats = [];
  const alias = "c" + "1".repeat(30);
  // Browser owns the CSRF cookie. An opaque bearer never enters model context.
  await page.context().addCookies([{
    name: "__Host-dz_csrf", value: "synthetic-native-csrf", secure: true,
    sameSite: "Lax", url: "https://127.0.0.1:5189",
  }]);

  await page.route("**/api/**", async route => {
    oldRoutes.push(new URL(route.request().url()).pathname);
    await route.fulfill({ status: 410, contentType: "application/json",
      body: JSON.stringify({ detail: "Retired Operly API" }) });
  });
  await page.route("**/dz/status", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ web_cutover_enabled: true }),
  }));
  await page.route("**/dz/v2/personal/session", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ authenticated: true, runtime: "dragonzpyder" }),
  }));
  await page.route("**/dz/v2/personal/conversations", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ conversations: [] }),
  }));
  await page.route("**/dz/internal/mcp/providers", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ providers: [] }),
  }));
  await page.route("**/dz/internal/mcp/connections", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ connections: [
      { connection_id: alias, status: "active", label: "Test workspace", provider_id: "operly" },
    ] }),
  }));
  await page.route("**/dz/v2/personal/chat", async route => {
    expect(route.request().headers()["x-dz-csrf"]).toBe("synthetic-native-csrf");
    expect(route.request().headers()["x-csrf-token"]).toBeUndefined();
    chats.push(route.request().postDataJSON());
    await route.fulfill({ status: 200, contentType: "application/json",
      body: JSON.stringify({ conversation_id: "00000000-0000-4000-8000-000000000001",
        message: "DragonZpyder native runtime", dispatch: "dragonzpyder_first_party",
        execution_receipts: { tool_names: [], failed_tool_count: 0, status: "completed" } }) });
  });
  await page.goto("/app");
  await expect(page.locator("#auth-modal")).toBeHidden();
  await expect(page.locator("#mesh-switch")).toBeHidden();
  await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
  await expect(page.locator('[aria-label="DragonZpyder MCP connections"][role="region"],[aria-label="DragonZpyder MCP connections"][role="dialog"]')).toBeVisible();
  const apps=page.locator('[aria-label="DragonZpyder MCP connections"][role="region"],[aria-label="DragonZpyder MCP connections"][role="dialog"]');
  await expect(apps.locator(".v4-app-card")).toHaveCount(1);
  await apps.getByRole("searchbox",{name:"Search apps"}).fill("missing");
  await expect(apps.getByText("No matching accounts or providers.")).toBeVisible();
  await apps.getByRole("searchbox",{name:"Search apps"}).fill("operly");
  await apps.getByRole("checkbox",{name:"Test workspace",exact:true}).check();
  await page.getByRole("button", { name: /Close/ }).last().click();
  await page.locator("#message-input").fill("Research this for me");
  await page.locator("#composer").evaluate(element => element.requestSubmit());
  await expect(page.getByText("DragonZpyder native runtime")).toBeVisible();
  expect(chats.length).toBe(1);
  expect(chats[0].mcp_connection_ids).toEqual([alias]);
  expect(chats[0].mcp_connection_mode).toBe("selected_only");
  expect(oldRoutes).toEqual([]);
});


test("native archived transcripts are read-only and never submitted to the harness", async ({ page }) => {
  const cid = "00000000-0000-4000-8000-000000000012";
  const calls = [];
  await page.route("**/api/**", route => route.fulfill({status:410,body:"legacy disabled"}));
  await page.route("**/dz/status", route => route.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session", route => route.fulfill({json:{authenticated:true,runtime:"dragonzpyder"}}));
  await page.route("**/dz/v2/personal/conversations", route => route.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*", route => route.fulfill({
    json:{conversations:[{id:cid,title:"Imported conversation",archived:true}],next_offset:null}
  }));
  await page.route("**/dz/v2/personal/archive/conversations/*/messages?*", route => {
    const offset = new URL(route.request().url()).searchParams.get("offset");
    return route.fulfill({json:{archived:true,messages:[{role:"user",content:offset==="0"?"<img src=x onerror=alert(1)>":"Second page"}],next_offset:offset==="0"?10:null}});
  });
  await page.route("**/dz/v2/personal/chat", route => { calls.push(route.request().postDataJSON()); return route.fulfill({json:{conversation_id:cid,message:"Unexpected send"}}); });
  await page.goto("/app");
  await expect(page.getByRole("button",{name:"Archive · Imported conversation"})).toBeVisible();
  await expect(page.getByText("Read-only Operly archive. Start a new chat to use DragonZpyder.")).toBeVisible();
  await expect(page.getByText("<img src=x onerror=alert(1)>",{exact:true})).toBeVisible();
  await expect(page.getByText("Second page",{exact:true})).toBeVisible();
  await expect(page.locator("#message-input")).toBeDisabled();
  await page.locator("#composer").evaluate(form => form.requestSubmit());
  expect(calls).toEqual([]);
});


test("migration proof pilot does not sign in or call Operly", async ({page}) => {
  const legacy=[], login=[], proofs=[];
  const ref="00000000-0000-4000-8000-000000000023";
  await page.route("**/api/**",route=>{legacy.push(route.request().url());return route.fulfill({status:410,body:"not allowed"});});
  await page.route("**/dz/import-proof/status",route=>route.fulfill({json:{enabled:true}}));
  await page.route("**/dz/identity/v1/import-proof/google/start",route=>route.fulfill({status:503,json:{detail:"not configured"}}));
  await page.route("**/dz/identity/v1/password/login",route=>{login.push(route.request().url());return route.fulfill({status:500});});
  await page.route("**/dz/identity/v1/import-proof/password",route=>{
    proofs.push(route.request().postDataJSON());
    return route.fulfill({status:202,json:{proof_reference:ref,status:"awaiting_review"}});
  });
  await page.goto("/account?mode=migration");
  await expect(page.getByRole("heading",{name:"Verify your existing account."})).toBeVisible();
  await page.locator("#migration-email").fill("synthetic@example.test");
  await page.locator("#migration-password").fill("synthetic-test-password");
  await page.getByRole("button",{name:"Verify existing account"}).click();
  await expect(page.getByText("Verification recorded. No account has been activated. Review reference: "+ref)).toBeVisible();
  await expect(page.locator("#migration-password")).toHaveValue("");
  expect(proofs).toEqual([{email:"synthetic@example.test",password:"synthetic-test-password"}]);
  expect(legacy).toEqual([]);
  expect(login).toEqual([]);
  expect(new URL(page.url()).pathname).toBe("/account");
});

test("migration proof pilot fails closed when disabled", async ({page})=>{
  await page.route("**/dz/import-proof/status",route=>route.fulfill({json:{enabled:false}}));
  await page.goto("/account?mode=migration");
  await expect(page.getByText("Account migration verification is not available. Return to /account for regular access.")).toBeVisible();
  await expect(page.locator("#migration-form")).toBeHidden();
  await expect(page.locator("#login-form")).toBeHidden();
});


for(const entry of ["/login","/account"]) test("only native login before global web cutover: "+entry, async ({page}) => {
    const legacy = [], logins = [];
    await page.route("**/api/**", route => { legacy.push(route.request().url()); return route.fulfill({status:410}); });
    await page.route("**/dz/status", route => route.fulfill({json:{web_cutover_enabled:false,native_session_present:logins.length>0}}));
    await page.route("**/dz/recovery/status", route => route.fulfill({json:{enabled:false}}));
    await page.route("**/dz/identity/v1/provider/google/start", route => route.fulfill({status:503}));
    await page.route("**/dz/identity/v1/me", route => route.fulfill(logins.length?
        {json:{id:"test-account",email:"test@example.test"}}:{status:401}));
    await page.route("**/dz/identity/v1/password/login", route => {
        logins.push(route.request().postDataJSON()); return route.fulfill({json:{authenticated:true}});
    });
    await page.route("**/dz/v2/personal/session", route => route.fulfill({json:{authenticated:true,runtime:"dragonzpyder"}}));
    await page.route("**/dz/v2/personal/conversations", route => route.fulfill({json:{conversations:[]}}));
    await page.goto(entry);
    await expect(page.getByText("Use an existing Operly account")).toHaveCount(0);
    await expect(page.locator("#dragonzpyder-central-signin")).toHaveCount(0);
    await page.locator("#login-email").fill("test@example.test");
    await page.locator("#login-password").fill("test-password");
    await page.locator("#login-form button[type=submit]").click();
    await expect(page).toHaveURL(/\/app$/);
    expect(logins).toEqual([{email:"test@example.test",password:"test-password"}]);
    expect(legacy).toEqual([]);
});

test("native identity initials are not the device name and unavailable chat cannot submit", async ({page}) => {
  let submissions=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:false}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada Lovelace"}}));
  await page.route("**/dz/v2/personal/chat",r=>{submissions++;return r.fulfill({json:{}})});
  await page.goto("/app");
  await expect(page.locator("#profile-initial")).toHaveText("AL");
  await expect(page.locator("#dz-runtime-notice")).toBeVisible();
  await expect(page.getByText("Conversation history is unavailable while the runtime is offline.")).toBeVisible();
  await page.locator("#message-input").fill("Preserve this draft");
  await expect(page.locator("#send-button")).toBeDisabled();
  await expect(page.locator(".prompt-chip, .v4-quick-card").first()).toBeDisabled();
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  await expect(page.locator("#message-input")).toHaveValue("Preserve this draft");
  expect(submissions).toBe(0);
});

test("native Personal goals show server receipts without legacy execution", async ({page}) => {
  const id="00000000-0000-4000-8000-000000000042",legacy=[];
  await page.route("**/api/**",r=>{legacy.push(r.request().url());return r.fulfill({status:410,body:"legacy retired"})});
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada Lovelace"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[{goal_id:id,title:"Goal deadbeef",conversation_title:"Weekly research review",state:"active",completed_wakes:2,total_wakes:5,updated_at:"2026-11-26T00:00:00Z"},{goal_id:"00000000-0000-4000-8000-000000000043",state:"uncertain",completed_wakes:0,total_wakes:1,updated_at:"2026-11-26T00:00:00Z"}]}}));
  await page.route("**/dz/v2/personal/goals/"+id,r=>r.fulfill({json:{goal_id:id,state:"active",receipts:[{sequence:1,status:"completed",tool_names:["tasks.list"],at:"2026-11-26T00:00:00Z"}]}}));
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true}).click();
  const dialog=page.locator('[aria-label="DragonZpyder Personal goals"][role="region"],[aria-label="DragonZpyder Personal goals"][role="dialog"]');
  await expect(dialog.getByText("2 of 5 scheduled wakes")).toBeVisible();
  await expect(dialog.getByText("Scheduled goal · Weekly research review",{exact:true})).toBeVisible();
  await expect(dialog.getByText("Result not yet verified", {exact:false})).toBeVisible();
  await expect(dialog.getByText("Goal deadbeef",{exact:true})).toHaveCount(0);
  const researchGoal=dialog.locator(".dz-center-row").filter({hasText:"Scheduled goal · Weekly research review"});
  await expect(researchGoal).toHaveCount(1);
  await researchGoal.getByRole("button",{name:"Details",exact:true}).click();
  await expect(dialog.getByText("tasks.list",{exact:true})).toBeVisible();
  await researchGoal.getByRole("button",{name:"Cancel goal",exact:true}).click();
  await expect(dialog.getByRole("button",{name:"Confirm cancellation"})).toBeVisible();
  await dialog.getByRole("button",{name:"Keep goal"}).click();
  await expect(dialog.getByRole("button",{name:"Confirm cancellation"})).toHaveCount(0);
  await dialog.getByRole("button",{name:"Close capability center"}).click();
  await expect(dialog).toHaveCount(0);
  expect(legacy).toEqual([]);
});

test("verified avatar uses only the owner-scoped image route and falls back when unavailable",async({page})=>{
  let missing=false,requests=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:false}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada Lovelace",avatar_available:true}}));
  await page.route("**/dz/identity/v1/avatar",r=>{
    requests++;return missing?r.fulfill({status:404,body:"unavailable"}):r.fulfill({contentType:"image/png",body:Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a8R0AAAAASUVORK5CYII=","base64")});
  });
  await page.goto("/app");
  await expect(page.locator("#profile-avatar")).toBeVisible();
  await expect(page.locator("#profile-initial")).toBeHidden();
  expect(requests).toBe(1);
  missing=true;await page.reload();
  await expect(page.locator("#profile-initial")).toHaveText("AL");
  await expect(page.locator("#profile-initial")).toBeVisible();
  await expect(page.locator("#profile-avatar")).toBeHidden();
});

test("canonical native voice uses owner-scoped session start and hangup without WebRTC",async({page})=>{
  const starts=[],ends=[],retired=[];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"native-voice-csrf",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.addInitScript(()=>{
    window.__voiceNative={closed:0,stopped:0,worklets:0};
    const track={enabled:true,stop(){window.__voiceNative.stopped++}};
    Object.defineProperty(navigator,"mediaDevices",{configurable:true,value:{getUserMedia:async()=>({getTracks:()=>[track],getAudioTracks:()=>[track]})}});
    Object.defineProperty(window,"RTCPeerConnection",{configurable:true,value:undefined});
    const link=()=>({connect(){},disconnect(){}});
    class Context{
      constructor(){this.sampleRate=16000;this.destination={};this.state="running";this.audioWorklet={addModule:async()=>{}};}
      async resume(){}
      async close(){window.__voiceNative.closed++;this.state="closed";}
      createMediaStreamSource(){return link();}
      createMediaStreamDestination(){return {...link(),stream:{}};}
      createGain(){return {...link(),gain:{value:1}};}
      createAnalyser(){return {...link(),fftSize:2048,frequencyBinCount:1024,getByteTimeDomainData(a){a.fill(128)},getByteFrequencyData(a){a.fill(0)},getFloatTimeDomainData(a){a.fill(0)}};}
    }
    class Worklet{constructor(){window.__voiceNative.worklets++;this.port={};}connect(){}disconnect(){}}
    Object.defineProperty(window,"AudioContext",{configurable:true,value:Context});
    Object.defineProperty(window,"AudioWorkletNode",{configurable:true,value:Worklet});
  });
  for(const route of ["**/api/**","**/companion/realtime","**/dz/v2/personal/voice/start","**/dz/v2/personal/voice/modular/**"]){
    await page.route(route,r=>{retired.push(r.request().url());return r.fulfill({status:410});});
  }
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{openrouter_voice_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true,voice_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/voice/availability",r=>r.fulfill({json:{available:true,code:"voice_admission_available"}}));
  await page.route("**/dz/v2/personal/voice/sessions",r=>{
    expect(r.request().headers()["x-dz-csrf"]).toBe("native-voice-csrf");
    expect(r.request().headers()["x-csrf-token"]).toBeUndefined();
    const body=r.request().postDataJSON();starts.push(body);
    expect(body).not.toHaveProperty("sdp");
    return r.fulfill({json:{session_id:body.session_id,transport:"openrouter",contract_version:1,duration_seconds:60,expires_at:new Date(Date.now()+60000).toISOString()}});
  });
  await page.route("**/dz/v2/personal/voice/sessions/*/end",r=>{
    const id=new URL(r.request().url()).pathname.split("/").at(-2);ends.push(id);
    expect(r.request().headers()["x-dz-csrf"]).toBe("native-voice-csrf");
    return r.fulfill({json:{session_id:id,state:"closed"}});
  });
  await page.goto("/app");
  await page.locator("#companion-open").click();
  const panel=page.getByRole("dialog",{name:"Live companion"});
  await expect(panel.locator("canvas.dz-voice-original-canvas")).toBeVisible();
  await expect(panel.getByText("VOICE CONNECTED")).toBeVisible();
  await panel.getByRole("button",{name:"Mute microphone"}).click();
  await expect(panel.getByRole("button",{name:"Unmute microphone"})).toBeEnabled();
  await panel.getByRole("button",{name:"End conversation"}).click();
  await expect(panel).toBeHidden();
  await expect.poll(()=>ends.length).toBe(1);
  expect(starts.length).toBe(1);expect(ends[0]).toBe(starts[0].session_id);
  expect(await page.evaluate(()=>window.__voiceNative.stopped)).toBe(1);
  expect(await page.evaluate(()=>window.__voiceNative.worklets)).toBe(1);
  expect(retired).toEqual([]);
});

test("native voice never falls back to retired transports when canonical readiness is false",async({page})=>{
  const calls=[];
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{openrouter_voice_enabled:false,modular_voice_enabled:true,voice_agent_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true,voice_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Voice fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/voice/**",r=>{calls.push(r.request().url());return r.fulfill({status:410});});
  await page.route("**/companion/realtime",r=>{calls.push(r.request().url());return r.fulfill({status:410});});
  await page.goto("/app");
  await expect.poll(()=>page.evaluate(()=>window.dragonzpyderVoiceContext?.().native)).toBe(true);
  await expect(page.locator("#companion-open")).toBeHidden();
  await page.keyboard.press("Control+Space");
  expect(calls).toEqual([]);
});

test("signed-out native chat goes directly to compact sign-in",async({page})=>{
  const legacy=[];
  await page.setViewportSize({width:360,height:740});
  await page.route("**/api/**",r=>{legacy.push(r.request().url());return r.fulfill({status:410})});
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({status:401,json:{detail:"Sign in required"}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({status:401}));
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  await page.route("**/dz/identity/v1/provider/google/start",r=>r.fulfill({status:503}));
  await page.goto("/app");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading",{name:"Sign in",exact:true})).toBeVisible();
  await expect(page.locator("#login-email")).toBeInViewport();
  await expect(page.locator("#login-password")).toBeInViewport();
  await expect(page.locator("#legacy-login-link")).toHaveCount(0);
  await expect(page.locator(".intro")).toHaveCount(0);
  expect(legacy).toEqual([]);
});
test("failed native session probe offers retry, not a duplicate credential form",async({page})=>{
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({status:503,json:{detail:"Runtime unavailable"}}));
  await page.goto("/app");
  await expect(page.getByRole("dialog",{name:"Unable to connect"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Try again"})).toBeVisible();
  await expect(page.locator("#login-form")).toHaveCount(0);
});

test("mobile sign-in has one brand and accessible password visibility",async({page})=>{
  await page.setViewportSize({width:360,height:640});
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({status:401}));
  await page.route("**/dz/identity/v1/provider/google/start",r=>r.fulfill({status:503}));
  await page.goto("/login");
  await expect(page.locator(".dz-auth-brand")).toBeVisible();
  await expect(page.locator("header.top")).toBeHidden();
  await expect(page.locator("#login-form button[type=submit]")).toBeInViewport();
  await page.locator("#login-password").fill("synthetic-test-password");
  await page.getByRole("button",{name:"Show password"}).click();
  await expect(page.locator("#login-password")).toHaveAttribute("type","text");
  await page.getByRole("button",{name:"Hide password"}).click();
  await expect(page.locator("#login-password")).toHaveAttribute("type","password");
  await page.getByRole("button",{name:"Create account"}).click();
  await expect(page.getByText("Google sign-up is temporarily unavailable.")).toBeVisible();
  await expect(page.getByRole("button",{name:"Try again"})).toBeVisible();
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  await expect(page.locator("#login-password")).toHaveValue("");
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
});

test("restored conversation shows trusted downloadable outputs and no empty assistant rows",async({page})=>{
  const id="00000000-0000-4000-8000-000000000042",file="00000000-0000-4000-8000-000000000043";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true,openrouter_voice_enabled:true,computer_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Report test",updated_at:"2026-11-29T00:00:00Z"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Create report"},{role:"assistant",content:""},{role:"assistant",content:"Report created.\n[Open report](sandbox:/mnt/data/report.pdf)"}],artifacts:[{id:file,filename:"report.pdf",size:1234}],artifacts_available:true}}));
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Report test",exact:true}).click();
  await expect(page.getByText("Report created.",{exact:false}).first()).toBeVisible();
  await expect(page.getByRole("link",{name:"Open report",exact:true})).toHaveAttribute("href","/dz/v2/personal/files/"+file);
  await expect(page.locator(".message.assistant")).toHaveCount(1);
  await expect(page.getByRole("link",{name:"Download report.pdf"})).toHaveAttribute("href","/dz/v2/personal/files/"+file);
  await expect(page.locator("#native-harness-tests")).toBeHidden();
});

test("Activity presents native workflow receipts and distinguishes requested cancellation",async({page},testInfo)=>{
  const id="00000000-0000-4000-8000-000000000042",oldChat="00000000-0000-4000-8000-000000000047";
  let finishHistory;const history=new Promise(resolve=>finishHistory=resolve);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",async r=>{await history;return r.fulfill({json:{conversations:[{id:oldChat,title:"Earlier chat"}]}});});
  await page.route("**/dz/v2/personal/conversations/"+oldChat+"/messages",r=>r.fulfill({json:{messages:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[{goal_id:id,objective:"Prepare report",state:"inflight",completed_phases:1,total_phases:3,updated_at:"2026-11-29T00:00:00Z"}]}}));
  await page.route("**/dz/v2/personal/workflows/"+id,r=>r.fulfill({json:{goal_id:id,state:"inflight",completed_phases:1,phase_plan:[{id:"collect",title:"Collect sources"},{id:"draft",title:"Draft report"},{id:"finish",title:"Finish report"}],phase_receipts:[{sequence:0,phase_id:"collect",created_at:"2026-11-29T00:00:00Z",report:{answer:"Sources collected",acceptance_verified:true}}],objective_verified:false}}));
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true}).click();
  const activity=page.getByRole("region",{name:"Native workflows"});
  await expect(activity.getByText("Prepare report")).toBeVisible();
  await expect(activity.getByText("1 of 3 phases recorded")).toBeVisible();
  await activity.getByRole("button",{name:"Workflow details"}).click();
  await expect(activity.getByText("Sources collected")).toBeVisible();
  const phases=activity.getByRole("region",{name:"Workflow dependency graph"});
  await expect(phases.locator("[data-node-id=collect]")).toHaveAttribute("data-node-state","verified");
  await expect(phases.locator("[data-node-id=draft]")).toHaveAttribute("data-node-state","serial_current");
  await expect(phases.locator("[data-node-id=finish]")).toHaveAttribute("data-node-state","serial_pending");
  await expect(activity.getByText(/Legacy serial cursor/)).toBeVisible();
  await expect(activity.getByText(/Objective not independently verified/)).toBeVisible();
  await activity.getByRole("button",{name:"Stop workflow"}).click();
  await expect(activity.getByRole("button",{name:"Confirm stop"})).toBeVisible();
  await activity.getByRole("button",{name:"Keep workflow"}).click();
  await activity.getByRole("button",{name:"Create revised workflow"}).click();
  const builder=page.getByRole("region",{name:"Workflow graph editor"});
  await expect(builder.getByLabel("Workflow objective")).toHaveValue("Prepare report");
  await builder.getByRole("button",{name:"Cancel edits"}).click();
  await page.getByRole("button",{name:"Build workflow",exact:true}).click();
  await builder.getByLabel("Workflow objective").fill("Old editor draft");
  await builder.getByLabel("Phase instructions").fill("Old phase");
  // An authorized history hydration can still complete while Tasks is open.
  // A draft created against the previously visible scope must not rebind.
  finishHistory();
  await expect(builder.getByRole("alert")).toContainText("originating chat changed");
  await expect(builder.getByRole("button",{name:"Prepare revised proposal in chat"})).toBeDisabled();
  await builder.getByRole("button",{name:"Cancel edits"}).click();
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Chat",exact:true}).click();
  await page.locator("#new-chat").click();
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true}).click();
  await page.getByRole("button",{name:"Build workflow",exact:true}).click();
  await builder.getByLabel("Workflow objective").fill("Create a report");
  await builder.getByLabel("Phase instructions").fill("Collect sources");
  await builder.getByLabel("Trigger type").selectOption("recurring");
  await builder.getByLabel("Schedule or timing").fill("Mondays at 8 AM");
  await builder.getByRole("button",{name:"Prepare revised proposal in chat"}).click();
  await expect(page.locator("#message-input")).toHaveValue(/Create a report/);
  await expect(page.locator("#message-input")).toHaveValue(/Mondays at 8 AM/);
  const prepared=page.getByRole("region",{name:"Prepared workflow request"});
  await expect(prepared.getByText("Create a report",{exact:true})).toBeVisible();
  await expect(prepared.getByText(/Repeating task · Mondays at 8 AM/)).toBeVisible();
  await expect(page.locator("#message-input")).toBeHidden();
  await page.screenshot({path:testInfo.outputPath("workflow-prepared-desktop.png"),animations:"disabled"});
  await page.setViewportSize({width:390,height:844});
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
  await page.screenshot({path:testInfo.outputPath("workflow-prepared-mobile.png"),animations:"disabled"});
  await prepared.getByRole("button",{name:"Clear request"}).click();
  await expect(page.getByRole("textbox",{name:"Message DragonZpyder"})).toBeFocused();
});

test("DAG graph renders fork join, recorded concurrent states, diagnostics and live node updates",async({page},testInfo)=>{
  const id="00000000-0000-4000-8000-000000000241";
  const time="2026-12-25T00:00:00Z",later="2026-12-25T00:00:04Z";
  let version=0,reads=0;
  const phases=[
    {id:"root",title:"Extract and reconcile sales, regional costs, and the complete weekly operational report with all supporting records",depends_on:[],objective:"Extract values"},
    {id:"left",title:"Calculate sales",depends_on:["root"],expected_answer:"42",tool_chain:{steps:[{id:"calculate",tool:"workflow_value",bindings:{value:{source:"phase:root",path:["output","sales"]}}}],result:{source:"calculate",path:["result"]}}},
    {id:"right",title:"Calculate costs",depends_on:["root"],run_if:{phase_id:"root",path:["eligible"],equals:true}},
    {id:"join",title:"Combine figures",depends_on:["left","right"]},
    {id:"independent",title:"Optional audit",depends_on:["root"],run_if:{phase_id:"root",path:["eligible"],equals:false}}
  ];
  const node=(phase_id,state,extra={})=>({phase_id,state,attempts:state==="pending"?0:1,started_at:null,finished_at:null,due_at:null,error_code:null,...extra});
  const report=phase_id=>({phase_id,sequence:phases.findIndex(p=>p.id===phase_id),created_at:later,report:{answer:phase_id==="left"?"Sales result 42":"Extraction complete",acceptance_verified:true,tool_names:["eval"],successful_step_ids:["calculate"],failed_tool_count:0,chain_output:{value:42}}});
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"DAG fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{durable_dag_preview_enabled:true,workflows:[{goal_id:id,objective:"Compare sales and costs",state:version===2?"completed":version?"failed":"inflight",completed_phases:version===2?4:version?2:1,total_phases:5,updated_at:version?later:time,execution_mode:"dag_v1",node_status_counts:version===2?{completed:4,skipped:1}:version?{completed:2,failed:1,blocked:1,skipped:1}:{completed:1,running:2,pending:2},settled_nodes:version?5:1}]}}));
  await page.route("**/dz/v2/personal/workflows/"+id,r=>{reads++;return r.fulfill({json:{goal_id:id,state:version===2?"completed":version?"failed":"inflight",execution_mode:"dag_v1",updated_at:version?later:time,phase_plan:phases,phase_receipts:version===2?[report("root"),report("left"),report("right"),report("join")]:version?[report("root"),report("left")]:[report("root")],node_states:[
    node("root","completed",{started_at:time,finished_at:later}),
    node("left",version?"completed":"running",{started_at:time,finished_at:version?later:null}),
    node("right",version===2?"completed":version?"failed":"running",{started_at:time,finished_at:version?later:null,error_code:version===1?"chain_step_failed":null}),
    node("join",version===2?"completed":version?"blocked":"pending"),node("independent",version?"skipped":"pending",version?{}:{due_at:"2099-01-01T00:00:00Z"})
  ],node_attempts:[
    {phase_id:"left",attempt_ref:"att_"+"1".repeat(32),attempt_number:1,state:version?"completed":"running",claimed_at:time,settled_at:version?later:null,execution_started_at:version?"2026-12-25T00:00:00.999900Z":null,execution_finished_at:version?"2026-12-25T00:00:01.000050Z":null},
    {phase_id:"right",attempt_ref:"att_"+"2".repeat(32),attempt_number:1,state:version?"failed":"running",claimed_at:time,settled_at:version?later:null,execution_started_at:version?"2026-12-25T00:00:01Z":null,execution_finished_at:version?"2026-12-25T00:00:03Z":null}
  ],objective_verified:false}});});
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true}).click();
  const activity=page.getByRole("region",{name:"Native workflows"});
  await activity.getByRole("button",{name:"Workflow details"}).click();
  const analysis=activity.getByRole("region",{name:"Workflow execution analysis"}),graph=analysis.getByRole("region",{name:"Workflow dependency graph"});
  await expect(graph.locator(".fe15-graph-node")).toHaveCount(5);
  await expect(graph.locator(".fe15-graph-edges > path")).toHaveCount(5);
  await expect(graph.locator("[data-node-id=left]")).toHaveAttribute("data-level","1");
  await expect(graph.locator("[data-node-id=right]")).toHaveAttribute("data-level","1");
  await expect(graph.locator("[data-from=right][data-to=join]")).toBeAttached();
  await expect(graph.locator("[data-from=root][data-to=left]")).toHaveAttribute("data-edge-kind","value");
  await expect(graph.locator("[data-from=root][data-to=right]")).toHaveAttribute("data-edge-kind","condition");
  await expect(graph.locator("[data-from=right][data-to=join]")).toHaveAttribute("data-edge-kind","order");
  await expect(analysis.getByText("2 nodes reported running in the same recorded snapshot.")).toBeVisible();
  await expect(analysis.getByText(/No overlapping chain execution intervals recorded yet/)).toBeVisible();
  await expect(analysis.getByRole("progressbar")).toHaveAttribute("value","1");
  const progressColor=locator=>locator.evaluate(el=>getComputedStyle(el).accentColor);
  const graphProgress=analysis.getByRole("progressbar"),listProgress=activity.locator(".dz-workflow-row").getByRole("progressbar");
  await expect(graphProgress).toHaveAttribute("data-node-state","running");
  expect(await progressColor(graphProgress)).toBe("rgb(39, 120, 220)");
  const color=async(id)=>graph.locator("[data-node-id="+id+"]").evaluate(el=>getComputedStyle(el).getPropertyValue("--fe15-node-color").trim());
  expect(await color("root")).toBe("#23864d");
  expect(await color("left")).toBe("#2778dc");
  expect(await color("join")).toBe("#8190a0");
  expect(await color("independent")).toBe("#ca8b10");
  await expect(graph.locator("[data-node-id=independent]")).toHaveAttribute("data-recorded-state","pending");
  await expect(graph.locator("[data-node-id=independent]")).toHaveAttribute("data-node-state","waiting");
  await expect(graph.getByText("Waiting for scheduled time",{exact:true})).toBeVisible();
  const statusesFit=()=>graph.locator(".fe15-graph-node").evaluateAll(nodes=>nodes.every(n=>{const outer=n.getBoundingClientRect(),status=n.querySelector(".fe15-node-status").getBoundingClientRect();return status.top>=outer.top&&status.bottom<=outer.bottom&&status.left>=outer.left&&status.right<=outer.right;}));
  expect(await statusesFit()).toBeTruthy();
  await graph.screenshot({path:testInfo.outputPath("dag-status-desktop.png"),animations:"disabled"});
  const selected=analysis.getByRole("article",{name:"Selected node details"});
  await graph.getByRole("button",{name:"Calculate costs · Running"}).focus();
  await page.keyboard.press("Enter");
  await expect(selected.getByRole("heading",{name:"Calculate costs",exact:true})).toBeVisible();
  await expect(selected.getByText("No output, tool or approval receipt returned for this node.")).toBeVisible();
  const before=reads;version=1;
  await expect(graph.locator("[data-node-id=right]")).toHaveAttribute("data-node-state","failed",{timeout:10000});
  expect(reads).toBeGreaterThan(before);
  await expect(graph.locator("[data-node-id=join]")).toHaveAttribute("data-node-state","blocked");
  expect(await color("right")).toBe("#d74b44");
  expect(await color("join")).toBe("#d74b44");
  expect(await color("independent")).toBe("#8190a0");
  await expect(graph.locator("[data-from=right][data-to=join]")).toHaveAttribute("stroke-dasharray","5 4");
  await expect(graph.locator("[data-node-id=independent]")).toHaveAttribute("data-node-state","skipped");
  await expect(graph.locator("[data-from=right][data-to=join]")).toHaveAttribute("data-node-state","blocked");
  await expect(selected.getByRole("heading",{name:"Calculate costs",exact:true})).toBeVisible();
  await expect(selected.getByText("chain_step_failed")).toBeVisible();
  await expect(selected.getByText(/A tool step failed/)).toBeVisible();
  await analysis.getByLabel("Step status").selectOption("Issues");
  await expect(analysis.locator(".fe15-node-list").getByRole("button")).toHaveCount(2);
  await expect(graph.locator("[data-node-id=left]")).toHaveAttribute("data-match","false");
  await analysis.getByRole("searchbox",{name:"Find a step"}).fill("does-not-match");
  await expect(analysis.getByText(/No matching steps/)).toBeVisible();
  await expect(graph.locator(".fe15-graph-node")).toHaveCount(5);
  await analysis.getByRole("button",{name:"Clear filters"}).click();
  await expect(selected.getByText("4.0 s")).toBeVisible();
  await expect(selected.getByText("2.0 s")).toBeVisible();
  await expect(selected.getByText("att_"+"2".repeat(32))).toBeVisible();
  await expect(analysis.getByText(/Recorded chain execution intervals overlap for distinct nodes/)).toBeVisible();
  await expect(analysis.getByRole("progressbar")).toHaveAttribute("value","5");
  await expect(graphProgress).toHaveAttribute("data-node-state","failed");
  expect(await progressColor(graphProgress)).toBe("rgb(215, 75, 68)");
  await analysis.getByRole("button",{name:/Calculate sales Completed/}).click();
  await expect(selected.getByText("Sales result 42")).toBeVisible();
  await expect(selected.getByRole("heading",{name:"Actual recorded result"})).toBeVisible();
  await expect(selected.getByText("Declared value reference · Completed",{exact:true})).toBeVisible();
  await expect(selected.getByText("0.150 ms")).toBeVisible();
  await expect(selected.getByText("2026-12-25T00:00:01.000050Z")).toBeVisible();
  await expect(selected.getByText("eval",{exact:true})).toBeVisible();
  await page.setViewportSize({width:390,height:844});
  await expect(graph.getByRole("region",{name:"Scrollable dependency diagram"})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  await expect(graph.locator(".fe15-graph-scroll")).toBeVisible();
  expect(await statusesFit()).toBeTruthy();
  const diagram=graph.getByRole("region",{name:"Scrollable dependency diagram"});
  const right=graph.getByRole("button",{name:"Scroll diagram right"});
  await expect(right).toBeEnabled();
  const previousScroll=await diagram.evaluate(el=>el.scrollLeft);
  await right.click();
  await expect.poll(()=>diagram.evaluate(el=>el.scrollLeft)).toBeGreaterThan(previousScroll);
  await expect(graph.getByRole("button",{name:"Scroll diagram left"})).toBeEnabled();
  await graph.screenshot({path:testInfo.outputPath("dag-status-mobile.png"),animations:"disabled"});
  expect(await graph.locator(".fe15-graph-scroll").evaluate(el=>el.scrollWidth>el.clientWidth)).toBeTruthy();
  await expect(graph.getByRole("img",{name:"Diagram overview and visible area"})).toBeVisible();
  await graph.getByRole("button",{name:"Zoom in"}).click();
  await expect(graph.getByLabel("Diagram zoom level")).toHaveText("115%");
  await graph.getByRole("button",{name:"Horizontal",exact:true}).click();
  await expect(graph.getByRole("button",{name:"Horizontal",exact:true})).toHaveAttribute("aria-pressed","true");
  await graph.getByRole("button",{name:"Fit graph"}).click();
  await expect.poll(async()=>parseInt(await graph.getByLabel("Diagram zoom level").innerText(),10)).toBeLessThan(100);
  await expect(graph.locator(".fe15-graph-node")).toHaveCount(5);
  await expect(selected.getByRole("heading",{name:"Calculate sales",exact:true})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  await graph.screenshot({path:testInfo.outputPath("dag-fit-horizontal-mobile.png"),animations:"disabled"});
  version=2;
  await activity.getByRole("button",{name:"Refresh workflows"}).click();
  await expect(activity.getByText("5 of 5 steps settled · 4 successful · 1 skipped",{exact:true})).toBeVisible();
  await expect(graph.locator("[data-node-id=join]")).toHaveAttribute("data-node-state","completed",{timeout:10000});
  await expect(analysis.getByRole("progressbar")).toHaveAttribute("value","5");
  await expect(analysis.getByText("4 successful · 1 skipped",{exact:true})).toBeVisible();
  await expect(graphProgress).toHaveAttribute("data-node-state","completed");
  await expect(listProgress).toHaveAttribute("data-node-state","completed");
  expect(await progressColor(graphProgress)).toBe("rgb(35, 134, 77)");
  expect(await progressColor(listProgress)).toBe("rgb(35, 134, 77)");
  await expect(activity.getByText(/Objective not independently verified/)).toBeVisible();
  expect(await color("independent")).toBe("#8190a0");
  await activity.getByRole("button",{name:"Create revised workflow"}).click();
  const builder=page.getByRole("region",{name:"Workflow graph editor"});
  await expect(builder.getByLabel("Execution mode")).toHaveValue("dag_v1");
  await expect(builder.getByText(/General agent, Computer, connector and recurring parallel execution are not supported/)).toBeVisible();
  await expect(builder.getByRole("button",{name:"Prepare revised proposal in chat"})).toBeDisabled();
  await builder.getByRole("button",{name:"Cancel edits"}).click();
  await page.getByRole("button",{name:"Build workflow",exact:true}).click();
  await builder.getByLabel("Execution mode").selectOption("dag_v1");
  await builder.getByLabel("Workflow objective").fill("Calculate and branch");
  await builder.getByLabel("Phase instructions").fill("Compare values");
  const chain=(tool,args)=>JSON.stringify({steps:[{id:"calculate",tool,arguments:args}],result:{source:"calculate",path:["result","value"]}});
  await builder.getByText("Advanced deterministic tool chain (required for this preview)",{exact:true}).click();
  await builder.getByLabel("Tool chain JSON").fill(chain("web_search",{query:"not allowed"}));
  await expect(builder.getByRole("button",{name:"Prepare revised proposal in chat"})).toBeDisabled();
  await builder.getByLabel("Tool chain JSON").fill(chain("workflow_compare",{left:1,right:1}));
  await builder.getByLabel("Required successful tool step IDs (one per line)").fill("calculate");
  await builder.getByRole("button",{name:"Add phase"}).click();
  await builder.getByLabel("Phase instructions").fill("Calculate a number");
  await builder.getByLabel("Tool chain JSON").fill(chain("workflow_value",{value:42}));
  await builder.getByLabel("Required successful tool step IDs (one per line)").fill("calculate");
  await builder.getByText("Advanced exact branch condition",{exact:true}).click();
  await builder.getByLabel("Optional branch condition JSON").fill(JSON.stringify({phase_id:"missing",path:[],equals:true}));
  await expect(builder.getByRole("button",{name:"Prepare revised proposal in chat"})).toBeDisabled();
  await builder.getByLabel("Optional branch condition JSON").fill("");
  await builder.getByRole("checkbox",{name:/Only run this step/}).check();
  await expect(builder.getByLabel("Check result from")).toHaveValue("phase_1");
  await expect(builder.getByLabel("Run when the value is")).toHaveValue("true");
  await builder.getByLabel("Wait after prerequisites finish (seconds)").fill("3");
  await expect(builder.getByRole("button",{name:"Prepare revised proposal in chat"})).toBeEnabled();
  await builder.getByRole("button",{name:"Prepare revised proposal in chat"}).click();
  const card=page.getByRole("region",{name:"Prepared workflow request"});
  await expect(card).toBeVisible();
  await expect(card.getByText("Calculate and branch",{exact:true})).toBeVisible();
  await card.getByText("2 steps · review instructions",{exact:true}).click();
  await expect(card.getByText(/Only if Step 1’s result is true/)).toBeVisible();
  await expect(card.getByText(/Wait 3 seconds after prerequisites/)).toBeVisible();
  await expect(card.locator("pre")).toBeHidden();
  await card.getByText("Advanced: exact request sent to the agent",{exact:true}).click();
  const draft=await card.locator("pre").textContent();
  expect(draft).toBe(await page.locator("#message-input").inputValue());
  const plan=JSON.parse(draft.slice(draft.indexOf("\n")+1));
  expect(plan.execution_mode).toBe("dag_v1");
  expect(plan.phases[1].run_if).toEqual({phase_id:"phase_1",path:[],equals:true});
  expect(plan.phases[1].wait_after_dependencies_seconds).toBe(3);
});

test("Library lists authenticated files with real download destinations and filters",async({page})=>{
  const id="00000000-0000-4000-8000-000000000043";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files:[{id,filename:"report.pdf",direction:"generated",size:1234},{id:"00000000-0000-4000-8000-000000000044",filename:"notes.txt",direction:"upload",size:80}],usage:{bytes:2048,byte_limit:2048,files:2,file_limit:100}}}));
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Files",exact:true}).click();
  const dialog=page.locator('[aria-label="DragonZpyder file library"][role="region"],[aria-label="DragonZpyder file library"][role="dialog"]');
  await expect(dialog.getByRole("link",{name:"Download report.pdf"})).toHaveAttribute("href","/dz/v2/personal/files/"+id);
  await expect(dialog.getByText("2 of 2 files")).toBeVisible();
  await expect(dialog.getByRole("region",{name:"Storage quota"})).toContainText("2.0 KiB used of 2.0 KiB · 0 B remaining");
  await expect(dialog.getByRole("region",{name:"Storage quota"})).toContainText("Storage quota reached");
  await expect(dialog.getByRole("progressbar",{name:"Storage bytes used"})).toHaveAttribute("value","2048");
  await page.setViewportSize({width:390,height:844});
  await expect(dialog.getByRole("region",{name:"Storage quota"})).toContainText("0 B remaining");
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await page.setViewportSize({width:1365,height:850});
  await expect(dialog.locator(".v4-file-card")).toHaveCount(2);
  await expect(dialog.locator(".fe15-file-visual[data-file-kind=file]")).toHaveCount(2);
  await expect(dialog.locator(".fe15-file-visual").first()).toContainText(/PDF document|File/);
  await dialog.getByRole("button",{name:"Spreadsheets",exact:true}).click();
  await expect(dialog.getByText("No matching files")).toBeVisible();
  await dialog.getByRole("group",{name:"File category"}).getByRole("button",{name:"Documents",exact:true}).click();
  await expect(dialog.locator(".v4-file-card")).toHaveCount(2);
  await dialog.getByRole("button",{name:"List",exact:true}).click();
  await expect(dialog.locator(".v4-file-card")).toHaveCount(0);
  await dialog.getByRole("combobox",{name:"Sort files"}).selectOption("reverse");
  await expect(dialog.locator(".dz-center-row").first()).toContainText("report.pdf");
  await dialog.getByRole("combobox",{name:"Sort files"}).selectOption("name");
  await expect(dialog.locator(".dz-center-row").first()).toContainText("notes.txt");
  await dialog.getByRole("button",{name:"Generated",exact:true}).click();
  await expect(dialog.getByText("notes.txt")).toHaveCount(0);
  await dialog.getByRole("searchbox",{name:"Search files"}).fill("missing");
  await expect(dialog.getByText("No matching files")).toBeVisible();
});


test("home preserves word boundaries and responsive capability navigation",async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto("/");
  await expect(page.getByRole("heading",{name:/Put intelligence to work/})).toBeVisible();
  await expect(page.locator(".dz-status-strip b").first()).toContainText("Personal workspace Live in production");
  await expect(page.locator("#capabilities .product-card")).toHaveCount(6);
  await expect(page.locator("#workflows")).toBeVisible();
  await expect(page.locator("#ecosystem").getByRole("heading",{name:"DragonZpyder Developer",exact:true})).toBeVisible();
  await expect(page.locator("#ecosystem").getByText("In development",{exact:true})).toBeVisible();
  // Visual regression found unreadable dark-on-dark release CTAs and a low-contrast footer.
  for(const link of [page.getByRole("link",{name:"Open your workspace"}),page.getByRole("link",{name:"Open Personal AI"})]){
    await expect(link).toHaveAttribute("href","/app");
    await expect(link).toHaveCSS("color","rgb(255, 255, 255)");
    await expect(link).toHaveCSS("background-color","rgb(184, 62, 21)");
  }
  await expect(page.locator("footer").getByRole("link",{name:"Privacy"})).toHaveCSS("color","rgb(89, 83, 78)");
  await expect(page.locator('a[href*="operly.dragonzpyder.xyz"]')).toHaveCount(0);
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
});


test("execution progress displays only real tool and artifact events with automatic ordinary tools",async({page})=>{
  const id="00000000-0000-4000-8000-000000000099";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true,request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true,computer_enabled:true,media_enabled:true,durable_workflows_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  const artifact={id,filename:"report.pdf",size:1234};
  await page.route("**/dz/v2/personal/chat/stream",r=>{const body=r.request().postDataJSON();expect(r.request().headers()["x-dz-client-surface"]).toBe("web");expect(body.automatic_tools).toBe(true);expect(body.allow_computer).toBeUndefined();expect(body.allow_media).toBeUndefined();return r.fulfill({contentType:"text/event-stream",body:[
    {type:"phase",message:"Executing request"},
    {type:"plan_status",sequence:1,items:[{id:"0",title:"Prepare the report",status:"in_progress"}]},
    {type:"tool_status",id:"call-1",name:"create_document_artifact",status:"dispatched"},
    {type:"tool_status",id:"call-1",name:"create_document_artifact",status:"returned",elapsed_ms:200},
    {type:"artifact_status",artifact,status:"integrity_verified"},
    {type:"done",response:{message:"One file published",status:"incomplete",artifacts:[artifact]}}
  ].map(e=>"data: "+JSON.stringify(e)+"\n\n").join("")});});
  await page.goto("/app");
  await expect(page.getByText("Allow scheduled work",{exact:true})).toHaveCount(1);
  await expect(page.getByText("Use isolated computer",{exact:true})).toHaveCount(0);
  await expect(page.getByText("Use media tools",{exact:true})).toHaveCount(0);
  await page.locator("#message-input").fill("Create a PDF report and CSV dataset about JSON validation");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  const panel=page.getByRole("region",{name:"Execution progress"});
  const deliverables=page.getByRole("region",{name:"Files from this response"});
  await expect(deliverables.getByText(/Readback checked/)).toBeVisible();
  await expect(panel.getByText("Prepare the report",{exact:true})).toBeVisible();
  await expect(panel.getByText("Stopped before confirmation",{exact:true})).toBeVisible();
  await expect(panel.getByText("JSON dataset",{exact:true})).toHaveCount(0);
  await expect(panel.getByText("CSV dataset",{exact:true})).toHaveCount(0);
  await expect(panel.getByText("Creating a document",{exact:true})).toBeVisible();
  await expect(deliverables.getByRole("link",{name:"Download report.pdf"})).toHaveCount(1);
  await expect(panel.getByRole("link",{name:"Download report.pdf"})).toHaveCount(0);
  await expect(panel.getByText(/Execution incomplete/)).toBeVisible();
});


test("refresh recovers accepted execution metadata without resubmission",async({page})=>{
  const id="00000000-0000-4000-8000-000000000098";
  await page.addInitScript(requestId=>sessionStorage.setItem("dz-v3-active-request",requestId),id);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  let sends=0;
  await page.route("**/dz/v2/personal/chat*",r=>{sends++;return r.fulfill({status:500,body:"unexpected"});});
  await page.route("**/dz/v2/personal/requests/"+id,r=>r.fulfill({json:{request_id:id,status:"accepted",progress_available:true,progress_events:[{type:"tool_status",sequence:1,id:"call-1",name:"create_document_artifact",status:"returned",elapsed_ms:100}]}}));
  await page.goto("/app");
  const panel=page.getByRole("region",{name:"Execution progress"});
  await expect(panel.getByText("Creating a document",{exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Check request status",exact:true})).toBeVisible();
  expect(sends).toBe(0);
  await page.locator("#message-input").fill("An independent question");
  await expect(page.getByRole("button",{name:"Send message",exact:true})).toBeEnabled();
});


test("structured document edits create an immutable linked revision",async({page})=>{
  const id="00000000-0000-4000-8000-000000000093",revision="00000000-0000-4000-8000-000000000094";
  const files=[{id,filename:"report.docx",direction:"generated",size:1234,editable_source:true}];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"synthetic-native-csrf",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files,next_offset:null}}));
  await page.route("**/dz/v2/personal/files/"+id+"/editor",r=>r.fulfill({json:{kind:"docx",specification:{title:"Original title",paragraphs:["Original paragraph"]}}}));
  let edits=0;
  await page.route("**/dz/v2/personal/files/"+id+"/revisions",r=>{
    edits++;
    const body=r.request().postDataJSON();
    expect(body.specification.title).toBe("New title");
    expect(body.specification.paragraphs).toEqual(["Original paragraph"]);
    expect(r.request().headers()["x-dz-csrf"]).toBe("synthetic-native-csrf");
    const item={id:revision,filename:body.filename,direction:"upload",size:1300,editable_source:true,parent_artifact_id:id,integrity_verified:true};
    files.push(item);
    return r.fulfill({json:item});
  });
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Files",exact:true}).click();
  const dialog=page.locator('[aria-label="DragonZpyder file library"][role="region"],[aria-label="DragonZpyder file library"][role="dialog"]');
  await dialog.getByRole("button",{name:"Preview",exact:true}).click();
  await dialog.getByRole("button",{name:"Edit document",exact:true}).click();
  await dialog.getByLabel("Title",{exact:true}).fill("New title");
  await dialog.getByRole("button",{name:"Save edited document"}).click();
  await expect(dialog.getByText(/Saved a separate copy/)).toBeVisible();
  await expect(dialog.getByText("Revision of report.docx",{exact:true})).toBeVisible();
  const lineage=dialog.getByRole("region",{name:"Revision history"});
  await expect(lineage.getByText("Direct revision",{exact:true})).toBeVisible();
  await expect(lineage.getByRole("button",{name:/Open revision report-edited/})).toBeVisible();
  await expect(dialog.getByRole("link",{name:"Download report.docx",exact:true})).toHaveCount(1);
  expect(edits).toBe(1);
});


test("React account profile loads only after session confirmation and preserves native CSRF",async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"account-test-csrf",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  const updates=[];let displayName="Original name";
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  await page.route("**/dz/identity/v1/me",r=>{
    if(r.request().method()==="PATCH"){
      expect(r.request().headers()["x-dz-csrf"]).toBe("account-test-csrf");
      expect(r.request().headers()["x-csrf-token"]).toBeUndefined();
      updates.push(r.request().postDataJSON());
      displayName=updates.at(-1).display_name;
      return r.fulfill({json:{id:"account-test",display_name:displayName}});
    }
    return r.fulfill({json:{id:"account-test",display_name:displayName,email:"synthetic@example.test",identity_origin:"operly_import"}});
  });
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/notifications/push",r=>r.fulfill({json:{available:false}}));
  await page.goto("/account");
  await expect(page.locator("#profile-panel")).toBeVisible();
  await expect(page.locator("#login-panel")).toBeHidden();
  await expect(page.getByText("Imported account",{exact:true})).toBeVisible();
  await expect(page.locator('a[href*="operly.dragonzpyder.xyz"]')).toHaveCount(0);
  await page.locator("#profile-name").fill("Updated name");
  await page.locator("#profile-form").getByRole("button",{name:"Save changes"}).click();
  await expect(page.getByText("Your account has been updated.",{exact:true})).toBeVisible();
  expect(updates).toEqual([{display_name:"Updated name"}]);
  await expect(page.locator("#profile-name")).toHaveValue("Updated name");
});

test("React account session connectivity error never exposes sign-in or settings",async({page})=>{
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({status:503,json:{detail:"Unavailable"}}));
  await page.goto("/account");
  await expect(page.getByText("Unable to check your session. Refresh this page to try again.")).toBeVisible();
  await expect(page.locator("#login-panel")).toBeHidden();
  await expect(page.locator("#profile-panel")).toBeHidden();
  await expect(page).toHaveURL(/\/account$/);
});


test("native React transcript clears selection and does not retain another chat's artifacts",async({page})=>{
  const a="00000000-0000-4000-8000-000000000101",b="00000000-0000-4000-8000-000000000102",file="00000000-0000-4000-8000-000000000103";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:a,title:"First conversation"},{id:b,title:"Second conversation"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+a+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"First answer"}],artifacts:[{id:file,filename:"first.pdf",size:100}]}}));
  await page.route("**/dz/v2/personal/conversations/"+b+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Second answer"}],artifacts:[]}}));
  await page.goto("/app");
  await expect(page.getByText("First answer",{exact:true})).toBeVisible();
  await expect(page.getByRole("link",{name:"Download first.pdf"})).toBeVisible();
  await page.getByRole("button",{name:"Second conversation",exact:true}).click();
  await expect(page.getByText("Second answer",{exact:true})).toBeVisible();
  await expect(page.getByText("First answer",{exact:true})).toHaveCount(0);
  await expect(page.getByRole("link",{name:"Download first.pdf"})).toHaveCount(0);
  await page.locator("#new-chat").click();
  await expect(page.locator("#messages .message")).toHaveCount(0);
  await expect(page.getByRole("heading",{name:"What would you like to get done today?",exact:true})).toBeVisible();
});

test("conversation CSV preview reads owner-scoped bytes as a table",async({page})=>{
  const id="00000000-0000-4000-8000-000000000071",file="00000000-0000-4000-8000-000000000072";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"CSV test",updated_at:"2026-12-04T00:00:00Z"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Data ready."}],artifacts:[{id:file,filename:"sales.csv",size:32}]}}));
  await page.route("**/dz/v2/personal/files/"+file,r=>r.fulfill({contentType:"text/csv",body:'Name,Amount\n"North, Inc.",42'}));
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"CSV test",exact:true}).click();
  await page.getByRole("button",{name:"Preview sales.csv"}).click();
  const table=page.getByRole("region",{name:"Data preview"});
  await expect(table.getByText("North, Inc.",{exact:true})).toBeVisible();
  await expect(table.getByText("42",{exact:true})).toBeVisible();
});

test("long native Activity and Library panels scroll inside a bounded modal",async({page})=>{
  await page.setViewportSize({width:1050,height:540});
  const id=i=>"00000000-0000-4000-8000-"+String(i).padStart(12,"0");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Scroll test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:Array.from({length:20},(_,i)=>({goal_id:id(i+1),objective:"Workflow "+i,state:"completed"}))}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files:Array.from({length:20},(_,i)=>({id:id(i+30),filename:"file-"+i+".txt",size:80,direction:"generated"})),next_offset:null}}));
  await page.goto("/app");
  for(const name of ["Tasks","Files"]){
    await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name,exact:true}).click();
    const panel=page.locator(".dz-center-body");
    await expect(panel.locator(".dz-center-row").first()).toBeVisible();
    await expect.poll(()=>panel.evaluate(el=>el.scrollHeight>el.clientHeight)).toBe(true);
    await panel.evaluate(el=>el.scrollTop=el.scrollHeight);
    await expect.poll(()=>panel.evaluate(el=>el.scrollTop)).toBeGreaterThan(0);
    await expect(page.locator(".dz-center-top")).toBeInViewport();
    await page.getByRole("button",{name:"Close capability center"}).click();
  }
});

test("native request survives navigation without writing into a different conversation",async({page})=>{
  const a="00000000-0000-4000-8000-000000000081",b="00000000-0000-4000-8000-000000000082";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Navigation test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:a,title:"Chat A"},{id:b,title:"Chat B"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+a+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Original A"}]}}));
  await page.route("**/dz/v2/personal/conversations/"+b+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Original B"}]}}));
  let finish,received=false;
  const gate=new Promise(resolve=>finish=resolve);
  await page.route("**/dz/v2/personal/chat/stream",async r=>{
    expect(r.request().postDataJSON().conversation_id).toBe(a);received=true;await gate;
    await r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{conversation_id:a,message:"Result belongs to A",status:"completed"}})+"\n\n"});
  });
  await page.goto("/app");
  await page.getByRole("button",{name:"Chat A",exact:true}).click();
  await expect(page.getByText("Original A",{exact:true})).toBeVisible();
  await page.locator("#message-input").fill("Long request");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  try{
    await expect.poll(()=>received).toBe(true);
    await page.getByRole("button",{name:"Chat B",exact:true}).click();
    await expect(page.getByText("Original B",{exact:true})).toBeVisible();
    await expect(page.getByRole("button",{name:"Chat A",exact:true})).toHaveAttribute("data-request-state","running");
    await expect(page.getByRole("button",{name:"Running conversation",exact:true})).toHaveCount(0);
    await page.getByRole("button",{name:"Chat A",exact:true}).click();
    await expect(page.getByRole("region",{name:"Execution progress"})).toBeVisible();
    await page.getByRole("button",{name:"New chat",exact:true}).click();
    await page.locator("#message-input").fill("New draft");
    await page.getByRole("button",{name:"Chat B",exact:true}).click();
    await expect(page.getByText("Original B",{exact:true})).toBeVisible();
  }finally{finish();}
  await expect(page.getByRole("button",{name:"Chat A",exact:true})).toHaveAttribute("data-request-state","finished");
  await expect(page.getByRole("button",{name:"Previous request",exact:true})).toHaveCount(0);
  await expect(page.getByText("Original B",{exact:true})).toBeVisible();
  await expect(page.getByText("Result belongs to A",{exact:true})).toHaveCount(0);
  await page.getByRole("button",{name:"Chat A",exact:true}).click();
  await expect(page.getByText("Result belongs to A",{exact:true})).toBeVisible();
});

test("restored response differentiates observed source from unconfirmed hyperlink",async({page})=>{
  const id="00000000-0000-4000-8000-000000000083";
  const {createHash}=await import("node:crypto");
  const url="https://example.org/read",hash=createHash("sha256").update(url).digest("hex");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Source test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Sources test"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"[Read]("+url+") [Other](https://example.org/other)",source_hashes:{[hash]:"direct_read"}}]}}));
  await page.goto("/app");
  await page.getByRole("button",{name:"Sources test",exact:true}).click();
  await page.locator(".dz-response-links summary").click();
  await expect(page.locator(".dz-response-links").getByText("example.org · Page read",{exact:true})).toBeVisible();
  await expect(page.locator(".dz-response-links").getByText(/Retrieval unconfirmed/)).toHaveCount(0);
  await expect(page.locator(".message-content").getByRole("link",{name:"Other",exact:true})).toHaveAttribute("href","https://example.org/other");
});

test("automatic workflow-capable shell does not require manual tool toggles",async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true,automatic_workflow_selection:true,durable_workflows_enabled:true,computer_enabled:true,media_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Automatic workflow test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/chat/stream",r=>{
    const body=r.request().postDataJSON();
    expect(body.automatic_tools).toBe(true);
    expect(body.allow_durable).toBeUndefined();
    expect(body.message).toBe("Schedule a workflow to say hello");
    return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{message:"Workflow receipt",status:"completed"}})+"\n\n"});
  });
  await page.goto("/app");
  await expect(page.locator("#dz-tools-menu")).toBeHidden();
  await page.locator("#message-input").fill("Schedule a workflow to say hello");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  await expect(page.getByText("Workflow receipt",{exact:true})).toBeVisible();
});

// The test writes a valid stored ZIP fixture with CRCs; no Office application
// or external converter is required to verify actual binary readback.
function storedPreviewZip(entries){
  const local=[],central=[];let offset=0,centralSize=0;
  const crc32=bytes=>{let crc=0xffffffff;for(const v of bytes){crc^=v;for(let k=0;k<8;k++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}return (crc^0xffffffff)>>>0;};
  for(const [name,text] of Object.entries(entries)){
    const n=Buffer.from(name),data=Buffer.from(text),crc=crc32(data),head=Buffer.alloc(30),dir=Buffer.alloc(46);
    head.writeUInt32LE(0x04034b50);head.writeUInt16LE(20,4);head.writeUInt32LE(crc,14);head.writeUInt32LE(data.length,18);head.writeUInt32LE(data.length,22);head.writeUInt16LE(n.length,26);
    dir.writeUInt32LE(0x02014b50);dir.writeUInt16LE(20,4);dir.writeUInt16LE(20,6);dir.writeUInt32LE(crc,16);dir.writeUInt32LE(data.length,20);dir.writeUInt32LE(data.length,24);dir.writeUInt16LE(n.length,28);dir.writeUInt32LE(offset,42);
    local.push(head,n,data);central.push(dir,n);offset+=head.length+n.length+data.length;centralSize+=dir.length+n.length;
  }
  const end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50);end.writeUInt16LE(Object.keys(entries).length,8);end.writeUInt16LE(Object.keys(entries).length,10);end.writeUInt32LE(centralSize,12);end.writeUInt32LE(offset,16);
  return Buffer.concat([...local,...central,end]);
}
function previewPdfFixture(){
  const content="BT /F1 16 Tf 50 100 Td (Preview test) Tj ET";
  const objects=["<< /Type /Catalog /Pages 2 0 R >>","<< /Type /Pages /Kids [3 0 R] /Count 1 >>","<< /Type /Page /Parent 2 0 R /MediaBox [0 0 220 160] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>","<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>","<< /Length "+content.length+" >>\nstream\n"+content+"\nendstream"];
  let data="%PDF-1.4\n";const offsets=[0];
  for(let i=0;i<objects.length;i++){offsets.push(data.length);data+=(i+1)+" 0 obj\n"+objects[i]+"\nendobj\n";}
  const xref=data.length;data+="xref\n0 "+offsets.length+"\n0000000000 65535 f \n"+offsets.slice(1).map(o=>String(o).padStart(10,"0")+" 00000 n \n").join("")+"trailer\n<< /Root 1 0 R /Size "+offsets.length+" >>\nstartxref\n"+xref+"\n%%EOF\n";
  return Buffer.from(data);
}
test("binary Word, workbook, and PDF previews open actual owner-scoped files",async({page})=>{
  const id=i=>"00000000-0000-4000-8000-"+String(i).padStart(12,"0");
  const doc=storedPreviewZip({"[Content_Types].xml":"<Types/>","word/document.xml":'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Binary Word paragraph</w:t></w:r></w:p></w:body></w:document>'});
  const workbook=storedPreviewZip({"[Content_Types].xml":"<Types/>","xl/workbook.xml":'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Revenue" r:id="rId1"/></sheets></workbook>',"xl/_rels/workbook.xml.rels":'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',"xl/worksheets/sheet1.xml":'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Sales</t></is></c><c r="B1"><v>42</v></c></row></sheetData></worksheet>'});
  const pdf=previewPdfFixture();
  const fixtures=[{id:id(91),filename:"binary.docx",bytes:doc},{id:id(92),filename:"binary.xlsx",bytes:workbook},{id:id(93),filename:"binary.pdf",bytes:pdf}];
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Binary preview test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files:fixtures.map(f=>({id:f.id,filename:f.filename,size:f.bytes.length,direction:"upload"}))}}));
  for(const f of fixtures)await page.route("**/dz/v2/personal/files/"+f.id,r=>r.fulfill({contentType:"application/octet-stream",body:f.bytes}));
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Files",exact:true}).click();
  const dialog=page.locator('[aria-label="DragonZpyder file library"][role="region"],[aria-label="DragonZpyder file library"][role="dialog"]');
  const open=filename=>dialog.locator(".dz-center-row").filter({hasText:filename}).getByRole("button",{name:"Preview",exact:true}).click();
  await open("binary.docx");await expect(dialog.getByText("Binary Word paragraph",{exact:true})).toBeVisible();
  await dialog.getByRole("button",{name:"Close preview"}).click();
  await open("binary.xlsx");await expect(dialog.getByRole("combobox",{name:"Worksheet"})).toBeVisible();
  await expect(dialog.getByRole("region",{name:"Document data preview"}).getByText("42",{exact:true})).toBeVisible();
  await dialog.getByRole("button",{name:"Close preview"}).click();
  await open("binary.pdf");await expect(dialog.getByLabel("PDF page 1",{exact:true})).toBeVisible({timeout:20000});
});

test("two independent native chats can execute concurrently with isolated results",async({page})=>{
  const a="00000000-0000-4000-8000-000000000101",b="00000000-0000-4000-8000-000000000102";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Parallel test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:a,title:"First chat"},{id:b,title:"Second chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  for(const [id,title] of [[a,"History A"],[b,"History B"]])await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:title}]}}));
  const releases={},ids={};
  const gates=Object.fromEntries([a,b].map(id=>[id,new Promise(resolve=>releases[id]=resolve)]));
  await page.route("**/dz/v2/personal/chat/stream",async r=>{
    const body=r.request().postDataJSON();ids[body.conversation_id]=body.request_id;
    await gates[body.conversation_id];
    await r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{conversation_id:body.conversation_id,message:body.conversation_id===a?"Answer A":"Answer B",status:"completed"}})+"\n\n"});
  });
  let cancelled=null;
  await page.route("**/dz/v2/personal/requests/*/cancel",r=>{cancelled=new URL(r.request().url()).pathname.split("/").at(-2);return r.fulfill({json:{status:"accepted",cancel_requested:true}});});
  await page.goto("/app");
  const send=async(title,history,question)=>{
    await page.getByRole("button",{name:title,exact:true}).click();
    await expect(page.getByText(history,{exact:true})).toBeVisible();
    await page.locator("#message-input").fill(question);
    await page.locator("#composer").evaluate(form=>form.requestSubmit());
  };
  try{
    await send("First chat","History A","Task A");await expect.poll(()=>Boolean(ids[a])).toBe(true);
    await send("Second chat","History B","Task B");await expect.poll(()=>Boolean(ids[b])).toBe(true);
    expect(ids[a]).not.toBe(ids[b]);
    await expect.poll(()=>page.evaluate(()=>JSON.parse(sessionStorage.getItem("dz-v3-active-request")).length)).toBe(2);
    await page.getByRole("button",{name:"Stop running request"}).click();
    await expect.poll(()=>cancelled).toBe(ids[b]);
    releases[a]();
    await expect(page.getByRole("button",{name:"First chat",exact:true})).toHaveAttribute("data-request-state","finished");
    await expect(page.getByText("Answer A",{exact:true})).toHaveCount(0);
    releases[b]();
    await expect(page.getByText("Answer B",{exact:true})).toBeVisible();
    await page.getByRole("button",{name:"First chat",exact:true}).click();
    await expect(page.getByText("Answer A",{exact:true})).toBeVisible();
    await expect(page.getByText("Answer B",{exact:true})).toHaveCount(0);
  }finally{releases[a]();releases[b]();}
});


test("V4 account appearance reads remote revision and updates through same-origin API",async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"appearance-fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  let snapshot={revision:1,preferences:{theme:"dark",accent:"#eab308",navPosition:"top"}};
  const updates=[];
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"fixture",display_name:"Appearance test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/appearance",r=>{
    if(r.request().method()==="PATCH"){
      const body=r.request().postDataJSON();
      updates.push(body);
      expect(r.request().headers()["x-dz-csrf"]).toBe("appearance-fixture");
      expect(body.expected_revision).toBe(snapshot.revision);
      snapshot={revision:snapshot.revision+1,preferences:{...snapshot.preferences,...body.patch}};
    }
    return r.fulfill({json:snapshot});
  });
  await page.goto("/app");
  await expect(page.locator("html")).toHaveAttribute("data-workspace-theme","dark");
  await expect(page.locator("html")).toHaveAttribute("data-v4-nav","top");
  await expect.poll(()=>page.evaluate(()=>document.documentElement.style.getPropertyValue("--v4-pref-accent"))).toBe("#eab308");
  await page.locator("#workspace-theme-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("data-workspace-theme","light");
  expect(updates).toEqual([{expected_revision:1,patch:{theme:"light"}}]);
  snapshot={revision:3,preferences:{...snapshot.preferences,accent:"#438cf0",navPosition:"bottom"}};
  await expect(page.locator("html")).toHaveAttribute("data-v4-nav","bottom",{timeout:12000});
  await expect.poll(()=>page.evaluate(()=>document.documentElement.style.getPropertyValue("--v4-pref-accent"))).toBe("#438cf0");
  expect(updates).toHaveLength(1);
  snapshot={revision:4,preferences:{...snapshot.preferences,locale:"ar"}};
  const nav=page.getByRole("navigation",{name:"التنقل الرئيسي"});
  await expect(nav).toHaveAttribute("dir","rtl",{timeout:12000});
  await showAdvancedRail(page);
  await expect(nav.getByRole("button",{name:"المشاريع"})).toBeVisible();
  const quick=page.getByRole("button",{name:/ادرس موضوعًا/});
  await expect(quick).toBeVisible();
  let localizedRequest;
  await page.route("**/dz/v2/personal/chat",r=>{localizedRequest=r.request().postDataJSON();return r.fulfill({json:{dispatch:"dragonzpyder_first_party",message:"Localized response"}});});
  await quick.click();
  const localizedPrompt="ساعدني على فهم [الموضوع] بشرح بسيط وأمثلة واختبار قصير.";
  await expect(page.locator("#message-input")).toHaveValue(localizedPrompt);
  expect(localizedRequest).toBeUndefined();
  await page.locator("#send-button").click();
  await expect.poll(()=>localizedRequest?.message).toBe(localizedPrompt);
  await expect(page.getByText("Localized response",{exact:true})).toBeVisible();
  await expect(page.locator("#message-input")).toHaveAttribute("dir","auto");
  await page.getByRole("button",{name:"Toggle assistant panel",exact:true}).click();
  const context=page.getByRole("complementary",{name:"لوحة المساعد"});
  await expect(context).toHaveAttribute("dir","rtl");
  await expect(context.getByRole("button",{name:"السياق",exact:true})).toBeVisible();
  await context.getByRole("button",{name:"إغلاق لوحة المساعد",exact:true}).click();
  await expect(context).toHaveCount(0);
});

test("V4 project folders use persisted owner-scoped API and keep chat available",async({page})=>{
 const id="00000000-0000-4000-8000-000000000099", projects=[];
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada",id:"owner-a"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>{if(r.request().method()==="POST"){expect(r.request().headers()["x-dz-csrf"]).toBe("test-csrf");const data=r.request().postDataJSON();expect(Object.keys(data).sort()).toEqual(["id","name"]);projects.push({id,name:data.name,conversations:[]});return r.fulfill({json:{id,name:data.name}});}return r.fulfill({json:{projects}});});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 await expect(page.locator("#sidebar .v4-sidebar-heading #new-chat")).toBeVisible();
 await page.getByRole("button",{name:"Manage project folders"}).click();
 const panel=page.getByRole("region",{name:"Project folders"});
 await expect(panel.getByText("No projects yet.")).toBeVisible();
 await panel.getByRole("textbox",{name:"Project name"}).fill("Research");
 await panel.getByRole("button",{name:"Create project"}).click();
 await expect(panel.getByRole("heading",{name:"Research",exact:true})).toBeVisible();
 await panel.getByRole("button",{name:"Back to chat"}).click();
 const folder=page.locator("#sidebar .v4-sidebar-folder").filter({hasText:"Research"});
 await expect(folder).toHaveCount(1);
 await folder.locator("summary").click();
 await expect(folder.getByText("No chats yet")).toBeVisible();
 const draft=page.getByRole("textbox",{name:"Message DragonZpyder"});
 await expect(draft).toBeVisible();
 await draft.fill("Keep this draft while viewing tasks");
 await page.getByRole("button",{name:"Open scheduled tasks"}).click();
 await expect(page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true})).toHaveAttribute("aria-current","page");
 await page.getByRole("button",{name:"Close capability center"}).click();
 await expect(draft).toHaveValue("Keep this draft while viewing tasks");
});


test("workflow receipts are restored in their origin conversation once per execution",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000091";
  const other="00000000-0000-4000-8000-000000000092";
  const goal="00000000-0000-4000-8000-000000000093";
  const file={id:"00000000-0000-4000-8000-000000000094",filename:"pulse.csv",size:32};
  const row=(sequence,conversation=cid)=>({id:"workflow-result:"+goal+":"+sequence,conversation_id:conversation,
    goal_id:goal,sequence,content:"PULSE-OK",objective:"Recurring pulse",created_at:"2026-12-05T19:32:00Z",artifacts:sequence===0?[file]:[]});
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,durable_workflows_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Workflow test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Pulse chat",updated_at:"2026-12-05T19:32:00Z"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Schedule a pulse"}],artifacts:[file],workflow_results:[row(0),row(0),row(1),row(2,other)]}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/workflow-results",r=>r.fulfill({json:{workflow_results:[row(0),row(1),row(2,other),row(3)]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.goto("/app");
  await expect(page.getByText("Schedule a pulse",{exact:true})).toBeVisible();
  await expect(page.getByText("PULSE-OK",{exact:true})).toHaveCount(3,{timeout:20000});
  await expect(page.getByText("Recurring pulse",{exact:false})).toHaveCount(3);
  const attached=page.getByRole("region",{name:"Files from this response"});
  await expect(attached.getByRole("link",{name:"Download pulse.csv"})).toHaveAttribute("href","/dz/v2/personal/files/"+file.id);
  await expect(page.getByRole("link",{name:"Download pulse.csv"})).toHaveCount(1);
});

test("V4 memory recall filter uses owner-scoped records without changing recall permission",async({page})=>{
  const memories=[{id:"00000000-0000-4000-8000-000000000081",content:"Prefer concise examples",recall_in_chat:true,sha256:"a".repeat(64)},{id:"00000000-0000-4000-8000-000000000082",content:"Stored project note",recall_in_chat:false,sha256:"b".repeat(64)}];
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Memory test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  const methods=[];
  await page.route("**/dz/v2/personal/memory",r=>{methods.push(r.request().method());return r.fulfill({json:{memories}});});
  await page.goto("/app");
  await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Personal memory"}).click();
  const panel=page.getByRole("region",{name:"Personal memory"});
  await expect(panel.getByText("Prefer concise examples",{exact:true})).toBeVisible();
  await expect(panel.getByText("Stored project note",{exact:true})).toBeVisible();
  await panel.getByRole("group",{name:"Memory recall filter"}).getByRole("button",{name:"Recall allowed",exact:true}).click();
  await expect(panel.getByText("Stored project note",{exact:true})).toHaveCount(0);
  await panel.getByRole("searchbox",{name:"Search memories"}).fill("missing");
  await expect(panel.getByText("No matching memories.")).toBeVisible();
  expect(methods).toEqual(["GET"]);
});

test("V4 Computer reads real owner allocation counts without promising live execution",async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{computer_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Computer test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  let reads=0;
  await page.route("**/dz/v2/personal/computer/allocations",r=>{
    expect(r.request().method()).toBe("GET");
    reads++;
    return r.fulfill({json:{source:"owner_allocation_ledger",reserved:1,active:2,uncertain:3,retained:1,observed_at:"2026-12-05T20:00:00Z",live_runtime_verified:false}});
  });
  let liveChecks=0;
  await page.route("**/dz/v2/personal/computer/sessions",r=>{liveChecks++;return r.fulfill({json:{sessions:[{run_id:"fixture",recorded_state:"active",live_verified:true,live_state:"active",expires_at:null}],truncated:false,observed_at:"2026-12-05T20:00:00Z"}});});
  let commands=0;
  await page.route("**/dz/v2/personal/computer/command",r=>{commands++;expect(r.request().method()).toBe("POST");const b=r.request().postDataJSON();expect(b.command).toBe("printf fixture");expect(r.request().headers()["x-dz-csrf"]).toBe("fixture");return r.fulfill({json:{command_id:b.command_id,outcome:"returned",exit_code:0,stdout:"fixture",cleanup_confirmed:true}});});
  await page.goto("/app");
  await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Computer",exact:true}).click();
  const computer=page.getByRole("region",{name:"Computer workspace"});
  await computer.getByText("Execution status and technical details",{exact:true}).click();
  await expect(computer.getByText("1 retained lease records")).toBeVisible();
  await computer.getByRole("button",{name:"Check live sessions"}).click();
  await expect(computer.getByText("Runtime: active · Record: active")).toBeVisible();
  expect(liveChecks).toBe(1);
  const terminal=computer.getByRole("region",{name:"Isolated command console"});
  await terminal.getByLabel("Shell command").fill("printf fixture");
  expect(commands).toBe(0);
  await terminal.getByRole("button",{name:"Run command",exact:true}).click();
  await expect(terminal.getByRole("region",{name:"Command result"})).toContainText("Cleanup confirmed");
  await expect(terminal.getByRole("button",{name:"Stop command",exact:true})).toHaveCount(0);
  expect(commands).toBe(1);
  await expect(computer.getByText(/not live machine or process telemetry/)).toBeVisible();
  await computer.getByRole("button",{name:"Refresh computer status"}).click();
  await expect.poll(()=>reads).toBeGreaterThanOrEqual(2);
  await computer.getByRole("button",{name:"Open chat",exact:true}).click();
  await expect(page.getByRole("textbox",{name:"Message DragonZpyder"})).toBeVisible();
});

for(const testCase of [
  {state:"cancelled",cancelled:true,cleanup_confirmed:true,expected:"Stop confirmed; process cleanup confirmed.",terminalCancelled:true},
  {state:"already_completed",cancelled:false,cleanup_confirmed:true,expected:"Command already completed before the stop; process cleanup confirmed."},
  {state:"not_active",cancelled:false,cleanup_confirmed:false,expected:"No active command was confirmed"},
  {state:"unconfirmed",cancelled:false,cleanup_confirmed:false,expected:"Stop outcome unconfirmed."},
  {state:"cancelled",cancelled:true,cleanup_confirmed:false,expected:"Stop outcome unconfirmed.",invalid:true}
]){
 test("Computer command Stop requires server receipt: "+testCase.state+(testCase.invalid?" (inconsistent)":"") ,async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{computer_enabled:true,computer_shell_cancellation_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Computer stop fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/computer/allocations",r=>r.fulfill({json:{source:"owner_allocation_ledger",reserved:0,active:0,uncertain:0,retained:0,observed_at:"2026-12-05T20:00:00Z",live_runtime_verified:false}}));
  let commandId,stopRequests=0,commandRequestFailed=false,releaseCommand,releaseStop;
  const commandGate=new Promise(resolve=>releaseCommand=resolve);
  const stopGate=new Promise(resolve=>releaseStop=resolve);
  page.on("requestfailed",req=>{if(req.url().endsWith("/computer/command"))commandRequestFailed=true;});
  await page.route("**/dz/v2/personal/computer/command",async r=>{
    expect(r.request().headers()["x-dz-csrf"]).toBe("fixture");
    commandId=r.request().postDataJSON().command_id;
    await commandGate;
    return r.fulfill({json:{command_id:commandId,outcome:"returned",exit_code:0,stdout:"fixture terminal receipt",cleanup_confirmed:true,cancelled:testCase.terminalCancelled===true}});
  });
  await page.route("**/dz/v2/personal/computer/command/cancel",async r=>{
    stopRequests++;
    expect(r.request().method()).toBe("POST");
    expect(r.request().headers()["x-dz-csrf"]).toBe("fixture");
    expect(r.request().postDataJSON()).toEqual({command_id:commandId});
    await stopGate;
    return r.fulfill({json:{command_id:commandId,state:testCase.state,cancelled:testCase.cancelled,cleanup_confirmed:testCase.cleanup_confirmed}});
  });
  await page.goto("/app");await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Computer",exact:true}).click();
  const terminal=page.getByRole("region",{name:"Isolated command console"});
  await terminal.getByLabel("Shell command").fill("printf fixture");
  await expect(terminal.getByRole("button",{name:"Stop command",exact:true})).toHaveCount(0);
  await terminal.getByRole("button",{name:"Run command",exact:true}).click();
  await expect.poll(()=>commandId).toMatch(/^[a-f0-9-]{36}$/);
  await terminal.getByRole("button",{name:"Stop command",exact:true}).click();
  await expect(terminal.getByRole("button",{name:"Stopping…",exact:true})).toBeDisabled();
  await expect(terminal.getByRole("status")).toContainText("Requesting stop");
  await expect(terminal.getByText("Stop confirmed; process cleanup confirmed.",{exact:false})).toHaveCount(0);
  releaseStop();
  await expect(terminal.getByRole("status")).toContainText(testCase.expected);
  await expect(terminal.getByRole("button",{name:"Running…",exact:true})).toBeDisabled();
  await expect(terminal.getByRole("region",{name:"Command result"})).toHaveCount(0);
  releaseCommand();
  await expect(terminal.getByRole("region",{name:"Command result"})).toContainText("fixture terminal receipt");
  await expect(terminal.getByRole("button",{name:"Run command",exact:true})).toBeEnabled();
  await expect(terminal.getByRole("button",{name:"Stop command",exact:true})).toHaveCount(0);
  expect(stopRequests).toBe(1);expect(commandRequestFailed).toBe(false);
 });
}

test("Computer Chromium snapshot uses selected file digest and verified PNG only",async({page})=>{
  const {createHash}=await import("node:crypto");
  const id="00000000-0000-4000-8000-000000000081", outputId="00000000-0000-4000-8000-000000000082";
  const sourceHash="a".repeat(64);
  const png=Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+kvioAAAAASUVORK5CYII=","base64");
  const digest=createHash("sha256").update(png).digest("hex");
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{computer_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Computer preview fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/computer/allocations",r=>r.fulfill({json:{source:"owner_allocation_ledger",reserved:0,active:0,uncertain:0,retained:0,observed_at:"2026-12-05T20:00:00Z",live_runtime_verified:false}}));
  let scans=0,renders=0,reads=0;
  await page.route("**/dz/v2/personal/files?offset=0&limit=100",r=>{
    scans++;expect(r.request().method()).toBe("GET");
    return r.fulfill({json:{files:[{id,filename:"page.html",sha256:sourceHash,size:200,content_type:"text/html"},{id:outputId,filename:"no.png",sha256:digest,size:200,content_type:"image/png"}]}});
  });
  await page.route("**/dz/v2/personal/computer/browser-preview",r=>{
    renders++;const b=r.request().postDataJSON();
    expect(b.artifact_id).toBe(id);expect(b.expected_sha256).toBe(sourceHash);expect(Object.keys(b).sort()).toEqual(["artifact_id","command_id","expected_sha256"]);expect(r.request().headers()["x-dz-csrf"]).toBe("fixture");
    return r.fulfill({json:{command_id:b.command_id,source_id:id,source_sha256:sourceHash,outcome:"rendered",cleanup_confirmed:true,render_mode:"static_offline",javascript_enabled:false,width:960,height:640,artifact:{id:outputId,filename:"browser-preview.png",content_type:"image/png",sha256:digest,size:png.length}}});
  });
  await page.route("**/dz/v2/personal/files/"+outputId,r=>{reads++;return r.fulfill({body:png,contentType:"application/octet-stream"});});
  await page.goto("/app");await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Computer",exact:true}).click();
  const panel=page.getByRole("region",{name:"Offline Chromium preview"});
  await expect(panel).toBeVisible();expect(renders).toBe(0);expect(scans).toBe(0);
  await panel.getByRole("button",{name:"Find HTML files"}).click();
  await panel.getByLabel("HTML file").selectOption(id);expect(scans).toBe(1);expect(renders).toBe(0);
  await panel.getByRole("button",{name:"Render and save PNG"}).click();
  await expect(panel.locator('[aria-label="Rendered Chromium screenshot"]')).toContainText("Static screenshot saved to Files.");
  await expect(panel.locator("img")).toBeVisible();expect(reads).toBe(1);expect(renders).toBe(1);
  await expect(panel.locator("iframe")).toHaveCount(0);
});

test("V4 declarative response widgets are bounded, local and safely fall back",async({page})=>{
  const id="00000000-0000-4000-8000-000000000071";
  const fence=data=>["```dz-ui",JSON.stringify(data),"```"].join("\n");
  const metrics={version:1,type:"metrics",title:"Summary metrics",items:[{label:"Total",value:"12 files"}]};
  const checklist={version:1,type:"checklist",title:"Review checklist",items:[{label:"Read the report"},{label:"Check the source"}]};
  const bad={version:1,type:"checklist",title:"Rejected widget",items:[{label:"Not an action",url:"https://example.invalid/"}]};
  const bar={version:1,type:"bar",title:"Recorded quantities",items:[{label:"First",value:4},{label:"Second",value:8}]};
  const content=["Useful explanation.",fence(bad),fence(metrics),fence(checklist),fence(bar),fence({...metrics,title:"Fourth widget"})].join("\n\n");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"UI test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Visual response"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content}]}}));
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Visual response",exact:true}).click();
  await expect(page.getByText("Useful explanation.",{exact:true})).toBeVisible();
  await expect(page.getByRole("region",{name:"Summary metrics"}).getByText("12 files")).toBeVisible();
  const list=page.getByRole("region",{name:"Review checklist"});
  await list.getByRole("checkbox",{name:"Read the report"}).check();
  await expect(list.getByText("1 of 2 checked · local to this view")).toBeVisible();
  await expect(page.getByRole("region",{name:"Recorded quantities"}).locator("meter")).toHaveCount(2);
  await expect(page.getByRole("region",{name:"Fourth widget"}).getByText("12 files")).toBeVisible();
  await expect(page.getByRole("region",{name:"Rejected widget"})).toHaveCount(0);
  await expect(page.locator(".message-content").getByText(/Rejected widget/)).toBeVisible();
  await expect(page.locator(".v4-generated-ui a")).toHaveCount(0);
});

test("V4 rich UI supports responsive layouts, exact data, local input and rejects unsafe schemas",async({page})=>{
  const id="00000000-0000-4000-8000-000000000072";
  const ui=(type,title,props)=>({version:2,type,title,...props});
  const fence=data=>["```dz-ui",JSON.stringify(data),"```"].join("\n");
  const metrics=ui("metrics","Headline",{items:[{label:"Total",value:"30"}]});
  const chart=ui("line","Monthly trend",{items:[{label:"Jan",value:-5},{label:"Feb",value:0},{label:"Mar",value:12}]});
  const donut=ui("donut","Composition",{items:[{label:"A",value:20},{label:"B",value:10}]});
  const table=ui("table","Exact data",{columns:["Name","Value"],rows:[["Measured",123456789.123]]});
  const dashboard=ui("layout","Results dashboard",{columns:2,children:[metrics,chart,donut,table]});
  const plan=ui("layout","Plan",{columns:2,children:[
    ui("timeline","Stages",{items:[{label:"Research",detail:"Collect sources.",status:"pending"}]}),
    ui("cards","Alternatives",{items:[{label:"Option A",detail:"Simple approach."}]}),
    ui("accordion","Details",{items:[{label:"Why this?",detail:"Additional context."}]}),
    ui("checklist","Review",{items:[{label:"Read report"}]})]});
  const worksheet=ui("layout","Worksheet",{columns:2,children:[
    ui("calculator","Adjust budget",{operation:"product",inputs:[{label:"Units",initial:3},{label:"Unit cost",initial:10}],resultLabel:"Total cost"}),
    ui("form","Preferences",{fields:[{label:"Mode",type:"choice",options:["Basic","Advanced"],initial:"Basic"},{label:"Enabled",type:"toggle",initial:false},{label:"Count",type:"range",min:0,max:10,step:1,initial:4},{label:"Note",type:"text",initial:""}]}),
    ui("bar","Comparison",{items:[{label:"First",value:4},{label:"Second",value:8}]})]});
  const invalidNested=ui("layout","Rejected nesting",{columns:2,children:[dashboard]});
  const invalidAction=ui("form","Rejected action",{fields:[{label:"Action",type:"text",initial:"",url:"https://example.invalid/"}]});
  const invalidNumber=ui("donut","Rejected zero total",{items:[{label:"A",value:0},{label:"B",value:0}]});
  const invalidFormula=ui("calculator","Rejected expression",{operation:"eval",inputs:[{label:"A",initial:1},{label:"B",initial:2}],resultLabel:"Result"});
  const content=["Compare the illustrative values.",fence(invalidNested),fence(invalidAction),fence(invalidNumber),fence(invalidFormula),fence(dashboard),fence(plan),fence(worksheet)].join("\n\n");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Rich UI fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Rich presentation"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content}]}}));
  let submissions=0;
  await page.route("**/dz/v2/personal/chat*",r=>{submissions++;return r.fulfill({status:500});});
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Rich presentation",exact:true}).click();
  const dash=page.getByRole("region",{name:"Results dashboard",exact:true});
  await expect(dash.getByRole("region",{name:"Monthly trend"}).locator("svg polyline")).toHaveCount(1);
  await expect(dash.getByRole("region",{name:"Composition"}).getByText("20 · 66.7%")).toBeVisible();
  await expect(dash.getByRole("region",{name:"Exact data"}).getByRole("cell",{name:"123456789.123"})).toBeVisible();
  const details=page.getByRole("region",{name:"Details",exact:true});
  await details.getByText("Why this?",{exact:true}).click();
  await expect(details.getByText("Additional context.")).toBeVisible();
  const calc=page.getByRole("region",{name:"Adjust budget",exact:true});
  await expect(calc.locator("output")).toHaveText("30");
  await calc.getByRole("spinbutton",{name:"Units"}).fill("5");
  await expect(calc.locator("output")).toHaveText("50");
  const form=page.getByRole("region",{name:"Preferences",exact:true});
  await form.getByRole("combobox",{name:"Mode"}).selectOption("Advanced");
  await form.getByRole("checkbox",{name:"Enabled"}).check();
  await form.getByRole("textbox",{name:"Note"}).fill("Local only");
  await form.getByRole("button",{name:"Reset inputs"}).click();
  await expect(form.getByRole("combobox",{name:"Mode"})).toHaveValue("Basic");
  await expect(form.getByRole("checkbox",{name:"Enabled"})).not.toBeChecked();
  await expect(form.getByRole("textbox",{name:"Note"})).toHaveValue("");
  for(const name of ["Rejected nesting","Rejected action","Rejected zero total","Rejected expression"]){
    await expect(page.getByRole("region",{name,exact:true})).toHaveCount(0);
  }
  await expect(page.locator(".v4-generated-ui a")).toHaveCount(0);
  await expect(page.locator(".v4-generated-ui form")).toHaveCount(0);
  expect(submissions).toBe(0);
  await page.setViewportSize({width:390,height:844});
  await expect(dash.locator(".v4-generated-layout").first()).toHaveCSS("grid-template-columns",/^[0-9.]+px$/);
});

test("V4 governed reply widgets preserve drafts and send only through explicit chat submission",async({page})=>{
  const id="00000000-0000-4000-8000-000000000073";
  const second="00000000-0000-4000-8000-000000000074";
  const ui=(type,title,props)=>({version:3,type,title,...props});
  const fence=data=>["```dz-ui",JSON.stringify(data),"```"].join("\n");
  const choices=ui("reply_choices","Choose format",{options:["PDF","Slides"]});
  const form=ui("reply_form","Report preferences",{fields:[{label:"Length",type:"choice",options:["Brief","Detailed"],initial:"Brief"},{label:"Topic",type:"text",initial:"Research"}]});
  const list=ui("reply_checklist","Include sections",{items:[{label:"Methods"},{label:"Results"}]});
  const bad={...choices,title:"Hidden action",action:"approve",destination:"other"};
  const invalidLayout={version:2,type:"layout",title:"Rejected mixed version",columns:1,children:[choices]};
  const content=["Choose what to include.",fence(bad),fence(invalidLayout),fence(choices),fence(form),fence(list)].join("\n\n");
  const sent=[];
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Reply fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Original chat"},{id:second,title:"Other chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content}]}}));
  await page.route("**/dz/v2/personal/conversations/"+second+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Other conversation."}]}}));
  await page.route("**/dz/v2/personal/chat",r=>{sent.push(r.request().postDataJSON());return r.fulfill({json:{conversation_id:id,message:"Received your selected values."}});});
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Original chat",exact:true}).click();
  const widget=page.getByRole("region",{name:"Choose format",exact:true});
  const composer=page.getByRole("textbox",{name:"Message DragonZpyder"});
  await expect(widget.getByRole("button",{name:"Review reply in composer"})).toBeDisabled();
  await widget.getByRole("button",{name:"Slides",exact:true}).click();
  await composer.fill("Existing draft");
  await widget.getByRole("button",{name:"Review reply in composer"}).click();
  await expect(composer).toHaveValue("Existing draft");
  await expect(widget.getByText(/existing draft, attachments or tool selections are preserved/)).toBeVisible();
  await composer.fill("");
  await widget.getByRole("button",{name:"Review reply in composer"}).click();
  await expect(composer).toHaveValue(/"value": "Slides"/);
  expect(sent).toHaveLength(0);
  await page.locator("#sidebar").getByRole("button",{name:"Other chat",exact:true}).click();
  await expect(composer).toHaveValue("");
  await expect(page.getByRole("region",{name:"Choose format",exact:true})).toHaveCount(0);
  await page.locator("#sidebar").getByRole("button",{name:"Original chat",exact:true}).click();
  await expect(composer).toHaveValue(/"value": "Slides"/);
  await composer.fill("");
  const prefs=page.getByRole("region",{name:"Report preferences",exact:true});
  await prefs.getByRole("combobox",{name:"Length"}).selectOption("Detailed");
  await prefs.getByRole("textbox",{name:"Topic"}).fill("Physics");
  await prefs.getByRole("button",{name:"Review reply in composer"}).click();
  await expect(composer).toHaveValue(/"value": "Physics"/);
  await expect(composer).toHaveValue(/"value": "Detailed"/);
  expect(sent).toHaveLength(0);
  await composer.fill("");
  const checks=page.getByRole("region",{name:"Include sections",exact:true});
  await checks.getByRole("checkbox",{name:"Methods"}).check();
  await checks.getByRole("button",{name:"Review reply in composer"}).click();
  const draft=await composer.inputValue();
  expect(draft).toContain('"value": true');
  expect(draft).toContain('"value": false');
  expect(draft).toContain('"label": "Methods"');
  expect(sent).toHaveLength(0);
  await expect(page.getByRole("region",{name:"Hidden action",exact:true})).toHaveCount(0);
  await expect(page.getByRole("region",{name:"Rejected mixed version",exact:true})).toHaveCount(0);
  await page.getByRole("button",{name:"Send message",exact:true}).click();
  await expect.poll(()=>sent.length).toBe(1);
  expect(sent[0].conversation_id).toBe(id);
  expect(sent[0].message).toBe(draft);
});

test("V4 live records use only explicit owner-scoped reads and native navigation",async({page})=>{
  const id="00000000-0000-4000-8000-000000000075";
  const second="00000000-0000-4000-8000-000000000076";
  const record="00000000-0000-4000-8000-000000000077";
  const ui=(source,title)=>({version:4,type:"live_records",source,title});
  const fence=data=>["```dz-ui",JSON.stringify(data),"```"].join("\n");
  const dashboard={version:4,type:"layout",title:"Account records",columns:2,children:[ui("workflows","Workflow records"),ui("files","File records"),ui("computer","Allocation records"),ui("connections","App records")]};
  const content=["Review the current records.",fence({...ui("files","Rejected endpoint"),url:"/dz/internal/mcp/actions"}),fence(ui("unknown","Rejected source")),fence({version:3,type:"layout",title:"Rejected version",columns:1,children:[ui("files","Nested source")]}),fence(dashboard),fence(ui("projects","Project records"))].join("\n\n");
  const reads={workflows:0,files:0,computer:0,connections:0,projects:0};
  let failed=false,mutations=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Live records fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Live records chat"},{id:second,title:"Other chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content}]}}));
  await page.route("**/dz/v2/personal/conversations/"+second+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Other conversation."}]}}));
  const sources=[
    ["workflows","**/dz/v2/personal/workflows",{workflows:[{goal_id:record,objective:"Research run",state:"inflight",completed_phases:1,total_phases:3}]}],
    ["files","**/dz/v2/personal/files",{files:[{id:record,filename:"report.pdf",direction:"generated",size:120}],next_offset:10}],
    ["computer","**/dz/v2/personal/computer/allocations",{source:"owner_allocation_ledger",reserved:1,active:2,uncertain:3,retained:1,observed_at:"2026-12-05T20:00:00Z",live_runtime_verified:false}],
    ["connections","**/dz/internal/mcp/connections",{connections:[{connection_id:"c"+"a".repeat(30),provider_id:"fixture",label:"Research account",status:"active",credentials:"DO_NOT_RENDER"}]}],
    ["projects","**/dz/v2/personal/projects",{projects:[{id:record,name:"Physics",conversations:[{id,title:"Private chat title"}]}]}]
  ];
  for(const [name,route,payload] of sources)await page.route(route,r=>{
    if(r.request().method()!=="GET"){mutations++;return r.fulfill({status:405});}
    reads[name]++;
    return name==="files"&&failed?r.fulfill({status:503,json:{detail:"Unavailable"}}):r.fulfill({json:payload});
  });
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Live records chat",exact:true}).click();
  const widgets=["Workflow records","File records","Allocation records","App records","Project records"].map(name=>page.getByRole("region",{name,exact:true}));
  for(const widget of widgets)await expect(widget.getByRole("button",{name:"Load current records"})).toBeVisible();
  // Projects may also be retrieved by the existing sidebar, independently.
  for(const name of ["workflows","files","computer","connections"])expect(reads[name]).toBe(0);
  for(const widget of widgets)await widget.getByRole("button",{name:"Load current records"}).click();
  await expect(widgets[0].getByText("Research run",{exact:true})).toBeVisible();
  await expect(widgets[0].getByText(/1 \/ 3 phases recorded/)).toBeVisible();
  await expect(widgets[1].getByText("report.pdf",{exact:true})).toBeVisible();
  await expect(widgets[1].getByText(/Additional records may be available/)).toBeVisible();
  await expect(widgets[2].getByText("Uncertain cleanup",{exact:true})).toBeVisible();
  await expect(widgets[2].getByText("3",{exact:true})).toBeVisible();
  await expect(widgets[3].getByText("Research account",{exact:true})).toBeVisible();
  await expect(widgets[3].getByText("DO_NOT_RENDER",{exact:true})).toHaveCount(0);
  await expect(widgets[4].getByText("Physics",{exact:true})).toBeVisible();
  await expect(widgets[4].getByText("1 returned chats",{exact:true})).toBeVisible();
  await expect(widgets[4].getByText("Private chat title",{exact:true})).toHaveCount(0);
  for(const name of ["Rejected endpoint","Rejected source","Rejected version"])await expect(page.getByRole("region",{name,exact:true})).toHaveCount(0);
  failed=true;
  await widgets[1].getByRole("button",{name:"Refresh records"}).click();
  await expect(widgets[1].getByRole("alert")).toHaveText("Source unavailable. No current records confirmed.");
  await expect(widgets[1].getByText("report.pdf",{exact:true})).toHaveCount(0);
  failed=false;
  await widgets[2].getByRole("button",{name:"Open workspace"}).click();
  await expect(page.getByRole("region",{name:"Computer workspace"})).toBeVisible();
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Chat",exact:true}).click();
  await expect(widgets[2].getByRole("button",{name:"Load current records"})).toBeVisible();
  await expect(widgets[2].getByText("Uncertain cleanup",{exact:true})).toHaveCount(0);
  await page.locator("#sidebar").getByRole("button",{name:"Other chat",exact:true}).click();
  await expect(widgets[0]).toHaveCount(0);
  expect(mutations).toBe(0);
});

test("Widget values are explicitly remembered per receipt and conversation, not for text inputs",async({page})=>{
  const id="00000000-0000-4000-8000-000000000081";
  const second="00000000-0000-4000-8000-000000000082";
  const receipt="00000000-0000-4000-8000-000000000083";
  const otherReceipt="00000000-0000-4000-8000-000000000084";
  const fence=data=>["```dz-ui",JSON.stringify(data),"```"].join("\n");
  const content=[
    fence({version:2,type:"checklist",title:"Review",items:[{label:"Verify values"},{label:"Read sources"}]}),
    fence({version:2,type:"calculator",title:"Budget",operation:"product",inputs:[{label:"Units",initial:2},{label:"Price",initial:10}],resultLabel:"Total"}),
    fence({version:3,type:"reply_form",title:"Notes",fields:[{label:"Note",type:"text",initial:""}]})
  ].join("\n\n");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"State test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"First state chat"},{id:second,title:"Second state chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content,widget_request_id:receipt}]}}));
  await page.route("**/dz/v2/personal/conversations/"+second+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content,widget_request_id:otherReceipt}]}}));
  let sends=0;
  await page.route("**/dz/v2/personal/chat*",r=>{sends++;return r.fulfill({status:500});});
  await page.goto("/app");
  const select=title=>page.locator("#sidebar").getByRole("button",{name:title,exact:true}).click();
  await select("First state chat");
  const list=page.getByRole("region",{name:"Review",exact:true});
  const calc=page.getByRole("region",{name:"Budget",exact:true});
  const notes=page.getByRole("region",{name:"Notes",exact:true});
  await list.getByRole("checkbox",{name:"Verify values"}).check();
  await list.getByRole("button",{name:"Remember values for this session"}).click();
  await calc.getByRole("spinbutton",{name:"Units"}).fill("5");
  await calc.getByRole("button",{name:"Remember values for this session"}).click();
  await notes.getByRole("textbox",{name:"Note"}).fill("Not remembered");
  await expect(notes.getByRole("button",{name:"Remember values for this session"})).toHaveCount(0);
  await select("Second state chat");
  await expect(list.getByRole("checkbox",{name:"Verify values"})).not.toBeChecked();
  await expect(calc.locator("output")).toHaveText("20");
  await select("First state chat");
  await expect(list.getByRole("checkbox",{name:"Verify values"})).toBeChecked();
  await expect(calc.locator("output")).toHaveText("50");
  await expect(notes.getByRole("textbox",{name:"Note"})).toHaveValue("");
  await list.getByRole("button",{name:"Forget remembered values"}).click();
  await select("Second state chat");
  await select("First state chat");
  await expect(list.getByRole("checkbox",{name:"Verify values"})).not.toBeChecked();
  expect(sends).toBe(0);
  await page.reload();
  await select("First state chat");
  await expect(calc.locator("output")).toHaveText("20");
});

test("Generated action review uses real approval records and exact one-shot provider continuation",async({page})=>{
  const id="00000000-0000-4000-8000-000000000091";
  const other="00000000-0000-4000-8000-000000000092";
  const aid="00000000-0000-4000-8000-000000000093";
  const digest="a".repeat(64),newDigest="b".repeat(64);
  const widget={version:5,type:"action_review",title:"Review pending operations"};
  const fence=data=>["```dz-ui",JSON.stringify(data),"```"].join("\n");
  const content=["Review your account-wide approvals.",fence({...widget,title:"Rejected injection",action_id:aid,arguments:{amount:999}}),fence(widget)].join("\n\n");
  let record={action_id:aid,state:"pending",approval_digest:digest,expires_at:"2099-01-01T00:00:00Z",connection_id:"c"+"a".repeat(30),account_label:"Test account",provider_id:"fixture",tool_name:"create_report",arguments:{title:"Original report"},required_scopes:["report:write"],question:null};
  let reads=0;const posts=[];let uncertain=false;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Approval fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Action review chat"},{id:other,title:"Other action chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content}]}}));
  await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Other chat."}]}}));
  await page.route("**/dz/internal/mcp/actions",r=>{expect(r.request().method()).toBe("GET");reads++;return r.fulfill({json:{enabled:true,actions:[record]}});});
  await page.route("**/dz/internal/mcp/actions/"+aid+"/approve",r=>{
    expect(r.request().method()).toBe("POST");
    posts.push({body:r.request().postDataJSON(),csrf:r.request().headers()["x-dz-csrf"]});
    if(uncertain)return r.fulfill({status:503,json:{detail:"Outcome unconfirmed"}});
    record={...record,approval_digest:newDigest,question:{round:1,message:"Choose a report format.",schema:{type:"object",properties:{format:{type:"string",enum:["PDF","HTML"]}},required:["format"],additionalProperties:false}}};
    return r.fulfill({json:record});
  });
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Action review chat",exact:true}).click();
  const panel=page.getByRole("region",{name:"Review pending operations",exact:true});
  await expect(panel.getByRole("button",{name:"Load action reviews"})).toBeVisible();
  expect(reads).toBe(0);
  expect(posts).toHaveLength(0);
  await expect(page.getByRole("region",{name:"Rejected injection",exact:true})).toHaveCount(0);
  await panel.getByRole("button",{name:"Load action reviews"}).click();
  await expect(panel.getByText("fixture · create_report",{exact:true})).toBeVisible();
  await expect(panel.locator("pre")).toContainText("Original report");
  await expect(panel.getByText(/Account-wide external action review/)).toBeVisible();
  page.once("dialog",d=>d.dismiss());
  await panel.getByRole("button",{name:"Approve once",exact:true}).click();
  expect(posts).toHaveLength(0);
  page.once("dialog",d=>d.accept());
  await panel.getByRole("button",{name:"Approve once",exact:true}).click();
  await expect.poll(()=>posts.length).toBe(1);
  expect(posts[0]).toEqual({body:{approval_digest:digest},csrf:"test-csrf"});
  const question=panel.getByRole("region",{name:"Provider question",exact:true});
  await expect(question.getByRole("button",{name:"Submit answers and continue once"})).toBeDisabled();
  await question.getByRole("combobox",{name:/format/}).selectOption("1");
  uncertain=true;
  page.once("dialog",d=>d.accept());
  await question.getByRole("button",{name:"Submit answers and continue once"}).click();
  await expect.poll(()=>posts.length).toBe(2);
  expect(posts[1]).toEqual({body:{approval_digest:newDigest,answers:{format:"HTML"}},csrf:"test-csrf"});
  await expect(panel.getByRole("alert")).toContainText("Action outcome unconfirmed");
  await expect(panel.getByRole("button",{name:"Submit answers and continue once"})).toHaveCount(0);
  await expect(panel.getByRole("button",{name:"Approve once"})).toHaveCount(0);
  await page.locator("#sidebar").getByRole("button",{name:"Other action chat",exact:true}).click();
  await expect(panel).toHaveCount(0);
  expect(posts).toHaveLength(2);
  let cancelled=0;
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[]}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[]}}));
  await page.route("**/dz/internal/mcp/actions/"+aid+"/cancel",r=>{
    expect(r.request().method()).toBe("POST");
    expect(r.request().headers()["x-dz-csrf"]).toBe("test-csrf");
    cancelled++;record={...record,state:"cancelled",question:null};
    return r.fulfill({json:record});
  });
  await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
  const workspace=page.getByRole("region",{name:"DragonZpyder MCP connections"});
  const review=workspace.getByRole("region",{name:"External action approvals"});
  await expect(review.getByRole("region",{name:"Provider question"})).toBeVisible();
  await review.getByRole("button",{name:"Stop continuation"}).click();
  await expect.poll(()=>cancelled).toBe(1);
  await review.getByText("Recent action history (1)",{exact:true}).click();
  await expect(review.getByText(/cancelled · expires/)).toBeVisible();
  expect(posts).toHaveLength(2);
});

test("Streaming GenUI previews only complete presentation blocks and reconciles final receipts",async({page})=>{
  const id="00000000-0000-4000-8000-000000000095";
  const fence=data=>["```dz-ui",JSON.stringify(data),"```"].join("\n");
  const preview=fence({version:2,type:"metrics",title:"Provisional metrics",items:[{label:"Count",value:"7"}]});
  const action=fence({version:5,type:"action_review",title:"Deferred approval"});
  const receipt=fence({version:6,type:"execution_records",title:"Recorded execution"});
  await page.addInitScript(()=>{
    const original=window.fetch.bind(window);
    window.fetch=(input,init)=>{
      if(input==="/dz/v2/personal/chat/stream"){
        const encoder=new TextEncoder();
        const stream=new ReadableStream({start(controller){window.__widgetStream=event=>controller.enqueue(encoder.encode("data: "+JSON.stringify(event)+"\n\n"));}});
        return Promise.resolve(new Response(stream,{headers:{"Content-Type":"text/event-stream"}}));
      }
      return original(input,init);
    };
  });
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Streaming UI fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Stream chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[]}}));
  let approvalReads=0;
  await page.route("**/dz/internal/mcp/actions",r=>{approvalReads++;return r.fulfill({json:{enabled:true,actions:[]}});});
  await page.goto("/app");
  await page.getByRole("button",{name:"Stream chat",exact:true}).click();
  await page.locator("#message-input").fill("Show metrics and execution evidence");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  await expect.poll(()=>page.evaluate(()=>typeof window.__widgetStream)).toBe("function");
  const emit=event=>page.evaluate(e=>window.__widgetStream(e),event);
  const metric=page.getByRole("region",{name:"Provisional metrics",exact:true});
  await emit({type:"delta",text:"Context sentence. ".repeat(1100)+"\n\n"+preview.slice(0,-3)});
  await expect(metric).toHaveCount(0);
  await expect(page.getByText("Preparing visual preview…",{exact:true})).toBeVisible();
  const excess=fence({version:2,type:"metrics",title:"Fourth preview is supported",items:[{label:"Count",value:"8"}]});
  await emit({type:"delta",text:preview.slice(-3)+"\n\n"+action+"\n\n"+receipt+"\n\n"+excess});
  await expect(metric.getByText("7",{exact:true})).toBeVisible();
  await expect(page.getByText(/Provisional visual preview/)).toBeVisible();
  await expect(page.getByRole("region",{name:"Deferred approval",exact:true})).toHaveCount(0);
  await expect(page.getByRole("region",{name:"Recorded execution",exact:true})).toHaveCount(0);
  await expect(page.getByRole("region",{name:"Fourth preview is supported",exact:true}).getByText("8",{exact:true})).toBeVisible();
  await expect(page.getByText("Interactive or recorded panel will appear with the final response.",{exact:true})).toHaveCount(2);
  expect(approvalReads).toBe(0);
  await emit({type:"reset"});
  await expect(metric).toHaveCount(0);
  await emit({type:"tool_status",sequence:1,id:"call-1",name:"mcp_fixture_read",status:"returned",elapsed_ms:150});
  await emit({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:id,status:"completed",message:"Final answer.\n\n"+receipt,execution_receipts:{tool_names:["mcp_fixture_read"],failed_tool_count:0,status:"completed",objective_verified:false}}});
  const final=page.getByRole("region",{name:"Recorded execution",exact:true});
  await expect(final.getByText("mcp_fixture_read",{exact:true}).first()).toBeVisible();
  await expect(final.getByText("Reported successful tool names",{exact:true})).toBeVisible();
  await expect(final.getByText(/Objective not independently verified/)).toBeVisible();
  await expect(page.getByText(/Provisional visual preview/)).toHaveCount(0);
  await expect(metric).toHaveCount(0);
  expect(approvalReads).toBe(0);
});


test("MCP action status updates stay in their origin chat and replace prior status",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000101";
  const other="00000000-0000-4000-8000-000000000102";
  const aid="00000000-0000-4000-8000-000000000103";
  const receipt=(state,conversation_id=cid,action_id=aid)=>({state,conversation_id,action_id});
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,durable_workflows_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"MCP test"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"MCP chat",updated_at:"2026-12-05T19:32:00Z"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Prepare an action"}],workflow_results:[],mcp_action_updates:[receipt("pending"),receipt("pending")]}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/workflow-results",r=>r.fulfill({json:{workflow_results:[],mcp_action_updates:[receipt("completed"),receipt("completed"),receipt("uncertain",other,"00000000-0000-4000-8000-000000000104")]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.goto("/app");
  await expect(page.getByText("Prepare an action",{exact:true})).toBeVisible();
  await expect(page.getByText("The MCP provider returned a response. The external effect has not been independently verified.",{exact:true})).toHaveCount(1,{timeout:20000});
  await expect(page.getByText("Awaiting your approval in Connected Apps.",{exact:true})).toHaveCount(0);
  await expect(page.getByText("Action outcome is uncertain. Do not retry automatically.",{exact:true})).toHaveCount(0);
});



test("GenUI accepts bounded long CRLF responses without weakening fence validation",async({page})=>{
  const id="00000000-0000-4000-8000-000000000111";
  const widget={version:2,type:"metrics",title:"Long response metrics",items:[{label:"Total",value:"42"}]};
  const fence=(data)=>["\x60\x60\x60dz-ui",JSON.stringify(data),"\x60\x60\x60"].join("\r\n");
  const content=["Long response introduction.",("Context sentence. ".repeat(1100)),fence(widget),fence({...widget,title:"Unsafe generated URL",url:"https://example.invalid"}),"End of long answer."].join("\r\n\r\n");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"UI fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Long response"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content}]}}));
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Long response",exact:true}).click();
  await expect(page.getByRole("region",{name:"Long response metrics",exact:true}).getByText("42",{exact:true})).toBeVisible();
  await expect(page.getByRole("region",{name:"Unsafe generated URL",exact:true})).toHaveCount(0);
  await expect(page.getByText("End of long answer.",{exact:true})).toBeVisible();
  const response=page.locator(".message.assistant").filter({has:page.getByRole("region",{name:"Long response metrics",exact:true})});
  const order=await response.evaluate(el=>Array.from(el.querySelectorAll(".message-content,.v4-generated-ui")).map(node=>node.classList.contains("v4-generated-ui")?node.getAttribute("aria-label"):node.textContent.includes("Long response introduction.")?"before":node.textContent.includes("End of long answer.")?"after":"unexpected"));
  expect(order).toEqual(["before","Long response metrics","after"]);
});

test("Workflow failure receipts appear once in their originating conversation",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000112";
  const other="00000000-0000-4000-8000-000000000113";
  const goal="00000000-0000-4000-8000-000000000114";
  const receipt={id:"workflow-result:"+goal+":failure:2",conversation_id:cid,goal_id:goal,sequence:2,phase_id:"failure",state:"blocked",content:"Recorded workflow failure.",artifacts:[]};
  const rows=[receipt,receipt,{...receipt,conversation_id:other,content:"Foreign receipt"},{...receipt,id:"workflow-result:"+goal+":invalid:2",content:"Malformed receipt"}];
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Workflow fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Failure chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Schedule work"}],workflow_results:rows}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/workflow-results",r=>r.fulfill({json:{workflow_results:rows}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Failure chat",exact:true}).click();
  await expect(page.getByText("Recorded workflow failure.",{exact:true})).toHaveCount(1);
  await expect(page.getByText("Background workflow · needs attention",{exact:true})).toBeVisible();
  await expect(page.getByText("Foreign receipt",{exact:true})).toHaveCount(0);
  await expect(page.getByText("Malformed receipt",{exact:true})).toHaveCount(0);
});


test("Connected apps preserve selections on failed refresh and expose inactive lifecycle states",async({page})=>{
  const alias="c"+"a".repeat(30),expired="c"+"b".repeat(30);
  let unavailable=false;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Apps fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"fixture",description:"Fixture provider",requested_scopes:["read:repo"]},{provider_id:"other",description:"Other provider",requested_scopes:[]}]}}));
  await page.route("**/dz/internal/mcp/connections",r=>unavailable?r.fulfill({status:503,json:{detail:"Unavailable"}}):r.fulfill({json:{connections:[{connection_id:alias,status:"active",provider_id:"fixture",label:"Active fixture",scopes:["read:repo"]},{connection_id:expired,status:"expired",provider_id:"fixture",label:"Expired fixture",scopes:[]}]}}));
  await page.goto("/app");
  await page.getByRole("button",{name:"Open attachment and input menu"}).click();
  const menu=page.getByRole("group",{name:"Input options"});
  await expect(menu.getByRole("button",{name:/Fixture provider/})).toContainText("Connected");
  await expect(menu.getByRole("button",{name:/Other provider/})).toContainText("Connect to use");
  await menu.getByRole("searchbox",{name:"Search apps and tools"}).fill("other");
  await expect(menu.getByRole("button",{name:/Fixture provider/})).toHaveCount(0);
  await page.keyboard.press("Escape");
  await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
  const apps=page.getByRole("region",{name:"DragonZpyder MCP connections"});
  const active=apps.getByRole("checkbox",{name:"Active fixture",exact:true});
  const inactive=apps.getByRole("checkbox",{name:"Expired fixture",exact:true});
  await expect(active).toBeEnabled();
  await expect(inactive).toBeDisabled();
  await expect(apps.getByRole("button",{name:"Reconnect (new authorization)"})).toBeVisible();
  await active.check();
  unavailable=true;
  await apps.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(apps.getByText(/Last verified accounts are shown/)).toBeVisible();
  await expect(active).toBeChecked();
  await expect(active).toBeDisabled();
  unavailable=false;
  await apps.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(active).toBeEnabled();
  await expect(active).toBeChecked();
});

test("Failed background result read is visible and retry reconciles without resending",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000121";
  const goal="00000000-0000-4000-8000-000000000122";
  let unavailable=true,chatCalls=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,durable_workflows_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Polling fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Polling chat",updated_at:"2026-12-09T00:00:00Z"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Schedule work"}],workflow_results:[]}}));
  const result={id:"workflow-result:"+goal+":1",conversation_id:cid,content:"Recovered background result."};
  await page.route("**/dz/v2/personal/conversations/"+cid+"/workflow-results",r=>unavailable?r.fulfill({status:503,json:{detail:"Unavailable"}}):r.fulfill({json:{workflow_results:[result,result],mcp_action_updates:[]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/chat*",r=>{chatCalls++;return r.fulfill({status:500,json:{}});});
  await page.goto("/app");
  await expect(page.getByText("Schedule work",{exact:true})).toBeVisible();
  const retry=page.getByRole("button",{name:"Retry background updates"});
  await expect(retry).toBeVisible({timeout:20000});
  // Verify real pointer hit testing while the failed read remains stable.
  await retry.click({trial:true});
  // Change the fixture only when the actual user click is dispatched, so
  // the periodic read cannot remove the button before the test clicks it.
  await page.exposeFunction("allowBackgroundFixtureRecovery",()=>{unavailable=false;});
  await retry.evaluate(button=>button.addEventListener("pointerdown",()=>window.allowBackgroundFixtureRecovery(),{once:true}));
  await retry.click();
  await expect(page.getByText("Recovered background result.",{exact:true})).toHaveCount(1,{timeout:20000});
  await expect(retry).toHaveCount(0);
  expect(chatCalls).toBe(0);
});


test("Recurring and event trigger management uses reviewed owner records and explicit mutations",async({page})=>{
  const cronId="00000000-0000-4000-8000-000000000131",eventId="00000000-0000-4000-8000-000000000132";
  const cron={cron_id:cronId,state:"active",expression_utc:"0 8 * * 1",max_runs:null,claimed_runs:1,expires_at:null,last_goal_id:null,objective:"Check approved state",phases:[{id:"check",objective:"Check approved state"}]};
  const event={subscription_id:eventId,state:"draft",event_type:"library.file.uploaded",objective:"Review the uploaded report",filters:[{field:"content_type",op:"eq",value:"application/pdf"}],phases:[{id:"review",objective:"Read and summarize the exact report."}],include_event_file:true,expires_at:"2027-01-01T00:00:00Z",goal_id:null,authorization:"bounded_runs_original_session",max_runs:3,claimed_runs:0};
  const mutations=[];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"trigger-fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_cron_enabled:true,native_events_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Trigger fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/crons",r=>r.fulfill({json:{crons:[cron]}}));
  await page.route("**/dz/v2/personal/crons/"+cronId,r=>r.fulfill({json:cron}));
  await page.route("**/dz/v2/personal/crons/"+cronId+"/run-now",r=>{
    expect(r.request().method()).toBe("POST");expect(r.request().headers()["x-dz-csrf"]).toBe("trigger-fixture");
    expect(r.request().postDataJSON().request_id).toMatch(/^[a-f0-9-]{36}$/i);mutations.push("run");
    return r.fulfill({json:{cron_id:cronId,state:"scheduled",goal_id:"00000000-0000-4000-8000-000000000133"}});
  });
  await page.route("**/dz/v2/personal/crons/"+cronId+"/cancel",r=>{
    expect(r.request().method()).toBe("POST");expect(r.request().headers()["x-dz-csrf"]).toBe("trigger-fixture");mutations.push("cancel");
    cron.state="cancelled";return r.fulfill({json:{...cron,hatchet_delete_confirmed:false,inflight_work_may_continue:true}});
  });
  await page.route("**/dz/v2/personal/event-subscriptions",r=>r.fulfill({json:{subscriptions:[event]}}));
  await page.route("**/dz/v2/personal/event-subscriptions/"+eventId,r=>r.fulfill({json:event}));
  await page.route("**/dz/v2/personal/event-subscriptions/"+eventId+"/confirm",r=>{
    expect(r.request().method()).toBe("POST");expect(r.request().headers()["x-dz-csrf"]).toBe("trigger-fixture");mutations.push("confirm");
    event.state="active";return r.fulfill({json:event});
  });
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true}).click();
  const crons=page.getByRole("region",{name:"Recurring schedules",exact:true});
  const events=page.getByRole("region",{name:"Event subscriptions",exact:true});
  await expect(crons.getByText("0 8 * * 1",{exact:true})).toBeVisible();
  await expect(crons.getByText(/1 of unlimited permitted occurrences claimed/)).toBeVisible();
  await expect(events.getByText("Review the uploaded report",{exact:true})).toBeVisible();
  expect(mutations).toEqual([]);
  await events.getByRole("button",{name:"Review event activation"}).click();
  const eventReview=events.getByRole("region",{name:"Exact trigger review"});
  await expect(eventReview.getByText(/Read and summarize the exact report/)).toBeVisible();
  await expect(eventReview.getByText(/single matching event file/)).toBeVisible();
  await expect(eventReview.getByText(/up to 3 matching event/)).toBeVisible();
  await expect(eventReview.getByText(/0 of 3 permitted events claimed/)).toBeVisible();
  expect(mutations).toEqual([]);
  await eventReview.getByRole("button",{name:"Confirm event activation"}).click();
  await expect(events.getByText(/Event activation recorded/)).toBeVisible();
  expect(mutations).toEqual(["confirm"]);
  await crons.getByRole("button",{name:"Review run now"}).click();
  const runReview=crons.getByRole("region",{name:"Exact trigger review"});
  await expect(runReview.getByText(/immediately starts a real occurrence/)).toBeVisible();
  expect(mutations).toEqual(["confirm"]);
  await runReview.getByRole("button",{name:"Run approved workflow now"}).click();
  await expect(crons.getByText(/Run dispatched/)).toBeVisible();
  expect(mutations).toEqual(["confirm","run"]);
  await crons.getByRole("button",{name:"Review cancellation"}).click();
  const cronReview=crons.getByRole("region",{name:"Exact trigger review"});
  await expect(cronReview.getByText(cronId,{exact:false})).toBeVisible();
  expect(mutations).toEqual(["confirm","run"]);
  await cronReview.getByRole("button",{name:"Confirm cancellation"}).click();
  await expect(crons.getByText(/Scheduler deletion not confirmed/)).toBeVisible();
  await expect(crons.getByText("Cancelled",{exact:true})).toBeVisible();
  expect(mutations).toEqual(["confirm","run","cancel"]);
});

test("Native approvals inbox and originating receipt share the exact-action reviewer",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000151",aid="00000000-0000-4000-8000-000000000152",other="00000000-0000-4000-8000-000000000153";
  const action=id=>({action_id:id,approval_digest:"a".repeat(64),provider_id:"fixture",tool_name:"write_record",account_label:"Test account",connection_id:"c"+"a".repeat(30),state:"pending",expires_at:"2027-01-01T00:00:00Z",arguments:{value:id===aid?"origin argument":"other argument"},required_scopes:["write:record"],question:null});
  const sent={...action("00000000-0000-4000-8000-000000000154"),provider_id:"googlegmail",tool_name:"send_message",state:"completed",arguments:{to:["fixture@example.test"],body:"Synthetic sent fixture"},
    receipt:{sent_readback:{status:"sent_metadata_verified",recipient_delivery_verified:false,attachment_bytes_verified:false}}};
  let reads=0,posts=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Approval fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Origin review"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Review my action"}],workflow_results:[],mcp_action_updates:[{action_id:aid,conversation_id:cid,state:"pending"}]}}));
  await page.route("**/dz/internal/mcp/actions",r=>{reads++;return r.fulfill({json:{enabled:true,actions:[action(aid),action(other),sent]}});});
  await page.route("**/dz/internal/mcp/actions/**",r=>{posts++;return r.fulfill({status:500,json:{}});});
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"Origin review",exact:true}).click();
  const inline=page.getByRole("region",{name:"External action approvals",exact:true});
  await expect(inline.getByRole("button",{name:"Load action reviews"})).toBeVisible();
  expect(reads).toBe(0);
  await inline.getByRole("button",{name:"Load action reviews"}).click();
  await expect(inline.getByText(/origin argument/)).toBeVisible();
  await expect(inline.getByText(/other argument/)).toHaveCount(0);
  const nav=page.getByRole("navigation",{name:"Main navigation"});
  await nav.getByRole("button",{name:"Approvals",exact:true}).click();
  const inbox=page.getByRole("region",{name:"Pending approvals",exact:true});
  await expect(inbox.getByText(/origin argument/)).toBeVisible();
  await expect(inbox.getByText(/other argument/)).toBeVisible();
  await inbox.getByText("Recent action history (1)").click();
  await inbox.getByText(/googlegmail · send_message/).click();
  await expect(inbox.getByText("Gmail Sent metadata verified for the exact returned message. Body, attachment bytes and recipient delivery are not independently verified.")).toBeVisible();
  expect(posts).toBe(0);
});

test("V4 keyboard navigation focuses the active workspace and Escape restores chat",async({page})=>{
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Keyboard fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files:[],next_offset:null}}));
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Files",exact:true}).click();
  await expect(page.getByRole("region",{name:"Product workspace"})).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("region",{name:"Product workspace"})).toHaveCount(0);
  await expect(page.locator("#message-input")).toBeFocused();
  await page.getByRole("button",{name:"Toggle assistant panel"}).click();
  await expect(page.getByRole("complementary",{name:"Assistant panel"})).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("complementary",{name:"Assistant panel"})).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Toggle assistant panel"})).toBeFocused();
});

test("Unconfirmed revision does not resubmit and can be reconciled from library metadata",async({page})=>{
  const id="00000000-0000-4000-8000-000000000161",revision="00000000-0000-4000-8000-000000000162";
  const files=[{id,filename:"report.docx",direction:"generated",size:1234,editable_source:true}];
  let posts=0;
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"revision-fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Revision fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files,next_offset:null}}));
  await page.route("**/dz/v2/personal/files/"+id+"/editor",r=>r.fulfill({json:{kind:"docx",specification:{title:"Original",paragraphs:["Original paragraph"]}}}));
  await page.route("**/dz/v2/personal/files/"+id+"/revisions",r=>{
    posts++;const body=r.request().postDataJSON();
    files.push({id:revision,filename:body.filename,direction:"upload",size:1300,parent_artifact_id:id,editable_source:true});
    return r.fulfill({status:503,json:{detail:"Copy may exist; linkage not confirmed."}});
  });
  await page.goto("/app");
  await expect(page.locator("#status-text")).toHaveText("Chat ready");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Files",exact:true}).click();
  const library=page.getByRole("region",{name:"DragonZpyder file library"});
  await library.getByRole("button",{name:"Preview",exact:true}).click();
  await library.getByRole("button",{name:"Edit document",exact:true}).click();
  await library.getByRole("button",{name:"Save edited document",exact:true}).click();
  const outcome=library.getByRole("region",{name:"Unconfirmed revision"});
  await expect(outcome).toBeVisible();
  await expect(library.getByRole("button",{name:"Save edited document",exact:true})).toBeDisabled();
  await outcome.getByRole("button",{name:"Check library records"}).click();
  await expect(outcome.getByText(/Matching linked file returned/)).toBeVisible();
  await outcome.getByRole("button",{name:"Close this edit without retrying"}).click();
  await expect(outcome).toHaveCount(0);
  expect(posts).toBe(1);
});


test("Account settings loads MCP providers using the confirmed shared session",async({page})=>{
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"account-mcp-test",display_name:"Fixture account",email:"fixture@example.test"}}));
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  let providerReads=0;
  await page.route("**/dz/internal/mcp/providers",r=>{providerReads++;return r.fulfill({json:{providers:[{provider_id:"github",description:"GitHub repositories",requested_scopes:[]}]}});});
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[]}}));
  await page.route("**/dz/internal/mcp/actions",r=>r.fulfill({json:{enabled:false,actions:[]}}));
  await page.goto("/account");
  await page.getByRole("link",{name:/Manage connected apps/}).click();
  const panel=page.getByRole("region",{name:"DragonZpyder MCP connections"});
  await expect(panel.getByText("GitHub",{exact:true})).toBeVisible();
  await expect(panel.locator('[data-provider-brand="github"]')).toBeVisible();
  await expect(panel.getByRole("button",{name:"Connect",exact:true})).toBeEnabled();
  await expect.poll(()=>providerReads).toBeGreaterThan(0);
});


test("routine appearance execution stays behind one receipt disclosure after the generated answer",async({page})=>{
  const id="00000000-0000-4000-8000-000000000192";
  const fence=["```dz-ui",JSON.stringify({version:2,type:"metrics",title:"Appearance summary",items:[{label:"Theme",value:"Dark"}]}),"```"].join("\n");
  await page.addInitScript(()=>{
    const original=window.fetch.bind(window);
    window.fetch=(input,init)=>{
      if(input==="/dz/v2/personal/chat/stream"){
        const encoder=new TextEncoder();
        return Promise.resolve(new Response(new ReadableStream({start(controller){window.__appearanceStream=event=>controller.enqueue(encoder.encode("data: "+JSON.stringify(event)+"\n\n"));}}),{headers:{"Content-Type":"text/event-stream"}}));
      }
      return original(input,init);
    };
  });
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Appearance fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Appearance chat"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[]}}));
  await page.goto("/app");
  await page.getByRole("button",{name:"Appearance chat",exact:true}).click();
  await page.locator("#message-input").fill("Change my UI to the best one that you can make please");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  await expect.poll(()=>page.evaluate(()=>typeof window.__appearanceStream)).toBe("function");
  const emit=event=>page.evaluate(e=>window.__appearanceStream(e),event);
  await emit({type:"tool_status",sequence:1,id:"get",name:"appearance_get",status:"returned",elapsed_ms:100});
  await emit({type:"tool_status",sequence:2,id:"update",name:"appearance_update",status:"returned",elapsed_ms:100});
  await expect(page.getByRole("region",{name:"Execution progress"}).getByText("Updating appearance",{exact:true})).toBeVisible();
  await emit({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:id,status:"completed",model_route:"default",message:"Your appearance was updated.\n\n"+fence,execution_receipts:{status:"completed",objective_verified:false,tool_names:["appearance_get","appearance_update"],failed_tool_count:0}}});
  const answer=page.locator("article.message.assistant").filter({hasText:"Your appearance was updated."});
  await expect(answer.getByRole("region",{name:"Appearance summary",exact:true})).toBeVisible();
  const disclosure=answer.locator("details.dz-execution-evidence");
  await expect(disclosure).toHaveCount(1);
  await expect(disclosure).not.toHaveAttribute("open","");
  await expect(answer.getByText("Recorded execution",{exact:true})).toBeHidden();
  expect(await disclosure.evaluate(el=>Boolean(el.closest("article").querySelector(".v4-generated-ui").compareDocumentPosition(el)&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  await disclosure.locator(":scope > summary").click();
  await expect(disclosure.locator(":scope > ul").getByText("appearance_update",{exact:true})).toBeVisible();
  await expect(disclosure.getByText(/overall objective has not been independently verified/)).toBeVisible();
});


test("Settings owns connection management and optional chat scope is restrictive, conversation-scoped and owner-bound",async({page},testInfo)=>{
  const alias="c"+"a".repeat(30),other="c"+"b".repeat(30),expired="c"+"d".repeat(30),cid="00000000-0000-4000-8000-000000000193",next="00000000-0000-4000-8000-000000000194";
  let accountId="mcp-fixture-account",calls=[],conversations=[];
  const accounts=[{connection_id:alias,status:"active",label:"GitHub fixture",provider_id:"github",automatic_chat:true,automatic_actions:false,scopes:["repo:read"]},{connection_id:other,status:"active",label:"Gmail fixture",provider_id:"googlegmail",automatic_chat:true,automatic_actions:false,scopes:["https://www.googleapis.com/auth/gmail.readonly"]},{connection_id:expired,status:"revoked",label:"Past Gmail",provider_id:"googlegmail",scopes:[]}];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"mcp-fixture-csrf",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:accountId,display_name:"Fixture account",email:"fixture@example.test"}}));
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations}}));
  await page.route("**/dz/v2/personal/conversations/*/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Fixture reply"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"github",description:"GitHub",requested_scopes:[]},{provider_id:"googlegmail",description:"Gmail",requested_scopes:["https://www.googleapis.com/auth/gmail.readonly"]}]}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:accounts}}));
  await page.route("**/dz/internal/mcp/actions",r=>r.fulfill({json:{enabled:false,actions:[]}}));
  await page.route("**/dz/v2/personal/chat",r=>{
    const body=r.request().postDataJSON();calls.push(body);
    const id=body.conversation_id||(conversations.length?next:cid);
    if(!conversations.some(c=>c.id===id))conversations.unshift({id,title:id===cid?"Original conversation":"New conversation"});
    return r.fulfill({json:{conversation_id:id,message:"Fixture reply "+calls.length,dispatch:"dragonzpyder_first_party",execution_receipts:{status:"completed",tool_names:[],failed_tool_count:0}}});
  });
  await page.goto("/account");
  await page.getByRole("link",{name:/Manage connected apps/}).click();
  const settings=page.getByRole("region",{name:"Connected apps settings"});
  await expect(settings.getByRole("heading",{name:"Connected apps",exact:true})).toBeVisible();
  await expect(settings.getByRole("checkbox",{name:"Allow automatic chat reads for GitHub fixture"})).toBeChecked();
  await expect(settings.getByRole("checkbox",{name:"GitHub fixture",exact:true})).toHaveCount(0);
  await expect(settings.getByRole("checkbox",{name:"Allow foreground writes for Gmail fixture"})).toBeDisabled();
  await settings.getByText(/Expired and disconnected apps/).click();
  await expect(settings.getByText(/Past Gmail · Revoked/)).toBeVisible();
  await settings.getByRole("searchbox",{name:"Search apps"}).fill("github");
  await expect(settings.getByText("GitHub",{exact:true})).toBeVisible();
  await settings.getByRole("searchbox",{name:"Search apps"}).fill("");
  for(const width of [320,390,1365]){
    await page.setViewportSize({width,height:850});
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    await expect.poll(()=>settings.locator(".dz-settings-app-center").evaluate(el=>{const body=el.querySelector(".dz-center-body");return el.clientHeight>350&&body.clientHeight>=body.scrollHeight-1;})).toBe(true);
    await page.evaluate(()=>scrollTo(0,0));
    await page.screenshot({path:testInfo.outputPath("settings-connected-"+width+".png"),animations:"disabled",fullPage:true});
  }
  await page.getByRole("navigation",{name:"Settings navigation"}).getByRole("link",{name:"Back to chat"}).click();
  const indicator=page.locator("#composer").getByRole("button",{name:"Chat app scope"});
  await expect(indicator).toHaveText("Apps · Auto");
  const send=async(text,n)=>{await page.locator("#message-input").fill(text);await page.locator("#composer").evaluate(form=>form.requestSubmit());await expect.poll(()=>calls.length).toBe(n);await expect(page.getByText("Fixture reply "+n,{exact:true})).toBeVisible();};
  await send("Use relevant apps automatically",1);
  expect(calls[0].mcp_connection_ids).toBeUndefined();
  expect(calls[0].mcp_connection_mode).toBeUndefined();
  await indicator.click();
  const picker=page.getByRole("region",{name:"Chat app access"});
  await expect(picker.getByRole("radio",{name:"Automatic (recommended)"})).toBeChecked();
  await picker.getByRole("radio",{name:"Only chosen apps"}).check();
  await picker.getByRole("checkbox",{name:/GitHub fixture/}).check();
  await expect(picker.getByRole("checkbox",{name:/Gmail fixture/})).not.toBeChecked();
  await page.keyboard.press("Escape");
  await expect(indicator).toHaveText("Apps · 1");
  await send("Only use this account",2);
  expect(calls[1].mcp_connection_ids).toEqual([alias]);
  expect(calls[1].mcp_connection_mode).toBe("selected_only");
  await page.reload();
  await expect(indicator).toHaveText("Apps · 1");
  await indicator.click();
  await picker.getByRole("button",{name:"Clear chosen apps"}).click();
  await page.keyboard.press("Escape");
  await expect(indicator).toHaveText("Apps · None");
  await send("No connected apps for this chat",3);
  expect(calls[2].mcp_connection_mode).toBe("selected_only");
  expect(calls[2].mcp_connection_ids).toEqual([]);
  await page.locator("#new-chat").click();
  await expect(indicator).toHaveText("Apps · Auto");
  await send("New chat defaults to auto",4);
  expect(calls[3].mcp_connection_mode).toBeUndefined();
  expect(calls[3].mcp_connection_ids).toBeUndefined();
  await page.locator("#sidebar").getByRole("button",{name:"Original conversation",exact:true}).click();
  await expect(indicator).toHaveText("Apps · None");
  for(const width of [320,390]){
    await page.setViewportSize({width,height:850});
    await indicator.click();
    await expect(picker).toBeVisible();
    await expect(indicator.locator("span")).toBeVisible();
    await expect.poll(()=>picker.evaluate(el=>{const b=el.getBoundingClientRect();return b.left>=0&&b.right<=innerWidth&&b.top>=0&&b.bottom<=innerHeight;})).toBe(true);
    await page.screenshot({path:testInfo.outputPath("chat-scope-"+width+".png"),animations:"disabled"});
    await page.keyboard.press("Escape");await expect(indicator).toBeFocused();
  }
  accountId="different-fixture-account";
  await page.reload();
  await expect(indicator).toHaveText("Apps · Auto");
});

test("inline MCP account consent continues the same conversation without replaying the original prompt",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000197",alias="c"+"a".repeat(30);
  const resumeId="00000000-0000-5000-8000-000000000198";
  const requests=[];let enabled=false,consentCalls=0,installed=false;
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true,request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"MCP consent fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"MCP consent test"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[]}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/workflow-results",r=>r.fulfill({json:{workflow_results:[],mcp_action_updates:[]}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"github",description:"GitHub",requested_scopes:[]}]}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[{connection_id:alias,provider_id:"github",label:"Fixture",status:"active",automatic_chat:true,automatic_actions:enabled,scopes:[]}]}}));
  await page.route("**/dz/internal/mcp/connections/"+alias+"/github-setup",r=>r.fulfill({json:{provider_id:"github",connection_id:alias,status:installed?"ready":"installation_required",installation_url:"https://github.com/apps/dragonzpyder/installations/new"}}));
  await page.route("**/dz/internal/mcp/connections/"+alias+"/automatic-chat",r=>{
    expect(r.request().postDataJSON()).toEqual({enabled:true,actions:true});consentCalls++;enabled=true;
    return r.fulfill({json:{automatic_chat:true,automatic_actions:true}});
  });
  await page.route("**/dz/v2/personal/chat/stream",r=>{
    const body=r.request().postDataJSON();requests.push(body);
    const response=requests.length===1?{dispatch:"dragonzpyder_first_party",conversation_id:cid,message:"Enable GitHub to continue.",status:"incomplete",termination_reason:"external_connection_required",mcp_connection_request:{provider_id:"github",mode:"enable",connection_id:alias,resume_id:resumeId}}:{dispatch:"dragonzpyder_first_party",conversation_id:cid,message:"Continuation returned",status:"completed"};
    return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response})+"\n\n"});
  });
  await page.goto("/app");
  await page.getByRole("button",{name:"MCP consent test",exact:true}).click();
  await page.locator("#message-input").fill("Work on my GitHub repository");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  const card=page.getByRole("region",{name:"Connect app to continue"});
  await expect(card).toBeVisible();
  expect(consentCalls).toBe(0);
  await card.getByRole("button",{name:"Enable and continue"}).click();
  await expect(card.getByText("GitHub authorized — app installation required")).toBeVisible();
  await expect(card.getByRole("link",{name:"Install GitHub App"})).toHaveAttribute("href","https://github.com/apps/dragonzpyder/installations/new");
  expect(requests).toHaveLength(1);
  installed=true;
  await card.getByRole("button",{name:"Check repository access"}).click();
  await expect(card.getByText("Repository access verified")).toBeVisible();
  await card.getByRole("button",{name:"Continue in chat"}).click();
  await expect(page.getByText("Continuation returned",{exact:true})).toBeVisible();
  expect(consentCalls).toBe(1);
  expect(requests).toHaveLength(2);
  expect(requests[1].conversation_id).toBe(cid);
  expect(requests[1].message).toBe("Resume authorized app request.");
  expect(requests[1].resume_request_id).toBe(requests[0].request_id);
  expect(requests[1].request_id).toBe(resumeId);
  await expect(page.getByText("Resume authorized app request.",{exact:true})).toHaveCount(0);
});


test("four independent conversations are not rejected by a browser concurrency ceiling",async({page})=>{
  const chats=Array.from({length:4},(_,i)=>({id:"00000000-0000-4000-8000-00000000019"+i,title:"Capacity chat "+i}));
  const releases={},requests=[];
  const gates=Object.fromEntries(chats.map(chat=>[chat.id,new Promise(resolve=>releases[chat.id]=resolve)]));
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Capacity fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:chats}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  for(const chat of chats){
    await page.route("**/dz/v2/personal/conversations/"+chat.id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"History "+chat.title}]}}));
    await page.route("**/dz/v2/personal/conversations/"+chat.id+"/workflow-results",r=>r.fulfill({json:{workflow_results:[],mcp_action_updates:[]}}));
  }
  await page.route("**/dz/v2/personal/chat/stream",async r=>{
    const body=r.request().postDataJSON();requests.push(body);
    await gates[body.conversation_id];
    await r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{conversation_id:body.conversation_id,message:"Answer "+body.conversation_id,status:"completed"}})+"\n\n"});
  });
  await page.goto("/app");
  try{
    for(const chat of chats){
      await page.getByRole("button",{name:chat.title,exact:true}).click();
      await expect(page.getByText("History "+chat.title,{exact:true})).toBeVisible();
      await page.locator("#message-input").fill("Task "+chat.title);
      await page.locator("#composer").evaluate(form=>form.requestSubmit());
      await expect.poll(()=>requests.some(r=>r.conversation_id===chat.id)).toBe(true);
    }
    expect(new Set(requests.map(r=>r.request_id)).size).toBe(4);
    releases[chats[3].id]();
    await expect(page.getByText("Answer "+chats[3].id,{exact:true})).toBeVisible();
  }finally{for(const release of Object.values(releases))release();}
});

test("Web GenUI v7 composes nested plots and measured progress within a render budget",async({page})=>{
  const id="00000000-0000-4000-8000-000000000171";
  const fence=d=>["```dz-ui",JSON.stringify(d),"```"].join("\n");
  const text=(title,body)=>({version:7,type:"text",title,body});
  const layout=(title,children)=>({version:7,type:"layout",title,columns:1,children});
  const scatter={version:7,type:"scatter",title:"Measured coordinates",xLabel:"Distance",yLabel:"Height",points:[{x:-2,y:3,label:"A"},{x:5,y:8,label:"B"}]};
  const progress={version:7,type:"progress",title:"Measured quota",value:4,maximum:10,unit:"files"};
  const invalid={...scatter,title:"Invalid plot",points:[{x:"no",y:3,label:"A"},{x:5,y:8,label:"B"}]};
  const deep=layout("Too deep",[layout("B",[layout("C",[layout("D",[text("E","hidden")])])])]);
  const message=[fence(layout("Research workspace",[text("Context","Measured values"),layout("Plots",[scatter,progress])])),fence(invalid),fence(deep),...Array.from({length:70},(_,i)=>fence(text("Budget "+i,"Value")))].join("\n\n");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"GenUI fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"GenUI composition"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:message}]}}));
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"GenUI composition",exact:true}).click();
  const workspace=page.getByRole("region",{name:"Research workspace",exact:true});
  await expect(workspace.getByText("Measured values",{exact:true})).toBeVisible();
  const plot=workspace.getByRole("region",{name:"Measured coordinates",exact:true});
  await expect(plot.getByRole("img")).toBeVisible();
  await plot.getByText("View data values").click();
  await expect(plot.getByRole("cell",{name:"-2",exact:true})).toBeVisible();
  await expect(workspace.getByRole("progressbar",{name:"Measured quota"})).toHaveAttribute("value","4");
  await expect(page.getByRole("region",{name:"Invalid plot",exact:true})).toHaveCount(0);
  await expect(page.getByRole("region",{name:"Too deep",exact:true})).toHaveCount(0);
  await expect(page.getByRole("region",{name:"Budget 3",exact:true})).toBeVisible();
  await expect(page.getByRole("region",{name:"Budget 69",exact:true})).toHaveCount(0);
});

test("HTML artifact visual and interactive previews isolate scripts from the chat",async({page})=>{
  const id="00000000-0000-4000-8000-000000000175",file="00000000-0000-4000-8000-000000000176";
  const html='<html><head><style>h1 {color: green}</style></head><body><h1>Dashboard fixture</h1><button id="counter">Count 0</button><p id="isolation">Not run</p><script>let n=0;document.querySelector("#counter").onclick=()=>{document.querySelector("#counter").textContent="Count "+(++n);try{parent.document.body.dataset.previewLeak="yes";document.querySelector("#isolation").textContent="Parent accessible"}catch(e){document.querySelector("#isolation").textContent="Parent isolated"}};</script></body></html>';
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Preview fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"HTML fixture"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"[Dashboard](/v2/personal/files/"+file+")"}],artifacts:[{id:file,filename:"dashboard.html",size:html.length}]}}));
  await page.route("**/dz/v2/personal/files/"+file,r=>r.fulfill({contentType:"text/html",body:html}));
  await page.goto("/app");
  await page.locator("#sidebar").getByRole("button",{name:"HTML fixture",exact:true}).click();
  await expect(page.locator(".message-content").getByRole("link",{name:"Dashboard",exact:true})).toHaveAttribute("href","/dz/v2/personal/files/"+file);
  await page.getByRole("button",{name:"Preview dashboard.html"}).click();
  const preview=page.getByRole("region",{name:"HTML artifact preview"});
  const frame=preview.frameLocator("iframe");
  await expect(frame.getByRole("heading",{name:"Dashboard fixture"})).toBeVisible();
  await expect(preview.locator("iframe")).toHaveAttribute("sandbox","");
  await frame.getByRole("button",{name:"Count 0"}).click();
  await expect(frame.getByRole("button",{name:"Count 0"})).toBeVisible();
  await preview.getByRole("button",{name:"Run scripts",exact:true}).click();
  await expect(preview.locator("iframe")).toHaveAttribute("sandbox","allow-scripts");
  await expect(preview.locator("iframe")).toHaveAttribute("credentialless","");
  await expect(preview.locator("iframe")).toHaveAttribute("allow",/camera 'none'/);
  await frame.getByRole("button",{name:"Count 0"}).click();
  await expect(frame.getByRole("button",{name:"Count 1"})).toBeVisible();
  await expect(frame.getByText("Parent isolated",{exact:true})).toBeVisible();
  await expect(page.locator("body")).not.toHaveAttribute("data-preview-leak","yes");
  await preview.getByRole("button",{name:"Source",exact:true}).click();
  await expect(preview.locator("iframe")).toHaveCount(0);
  await expect(preview.locator("pre")).toContainText("document.querySelector");
  await page.getByRole("button",{name:"Expand preview",exact:true}).click();
  const dialog=page.getByRole("dialog",{name:"Expanded preview: dashboard.html"});
  await expect(dialog).toBeVisible();
  await expect(dialog.locator("iframe")).toHaveAttribute("sandbox","");
  await expect(dialog.frameLocator("iframe").getByRole("button",{name:"Count 0"})).toBeVisible();
  await expect(page.locator("iframe[title=\"dashboard.html preview\"]")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Expand preview",exact:true})).toBeFocused();
});

test("execution progress presents actual external operation and provider outcome, not hashed aliases",async({page})=>{
  const id="00000000-0000-4000-8000-000000000177";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Evidence fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Provider evidence"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[]}}));
  await page.route("**/dz/v2/personal/chat/stream",r=>r.fulfill({contentType:"text/event-stream",body:[
    {type:"tool_status",id:"external",name:"prepare_mcp_action",status:"dispatched"},
    {type:"tool_status",id:"external",name:"prepare_mcp_action",status:"returned",operation:"merge_pull_request",outcome:"provider_response",elapsed_ms:250},
    {type:"tool_status",id:"read1",name:"web_search",status:"returned",elapsed_ms:100},
    {type:"tool_status",id:"read2",name:"web_search",status:"returned",elapsed_ms:200},
    {type:"tool_status",id:"next",name:"request_app_connection",status:"returned",outcome:"authorization_required"},
    {type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:id,status:"incomplete",message:"External response received; another authorization is needed."}}
  ].map(e=>"data: "+JSON.stringify(e)+"\n\n").join("")}));
  await page.goto("/app");
  await page.getByRole("button",{name:"Provider evidence",exact:true}).click();
  await page.locator("#message-input").fill("Check the provider operation");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  const panel=page.getByRole("region",{name:"Execution progress"});
  const visible=panel.getByRole("list",{name:"Recorded tool activity"});
  await expect(visible.getByText("merge pull request",{exact:true})).toBeVisible();
  await expect(visible.getByText(/Provider response received · 0.3s/)).toBeVisible();
  await expect(visible.getByText("Waiting for authorization",{exact:true})).toBeVisible();
  await expect(visible.getByText("Searching the web × 2",{exact:true})).toBeVisible();
  await expect(visible.getByText(/0.3s summed tool time/)).toBeVisible();
  await expect(panel.getByText("prepare_mcp_action",{exact:true})).not.toBeVisible();
  await panel.getByText("Technical tool names",{exact:true}).click();
  await expect(panel.getByText("prepare_mcp_action",{exact:true})).toBeVisible();
});


test("artifact-backed GenUI restores only an artifact attached to the exact response",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000181",aid="00000000-0000-4000-8000-000000000182",other="00000000-0000-4000-8000-000000000183";
  const block=(title,id)=>"\x60\x60\x60dz-ui\n"+JSON.stringify({version:7,type:"artifact_preview",title,artifact_id:id})+"\n\x60\x60\x60";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Artifact widget"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Artifact conversation"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  const file={id:aid,filename:"example.txt",size:5};
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:block("Owned preview",aid),artifacts:[file]},{role:"assistant",content:block("Unbound preview",other)}],artifacts:[file,{id:other,filename:"unbound.txt",size:5}]}}));
  let reads=0;await page.route("**/dz/v2/personal/files/"+aid,r=>{reads++;return r.fulfill({body:"hello",contentType:"text/plain"});});
  await page.route("**/dz/v2/personal/files/"+other,r=>{throw Error("Unbound widget attempted a file read");});
  await page.goto("/app");await page.getByRole("button",{name:"Artifact conversation",exact:true}).click();
  const owned=page.getByRole("region",{name:"Owned preview"}),unbound=page.getByRole("region",{name:"Unbound preview"});
  await expect(owned.getByRole("button",{name:"Open artifact preview"})).toBeVisible();
  expect(reads).toBe(0);
  await expect(unbound.getByText("Preview is not associated with a supported artifact from this response.")).toBeVisible();
  await owned.getByRole("button",{name:"Open artifact preview"}).click();
  await expect(owned.getByText("hello",{exact:true})).toBeVisible();expect(reads).toBe(1);
});


test("native title editor saves an owner-scoped rename and refreshes the canonical conversation list",async({page})=>{
  const id="00000000-0000-4000-8000-000000000191";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  let title="Old title",writes=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Title fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Original content"}]}}));
  await page.route("**/dz/v2/personal/conversations/"+id,r=>{expect(r.request().method()).toBe("PATCH");expect(r.request().postDataJSON()).toEqual({title:"Paycheck Totals"});writes++;title="Paycheck Totals";return r.fulfill({json:{id,title}});});
  await page.goto("/app");
  await page.getByRole("button",{name:"Old title",exact:true}).click();
  await page.getByRole("button",{name:"Rename conversation",exact:true}).click();
  await page.getByRole("textbox",{name:"Conversation title"}).fill("Paycheck Totals");
  await page.locator(".dz-chat-title-editor").getByRole("button",{name:"Save",exact:true}).click();
  await expect(page.getByRole("button",{name:"Paycheck Totals",exact:true})).toBeVisible();
  await expect(page.locator(".workspace-breadcrumb strong")).toHaveText("Paycheck Totals");
  await expect(page.getByText("Original content",{exact:true})).toBeVisible();
  expect(writes).toBe(1);
});


test("restored execution shows recorded provider outcomes and time without dispatch",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000194";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"History fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Recorded execution"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"External task waiting for access.",recorded_progress:{status:"incomplete",elapsed_ms:64000,truncated:true,events:[{type:"tool_status",sequence:3,id:"one",name:"invoke_tool",status:"returned",operation:"get_pull_request",outcome:"provider_response"},{type:"tool_status",sequence:4,id:"two",name:"request_app_connection",status:"returned",outcome:"authorization_required"}]}}]}}));
  let dispatches=0;
  await page.route("**/dz/v2/personal/chat*",r=>{dispatches++;return r.fulfill({status:500});});
  await page.goto("/app");
  const panel=page.getByRole("region",{name:"Execution progress"});
  await expect(panel.getByText("get pull request",{exact:true})).toBeVisible();
  await expect(panel.getByText("Waiting for authorization",{exact:true})).toBeVisible();
  await expect(panel.getByText(/1m 04s recorded execution/)).toBeVisible();
  await expect(panel.getByText("Earlier execution events were not retained.")).toBeVisible();
  expect(dispatches).toBe(0);
});


test("curated account font loads local bytes without preloading the catalog",async({page})=>{
 const id="font-fixture-account",cid="00000000-0000-4000-8000-000000000195";
 const prefs={theme:"light",accent:null,ambient:null,glow:100,font:"google_ebgaramond",fontScale:100,density:"comfortable",navPosition:"auto",sidebarWidth:265,cornerRadius:20,glassBlur:18,messageWidth:800,navLabels:true};
 const loaded=[],external=[];page.on("request",r=>{if(r.resourceType()==="font")loaded.push(r.url());if(/fonts\.googleapis\.com|fonts\.gstatic\.com/.test(r.url()))external.push(r.url());});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id,display_name:"Font fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Font test"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"A sample in EB Garamond."}]}}));
 await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision:1,preferences:prefs}}));
 await page.goto("/app");
 await expect(page.locator("html")).toHaveAttribute("data-v4-font","google_ebgaramond");
 await expect(page.getByText("A sample in EB Garamond.",{exact:true})).toHaveCSS("font-family",/DZ EB Garamond/);
 await expect.poll(()=>page.evaluate(async()=>{const f=await document.fonts.load('16px "DZ EB Garamond"');return f.length>0&&f.every(face=>face.status==="loaded");})).toBe(true);
 expect(loaded.some(url=>/\/assets\/ebgaramond-.*\.ttf/.test(url))).toBe(true);
 expect(loaded.filter(url=>/\/assets\/(?:manrope|firacode|cinzel)-/.test(url))).toHaveLength(0);
 expect(external).toHaveLength(0);
});


test("GenUI nested tabs and local grid controls render validated native data",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000197";
  const grid={version:7,type:"data_grid",title:"Recorded values",columns:["Item","Value"],rows:[["Gamma",30],["Alpha",10],["Beta",20]]};
  const lines={version:7,type:"multi_line",title:"Comparison chart",labels:["Jan","Feb","Mar"],unit:"units",series:[{label:"First",values:[2,4,6]},{label:"Second",values:[1,3,5]}]};
  const tabs={version:7,type:"tabs",title:"Research view",tabs:[{label:"Table",child:grid},{label:"Chart",child:lines}]};
  const malformed={...tabs,title:"Invalid tabs",tabs:[{label:"Duplicate",child:grid},{label:"Duplicate",child:lines}]};
  const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Grid fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Grid fixture"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:fence(tabs)+"\n\n"+fence(malformed)}]}}));
  await page.goto("/app");
  const panel=page.getByRole("region",{name:"Research view",exact:true});
  await expect(panel).toBeVisible();
  const table=panel.getByRole("region",{name:"Recorded values",exact:true});
  await table.getByRole("button",{name:"Value",exact:true}).click();
  await expect(table.getByRole("row").nth(1)).toContainText("Alpha");
  await expect(table.getByRole("columnheader",{name:/Value/})).toHaveAttribute("aria-sort","ascending");
  await table.getByRole("searchbox",{name:"Filter rows"}).fill("beta");
  await expect(table.getByRole("row")).toHaveCount(2);
  await expect(table.getByRole("status")).toHaveText("1 of 3 rows");
  await panel.getByRole("tab",{name:"Table",exact:true}).focus();
  await page.keyboard.press("ArrowRight");
  await expect(panel.getByRole("tab",{name:"Chart",exact:true})).toHaveAttribute("aria-selected","true");
  const chart=panel.getByRole("region",{name:"Comparison chart",exact:true});
  await expect(chart.getByRole("img")).toBeVisible();
  await chart.getByText("View data values",{exact:true}).click();
  await expect(chart.getByRole("row").nth(3).getByRole("cell").nth(1)).toHaveText("6");
  await expect(chart.getByRole("row").nth(3).getByRole("cell").nth(2)).toHaveText("5");
  await expect(page.getByRole("region",{name:"Invalid tabs",exact:true})).toHaveCount(0);
});


test("submitted user text stays neutral across accent changes in both themes",async({page})=>{
  const id="00000000-0000-4000-8000-000000000201";
  const account="neutral-bubble-fixture";
  const prefs={theme:"dark",accent:"#008000",ambient:null,glow:100,font:"system",fontScale:100,density:"comfortable",navPosition:"auto",sidebarWidth:265,cornerRadius:20,glassBlur:18,messageWidth:800,navLabels:true};
  let revision=1;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:account,display_name:"Bubble fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Neutral text"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"My text should remain neutral."}]}}));
  await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision,preferences:prefs}}));
  for(const theme of ["dark","light"])for(const accent of ["#008000","#6096ef","#ed7a3c"]){
    prefs.theme=theme;prefs.accent=accent;revision++;
    await page.goto("/app");
    await expect.poll(()=>page.locator("html").evaluate(el=>el.style.getPropertyValue("--v4-pref-accent"))).toBe(accent);
    await expect(page.locator("html")).toHaveAttribute("data-workspace-theme",theme);
    const content=page.locator(".message.user .message-content");
    await expect(content).toHaveText("My text should remain neutral.");
    await expect(content).toHaveCSS("background-color","rgba(0, 0, 0, 0)");
    await expect(content).toHaveCSS("border-top-width","0px");
  }
});

test("long execution exposes bounded semantic activity and preserves every technical outcome",async({page})=>{
  const id="00000000-0000-4000-8000-000000000202";
  const calls=[];
  const add=(name,status="returned",outcome)=>calls.push({type:"tool_status",sequence:calls.length+1,id:"call-"+calls.length,name,status,outcome,elapsed_ms:100});
  add("web_search");add("computer_read_file");add("web_search");add("describe_tool");add("computer_python");add("create_document_artifact");add("computer_write_file");add("mcp_read_search_repositories_abcd1234");add("invoke_tool","failed","failed");add("request_app_connection","returned","authorization_required");
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Activity fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Long recorded activity"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Incomplete request.",recorded_progress:{status:"incomplete",events:calls}}]}}));
  await page.goto("/app");
  const panel=page.getByRole("region",{name:"Execution progress"});
  await expect(panel.getByText("10 recorded calls · 2 need attention")).toBeVisible();
  await expect(panel.getByRole("list",{name:"Recorded tool activity"}).locator("li")).toHaveCount(6);
  await expect(panel.getByRole("list",{name:"Recorded tool activity"}).getByText(/^Waiting for authorization · 0\.1s$/)).toBeVisible();
  await expect(panel.getByText("mcp_read_search_repositories_abcd1234",{exact:true})).not.toBeVisible();
  await panel.getByText("All activity · 9 operations",{exact:true}).click();
  await expect(panel.getByRole("list",{name:"All recorded operations"}).getByText("Searching the web × 2",{exact:true})).toBeVisible();
  await panel.getByText("Technical tool names",{exact:true}).click();
  await expect(panel.getByText("mcp_read_search_repositories_abcd1234",{exact:true})).toBeVisible();
});


test("native unsent text survives reload and remains scoped to a verified identity and chat",async({page})=>{
  const a="00000000-0000-4000-8000-000000000211",b="00000000-0000-4000-8000-000000000212";
  let owner="draft-account-a",submissions=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:owner,display_name:"Draft fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:a,title:"Draft A"},{id:b,title:"Draft B"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/*/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Stored response"}]}}));
  await page.route("**/dz/v2/personal/chat*",r=>{submissions++;return r.fulfill({status:500});});
  await page.goto("/app");
  await expect(page.getByText("Stored response",{exact:true})).toBeVisible();
  await page.locator("#message-input").fill("Unsent alpha");
  await page.getByRole("button",{name:"Draft B",exact:true}).click();
  await expect(page.locator("#message-input")).toHaveValue("");
  await page.locator("#message-input").fill("Unsent beta");
  await page.reload();
  await expect(page.locator("#message-input")).toHaveValue("Unsent alpha");
  await page.getByRole("button",{name:"Draft B",exact:true}).click();
  await expect(page.locator("#message-input")).toHaveValue("Unsent beta");
  owner="draft-account-b";
  await page.reload();
  await expect(page.getByText("Stored response",{exact:true})).toBeVisible();
  await expect(page.locator("#message-input")).toHaveValue("");
  await page.getByRole("button",{name:"Draft B",exact:true}).click();
  await expect(page.locator("#message-input")).toHaveValue("");
  expect(submissions).toBe(0);
});

test("already authenticated login entry goes to chat, not account settings",async({page})=>{
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"returning-owner",display_name:"Returning user"}}));
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.goto("/login");
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.locator("#message-input")).toBeVisible();
});


test("workflow confirmation uses exact committed proposal and originating conversation without manual UUID entry",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000221",rid="00000000-0000-4000-8000-000000000222";
  const proposal={kind:"finite",cron:null,digest:"a".repeat(64),expires_at:new Date(Date.now()+600000).toISOString(),plan:{request_id:rid,conversation_id:cid,objective:"Send a short reminder",start_after_minutes:5,start_at:null,phases:[{id:"remind",objective:"Send the reminder"}],attachment_ids:[],mcp_connection_ids:[],allow_computer:false}};
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true,durable_workflows_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"workflow-review-owner",display_name:"Workflow fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Reminder"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Older untrusted proposal"},{role:"assistant",content:"Server proposal",widget_request_id:rid,workflow_draft:proposal}]}}));
  let submissions=0;
  await page.route("**/dz/v2/personal/chat/stream",r=>{
    submissions++;
    const body=r.request().postDataJSON();
    expect(body.message).toBe("confirm workflow "+rid);
    expect(body.conversation_id).toBe(cid);
    expect(body.attachment_ids).toBeUndefined();
    expect(body.automatic_tools).toBe(true);
    return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:body.request_id,status:"completed",message:"Workflow scheduled."}})+"\n\n"});
  });
  await page.goto("/app");
  const review=page.getByRole("region",{name:"Review workflow proposal"});
  await expect(review).toHaveCount(1);
  await expect(review.getByText("5 minutes after confirmation")).toBeVisible();
  await expect(review.getByRole("heading",{name:"Send a short reminder",exact:true})).toBeVisible();
  expect(submissions).toBe(0);
  await review.getByRole("button",{name:"Edit workflow graph"}).click();
  const graph=review.getByRole("region",{name:"Workflow graph editor"});
  await graph.getByRole("button",{name:"Add phase"}).click();
  await graph.getByLabel("Phase instructions").fill("Review the result");
  await expect(graph.locator(".fe15-graph-node")).toHaveCount(2);
  await expect(graph.locator(".fe15-graph-edges > path")).toHaveCount(1);
  await graph.getByRole("button",{name:"Move earlier"}).click();
  await expect(graph.getByRole("alert")).toContainText("dependencies");
  await expect(graph.getByRole("button",{name:"Prepare revised proposal in chat"})).toBeEnabled();
  await expect(review.getByRole("button",{name:"Confirm schedule"})).toBeDisabled();
  await graph.getByRole("button",{name:"Cancel edits"}).click();
  expect(submissions).toBe(0);
  await review.getByRole("button",{name:"Confirm schedule"}).click();
  await expect(page.getByText("Workflow scheduled.",{exact:true})).toBeVisible();
  expect(submissions).toBe(1);
  await expect(review.getByRole("button",{name:"Confirm schedule"})).toHaveCount(0);
});


test("workflow review and graph revisions preserve explicit second-level timing without sending",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000225",rid="00000000-0000-4000-8000-000000000226";
 const proposal={kind:"finite",cron:null,digest:"b".repeat(64),expires_at:new Date(Date.now()+600000).toISOString(),plan:{request_id:rid,conversation_id:cid,objective:"Publish a QA result",start_after_minutes:1,start_after_seconds:10,start_at:null,phases:[{id:"calculate",objective:"Calculate"},{id:"publish",objective:"Publish",depends_on:["calculate"],wait_after_previous_minutes:0,wait_after_previous_seconds:10}],attachment_ids:[],mcp_connection_ids:[],allow_computer:false}};
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true,durable_workflows_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"workflow-seconds-owner",display_name:"Workflow fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"QA seconds"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 const stored=[{role:"assistant",content:"Server proposal",widget_request_id:rid,workflow_draft:proposal}];
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:stored}}));
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"workflow-review-fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let submissions=0,sent=[];
 await page.route("**/dz/v2/personal/chat/stream",r=>{
   submissions++;const body=r.request().postDataJSON();sent.push(body);
   if(submissions===1){
     const next={...proposal,digest:"c".repeat(64),plan:{...proposal.plan,request_id:body.request_id,phases:[proposal.plan.phases[0],{...proposal.plan.phases[1],wait_after_previous_seconds:12}]}};
     stored.push({role:"user",content:body.message},{role:"assistant",content:"Fresh server proposal",widget_request_id:body.request_id,workflow_draft:next});
     return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:body.request_id,status:"completed",message:"Fresh server proposal",workflow_draft:next}})+"\n\n"});
   }
   return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:body.request_id,status:"completed",message:"New workflow scheduled"}})+"\n\n"});
 });
 await page.goto("/app");
 const review=page.getByRole("region",{name:"Review workflow proposal"});
 await expect(review.getByText("10 seconds after confirmation",{exact:true})).toBeVisible();
 await expect(review.locator("ol").getByText(/Wait 10 seconds after previous phase/)).toBeVisible();
 await expect(review.getByText("1 minute after confirmation",{exact:true})).toHaveCount(0);
 await review.getByRole("button",{name:"Edit workflow graph"}).click();
 const editor=review.getByRole("region",{name:"Workflow graph editor"});
 await expect(editor.getByLabel("Schedule or timing")).toHaveValue("10 seconds after confirmation");
 await editor.getByRole("button",{name:/Phase 2 · publish/}).click();
 await expect(editor.getByLabel("Wait unit")).toHaveValue("seconds");
 await expect(editor.getByLabel("Wait after previous phase")).toHaveValue("10");
 await editor.getByLabel("Wait unit").selectOption("minutes");
 await expect(editor.getByRole("alert")).toContainText("cannot be represented as whole minutes");
 await expect(editor.getByLabel("Wait unit")).toHaveValue("seconds");
 await editor.getByLabel("Wait after previous phase").fill("12");
 await editor.getByRole("button",{name:"Prepare revised proposal in chat"}).click();
 const card=page.getByRole("region",{name:"Prepared workflow request"});
 await expect(card).toBeVisible();
 await expect(card.getByText("Publish a QA result",{exact:true})).toBeVisible();
 await expect(review.getByRole("button",{name:"Confirm schedule"})).toBeDisabled();
 await expect(page.locator("#message-input")).toBeHidden();
 await expect(card.locator("pre")).toBeHidden();
 await card.getByText("Advanced: exact request sent to the agent",{exact:true}).click();
 const draft=await card.locator("pre").textContent();
 const graph=JSON.parse(draft.slice(draft.indexOf("\n")+1));
 expect(graph.trigger.detail).toBe("10 seconds after confirmation");
 expect(graph.phases[1].wait_after_previous_seconds).toBe(12);
 expect(graph.phases[1].wait_after_previous_minutes).toBe(0);
 expect(graph.phases[1].waitUnit).toBeUndefined();
 expect(submissions).toBe(0);
 // Reopen the exact graph from the composer, then cancel without losing edits.
 await card.getByRole("button",{name:"Edit workflow"}).click();
 const modal=page.getByRole("dialog",{name:"Edit prepared workflow request"});
 await expect(modal.getByLabel("Workflow objective")).toHaveValue("Publish a QA result");
 await modal.getByRole("button",{name:/Phase 2 · publish/}).click();
 await expect(modal.getByLabel("Wait after previous phase")).toHaveValue("12");
 await modal.getByRole("button",{name:"Cancel edits"}).click();
 await expect(modal).toHaveCount(0);
 expect(submissions).toBe(0);
 // Reopening an owner-scoped stored draft requires explicitly opening its chat.
 await page.reload();
 await page.locator("#sidebar").getByRole("button",{name:"QA seconds",exact:true}).click();
 await expect(card).toBeVisible();
 await expect(card.locator("pre")).toBeHidden();
 await card.getByText("Advanced: exact request sent to the agent",{exact:true}).click();
 await expect(card.locator("pre")).toHaveText(draft);
 const msg=page.locator("#message-input");
 expect(await msg.inputValue()).toBe(draft);
 await page.getByRole("button",{name:"Send message",exact:true}).click();
 await expect.poll(()=>submissions).toBe(1);
 expect(sent[0].message).toBe(draft);
 expect(sent[0].conversation_id).toBe(cid);
 expect(sent[0].attachment_ids).toBeUndefined();
 const historyCard=page.getByRole("region",{name:"Workflow request from builder"});
 await expect(historyCard).toBeVisible();
 await expect(historyCard.getByText("Wait 12 seconds after previous phase")).toBeVisible();
 await expect(historyCard.locator("pre")).toBeHidden();
 await expect(review).toHaveCount(2);
 await expect(review.last().getByRole("button",{name:"Confirm schedule"})).toBeEnabled();
 await page.reload();
 await expect(historyCard).toBeVisible();
 await historyCard.getByText("Advanced: exact request sent to the agent",{exact:true}).click();
 await expect(historyCard.locator("pre")).toHaveText(draft);
 await expect(review.last().getByRole("button",{name:"Confirm schedule"})).toBeEnabled();
 await review.last().getByRole("button",{name:"Confirm schedule"}).click();
 await expect(page.getByText("New workflow scheduled",{exact:true})).toBeVisible();
 expect(submissions).toBe(2);
 expect(sent[1].message).toBe("confirm workflow "+sent[0].request_id);
});

test("native appearance widget previews locally and saves only an explicit revision-checked edit",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000231",rid="00000000-0000-4000-8000-000000000232";
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 let snapshot={revision:1,preferences:{theme:"light",accent:"#ed7a3c"}},writes=[];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"appearance-editor-owner",display_name:"Appearance fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Customize"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence({version:7,type:"appearance_editor",title:"Choose appearance"})+"\n\n"+fence({version:7,type:"appearance_editor",title:"Unsafe editor",patch:{accent:"#008000"}})}]}}));
 await page.route("**/dz/v2/personal/appearance",r=>{if(r.request().method()==="PATCH"){const b=r.request().postDataJSON();writes.push(b);expect(b.expected_revision).toBe(snapshot.revision);snapshot={revision:snapshot.revision+1,preferences:{...snapshot.preferences,...b.patch}};}return r.fulfill({json:snapshot});});
 await page.goto("/app");
 const widget=page.getByRole("region",{name:"Choose appearance",exact:true});
 await widget.getByRole("button",{name:"Open appearance editor"}).click();
 const accent=widget.locator('input[type="color"]').first();
 await expect(accent).toHaveValue("#ed7a3c");
 await accent.fill("#008000");
 await expect(widget.locator(".dz-appearance-sample")).toHaveCSS("--sample-accent","#008000");
 await expect(widget.getByText("Workspace preview",{exact:true})).toBeVisible();
 await expect(widget.getByText("Workspace and navigation",{exact:true})).toBeVisible();
 expect(writes).toHaveLength(0);
 await expect.poll(()=>page.locator("html").evaluate(el=>el.style.getPropertyValue("--v4-pref-accent"))).toBe("#ed7a3c");
 await widget.getByRole("button",{name:"Cancel edits"}).click();
 await expect(accent).toHaveValue("#ed7a3c");
 await accent.fill("#008000");
 await widget.getByRole("button",{name:"Save appearance"}).click();
 await expect.poll(()=>writes.length).toBe(1);
 expect(writes[0]).toEqual({expected_revision:1,patch:{accent:"#008000"}});
 await expect.poll(()=>page.locator("html").evaluate(el=>el.style.getPropertyValue("--v4-pref-accent"))).toBe("#008000");
 await expect(page.getByRole("region",{name:"Unsafe editor",exact:true})).toHaveCount(0);
});

test("native appearance preset previews readable draft and saves only explicit patch",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000231",rid="00000000-0000-4000-8000-000000000232";
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 let snapshot={revision:1,preferences:{theme:"light",accent:"#ed7a3c",font:"system",fontScale:100,density:"comfortable",glow:100}},writes=[];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"appearance-preset-owner",display_name:"Appearance fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Customize"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence({version:7,type:"appearance_editor",title:"Readable preview",preset:"readable"})+"\n\n"+fence({version:7,type:"appearance_editor",title:"Unsafe preset",preset:"arbitrary CSS"})}]}}));
 await page.route("**/dz/v2/personal/appearance",r=>{if(r.request().method()==="PATCH"){const b=r.request().postDataJSON();writes.push(b);expect(b.expected_revision).toBe(snapshot.revision);snapshot={revision:snapshot.revision+1,preferences:{...snapshot.preferences,...b.patch}};}return r.fulfill({json:snapshot});});
 await page.goto("/app");
 const widget=page.getByRole("region",{name:"Readable preview",exact:true});
 await expect(widget.getByRole("slider",{name:/Font size/})).toHaveValue("115");
 await expect(widget.getByText("Workspace preview",{exact:true})).toBeVisible();
 await expect(page.getByRole("region",{name:"Unsafe preset",exact:true})).toHaveCount(0);
 expect(writes).toHaveLength(0);
 await widget.getByRole("button",{name:"Save appearance"}).click();
 await expect.poll(()=>writes.length).toBe(1);
 expect(writes[0]).toEqual({expected_revision:1,patch:{font:"google_inter",fontScale:115,density:"spacious",glow:50}});
});


test("unconfirmed workflow stop prevents another mutation until a fresh read",async({page})=>{
 const id="00000000-0000-4000-8000-000000000241";let stops=0;
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"workflow-stop-owner",display_name:"Fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[{goal_id:id,objective:"Stop fixture",state:"active"}]}}));
 await page.route("**/dz/v2/personal/workflows/"+id+"/cancel",r=>{stops++;return r.fulfill({status:503,json:{detail:"Outcome unavailable"}});});
 await page.goto("/app");
 await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true}).click();
 const list=page.getByRole("region",{name:"Native workflows"});
 await list.getByRole("button",{name:"Stop workflow",exact:true}).click();
 await list.getByRole("button",{name:"Confirm stop"}).click();
 await expect(list.getByText("Stop outcome not confirmed. Refresh before acting again.")).toBeVisible();
 await expect(list.getByRole("button",{name:"Stop workflow",exact:true})).toBeDisabled();
 expect(stops).toBe(1);
 await list.getByRole("button",{name:"Refresh workflows"}).click();
 await expect(list.getByRole("button",{name:"Stop workflow",exact:true})).toBeEnabled();
 expect(stops).toBe(1);
});


test("provider branding and compact picker remain usable in a short viewport",async({page})=>{
 await page.setViewportSize({width:1000,height:650});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"owner-apps",display_name:"Apps fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"github",description:"Use authorized GitHub repositories and issues. ".repeat(5),requested_scopes:[]}]}}));
 await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[]}}));
 await page.goto("/app");
 await page.getByRole("button",{name:"Open attachment and input menu"}).click();
 const menu=page.getByRole("group",{name:"Input options"});
 const github=menu.getByRole("button",{name:/GitHub/});
 await expect(github.locator('[data-provider-brand="github"]')).toBeVisible();
 const search=menu.getByRole("searchbox",{name:"Search apps and tools"});
 await expect(search).toBeVisible();
 expect(await menu.evaluate(el=>Array.from(el.children).filter(x=>x.getClientRects().length>0).every((x,i,a)=>i===0||x.getBoundingClientRect().top>=a[i-1].getBoundingClientRect().bottom-1))).toBe(true);
 await page.keyboard.press("Escape");
 await showAdvancedRail(page);
 await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
 const apps=page.getByRole("region",{name:"DragonZpyder MCP connections"});
 await expect(apps.locator('[data-provider-brand="github"]')).toBeVisible();
 await expect(apps.getByText("GitHub",{exact:true})).toBeVisible();
 await expect(apps.getByRole("button",{name:"Connect",exact:true})).toBeEnabled();
});


test("research desk previews, rearranges, preserves edits, saves project and reloads undo",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000501",other="00000000-0000-4000-8000-000000000502",pid="00000000-0000-4000-8000-000000000503",qid="00000000-0000-4000-8000-000000000504",rid="00000000-0000-4000-8000-000000000505";
 const layout={panels:[{id:"chat",size:2},{id:"work",size:3},{id:"sources",size:1}]};
 const proposal={version:7,type:"workspace_layout",title:"Research desk",layout};
 const table={version:7,type:"data_grid",title:"Existing comparison",columns:["Material","Weight"],rows:[["Carbon",4],["Iron",9]]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 const url="https://example.org/research";
 const {createHash}=await import("node:crypto"),hash=createHash("sha256").update(url).digest("hex");
 let snapshot={revision:0,layout:null,previous_layout:null},writes=[];
 await page.setViewportSize({width:1560,height:900});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"desk-owner",display_name:"Desk fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Desk conversation"},{id:other,title:"Other conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[{id:pid,name:"Research project",conversations:[{id:cid,title:"Desk conversation"}]},{id:qid,name:"Other project",conversations:[{id:other,title:"Other conversation"}]}]}}));
 await page.route("**/dz/v2/personal/projects/"+qid+"/layout",r=>{expect(r.request().method()).toBe("GET");return r.fulfill({json:{revision:0,layout:null,previous_layout:null}});});
 await page.route("**/dz/v2/personal/projects/"+pid+"/layout",r=>{
   if(r.request().method()==="PATCH"){
     const body=r.request().postDataJSON();
     expect(r.request().headers()["x-dz-csrf"]).toBe("test");
     expect(body.conversation_id).toBe(cid);
     writes.push(body);
     if(body.expected_revision!==snapshot.revision)return r.fulfill({status:409,json:{detail:"Project changed"}});
     snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};
   }
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,source_hashes:{[hash]:"direct_read"},content:"[Recorded research]("+url+") [Unverified](https://example.org/unverified)\n\n"+fence(table)+"\n\n"+fence(proposal)+"\n\n"+fence({...proposal,title:"Invalid layout",layout:{...layout,css:"invalid"}})}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Other project."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 const preview=page.getByRole("button",{name:"Preview workspace layout",exact:true});
 await expect(preview).toBeVisible();
 await expect(page.getByRole("region",{name:"Invalid layout",exact:true})).toHaveCount(0);
 const chat=page.locator("#message-input");
 await chat.fill("Unsent research draft");
 await preview.click();
 const controls=page.getByRole("region",{name:"Workspace layout controls"}),work=page.getByRole("region",{name:"Work Area"}),sources=page.getByRole("region",{name:"Sources"});
 await expect(controls).toContainText("Project: Research project");
 await expect(controls).toContainText("Layout preview");
 await expect(sources.getByRole("link",{name:"Recorded research"})).toHaveAttribute("href",url);
 await expect(sources.getByRole("link",{name:"Unverified"})).toHaveCount(0);
 const cell=work.getByRole("textbox",{name:"Weight row 1"});
 await cell.fill("6");
 await work.getByRole("button",{name:"Use working table in chat"}).click();
 await expect(work.getByRole("status")).toContainText("existing draft");
 await expect(chat).toHaveValue("Unsent research draft");
 await chat.fill("");
 await work.getByRole("button",{name:"Use working table in chat"}).click();
 await expect(chat).toHaveValue(/Workspace selection for my next request[\s\S]*"Carbon","6"/);
 await chat.fill("Unsent research draft");
 await controls.getByText("Customize layout",{exact:true}).click();
 const move=controls.getByRole("button",{name:"Move Work Area earlier"});
 await move.focus();await page.keyboard.press("Enter");
 await expect(cell).toHaveValue("6");
 await expect(chat).toHaveValue("Unsent research draft");
 await controls.getByRole("button",{name:"Cancel",exact:true}).click();
 await expect(controls).toHaveCount(0);
 expect(writes).toHaveLength(0);
 await preview.click();
 await expect(cell).toHaveValue("6");
 await expect(chat).toHaveValue("Unsent research draft");
 await page.setViewportSize({width:390,height:844});
 await expect(work).toBeVisible();await expect(sources).toBeVisible();
 await page.setViewportSize({width:1560,height:900});
 await controls.getByRole("button",{name:"Save to this project"}).click();
 await expect(controls).toContainText("Project layout");
 expect(writes).toHaveLength(1);
 await expect(chat).toHaveValue("Unsent research draft");
 await page.reload();
 await expect(controls).toContainText("Project layout");
 await controls.getByRole("button",{name:"Undo project layout"}).click();
 await expect(controls).toHaveCount(0);
 expect(writes).toHaveLength(2);expect(snapshot.layout).toBeNull();
 await page.locator("#sidebar").getByRole("button",{name:"Other conversation",exact:true}).click();
 await expect(page.getByText("Other project.",{exact:true})).toBeVisible();
 await expect(controls).toHaveCount(0);
 expect(writes).toHaveLength(2);
});


test("adaptive desk accepts optional registered panels and never auto-opens historical proposals",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000611",rid="00000000-0000-4000-8000-000000000612";
 const layout={panels:[{id:"chat",size:3},{id:"files",size:2},{id:"activity",size:1}]};
 const widget={version:7,type:"workspace_layout_auto",title:"Development results",layout};
 const fence=["\x60\x60\x60dz-ui",JSON.stringify(widget),"\x60\x60\x60"].join("\n");
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"adaptive-owner",display_name:"Adaptive fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Adaptive conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:fence,widget_request_id:rid}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 const button=page.getByRole("button",{name:"Preview workspace layout",exact:true});
 await expect(button).toBeVisible();
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toHaveCount(0);
 await button.click();
 const controls=page.getByRole("region",{name:"Workspace layout controls"});
 await expect(controls).toBeVisible();
 await expect(page.getByRole("region",{name:"Files",exact:true})).toContainText("No recorded conversation files");
 await expect(page.getByRole("region",{name:"Activity",exact:true})).toContainText("No execution receipt");
 await expect(page.getByRole("region",{name:"Work Area",exact:true})).not.toBeVisible();
 await controls.getByText("Customize layout",{exact:true}).click();
 await controls.getByRole("button",{name:"Move Files earlier"}).click();
 await controls.getByRole("button",{name:"Cancel",exact:true}).click();
 await expect(controls).toHaveCount(0);
});


test("fresh native response adapts the workspace without a click and cancel respects the user lock",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000621";
 const layout={panels:[{id:"chat",size:3},{id:"files",size:2},{id:"activity",size:1}]};
 const fence=["\x60\x60\x60dz-ui",JSON.stringify({version:7,type:"workspace_layout_auto",title:"Task workspace",layout}),"\x60\x60\x60"].join("\n");
 let dispatches=0;
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"fresh-desk-owner",display_name:"Fresh desk fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Fresh task"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Original conversation"}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/v2/personal/chat/stream",r=>{
   const body=r.request().postDataJSON();
   expect(body.conversation_id).toBe(cid);
   dispatches++;
   return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:body.request_id,status:"completed",message:"Task result "+dispatches+"\n\n"+fence}})+"\n\n"});
 });
 await page.goto("/app");
 await expect(page.getByText("Original conversation",{exact:true})).toBeVisible();
 const controls=page.getByRole("region",{name:"Workspace layout controls"});
 const composer=page.locator("#composer"),input=page.locator("#message-input");
 const send=async message=>{await input.fill(message);await composer.evaluate(form=>form.requestSubmit());};
 await send("Show files and execution evidence.");
 await expect(controls).toContainText("Automatic task layout");
 await expect(page.getByRole("region",{name:"Files",exact:true})).toBeVisible();
 await expect(page.getByRole("region",{name:"Activity",exact:true})).toBeVisible();
 await controls.getByRole("button",{name:"Cancel",exact:true}).click();
 await expect(controls).toHaveCount(0);
 await expect(page.getByRole("button",{name:"Manual",exact:true})).toBeVisible();
 await send("Show the next task.");
 await expect(page.getByText("Task result 2",{exact:true})).toBeVisible();
 await expect(controls).toHaveCount(0);
 expect(dispatches).toBe(2);
});


test("official MCP App SDK view runs in isolated nested frames and routes reviewed reads and explicitly approved actions",async({page})=>{
 const {build}=await import("esbuild"),{createHash}=await import("node:crypto");
 const alias="c"+"a".repeat(30),tool="dashboard";
 const script=await build({stdin:{contents:`
 import {App,PostMessageTransport} from "@modelcontextprotocol/ext-apps";
 const app=new App({name:"Fixture app",version:"1.0.0"});
 const ready=document.getElementById("ready"),output=document.getElementById("output");
 let isolated=false;try{void parent.document.body;}catch{isolated=true;}
 document.getElementById("isolation").textContent=isolated?"isolated":"not isolated";
 app.connect(new PostMessageTransport(window.parent,window.parent)).then(()=>{ready.textContent="SDK connected";}).catch(()=>{ready.textContent="SDK connection failed";});
 document.getElementById("read").onclick=async()=>{try{const r=await app.callServerTool({name:"lookup",arguments:{x:2}});output.textContent=r.isError?"read failed":r.content[0].text;}catch{output.textContent="read failed";}};
 document.getElementById("write").onclick=async()=>{try{const r=await app.callServerTool({name:"update",arguments:{value:7}});output.textContent=r.isError?"write failed":r.content[0].text;}catch{output.textContent="write failed";}};
 document.getElementById("egress").onclick=async()=>{
  const result=await Promise.all([
    fetch("https://egress-fixture.invalid/fetch",{method:"POST",body:"synthetic"}).then(()=>"fetch allowed",()=>"fetch blocked"),
    new Promise(resolve=>{const img=new Image();img.onload=()=>resolve("image allowed");img.onerror=()=>resolve("image blocked");img.src="https://egress-fixture.invalid/image";})
  ]);
  let popup=null;try{popup=window.open("https://egress-fixture.invalid/popup","_blank");}catch{}
  if(popup)popup.close();
  document.getElementById("egress-result").textContent=result.join(", ")+(popup?", popup allowed":", popup blocked");
 };
 document.getElementById("navigate").onclick=()=>{location.assign("https://egress-fixture.invalid/navigate");};
 document.getElementById("denied").onclick=async()=>{try{const r=await app.callServerTool({name:"delete",arguments:{}});output.textContent=r.isError?"denied":"unexpected success";}catch{output.textContent="denied";}};
 `,resolveDir:process.cwd(),loader:"js"},bundle:true,write:false,format:"iife",platform:"browser",minify:true});
 const html='<html><body><div id="ready">starting</div><div id="isolation"></div><button id="read">Refresh data</button><button id="write">Update value</button><button id="denied">Unauthorized operation</button><button id="egress">Test blocked network</button><div id="egress-result"></div><button id="navigate">Test blocked navigation</button><div id="output"></div><script>'+script.outputFiles[0].text.replace(/<\/script/gi,"<\\/script")+'</'+'script></body></html>';
 expect(Buffer.byteLength(html)).toBeLessThan(1048576);
 const sha256=createHash("sha256").update(html).digest("hex"),base="**/dz/internal/mcp/connections/"+alias+"/app-views";
 let reads=0,opens=0,prepares=0,approvals=0,action=null,egressRequests=0;
 await page.context().route("https://egress-fixture.invalid/**",r=>{egressRequests++;return r.abort();});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"apps-fixture-owner",display_name:"App fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"archive",description:"Fixture",requested_scopes:[],interactive_views:true}]}}));
 await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[{connection_id:alias,provider_id:"archive",status:"active",label:"Fixture account"}]}}));
 await page.route(base,r=>r.fulfill({json:{views:[{tool_name:tool}]}}));
 await page.route(base+"/open",r=>{opens++;expect(r.request().postDataJSON()).toEqual({tool_name:tool});expect(r.request().headers()["x-dz-csrf"]).toBe("test");return r.fulfill({json:{tool_name:tool,html,sha256,view_token:"fixture-view-token",read_tools:["lookup"],action_tools:["update"]}});});
 await page.route(base+"/read",r=>{reads++;expect(r.request().postDataJSON()).toEqual({view_token:"fixture-view-token",tool_name:"lookup",arguments:{x:2}});return r.fulfill({json:{receipt:{status:"completed",provider_id:alias,capability_id:"lookup"},result:{content:[{type:"text",text:"Recorded read result"}]}}});});
 await page.route(base+"/action",r=>{prepares++;expect(r.request().postDataJSON()).toEqual({view_token:"fixture-view-token",tool_name:"update",arguments:{value:7}});action={action_id:"00000000-0000-4000-8000-000000000701",approval_digest:"a".repeat(64),provider_id:"archive",tool_name:"update",account_label:"Fixture account",connection_id:alias,state:"pending",expires_at:new Date(Date.now()+600000).toISOString(),arguments:{value:7},required_scopes:["write"]};return r.fulfill({json:action});});
 await page.route("**/dz/internal/mcp/actions",r=>r.fulfill({json:{enabled:true,actions:action?[action]:[]}}));
 await page.route("**/dz/internal/mcp/actions/*/approve",r=>{approvals++;expect(r.request().postDataJSON()).toEqual({approval_digest:"a".repeat(64)});action={...action,state:"completed"};return r.fulfill({json:{...action,app_result:{result:{content:[{type:"text",text:"Recorded write result"}]},result_truncated:false}}});});
 await page.goto("/app");
 await showAdvancedRail(page);
 await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
 await page.getByRole("button",{name:"Discover interactive views"}).click();
 await page.getByRole("button",{name:"Open dashboard",exact:true}).click();
 const view=page.getByRole("region",{name:"Interactive app dashboard"});
 await expect(view.getByText(/Connected · reviewed reads and actions/)).toBeVisible({timeout:20000});
 const inner=page.frameLocator('iframe[title="MCP App sandbox: dashboard"]').frameLocator('iframe[title="Provider app view"]');
 await expect(inner.locator("#ready")).toHaveText("SDK connected");
 await expect(inner.locator("#isolation")).toHaveText("isolated");
 await expect(view.locator("iframe")).toHaveAttribute("sandbox","allow-scripts");
 await inner.getByRole("button",{name:"Refresh data"}).click();
 await expect(inner.locator("#output")).toHaveText("Recorded read result");
 await inner.getByRole("button",{name:"Unauthorized operation"}).click();
 await expect(inner.locator("#output")).toHaveText("denied");
 await inner.getByRole("button",{name:"Update value"}).click();
 const review=view.getByRole("region",{name:"External action approvals"});
 await expect(review.getByRole("button",{name:"Approve once"})).toBeVisible();
 expect(prepares).toBe(1);expect(approvals).toBe(0);
 await expect(review).toContainText('"value": 7');
 await review.getByRole("button",{name:"Approve once"}).click();
 await expect(inner.locator("#output")).toHaveText("Recorded write result");
 expect(approvals).toBe(1);
 expect(reads).toBe(1);expect(opens).toBe(1);
 await inner.getByRole("button",{name:"Test blocked network"}).click();
 await expect(inner.locator("#egress-result")).toHaveText("fetch blocked, image blocked, popup blocked");
 expect(egressRequests).toBe(0);
 await inner.getByRole("button",{name:"Test blocked navigation"}).click();
 // Let the browser settle the attempted nested-frame navigation before checking.
 await expect.poll(()=>page.frames().some(f=>f.url().startsWith("https://egress-fixture.invalid/")),{timeout:2000}).toBe(false);
 expect(egressRequests).toBe(0);
 await view.getByRole("button",{name:"Close view"}).click();
 await expect(view).toHaveCount(0);
});


test("recorded MCP app result adapts once, loads actual SDK data, stages context and restores without reopening",async({page})=>{
 const {build}=await import("esbuild"),{createHash}=await import("node:crypto");
 const cid="00000000-0000-4000-8000-000000000801",other="00000000-0000-4000-8000-000000000802",alias="c"+"a".repeat(30),tool="dashboard",uri="ui://example/dashboard.html";
 const resourceHash=createHash("sha256").update(uri).digest("hex");
 const record={id:"00000000-0000-4000-8000-000000000803",account_id:alias,tool_name:tool,resource_id_sha256:resourceHash,result_sha256:"b".repeat(64),arguments:{query:"fixture"},result:{content:[{type:"text",text:"Recorded initial result"}],structuredContent:{value:42}}};
 const script=await build({stdin:{contents:`
 import {App,PostMessageTransport} from "@modelcontextprotocol/ext-apps";
 const app=new App({name:"Recorded result fixture",version:"1.0.0"});
 app.ontoolinput=params=>{document.getElementById("args").textContent=params.arguments.query;};
 app.ontoolresult=result=>{document.getElementById("result").textContent=result.content[0].text+" "+result.structuredContent.value;};
 document.getElementById("select").onclick=async()=>{await app.updateModelContext({content:[{type:"text",text:"Selected row"}],structuredContent:{value:42}});};
 app.connect(new PostMessageTransport(window.parent,window.parent));
 `,resolveDir:process.cwd(),loader:"js"},bundle:true,write:false,format:"iife",platform:"browser",minify:true});
 const html='<html><body><div id="args"></div><div id="result"></div><button id="select">Select row</button><script>'+script.outputFiles[0].text.replace(/<\/script/gi,"<\\/script")+'</'+'script></body></html>';
 const sha256=createHash("sha256").update(html).digest("hex"),base="**/dz/internal/mcp/connections/"+alias+"/app-views";
 let requestId=null,opens=0,reads=0,dispatches=0,mismatch=false;
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"app-history-owner",display_name:"App result fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"App results"},{id:other,title:"Other chat"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Original conversation"},...(requestId?[{role:"assistant",content:"Completed app read",widget_request_id:requestId,mcp_app_results:[record]}]:[])]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Other conversation"}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"archive",description:"Fixture",requested_scopes:[],interactive_views:true}]}}));
 await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[{connection_id:alias,provider_id:"archive",status:"active",label:"Fixture account"}]}}));
 await page.route(base+"/open",r=>{opens++;return r.fulfill({json:{tool_name:tool,html,sha256,resource_id_sha256:mismatch?"f".repeat(64):resourceHash,view_token:"fixture-view-token",read_tools:["lookup"]}});});
 await page.route(base+"/read",r=>{reads++;return r.abort();});
 await page.route("**/dz/v2/personal/chat/stream",r=>{
   const body=r.request().postDataJSON();expect(body.conversation_id).toBe(cid);requestId=body.request_id;dispatches++;
   return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:requestId,status:"completed",message:"Completed app read",mcp_app_results:[record]}})+"\n\n"});
 });
 await page.goto("/app");
 await expect(page.getByText("Original conversation",{exact:true})).toBeVisible();
 const input=page.locator("#message-input"),controls=page.getByRole("region",{name:"Workspace layout controls"}),result=page.getByRole("region",{name:"Recorded app result dashboard"});
 await input.fill("Show my dashboard");await page.locator("#composer").evaluate(form=>form.requestSubmit());
 await expect(controls).toContainText("Automatic task layout");
 await expect(result).toBeVisible();expect(opens).toBe(0);
 await input.fill("Keep this draft");await result.getByRole("button",{name:"Use recorded result in chat"}).click();
 await expect(input).toHaveValue("Keep this draft");
 await input.fill("");await result.getByRole("button",{name:"Use recorded result in chat"}).click();
 await expect(input).toHaveValue(/Workspace selection for my next request[\s\S]*Recorded initial result/);
 await input.fill("");
 await result.getByRole("button",{name:"Open result view"}).click();
 const inner=page.frameLocator('iframe[title="MCP App sandbox: dashboard"]').frameLocator('iframe[title="Provider app view"]');
 await expect(inner.locator("#args")).toHaveText("fixture");
 await expect(inner.locator("#result")).toHaveText("Recorded initial result 42");
 await inner.getByRole("button",{name:"Select row"}).click();
 const selection=page.getByRole("region",{name:"App selection for chat"});
 await expect(selection).toBeVisible();await expect(input).toHaveValue("");
 await selection.getByRole("button",{name:"Use app selection in chat"}).click();
 await expect(input).toHaveValue(/Workspace selection for my next request[\s\S]*Selected row/);
 await input.fill("");
 expect(reads).toBe(0);expect(opens).toBe(1);expect(dispatches).toBe(1);
 await page.reload();
 await expect(page.getByText("Completed app read",{exact:true})).toBeVisible();
 await expect(controls).toHaveCount(0);expect(opens).toBe(1);
 await page.getByRole("button",{name:"Preview research desk"}).click();
 await controls.getByText("Customize layout",{exact:true}).click();
 await controls.getByRole("combobox",{name:"Preview a workspace preset"}).selectOption("apps");
 await expect(result).toBeVisible();
 mismatch=true;await result.getByRole("button",{name:"Open result view"}).click();
 await expect(result.getByRole("alert")).toContainText("changed the view associated");
 expect(reads).toBe(0);expect(opens).toBe(2);
 await page.locator("#sidebar").getByRole("button",{name:"Other chat",exact:true}).click();
 await expect(page.getByText("Other conversation",{exact:true})).toBeVisible();
 await expect(result).toHaveCount(0);
});


test("separate Web sessions reconcile shared project revisions without overwriting a layout draft",async({browser})=>{
 const cid="00000000-0000-4000-8000-000000000811",pid="00000000-0000-4000-8000-000000000812";
 const first=await browser.newContext({viewport:{width:1500,height:900}}),second=await browser.newContext({viewport:{width:1400,height:850}});
 let snapshot={revision:0,layout:null,previous_layout:null},writes=0;
 try{
  for(const ctx of [first,second]){
   await ctx.addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
   await ctx.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
   await ctx.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
   await ctx.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
   await ctx.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"two-device-owner",display_name:"Workspace fixture"}}));
   await ctx.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Shared project chat"}]}}));
   await ctx.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
   await ctx.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[{id:pid,name:"Shared project",conversations:[{id:cid,title:"Shared project chat"}]}]}}));
   await ctx.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Shared conversation"}]}}));
   await ctx.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
   await ctx.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
   await ctx.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}}));
   await ctx.route("**/dz/v2/personal/projects/"+pid+"/layout",r=>{
    if(r.request().method()==="PATCH"){
     const body=r.request().postDataJSON();
     expect(body.conversation_id).toBe(cid);
     if(body.expected_revision!==snapshot.revision)return r.fulfill({status:409,json:{detail:"Project changed"}});
     writes++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};
    }
    return r.fulfill({json:snapshot});
   });
  }
  const a=await first.newPage(),b=await second.newPage();
  await Promise.all([a.goto("/app"),b.goto("/app")]);
  for(const page of [a,b])await expect(page.getByText("Shared conversation",{exact:true})).toBeVisible();
  const ca=a.getByRole("region",{name:"Workspace layout controls"}),cb=b.getByRole("region",{name:"Workspace layout controls"});
  for(const page of [a,b])await page.getByRole("button",{name:"Preview research desk"}).click();
  await expect(ca).toContainText("Project: Shared project");await expect(cb).toContainText("Project: Shared project");
  // A preview can precede membership retrieval; explicit rebase establishes
  // the loaded revision without changing its intended layout.
  for(const c of [ca,cb]){
   const rebase=c.getByRole("button",{name:"Use latest revision for this draft"});
   if(await rebase.count())await rebase.click();
   await expect(c.getByRole("button",{name:"Save to this project"})).toBeEnabled();
  }
  await cb.getByText("Customize layout",{exact:true}).click();
  await cb.getByRole("combobox",{name:"Preview a workspace preset"}).selectOption("development");
  await b.locator("#message-input").fill("Do not lose this draft");
  await ca.getByRole("button",{name:"Save to this project"}).click();
  await expect(ca).toContainText("Project layout");
  expect(writes).toBe(1);
  // Explicit refresh is also the fallback when a browser suppresses focus events.
  await cb.getByRole("button",{name:"Refresh project"}).click();
  await expect(cb.getByRole("button",{name:"Use latest revision for this draft"})).toBeVisible();
  await expect(cb.getByRole("button",{name:"Save to this project"})).toBeDisabled();
  await expect(b.getByRole("region",{name:"Files",exact:true})).toBeVisible();
  await expect(b.locator("#message-input")).toHaveValue("Do not lose this draft");
  await cb.getByRole("button",{name:"Use latest revision for this draft"}).click();
  await cb.getByRole("button",{name:"Save to this project"}).click();
  await expect(cb).toContainText("Project layout");
  expect(writes).toBe(2);expect(snapshot.layout.panels.map(p=>p.id)).toEqual(["chat","files","activity"]);
  await ca.getByRole("button",{name:"Refresh project"}).click();
  await expect(a.getByRole("region",{name:"Files",exact:true})).toBeVisible();
  await expect(a.getByRole("region",{name:"Work Area",exact:true})).not.toBeVisible();
  await expect(b.locator("#message-input")).toHaveValue("Do not lose this draft");
 }finally{await first.close();await second.close();}
});


// UI08 specialized editor fixture. These are real browser interactions with
// synthetic owner-scoped file records and revision receipts, not live acceptance.
async function openSpecializedEditor(page,filename,source){
  const id="00000000-0000-4000-8000-000000000171",revision="00000000-0000-4000-8000-000000000172";
  const sha256=s=>createHash("sha256").update(s,"utf8").digest("hex");
  const file={id,filename,direction:"generated",size:Buffer.byteLength(source),sha256:sha256(source)};
  const files=[file],writes=[];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"synthetic-native-csrf",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"UI08 fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files,next_offset:null}}));
  await page.route("**/dz/v2/personal/files/"+id,r=>r.fulfill({body:source,contentType:"text/plain; charset=utf-8"}));
  await page.route("**/dz/v2/personal/files/"+id+"/revisions",r=>{
    const body=r.request().postDataJSON();
    expect(r.request().method()).toBe("POST");
    expect(r.request().headers()["x-dz-csrf"]).toBe("synthetic-native-csrf");
    writes.push(body);
    const item={id:revision,filename:body.filename,direction:"upload",size:Buffer.byteLength(body.text),sha256:sha256(body.text),parent_artifact_id:id,integrity_verified:true};
    files.push(item);
    return r.fulfill({json:item});
  });
  await page.goto("/app");
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Files",exact:true}).click();
  const library=page.locator('[aria-label="DragonZpyder file library"][role="region"],[aria-label="DragonZpyder file library"][role="dialog"]');
  await library.getByRole("button",{name:"Preview",exact:true}).click();
  await library.getByRole("button",{name:"Edit a copy",exact:true}).click();
  return {library,writes};
}

test("UI08 CSV grid edits quoted and multiline data without truncation or implicit writes",async({page})=>{
  const {library,writes}=await openSpecializedEditor(page,"data.csv",'name,note\r\n"Ada","one,\r\ntwo"\r\n');
  await library.getByRole("button",{name:"CSV grid",exact:true}).click();
  await expect(library.getByLabel("CSV row 2, column 2",{exact:true})).toHaveValue("one,\ntwo");
  await library.getByLabel("CSV row 2, column 2",{exact:true}).fill('a,"b"\nc');
  await library.getByRole("button",{name:"Add CSV row",exact:true}).click();
  await library.getByLabel("CSV row 3, column 1",{exact:true}).fill("Grace");
  await expect(library.getByRole("button",{name:"Save edited copy"})).toBeEnabled();
  expect(writes).toHaveLength(0);
  await library.getByRole("button",{name:"Save edited copy"}).click();
  await expect(library.getByText(/Saved a separate copy/)).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0].text).toBe('"name","note"\r\n"Ada","a,""b""\nc"\r\n"Grace",""');
  await expect(library.getByRole("link",{name:"Download data.csv",exact:true})).toHaveCount(1);
});

test("UI08 JSON field edits preserve exact untouched literals and require explicit apply",async({page})=>{
  const {library,writes}=await openSpecializedEditor(page,"data.json",'{"big":9007199254740993, "x":1, "x":2}');
  await library.getByRole("button",{name:"JSON fields",exact:true}).click();
  await library.getByLabel("JSON field",{exact:true}).selectOption("2");
  await library.getByLabel("JSON value",{exact:true}).fill("{");
  await expect(library.getByRole("button",{name:"Apply JSON value"})).toBeDisabled();
  await expect(library.getByRole("button",{name:"Save edited copy"})).toBeDisabled();
  await expect(library.getByRole("button",{name:"Source",exact:true})).toBeDisabled();
  await library.getByLabel("JSON value",{exact:true}).fill('  {"ok":true}  ');
  await library.getByRole("button",{name:"Apply JSON value"}).click();
  await expect(library.getByLabel("JSON value",{exact:true})).toHaveValue('{"ok":true}');
  expect(writes).toHaveLength(0);
  await library.getByRole("button",{name:"Save edited copy"}).click();
  await expect(library.getByText(/Saved a separate copy/)).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0].text).toBe('{"big":9007199254740993, "x":1, "x":{"ok":true}}');
});

test("UI08 Markdown preview renders formatting without executable or external elements",async({page})=>{
  const {library,writes}=await openSpecializedEditor(page,"notes.md","# Original");
  await library.getByRole("button",{name:"Markdown preview",exact:true}).click();
  await library.getByLabel("Edit text copy",{exact:true}).fill('# Updated\n\n**Bold**\n\n<img src="https://example.invalid/tracker" onerror="alert(1)">\n\n[Link](https://example.invalid)');
  const preview=library.locator(".dz-preview-paper");
  await expect(preview.getByRole("heading",{name:"Updated",exact:true})).toBeVisible();
  await expect(preview.locator("strong")).toHaveText("Bold");
  await expect(preview.locator("img,script,iframe,[href],[src],[onerror]")).toHaveCount(0);
  expect(writes).toHaveLength(0);
  await library.getByRole("button",{name:"Cancel edit",exact:true}).click();
  expect(writes).toHaveLength(0);
});


// Capture authenticated synthetic surfaces at desktop and mobile widths. These
// screenshots are review artifacts, not silently regenerated golden baselines.
test("FE15 responsive visual review matrix",async({page},testInfo)=>{
  const file="00000000-0000-4000-8000-000000000351",goal="00000000-0000-4000-8000-000000000352";
  const owner="fe15-visual-owner",alias="c"+"a".repeat(30);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{computer_enabled:true,durable_workflows_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:owner,display_name:"Visual review",email:"visual@example.test"}}));
  await page.route("**/dz/recovery/status",r=>r.fulfill({json:{enabled:false}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
  await page.route("**/dz/v2/personal/frontend-diagnostics/consent",r=>r.fulfill({json:{available:false,enabled:false}}));
  await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision:1,preferences:{theme:"light",accent:"#ed7a3c"}}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"googlegmail",description:"Email",requested_scopes:["read"]},{provider_id:"github",description:"Repositories",requested_scopes:[]}]}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[{connection_id:alias,provider_id:"googlegmail",label:"Work email",status:"active",automatic_chat:true,automatic_actions:false,scopes:["read"]}]}}));
  await page.route("**/dz/internal/mcp/actions",r=>r.fulfill({json:{enabled:false,actions:[]}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files:[{id:file,filename:"quarterly-analysis.xlsx",direction:"generated",size:1234}],next_offset:null}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[{goal_id:goal,objective:"Review and summarize the weekly report",state:"active",completed_phases:0,total_phases:2,updated_at:"2026-12-13T08:00:00Z"}]}}));
  await page.route("**/dz/v2/personal/crons",r=>r.fulfill({json:{crons:[]}}));
  await page.route("**/dz/v2/personal/event-subscriptions",r=>r.fulfill({json:{subscriptions:[]}}));
  await page.route("**/dz/v2/personal/computer/allocations",r=>r.fulfill({json:{source:"owner_allocation_ledger",reserved:0,active:1,uncertain:0,retained:1,observed_at:"2026-12-13T08:00:00Z",live_runtime_verified:false}}));
  const capture=async(name,width)=>{
    await page.evaluate(()=>document.fonts.ready);
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    await page.screenshot({path:testInfo.outputPath("fe15-"+width+"-"+name+".png"),animations:"disabled",caret:"hide",fullPage:true});
  };
  for(const viewport of [{width:1440,height:960},{width:390,height:844}]){
    await page.setViewportSize(viewport);
    await page.goto("/");
    await expect(page.getByRole("heading",{level:1})).toBeVisible();
    await capture("home",viewport.width);
    await page.goto("/app");
    const nav=page.getByRole("navigation",{name:"Main navigation"});
    await expect(nav).toBeVisible();
    await page.getByRole("button",{name:"Open attachment and input menu"}).click();
    const menu=page.getByRole("group",{name:"Input options"});
    await expect(menu).toBeVisible();
    await expect(menu.getByText("Gmail",{exact:true})).toBeVisible();
    const menuLogo=menu.locator('img[data-provider-brand="googlegmail"]').first();
    await expect(menuLogo).toBeVisible();
    await expect.poll(()=>menuLogo.evaluate(el=>el.complete&&el.naturalWidth>0)).toBe(true);
    // The real composer resize observer follows the latest content with a
    // smooth scroll. Capture the settled viewport, not a mid-animation frame.
    await expect.poll(()=>page.locator("#chat-main").evaluate(el=>Math.abs(el.scrollHeight-el.clientHeight-el.scrollTop)<=1)).toBe(true);
    await expect.poll(()=>page.locator(".v4-welcome-content h1").evaluate(el=>el.getBoundingClientRect().top>=document.querySelector(".workspace-head").getBoundingClientRect().bottom-1)).toBe(true);
    await capture("composer",viewport.width);
    await page.keyboard.press("Escape");
    await showAdvancedRail(page);
    for(const [label,selector] of [["Apps",".fe15-app-name"],["Files",".fe15-file-visual"],["Tasks",".v4-task-card"],["Computer",".v4-computer-page"],["Customize",".fe15-appearance-layout"]]){
      if(viewport.width<=750&&!["Tasks","Files"].includes(label))await showAdvancedRail(page);
      await nav.getByRole("button",{name:label,exact:true}).click();
      await expect(page.locator(selector).first()).toBeVisible();
      if(label==="Apps"){const logo=page.locator('img[data-provider-brand="googlegmail"]').first();await expect(logo).toBeVisible();await expect.poll(()=>logo.evaluate(el=>el.complete&&el.naturalWidth>0)).toBe(true);}
      if(label==="Files"){await expect(page.getByLabel("Storage quota status")).toHaveText("· Storage usage unavailable");}
      await capture(label.toLowerCase(),viewport.width);
    }
    await page.goto("/account");
    await expect(page.getByRole("heading",{name:"Settings",exact:true})).toBeVisible();
    await expect(page.getByLabel("Browser diagnostics availability")).toContainText("Diagnostics N/A");
 await expect(page.getByLabel("Browser diagnostics availability")).toHaveAttribute("title","Diagnostics unavailable");
    await capture("settings",viewport.width);
  }
});


test("nested worksheet shares working state between chat and work area without account mutation",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const sheet={version:7,type:"workspace_sheet",title:"Live values",items:[{label:"January",value:12},{label:"February",value:18},{label:"March",value:15}]};
 const nested={version:7,type:"layout",title:"Working results",columns:1,children:[sheet,{version:7,type:"data_grid",title:"Comparison",columns:["Item","Value"],rows:[["A",7],["B",8]]}]};
 const proposal={version:7,type:"workspace_layout",title:"Worksheet layout",layout:{panels:[{id:"work",size:3},{id:"chat",size:2}]}};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null},widget={revision:0,values:null};
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/widgets/"+rid+"/**",r=>{if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(widget.revision);widget={revision:widget.revision+1,values:body.values};}return r.fulfill({json:widget});});
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)+"\n\n"+fence(nested)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 const preview=page.getByRole("button",{name:"Preview workspace layout",exact:true});
 await expect(preview).toBeVisible();
 await preview.click();
 const work=page.getByRole("region",{name:"Work Area",exact:true});
 const chat=page.locator(".workspace");
 await expect(work.getByRole("textbox",{name:"Value row 1"})).toHaveValue("7");
 const points=work.locator("polyline").getAttribute("points");
 const before=await points;
 await work.getByRole("spinbutton",{name:"January value"}).fill("30");
 await expect(work.getByLabel("Worksheet total")).toHaveText("63");
 await expect(chat.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 await expect(chat.getByLabel("Worksheet total")).toHaveText("63");
 await expect(work.locator("polyline")).not.toHaveAttribute("points",before);
 await work.getByRole("button",{name:"Save worksheet values"}).click();
 await expect(work.getByText(/Saved to this conversation/)).toBeVisible();
 await page.getByRole("button",{name:"Keep for this chat",exact:true}).click();
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toContainText("This chat layout");
 await page.locator("#sidebar").getByRole("button",{name:"Unrelated conversation",exact:true}).click();
 await expect(page.getByText("Unrelated chat.",{exact:true})).toBeVisible();
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toHaveCount(0);
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click();
 await expect(work.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 await page.reload();
 await expect(work.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toContainText("This chat layout");
 expect(writes).toBe(0);expect(chatWrites).toBe(1);
});


test("native retained-source workbook recalculates and saves verified expected values",async({page})=>{
 const id="00000000-0000-4000-8000-000000000821",revision="00000000-0000-4000-8000-000000000822",cid="00000000-0000-4000-8000-000000000823";
 const files=[{id,filename:"values.xlsx",direction:"generated",size:1000,editable_source:true}];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"editor-owner",display_name:"Editor fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Workbook conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Workbook ready.",artifacts:files}]}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files,next_offset:null}}));
 await page.route("**/dz/v2/personal/files/"+id+"/editor",r=>r.fulfill({json:{kind:"xlsx",specification:{title:"Values",rows:[[10],[20],[null]],formulas:{A3:"=SUM(A1:A2)"},expected_values:{A3:30}}}}));
 await page.route("**/dz/v2/personal/files/"+id+"/revisions",r=>{
   const body=r.request().postDataJSON();
   expect(body.specification.rows[0][0]).toBe(15);
   expect(body.specification.expected_values).toEqual({A3:35});
   expect(body.specification.sheets[0]).toMatchObject({name:"Forecast",rows:[["Category","Value"],["Item",42]],charts:[{type:"bar",category_column:1,value_columns:[2],end_row:2}],expected_values:{}});
   const next={id:revision,filename:body.filename,direction:"upload",size:1000,editable_source:true,parent_artifact_id:id,integrity_verified:true};files.push(next);
   return r.fulfill({json:next});
 });
 await page.goto("/app");
 await page.getByRole("button",{name:"Open editor for values.xlsx",exact:true}).click();
 const dialog=page.getByRole("dialog",{name:"Edit workspace: values.xlsx"});
 await dialog.getByRole("button",{name:"Edit document",exact:true}).click();
 await expect(dialog.getByLabel("Calculated A3",{exact:true})).toHaveText("30");
 await dialog.getByRole("textbox",{name:"Row 1, column 1",exact:true}).fill("15");
 await expect(dialog.getByLabel("Calculated A3",{exact:true})).toHaveText("35");
 await dialog.getByRole("button",{name:"Add sheet",exact:true}).click();
 await dialog.getByLabel("Sheet name",{exact:true}).fill("Forecast");
 await dialog.getByRole("textbox",{name:"Row 2, column 2",exact:true}).fill("42");
 await dialog.getByRole("button",{name:"Add chart",exact:true}).click();
 await dialog.getByRole("button",{name:"Save edited document"}).click();
 await expect(dialog.getByText(/Saved a separate copy/)).toBeVisible();
 await dialog.getByRole("button",{name:"Close editor workspace"}).click();
 await expect(dialog).toHaveCount(0);
});

test("native document editor creates sections and tables and saves a separate copy",async({page})=>{
 const id="00000000-0000-4000-8000-000000000821",revision="00000000-0000-4000-8000-000000000822",cid="00000000-0000-4000-8000-000000000823";
 const files=[{id,filename:"report.docx",direction:"generated",size:1000,editable_source:true}];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"editor-owner",display_name:"Editor fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Document conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Document ready.",artifacts:files}]}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files,next_offset:null}}));
 await page.route("**/dz/v2/personal/files/"+id+"/editor",r=>r.fulfill({json:{kind:"docx",specification:{title:"Report",paragraphs:["Introduction"]}}}));
 await page.route("**/dz/v2/personal/files/"+id+"/revisions",r=>{
   const body=r.request().postDataJSON();
   expect(body.specification.sections).toEqual([{heading:"Results",paragraphs:[],table:[["Metric","Value"],["Revenue","20"]]}]);
   expect(body.specification.rich_paragraphs[0].runs[0]).toMatchObject({text:"Verified report",bold:true,size:18});
   const next={id:revision,filename:body.filename,direction:"upload",size:1000,editable_source:true,parent_artifact_id:id,integrity_verified:true};files.push(next);
   return r.fulfill({json:next});
 });
 await page.goto("/app");
 await page.getByRole("button",{name:"Open editor for report.docx",exact:true}).click();
 const dialog=page.getByRole("dialog",{name:"Edit workspace: report.docx"});
 await dialog.getByRole("button",{name:"Edit document",exact:true}).click();
 await dialog.getByRole("button",{name:"Add section",exact:true}).click();
 await dialog.getByLabel("Heading",{exact:true}).fill("Results");
 await dialog.getByRole("button",{name:"Insert table",exact:true}).click();
 for(const [row,col,value] of [[1,1,"Metric"],[1,2,"Value"],[2,1,"Revenue"],[2,2,"20"]]){
   await dialog.getByLabel("Table row "+row+", column "+col,{exact:true}).fill(value);
 }
 await dialog.getByRole("button",{name:"Add formatted paragraph",exact:true}).click();
 const rich=dialog.getByRole("group",{name:"Rich Word content",exact:true});
 await rich.getByLabel("Text",{exact:true}).fill("Verified report");
 await rich.getByRole("checkbox",{name:"bold",exact:true}).check();
 await rich.getByLabel("Font size",{exact:true}).fill("18");
 await dialog.getByRole("button",{name:"Save edited document"}).click();
 await expect(dialog.getByText(/Saved a separate copy/)).toBeVisible();
 await dialog.getByRole("button",{name:"Close editor workspace"}).click();
 await expect(dialog).toHaveCount(0);
});

test("native slide canvas exports editable shape composition",async({page})=>{
 const id="00000000-0000-4000-8000-000000000821",revision="00000000-0000-4000-8000-000000000822",cid="00000000-0000-4000-8000-000000000823";
 const files=[{id,filename:"slides.pptx",direction:"generated",size:1000,editable_source:true}];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"editor-owner",display_name:"Editor fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Slide conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Slides ready.",artifacts:files}]}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files,next_offset:null}}));
 await page.route("**/dz/v2/personal/files/"+id+"/editor",r=>r.fulfill({json:{kind:"pptx",specification:{title:"Slides",slides:[{title:"Canvas",bullets:[]}]}}}));
 await page.route("**/dz/v2/personal/files/"+id+"/revisions",r=>{
   const body=r.request().postDataJSON();
   expect(body.specification.slides[0]).toMatchObject({layout:"blank",elements:[{type:"rectangle",text:"Custom shape",x:2,y:2,w:3,h:1}]});
   const next={id:revision,filename:body.filename,direction:"upload",size:1000,editable_source:true,parent_artifact_id:id,integrity_verified:true};files.push(next);
   return r.fulfill({json:next});
 });
 await page.goto("/app");
 await page.getByRole("button",{name:"Open editor for slides.pptx",exact:true}).click();
 const dialog=page.getByRole("dialog",{name:"Edit workspace: slides.pptx"});
 await dialog.getByRole("button",{name:"Edit document",exact:true}).click();
 await dialog.getByRole("combobox",{name:"Slide layout",exact:true}).selectOption("blank");
 await dialog.getByRole("button",{name:"Add rectangle",exact:true}).click();
 await dialog.getByLabel("Text",{exact:true}).fill("Custom shape");
 await dialog.getByLabel("Left (inches)",{exact:true}).fill("2");
 await expect(dialog.getByRole("button",{name:"Select rectangle 1"})).toHaveText("Custom shape");
 await dialog.getByRole("button",{name:"Save edited document"}).click();
 await expect(dialog.getByText(/Saved a separate copy/)).toBeVisible();
 await dialog.getByRole("button",{name:"Close editor workspace"}).click();
 await expect(dialog).toHaveCount(0);
});

test("independent application panes share dataset and restore exact response layout",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const proposal={version:7,type:"workspace_application",title:"Budget application",layout:{panels:[{id:"c_grid",size:3},{id:"c_chart",size:3},{id:"c_total",size:1},{id:"chat",size:2}],columns:[["c_grid","c_chart","c_total"],["chat"]]},datasets:[{id:"d_values",title:"Live values",kind:"numeric",items:[{label:"January",value:12},{label:"February",value:18},{label:"March",value:15}]}],components:[{id:"c_grid",title:"Budget editor",dataset:"d_values",view:"grid"},{id:"c_chart",title:"Budget chart",dataset:"d_values",view:"line"},{id:"c_total",title:"Budget total",dataset:"d_values",view:"total"}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null},widget={revision:0,values:null};
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/widgets/"+rid+"/**",r=>{if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(widget.revision);widget={revision:widget.revision+1,values:body.values};}return r.fulfill({json:widget});});
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 const preview=page.getByRole("button",{name:"Preview workspace layout",exact:true});
 await expect(preview).toBeVisible();
 await preview.click();
 const work=page.getByRole("region",{name:"Budget editor",exact:true});
 const chart=page.getByRole("region",{name:"Budget chart",exact:true});
 const total=page.getByRole("region",{name:"Budget total",exact:true});
 await expect(work.getByRole("spinbutton",{name:"January value"})).toHaveValue("12");
 const points=chart.locator("polyline").getAttribute("points");
 const before=await points;
 await work.getByRole("spinbutton",{name:"January value"}).fill("30");
 await expect(total.getByLabel("Live values total")).toHaveText("63");
 await expect(chart.locator("polyline")).not.toHaveAttribute("points",before);
 await page.getByRole("combobox",{name:"Focus workspace panel"}).selectOption("c_grid");
 await expect(work.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 await expect(total).not.toBeVisible();
 await page.getByRole("button",{name:"Restore all panels",exact:true}).click();
 await expect(total.getByLabel("Live values total")).toHaveText("63");
 expect(chatWrites).toBe(0);
 await work.getByRole("button",{name:"Save values"}).click();
 await expect(work.getByText(/Saved to this conversation/)).toBeVisible();
 await page.getByRole("button",{name:"Keep for this chat",exact:true}).click();
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toContainText("This chat layout");
 await page.locator("#sidebar").getByRole("button",{name:"Unrelated conversation",exact:true}).click();
 await expect(page.getByText("Unrelated chat.",{exact:true})).toBeVisible();
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toHaveCount(0);
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click();
 await expect(work.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 await page.reload();
 await expect(work.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toContainText("This chat layout");
 expect(writes).toBe(0);expect(chatWrites).toBe(1);expect(snapshot.layout.application).toEqual({request_id:rid,widget_index:0});
});



test("switch recorded applications and reopen original shared state by saved object identity",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const proposal={"version":7,"type":"workspace_application","title":"Original application","layout":{"panels":[{"id":"chat","size":1},{"id":"c_original","size":3}]},"datasets":[{"id":"d_values","title":"Shared values","kind":"numeric","items":[{"label":"January","value":12},{"label":"February","value":18}]}],"components":[{"id":"c_original","title":"Original editor","dataset":"d_values","view":"grid"}]},reopened={"version":7,"type":"workspace_application","title":"Reopened application","layout":{"panels":[{"id":"chat","size":1},{"id":"c_alias","size":3}]},"datasets":[],"components":[{"id":"c_alias","title":"Reopened editor","widget":{"version":7,"type":"workspace_object","title":"Existing values","object_id":"00000000-0000-4000-8000-000000000829"}}]},rid2="00000000-0000-4000-8000-000000000814",objectId="00000000-0000-4000-8000-000000000829";
 const raw=JSON.stringify({"version":7,"type":"workspace_sheet","title":"Shared values","items":[{"label":"January","value":12},{"label":"February","value":18}]}),digest=createHash("sha256").update(raw).digest("hex");
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null},widget={revision:1,values:["12","18"]},objectReads=0,legacyWrites=0;
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/widgets/"+rid+"/**",r=>{if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(widget.revision);expect(body.schema_json).toBe(raw);legacyWrites++;widget={revision:widget.revision+1,values:body.values};}return r.fulfill({json:widget});});
 await page.route("**/dz/v2/personal/conversations/"+cid+"/objects/"+objectId,r=>{objectReads++;return r.fulfill({json:{object_id:objectId,request_id:rid,path:"0.0",digest,schema_json:raw,...widget}});});
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)},{role:"assistant",widget_request_id:rid2,content:fence(reopened)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click({timeout:8000});
 const preview=page.getByRole("region",{name:"Original application",exact:true}).getByRole("button",{name:"Preview workspace layout"});
 await preview.click({timeout:8000});
 const original=page.getByRole("region",{name:"Original editor",exact:true});
 await expect(original.getByRole("spinbutton",{name:"January value"})).toHaveValue("12");
 await original.getByRole("spinbutton",{name:"January value"}).fill("30",{timeout:8000});
 const switcher=page.getByRole("combobox",{name:"Switch workspace application"});
 await switcher.selectOption(rid2+":0",{timeout:8000});
 const alias=page.getByRole("region",{name:"Reopened editor",exact:true});
 await expect(alias.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 expect(objectReads).toBeGreaterThan(0);
 await alias.getByRole("button",{name:"Save values",exact:true}).click({timeout:8000});
 await expect(alias.getByText("Saved to this conversation",{exact:true})).toBeVisible();
 await switcher.selectOption(rid+":0",{timeout:8000});
 await expect(original.getByRole("spinbutton",{name:"January value"})).toHaveValue("30");
 expect(legacyWrites).toBe(1);expect(chatWrites).toBe(0);expect(writes).toBe(0);
});

test("legacy GenUI calculator opens in the adaptive workspace with one shared live value",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const proposal={version:2,type:"calculator",title:"Legacy budget",operation:"product",inputs:[{label:"Units",initial:2},{label:"Price",initial:10}],resultLabel:"Total"};
 const rid2="00000000-0000-4000-8000-000000000814",second={version:1,type:"checklist",title:"Review tasks",items:[{label:"Inspect inputs"},{label:"Check result"}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null},widget={revision:1,values:["12","18"]},objectReads=0,legacyWrites=0;
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)},{role:"assistant",widget_request_id:rid2,content:fence(second)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click();
 const inline=page.locator(".v4-generated-ui[aria-label=\"Legacy budget\"]").filter({has:page.getByRole("button",{name:"Open in workspace",exact:true})});
 await expect(inline.getByRole("spinbutton",{name:"Units"})).toHaveValue("2");
 await inline.getByRole("spinbutton",{name:"Units"}).fill("5");
 await inline.getByRole("button",{name:"Open in workspace",exact:true}).click();
 const pane=page.locator(".dz-application-pane").filter({has:page.getByRole("spinbutton",{name:"Units"})});
 await expect(pane.getByRole("spinbutton",{name:"Units"})).toHaveValue("5");
 await pane.getByRole("spinbutton",{name:"Price"}).fill("20");
 await expect(inline.getByRole("spinbutton",{name:"Price"})).toHaveValue("20");
 await expect(pane.locator("output")).toHaveText("100");
 await page.getByText("Customize layout",{exact:true}).click();
 await page.getByRole("combobox",{name:"Add recorded application"}).selectOption(rid2+":0");
 const tasks=page.locator(".dz-application-pane").filter({has:page.getByRole("checkbox",{name:"Inspect inputs"})});
 await expect(tasks.getByRole("checkbox",{name:"Inspect inputs"})).toBeVisible();
 await tasks.getByRole("checkbox",{name:"Inspect inputs"}).check();
 await expect(page.locator(".v4-generated-ui[aria-label=\"Review tasks\"]").filter({has:page.getByRole("button",{name:"Open in workspace",exact:true})}).getByRole("checkbox",{name:"Inspect inputs"})).toBeChecked();
 await expect(pane.locator("output")).toHaveText("100");
 await page.getByRole("button",{name:"Keep for this chat",exact:true}).click();
 await expect.poll(()=>snapshot.layout?.bindings?.length).toBe(2);
 await page.reload();
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click();
 await expect(page.locator(".dz-application-pane").filter({has:page.getByRole("checkbox",{name:"Inspect inputs"})})).toBeVisible();
 expect(chatWrites).toBe(1);expect(writes).toBe(0);
});

test("named workspace lifecycle reopens the source conversation without duplicating data",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const proposal={version:2,type:"calculator",title:"Legacy budget",operation:"product",inputs:[{label:"Units",initial:2},{label:"Price",initial:10}],resultLabel:"Total"};
 const rid2="00000000-0000-4000-8000-000000000814",second={version:1,type:"checklist",title:"Review tasks",items:[{label:"Inspect inputs"},{label:"Check result"}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null},widget={revision:1,values:["12","18"]},objectReads=0,legacyWrites=0;
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true,named_workspaces_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)},{role:"assistant",widget_request_id:rid2,content:fence(second)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 let inventory=[],created=0,deleted=0;
 await page.route("**/dz/v2/personal/workspaces",r=>{
   if(r.request().method()==="POST"){const b=r.request().postDataJSON();expect(b.conversation_id).toBe(cid);inventory=[{...b,revision:1}];created++;return r.fulfill({json:inventory[0]});}
   return r.fulfill({json:{workspaces:inventory}});
 });
 await page.route("**/dz/v2/personal/workspaces/*",r=>{
   const old=inventory[0];
   if(r.request().method()==="DELETE"){expect(new URL(r.request().url()).searchParams.get("expected_revision")).toBe(String(old.revision));inventory=[];deleted++;return r.fulfill({json:{removed:true,id:old.id}});}
   const b=r.request().postDataJSON();expect(b.expected_revision).toBe(old.revision);inventory=[{...old,...(b.layout?{layout:b.layout}:{}),name:b.name,revision:old.revision+1}];return r.fulfill({json:inventory[0]});
 });
 await page.goto("/app");
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click();
 const inline=page.locator(".v4-generated-ui[aria-label=\"Legacy budget\"]").filter({has:page.getByRole("button",{name:"Open in workspace",exact:true})});
 await inline.getByRole("button",{name:"Open in workspace",exact:true}).click();
 await page.getByText("Saved workspaces",{exact:true}).click();
 const library=page.locator("#sidebar").locator("details").filter({has:page.getByText("Saved workspaces",{exact:true})});
 await library.getByLabel("Workspace name").fill("Budget workspace");
 await library.getByRole("button",{name:"Save current workspace",exact:true}).click();
 await expect(library.getByRole("button",{name:"Budget workspace",exact:true})).toBeVisible();
 expect(created).toBe(1);expect(inventory[0].layout.application.request_id).toBe(rid);
 page.once("dialog",d=>d.accept("Renamed budget"));
 await library.getByRole("button",{name:"Rename Budget workspace"}).click();
 await expect(library.getByRole("button",{name:"Renamed budget",exact:true})).toBeVisible();
 await page.reload();
 await page.locator("#sidebar").getByRole("button",{name:"Unrelated conversation",exact:true}).click();
 await page.getByText("Saved workspaces",{exact:true}).click();
 await library.getByRole("button",{name:"Renamed budget",exact:true}).click();
 await expect(page.locator(".dz-application-pane").filter({has:page.getByRole("spinbutton",{name:"Units"})})).toBeVisible();
 await expect(page.getByRole("button",{name:"Keep for this chat",exact:true})).toBeVisible();
 page.once("dialog",d=>d.accept());
 await library.getByRole("button",{name:"Remove Renamed budget"}).click();
 await expect(library.getByText("No named workspaces yet.")).toBeVisible();
 expect(created).toBe(1);expect(deleted).toBe(1);expect(chatWrites).toBe(0);expect(writes).toBe(0);
});


test("legacy tab selection and grid filters stay synchronized between chat and workspace",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const grid={version:7,type:"data_grid",title:"Records",columns:["Item","Value"],rows:[["Gamma",30],["Alpha",10],["Beta",20]]};
 const proposal={version:7,type:"tabs",title:"Research view",tabs:[{label:"Table",child:grid},{label:"Notes",child:{version:7,type:"form",title:"Notes",fields:[{label:"Working note",type:"text",initial:""}]}}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null},widget={revision:1,values:["12","18"]},objectReads=0,legacyWrites=0;
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click();
 const inline=page.locator(".v4-generated-ui[aria-label=\"Research view\"]").filter({has:page.getByRole("button",{name:"Open in workspace",exact:true})});
 await inline.getByRole("searchbox",{name:"Filter rows"}).fill("beta");
 await inline.getByRole("button",{name:"Value",exact:true}).click();
 await inline.getByRole("button",{name:"Open in workspace",exact:true}).click();
 const pane=page.locator(".dz-application-pane").filter({has:page.getByRole("tab",{name:"Table",exact:true})});
 await expect(pane.getByRole("searchbox",{name:"Filter rows"})).toHaveValue("beta");
 await expect(pane.getByRole("columnheader",{name:/Value/})).toHaveAttribute("aria-sort","ascending");
 await expect(pane.getByRole("status")).toHaveText("1 of 3 rows");
 await pane.getByRole("button",{name:"Reset table"}).click();
 await expect(inline.getByRole("searchbox",{name:"Filter rows"})).toHaveValue("");
 await expect(inline.getByRole("columnheader",{name:/Value/})).toHaveAttribute("aria-sort","none");
 await pane.getByRole("tab",{name:"Notes",exact:true}).click();
 await expect(inline.getByRole("tab",{name:"Notes",exact:true})).toHaveAttribute("aria-selected","true");
 await pane.getByRole("textbox",{name:"Working note"}).fill("Local draft");
 await expect(inline.getByRole("textbox",{name:"Working note"})).toHaveValue("Local draft");
 await expect(inline.getByRole("button",{name:"Remember values for this session"})).toHaveCount(0);
 await inline.getByRole("tab",{name:"Table",exact:true}).click();
 await expect(pane.getByRole("tab",{name:"Table",exact:true})).toHaveAttribute("aria-selected","true");
 await pane.getByRole("searchbox",{name:"Filter rows"}).fill("alpha");
 await pane.getByRole("tab",{name:"Notes",exact:true}).click();
 await expect(inline.getByRole("textbox",{name:"Working note"})).toHaveValue("Local draft");
 await inline.getByRole("tab",{name:"Table",exact:true}).click();
 await expect(pane.getByRole("searchbox",{name:"Filter rows"})).toHaveValue("alpha");
 expect(writes).toBe(0);expect(chatWrites).toBe(0);expect(legacyWrites).toBe(0);
});

test("Scientific and chart GenUI compose with shared controls and one animation clock",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000951",rid="00000000-0000-4000-8000-000000000952",rid2="00000000-0000-4000-8000-000000000953";
 const science={version:7,type:"scientific_view",title:"Shared simulation",columns:1,controls:[{id:"t",label:"Time",min:0,max:100,step:1,initial:1,unit:"s"}],panels:[{kind:"value",title:"Elapsed",expr:"t",unit:"s"}]};
 const chart={version:7,type:"chart",title:"Shared chart",kind:"bar",xLabel:"Group",yLabel:"Units",series:[{label:"Actual",points:[{x:"A",y:4}]},{label:"Plan",points:[{x:"A",y:5}]}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 let saved={revision:0,values:null},writes=0;
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"science-owner",display_name:"Science fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Shared science fixture"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(science)},{role:"assistant",widget_request_id:rid2,content:fence(chart)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/widgets/"+rid+"/**",r=>{if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(saved.revision);writes++;saved={revision:saved.revision+1,values:body.values};}return r.fulfill({json:saved});});
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 await page.locator("#sidebar").getByRole("button",{name:"Shared science fixture",exact:true}).click();
 const inline=page.locator(".v4-generated-ui[aria-label=\"Shared simulation\"]").filter({has:page.getByRole("button",{name:"Open in workspace",exact:true})});
 await inline.getByRole("slider",{name:"Time",exact:true}).fill("5");
 await inline.getByRole("button",{name:"Open in workspace",exact:true}).click();
 const pane=page.locator(".dz-application-pane").filter({has:page.getByRole("slider",{name:"Time",exact:true})});
 await expect(pane.getByRole("slider",{name:"Time",exact:true})).toHaveValue("5");
 await pane.getByRole("button",{name:"Play animation",exact:true}).click();
 await expect(inline.getByRole("button",{name:"Pause animation",exact:true})).toBeVisible();
 await expect(inline.getByRole("button",{name:"Save parameters",exact:true})).toBeDisabled();
 await inline.getByRole("button",{name:"Pause animation",exact:true}).click();
 await expect(pane.getByRole("button",{name:"Play animation",exact:true})).toBeVisible();
 await pane.getByRole("slider",{name:"Time",exact:true}).fill("12");
 await expect(inline.getByRole("slider",{name:"Time",exact:true})).toHaveValue("12");
 await expect(inline.locator("output")).toHaveText("12 s");
 await pane.getByRole("button",{name:"Save parameters",exact:true}).click();
 await expect(inline.getByText(/Saved to this conversation/)).toBeVisible();
 expect(saved.values).toEqual(["12"]);expect(writes).toBe(1);
 await page.getByText("Customize layout",{exact:true}).click();
 await page.getByRole("combobox",{name:"Add recorded application"}).selectOption(rid2+":0");
 const chartPane=page.locator(".dz-application-pane").filter({has:page.getByRole("combobox",{name:"Inspect chart point"})});
 const chartInline=page.locator(".v4-generated-ui[aria-label=\"Shared chart\"]").filter({has:page.getByRole("button",{name:"Open in workspace",exact:true})});
 await chartPane.getByRole("button",{name:/Actual/}).click();
 await expect(chartInline.getByRole("button",{name:/Actual/})).toHaveAttribute("aria-pressed","false");
 await chartInline.getByRole("combobox",{name:"Inspect chart point"}).selectOption("1:0");
 await expect(chartPane.getByRole("status")).toContainText("Plan");
 expect(writes).toBe(1);
});

test("semantic matrix and analysis share edits, sorting, undo and initial save",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const proposal={"version":7,"type":"workspace_application","title":"Unified analysis","layout":{"panels":[{"id":"chat","size":1},{"id":"c_matrix","size":3},{"id":"c_analysis","size":3}],"columns":[["chat"],["c_matrix","c_analysis"]]},"datasets":[{"id":"d_revenue","title":"Revenue","kind":"numeric","items":[{"label":"January","value":100},{"label":"February","value":300}]},{"id":"d_cost","title":"Expenses","kind":"numeric","items":[{"label":"February","value":150},{"label":"January","value":80}]}],"components":[{"id":"c_matrix","title":"Editable records","view":"matrix","datasets":["d_revenue","d_cost"]},{"id":"c_analysis","title":"Analysis","view":"analysis","datasets":["d_revenue","d_cost"],"operation":"profit_margin"}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null};const saved=new Map();
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/widgets/"+rid+"/**",r=>{const key=r.request().url();let widget=saved.get(key)||{revision:0,values:null};if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(widget.revision);expect(JSON.parse(body.schema_json).type).toBe("workspace_sheet");widget={revision:widget.revision+1,values:body.values};saved.set(key,widget);}return r.fulfill({json:widget});});
 await page.route("**/dz/v2/personal/conversations/"+cid+"/workspace-values/batch",r=>{
  const {datasets}=r.request().postDataJSON();
  expect(datasets).toHaveLength(2);
  const receipts=datasets.map(item=>{
   const key="https://127.0.0.1:5189/dz/v2/personal/conversations/"+cid+"/widgets/"+item.request_id+"/"+item.path+"/"+item.digest;
   const prior=saved.get(key)||{revision:0,values:null};expect(item.expected_revision).toBe(prior.revision);
   expect(JSON.parse(item.schema_json).type).toBe("workspace_sheet");
   const next={revision:prior.revision+1,values:item.values};saved.set(key,next);
   return {request_id:item.request_id,path:item.path,digest:item.digest,...next};
  });
  return r.fulfill({json:{datasets:receipts}});
 });
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 const preview=page.getByRole("button",{name:"Preview workspace layout",exact:true});
 await expect(preview).toBeVisible();
 await preview.click();
 const matrix=page.getByRole("region",{name:"Editable records",exact:true});
 const analysis=page.getByRole("region",{name:"Analysis",exact:true});
 await expect(analysis.getByLabel("Margin aggregate")).toHaveText("42.5%");
 await matrix.getByRole("searchbox",{name:"Search records"}).fill("January");
 await expect(matrix.getByRole("spinbutton",{name:"February Revenue"})).toHaveCount(0);
 await matrix.getByRole("spinbutton",{name:"January Revenue"}).fill("200");
 await expect(analysis.getByLabel("Margin aggregate")).toHaveText("54%");
 await matrix.getByText("Save and history by field",{exact:true}).click();
 const revenue=matrix.getByRole("region",{name:"Revenue changes",exact:true});
 await revenue.getByRole("button",{name:"Undo",exact:true}).click();
 await expect(analysis.getByLabel("Margin aggregate")).toHaveText("42.5%");
 await revenue.getByRole("button",{name:"Redo",exact:true}).click();
 await expect(analysis.getByLabel("Margin aggregate")).toHaveText("54%");
 await matrix.getByRole("button",{name:"Save all changes",exact:true}).click();
 await expect(revenue.getByText("Saved to this conversation",{exact:true})).toBeVisible();
 const cost=matrix.getByRole("region",{name:"Expenses changes",exact:true});
 await expect(cost.getByText("Saved to this conversation",{exact:true})).toBeVisible();
 expect(saved.size).toBe(2);
});

test("typed text application shares editor values with record view across refresh",async({page},testInfo)=>{
 const cid="00000000-0000-4000-8000-000000000811",other="00000000-0000-4000-8000-000000000812",rid="00000000-0000-4000-8000-000000000813";
 const proposal={version:7,type:"workspace_application",title:"Contact application",layout:{panels:[{id:"c_grid",size:3},{id:"c_chart",size:3},{id:"chat",size:2}],columns:[["c_grid","c_chart"],["chat"]]},datasets:[{id:"d_values",title:"Live values",kind:"text",items:[{label:"Name",value:"Ada"},{label:"Notes",value:"First contact"}]}],components:[{id:"c_grid",title:"Contact editor",dataset:"d_values",view:"editor"},{id:"c_chart",title:"Contact record",dataset:"d_values",view:"records"}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 let writes=0,chatWrites=0;
 let snapshot={revision:0,layout:null,previous_layout:null},widget={revision:0,values:null};
 await page.setViewportSize({width:1560,height:900});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"worksheet-owner",display_name:"Worksheet fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
   if(r.request().method()!=="GET")writes++;
   return r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}});
 });
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Worksheet conversation"},{id:other,title:"Unrelated conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/layout",r=>{
   if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(snapshot.revision);chatWrites++;snapshot={revision:snapshot.revision+1,layout:body.layout,previous_layout:snapshot.layout};}
   return r.fulfill({json:snapshot});
 });
 await page.route("**/dz/v2/personal/conversations/"+other+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/widgets/"+rid+"/**",r=>{if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(widget.revision);expect(body.value_kind).toBe("text");widget={revision:widget.revision+1,values:body.values};}return r.fulfill({json:widget});});
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(proposal)}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Unrelated chat."}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.goto("/app");
 const preview=page.getByRole("button",{name:"Preview workspace layout",exact:true});
 await expect(preview).toBeVisible();
 await preview.click();
 const work=page.getByRole("region",{name:"Contact editor",exact:true});
 const record=page.getByRole("region",{name:"Contact record",exact:true});
 await expect(work.getByRole("textbox",{name:"Name",exact:true})).toHaveValue("Ada");
 await work.getByRole("textbox",{name:"Name",exact:true}).fill("Grace");
 await expect(record.getByText("Grace",{exact:true})).toBeVisible();
 await page.screenshot({path:testInfo.outputPath("application-desktop.png"),fullPage:true});
 await page.setViewportSize({width:390,height:844});
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
 await page.screenshot({path:testInfo.outputPath("application-mobile.png"),fullPage:true});
 await page.setViewportSize({width:1560,height:900});
 await work.getByRole("button",{name:"Save values"}).click();
 await expect(work.getByText(/Saved to this conversation/)).toBeVisible();
 await page.getByRole("button",{name:"Keep for this chat",exact:true}).click();
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toContainText("This chat layout");
 await page.locator("#sidebar").getByRole("button",{name:"Unrelated conversation",exact:true}).click();
 await expect(page.getByText("Unrelated chat.",{exact:true})).toBeVisible();
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toHaveCount(0);
 await page.locator("#sidebar").getByRole("button",{name:"Worksheet conversation",exact:true}).click();
 await expect(work.getByRole("textbox",{name:"Name",exact:true})).toHaveValue("Grace");
 await page.reload();
 await expect(work.getByRole("textbox",{name:"Name",exact:true})).toHaveValue("Grace");
 await expect(page.getByRole("region",{name:"Workspace layout controls"})).toContainText("This chat layout");
 expect(writes).toBe(0);expect(chatWrites).toBe(1);expect(snapshot.layout.application).toEqual({request_id:rid,widget_index:0});
});



test("binary STL artifact preview retains source bounds even without WebGL",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000891",aid="00000000-0000-4000-8000-000000000892";
 const bytes=Buffer.alloc(134);bytes.writeUInt32LE(1,80);
 [0,0,1,0,0,0,2,0,0,0,3,0].forEach((v,i)=>bytes.writeFloatLE(v,84+i*4));
 const file={id:aid,filename:"triangle.stl",size:bytes.length,sha256:createHash("sha256").update(bytes).digest("hex")};
 await page.addInitScript(()=>{const original=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,...args){if(/^webgl/i.test(type)||type==="experimental-webgl")return null;return original.call(this,type,...args);};});
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Mesh fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Mesh conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Mesh fixture",artifacts:[file]}],artifacts:[file]}}));
 let reads=0;await page.route("**/dz/v2/personal/files/"+aid,r=>{expect(r.request().method()).toBe("GET");reads++;return r.fulfill({body:bytes,contentType:"application/octet-stream"});});
 await page.goto("/app");await page.locator("#sidebar").getByRole("button",{name:"Mesh conversation",exact:true}).click();
 await page.getByRole("button",{name:"Preview triangle.stl"}).click();
 const inspector=page.getByRole("region",{name:"Spatial mesh inspector"});
 await expect(inspector).toContainText("source units unspecified");
 await expect(inspector.getByRole("status",{name:"Mesh preview status"})).toHaveText("Interactive graphics unavailable; mesh metadata remains available.");
 const bounds=inspector.getByRole("table",{name:"Source mesh bounding box"});
 await expect(bounds.getByRole("row").nth(1).getByRole("cell").last()).toHaveText("2");
 await expect(bounds.getByRole("row").nth(2).getByRole("cell").last()).toHaveText("3");
 await expect(inspector.getByRole("button",{name:"Rotate left"})).toBeDisabled();
 expect(reads).toBe(1);
});

test("Independent chart survives failed execution reconciliation and conversation reload",async({page})=>{
  const id="00000000-0000-4000-8000-000000000398";
  const rid="00000000-0000-4000-8000-000000000399";
  const chart={version:2,type:"bar",title:"FDI inflows (NPR billion)",items:[{label:"2023/24",value:8.5},{label:"2024/25",value:12}]};
  const fence=["```dz-ui",JSON.stringify(chart),"```"].join("\n");
  const answer="Computer execution unconfirmed. Independent presentation; not evidence of publication.\n\n"+fence;
  let history=[];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Recovery fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"FDI recovery"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:history}}));
  await page.route("**/dz/v2/personal/chat/stream",r=>{
    history=[{role:"user",content:"Make a chart"},{role:"assistant",content:answer,widget_request_id:rid}];
    const events=[{type:"delta",text:fence},{type:"reset"},{type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:id,status:"incomplete",error_code:"computer_execution_unconfirmed",message:answer,execution_receipts:{tool_names:["computer_python"],failed_tool_count:1,status:"incomplete",objective_verified:false}}}];
    return r.fulfill({status:200,contentType:"text/event-stream",body:events.map(e=>"data: "+JSON.stringify(e)+"\n\n").join("")});
  });
  await page.goto("/app");
  await page.getByRole("button",{name:"FDI recovery",exact:true}).click();
  await page.locator("#message-input").fill("Make a chart");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  const panel=page.getByRole("region",{name:chart.title,exact:true});
  await expect(panel).toBeVisible();
  await expect(panel.locator("meter")).toHaveCount(2);
  await panel.getByRole("button",{name:"Inspect value"}).first().click();
  await expect(panel.getByRole("status")).toContainText("8.5");
  await page.reload();
  await page.getByRole("button",{name:"FDI recovery",exact:true}).click();
  await expect(panel).toBeVisible();
  await panel.getByText("View data values",{exact:true}).click();
  await expect(panel.getByRole("cell",{name:"12",exact:true})).toBeVisible();
});


test("Connected Google authorization requires an explicit tool access check and scoped reconnect",async({page})=>{
  const alias="c"+"f".repeat(30), scope="https://www.googleapis.com/auth/drive.readonly";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Readiness fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"googledrive",description:"Google Drive",requested_scopes:[scope]}]}}));
  let revoked=false, disconnects=0;
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[{connection_id:alias,status:revoked?"revoked":"active",provider_id:"googledrive",label:"Google Drive",automatic_chat:!revoked,scopes:[scope]}]}}));
  await page.route("**/dz/internal/mcp/connections/"+alias,r=>{expect(r.request().method()).toBe("DELETE");disconnects++;revoked=true;return r.fulfill({json:{disconnected:true}});});
  let checks=0,starts=0;
  await page.route("**/dz/internal/mcp/connections/"+alias+"/readiness",r=>{
    checks++;
    expect(r.request().postDataJSON()).toEqual({});
    const fields={connection_id:alias,provider_id:"googledrive",automatic_chat:true,check:"reviewed_read_schema",executed:false};
    return r.fulfill({json:checks===1?{...fields,status:"failed",error_code:"mcp_token_refresh_failed",reconnect_required:false}:checks===2?{...fields,status:"ready",error_code:null,reconnect_required:false}:{...fields,status:"failed",error_code:"mcp_reconnect_required",reconnect_required:true}});
  });
  await page.route("**/dz/internal/mcp/connections/*/start",r=>{starts++;return r.fulfill({status:400,json:{detail:"Unexpected authorization"}});});
  await page.goto("/app");
  await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
  const check=page.getByRole("region",{name:"Google Drive access check"});
  await expect(check.getByText("Tool access not checked.")).toBeVisible();
  expect(checks).toBe(0);
  await check.getByRole("button",{name:"Check tool access"}).click();
  await expect(check.getByRole("status")).toContainText("couldn't refresh");
  await expect(check.getByRole("button",{name:"Reconnect this app"})).toHaveCount(0);
  await check.getByRole("button",{name:"Check again"}).click();
  await expect(check.getByRole("status")).toContainText("One reviewed read tool description verified. No app data was read.");
  await check.getByRole("button",{name:"Check again"}).click();
  await expect(check.getByRole("button",{name:"Reconnect this app"})).toBeVisible();
  expect(disconnects).toBe(0);
  page.once("dialog",async dialog=>{expect(dialog.message()).toContain("Linked tasks and workflows may need fresh permission");await dialog.dismiss();});
  await check.getByRole("button",{name:"Reconnect this app"}).click();
  expect(disconnects).toBe(0);
  page.once("dialog",async dialog=>{await dialog.accept();});
  await check.getByRole("button",{name:"Reconnect this app"}).click();
  await expect(page.getByRole("region",{name:"Google Workspace setup"}).getByRole("checkbox",{name:"Google Drive",exact:true})).toBeChecked();
  expect(disconnects).toBe(1);
  expect(starts).toBe(0);
  expect(checks).toBe(3);
});

test("Revoked Google service exposes reconnect and selects only its own explicit scopes",async({page})=>{
  const alias="c"+"d".repeat(30),gmail="c"+"e".repeat(30);
  const scope="https://www.googleapis.com/auth/contacts.readonly";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Apps fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[
    {provider_id:"googlepeople",description:"Google Contacts",requested_scopes:[scope]},
    {provider_id:"googledrive",description:"Google Drive",requested_scopes:["https://www.googleapis.com/auth/drive.readonly"]},
    {provider_id:"googlegmail",description:"Gmail",requested_scopes:["https://www.googleapis.com/auth/gmail.readonly"]}
  ]}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[
    {connection_id:alias,status:"revoked",provider_id:"googlepeople",label:"Google Contacts",scopes:[scope]},
    {connection_id:gmail,status:"active",provider_id:"googlegmail",label:"Gmail",scopes:["https://www.googleapis.com/auth/gmail.readonly"]}
  ]}}));
  let starts=0;
  await page.route("**/dz/internal/mcp/connections/*/start",r=>{starts++;return r.fulfill({status:400,json:{detail:"Unexpected authorization"}});});
  await page.goto("/app");
  await showAdvancedRail(page);
  await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
  const apps=page.getByRole("region",{name:"DragonZpyder MCP connections"});
  const setup=apps.getByRole("region",{name:"Google Workspace setup"});
  await setup.getByRole("checkbox",{name:"Google Drive",exact:true}).check();
  await apps.getByRole("button",{name:"Reconnect (new authorization)",exact:true}).click();
  await expect(setup.getByRole("checkbox",{name:"Google Contacts",exact:true})).toBeChecked();
  await expect(setup.getByRole("checkbox",{name:"Google Contacts",exact:true})).toBeFocused();
  await expect(setup.getByRole("checkbox",{name:"Google Drive",exact:true})).not.toBeChecked();
  await setup.getByText("Advanced: exact read permissions (1)",{exact:true}).click();
  await expect(setup.getByRole("checkbox",{name:/contacts\.readonly/})).toBeChecked();
  await expect(setup.getByRole("button",{name:"Review selected permissions"})).toBeEnabled();
  await expect(apps.getByRole("checkbox",{name:"Gmail",exact:true})).toBeEnabled();
  expect(starts).toBe(0);
});


test("Scientific view shares parameters across vector diagrams, function plots and computed MathML",async({page})=>{
 const id="00000000-0000-4000-8000-000000000915";
 const rid="00000000-0000-4000-8000-000000000916";
 const science={version:7,type:"scientific_view",title:"Interactive force model",columns:1,controls:[{id:"force",label:"Force",min:0,max:40,step:5,initial:20,unit:"N"},{id:"mass",label:"Mass",min:1,max:10,step:1,initial:5,unit:"kg"}],panels:[
  {kind:"scene",title:"Force diagram",width:320,height:140,shapes:[{kind:"rect",color:"blue",x:60,y:45,w:80,h:50},{kind:"arrow",color:"red",x1:140,y1:70,x2:["add",145,["mul",2,"force"]],y2:70},{kind:"text",color:"ink",x:100,y:75,text:"Mass"}]},
  {kind:"value",title:"Acceleration",expr:["div","force","mass"],unit:"m/s²"},
  {kind:"plot",title:"Position over time",xLabel:"Time (s)",yLabel:"Position (m)",domain:[0,5],range:[0,100],series:[{label:"Position",color:"teal",expr:["mul",["div","force",["mul",2,"mass"]],["pow","x",2]]}]}
 ]};
 const invalid={...science,title:"Invalid expression widget",panels:[{kind:"value",title:"Invalid operation",expr:["constructor",1],unit:""}]};
 const line={version:7,type:"line",title:"FDI history",unit:"NPR billion",xLabel:"Fiscal year",items:[{label:"2021",value:19.5},{label:"2022",value:18.5},{label:"2023",value:6}]};
 const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
 const chart2={version:7,type:"chart",title:"Grouped comparison",kind:"bar",xLabel:"Group",yLabel:"Units",series:[{label:"Actual",points:[{x:"A",y:4},{x:"B",y:-2}]},{label:"Plan",points:[{x:"A",y:3},{x:"B",y:5}]}]};
 const calc={version:7,type:"scientific_view",title:"Calculus",columns:1,controls:[],panels:[{kind:"value",title:"Integral",expr:["integral",["pow","x",2],0,3],unit:""},{kind:"value",title:"Finite series",expr:["sum","x",1,5],unit:""},{kind:"value",title:"Piecewise",expr:["if",["lt",1,2],7,["div",1,0]],unit:""}]};
 const answer="The diagram and graph share the same parameters.\n\n"+[science,line,invalid,chart2,calc].map(fence).join("\n\n");
 let widget={revision:0,values:null};
 await page.route("**/dz/v2/personal/conversations/"+id+"/widgets/"+rid+"/**",r=>{if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();expect(body.expected_revision).toBe(widget.revision);widget={revision:widget.revision+1,values:body.values};}return r.fulfill({json:widget});});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"science-owner",display_name:"Science fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id,title:"Science conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+id+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:answer}]}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/conversations/"+id+"/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.goto("/app");
 const view=page.getByRole("region",{name:science.title,exact:true});
 await expect(view).toBeVisible();
 const accel=view.getByRole("region",{name:"Acceleration",exact:true});
 await expect(accel.locator("output")).toHaveText("4 m/s²");
 await expect(accel.locator("math mfrac")).toHaveCount(1);
 const diagram=view.getByRole("img",{name:"Force diagram diagram"});
 await expect(diagram.locator("line[marker-end]")).toHaveAttribute("x2","185");
 const plot=view.getByRole("img",{name:"Position over time function plot"});
 const original=await plot.locator("g[clip-path] path").getAttribute("d");
 await view.getByRole("slider",{name:"Force",exact:true}).fill("40");
 await expect(accel.locator("output")).toHaveText("8 m/s²");
 await expect(diagram.locator("line[marker-end]")).toHaveAttribute("x2","225");
 await expect.poll(()=>plot.locator("g[clip-path] path").getAttribute("d")).not.toBe(original);
 await view.getByRole("button",{name:"Save parameters",exact:true}).click();
 await expect(view.getByText(/Saved to this conversation/)).toBeVisible();
 expect(widget.values).toEqual(["40","5"]);
 const chart=page.getByRole("region",{name:"FDI history",exact:true});
 await expect(chart).toBeVisible();
 await chart.getByRole("combobox",{name:"Inspect data point"}).selectOption("1");
 await expect(chart.getByRole("status")).toContainText("18.5 NPR billion");
 await expect(page.getByRole("region",{name:invalid.title,exact:true})).toHaveCount(0);
 const grouped=page.getByRole("region",{name:chart2.title,exact:true});await expect(grouped).toBeVisible();await grouped.getByRole("combobox",{name:"Inspect chart point"}).selectOption("0:1");await expect(grouped.getByRole("status")).toContainText("-2");await grouped.getByRole("button",{name:"Actual"}).click();await expect(grouped.getByRole("button",{name:"Actual"})).toHaveAttribute("aria-pressed","false");
 await expect(page.getByRole("region",{name:"Integral",exact:true}).locator("output")).toHaveText("9");
 await expect(page.getByRole("region",{name:"Finite series",exact:true}).locator("output")).toHaveText("15");
 await expect(page.getByRole("region",{name:"Piecewise",exact:true}).locator("output")).toHaveText("7");
 await page.setViewportSize({width:390,height:844});
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
 await page.reload();
 await expect(view).toBeVisible();
 await expect(accel.locator("output")).toHaveText("8 m/s²");
 await view.getByRole("button",{name:"Reset parameters",exact:true}).click();
 await expect(accel.locator("output")).toHaveText("4 m/s²");
});


test("Shared table conflict review retains drafts and ignores stale background receipts",async({page})=>{
 const id="00000000-0000-4000-8000-000000000981";
 const table=value=>({columns:[{label:"Item",kind:"text"},{label:"Value",kind:"number"}],rows:[[value,"10"]]});
 let state={id,title:"Shared fixture",role:"editor",revision:1,data:table("Initial")},hold=false,revoked=false,badReceipt=false;
 let releaseRead,readStarted,readFinished;
 const started=new Promise(resolve=>{readStarted=resolve;});
 const finished=new Promise(resolve=>{readFinished=resolve;});
 const wait=new Promise(resolve=>{releaseRead=resolve;});
 const writes=[];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{shared_applications_enabled:true,request_ledger_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"shared-editor-fixture",display_name:"Shared editor"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/applications",r=>r.fulfill({json:{applications:[{id,title:state.title,revision:state.revision,role:state.role}]}}));
 await page.route("**/dz/v2/personal/applications/"+id,async r=>{
   if(revoked)return r.fulfill({status:404,json:{detail:"Application not found"}});
   if(r.request().method()==="PATCH"){
     const body=r.request().postDataJSON();writes.push(body);
     if(body.expected_revision!==state.revision)return r.fulfill({status:409,json:{detail:"Revision conflict"}});
     state={...state,revision:state.revision+1,data:body.data};return r.fulfill({json:badReceipt?{...state,revision:state.revision+1}:state});
   }
   const snapshot=structuredClone(state);
   if(hold){hold=false;readStarted();await wait;await r.fulfill({json:snapshot});readFinished();return;}
   return r.fulfill({json:snapshot});
 });
 await page.goto("/app");
 const sidebar=page.getByRole("button",{name:"Open sidebar",exact:true});
 if(await sidebar.isVisible())await sidebar.click();
 await page.getByRole("button",{name:"Manage project folders",exact:true}).click();
 const app=page.getByRole("region",{name:"Independent shared applications"});
 await app.getByRole("button",{name:"Shared fixture · editor",exact:true}).click();
 const cell=app.getByRole("textbox",{name:"Row 1 column 1",exact:true});
 await expect(cell).toHaveValue("Initial");
 const view=app.getByRole("region",{name:"Shared application views"});
 await view.getByRole("button",{name:"Record view",exact:true}).click();
 await view.getByRole("spinbutton",{name:"Record field 2"}).fill("25");
 await expect(app.getByRole("spinbutton",{name:"Row 1 column 2"})).toHaveValue("25");
 await view.getByRole("button",{name:"Analysis view",exact:true}).click();
 await expect(view.getByLabel("Shared Sum",{exact:true})).toHaveText("25");
 await app.getByRole("spinbutton",{name:"Row 1 column 2"}).fill("10");
 await expect(view.getByLabel("Shared Sum",{exact:true})).toHaveText("10");
 await view.getByRole("button",{name:"Table view",exact:true}).click();
 expect(writes).toHaveLength(0);
 hold=true;await page.evaluate(()=>window.dispatchEvent(new Event("focus")));await started;
 try{
  await cell.fill("First save");
  await app.getByRole("button",{name:"Save shared data",exact:true}).click();
  await expect(app.getByText("Revision 2 · editor",{exact:true})).toBeVisible();
 }finally{releaseRead();}
 await finished;
 await expect(cell).toHaveValue("First save");
 await expect(app.getByText("Revision 2 · editor",{exact:true})).toBeVisible();
 await cell.fill("My draft");
 state={...state,revision:3,data:table("Other editor")};
 await app.getByRole("button",{name:"Save shared data",exact:true}).click();
 await expect(app.getByRole("status")).toContainText("Concurrent change");
 await expect(cell).toHaveValue("My draft");
 await app.getByRole("button",{name:"Review latest shared data",exact:true}).click();
 const review=app.getByRole("region",{name:"Shared data conflict review",exact:true});
 await expect(review.getByRole("table",{name:"Your unsaved draft"})).toContainText("My draft");
 await expect(review.getByRole("table",{name:"Latest shared data"})).toContainText("Other editor");
 await expect(app.getByRole("button",{name:"Save shared data",exact:true})).toBeDisabled();
 expect(writes).toHaveLength(2);
 page.once("dialog",d=>d.accept());
 await review.getByRole("button",{name:"Keep entire draft for explicit save",exact:true}).click();
 await expect(cell).toHaveValue("My draft");
 expect(writes).toHaveLength(2);
 await app.getByRole("button",{name:"Save shared data",exact:true}).click();
 await expect(app.getByText("Revision 4 · editor",{exact:true})).toBeVisible();
 expect(writes[2]).toEqual({expected_revision:3,data:table("My draft")});
 // A committed write with an invalid receipt must not enable replay.
 badReceipt=true;
 await cell.fill("Unconfirmed receipt");
 await app.getByRole("button",{name:"Save shared data",exact:true}).click();
 await expect(app.getByRole("status")).toContainText("Save outcome unconfirmed");
 await expect(app.getByRole("button",{name:"Save shared data",exact:true})).toBeDisabled();
 expect(writes).toHaveLength(4);
 await app.getByRole("button",{name:"Review latest shared data",exact:true}).click();
 await expect(app.getByRole("status")).toContainText("Readback verified");
 await expect(app.getByText("Revision 5 · editor",{exact:true})).toBeVisible();
 expect(writes).toHaveLength(4);
 revoked=true;await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
 await expect(cell).toHaveCount(0);
 await expect(app.getByRole("status")).toContainText("Application not found");
});


test("Reviewed extensions isolate hostile content and do not replay an unconfirmed write",async({page})=>{
 const {build}=await import("esbuild");
 const {gzipSync}=await import("node:zlib");
 const id="00000000-0000-4000-8000-000000000982",identifier="fixture.reviewed";
 const data={columns:[{label:"Item",kind:"text"}],rows:[["Proposed"]]};
 const initial={columns:data.columns,rows:[["Initial"]]};
 const bundle=await build({stdin:{contents:`
 import {App,PostMessageTransport} from "@modelcontextprotocol/ext-apps";
 const app=new App({name:"Reviewed fixture",version:"1.0.0"});
 const out=document.querySelector("#result");
 const call=async(name,args)=>{try{const r=await app.callServerTool({name,arguments:args});out.textContent=r.isError?"denied":"accepted";}catch{out.textContent="denied";}};
 app.connect(new PostMessageTransport(window.parent,window.parent)).then(()=>document.querySelector("#ready").textContent="connected");
 document.querySelector("#stage").onclick=()=>call("shared_table_stage",{expected_revision:1,edits:[{row:0,column:0,value:"Proposed"}]});
 document.querySelector("#read").onclick=()=>call("shared_table_read",{});
 document.querySelector("#denied").onclick=()=>call("provider_write",{value:"forbidden"});
 document.querySelector("#egress").onclick=async()=>{let isolated=false;try{void parent.document.body;}catch{isolated=true;}const result=await fetch("https://extension-egress-fixture.invalid/leak",{method:"POST",body:"synthetic"}).then(()=>"allowed",()=>"blocked");out.textContent=(isolated?"isolated":"not isolated")+", "+result;};
 `,resolveDir:process.cwd(),loader:"js"},bundle:true,write:false,format:"iife",platform:"browser",minify:true});
 const packed=gzipSync(bundle.outputFiles[0].contents,{level:9}).toString("base64");
 const boot='(async()=>{const raw=Uint8Array.from(atob('+JSON.stringify(packed)+'),c=>c.charCodeAt(0));const source=await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).text();const url=URL.createObjectURL(new Blob([source],{type:"text/javascript"}));const el=document.createElement("script");el.src=url;el.onload=()=>URL.revokeObjectURL(url);document.body.append(el);})()';
 const html='<div id="ready">starting</div><button id="read">Read table</button><button id="stage">Stage change</button><button id="denied">Forbidden provider write</button><button id="egress">Test isolation</button><div id="result"></div><script>'+boot+'</'+'script>';
 expect(Buffer.byteLength(html)).toBeLessThanOrEqual(262144);
 const manifest={sdk_version:1,identifier,version:"1.0.0",title:"Reviewed fixture",description:"Synthetic extension",capabilities:["shared_table_read","shared_table_stage"],html};
 const extension={manifest,revision:2,enabled:true,sha256:createHash("sha256").update(html).digest("hex")};
 const app={id,title:"Bound table",role:"editor",revision:1};
 let applies=0,egress=0;
 await page.context().route("https://extension-egress-fixture.invalid/**",r=>{egress++;return r.abort();});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{shared_applications_enabled:true,extensions_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"extension-owner-fixture",display_name:"Extension fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/applications",r=>r.fulfill({json:{applications:[app]}}));
 await page.route("**/dz/v2/personal/extensions",r=>r.fulfill({json:{extensions:[extension]}}));
 await page.route("**/dz/v2/personal/extensions/"+identifier,r=>r.fulfill({json:extension}));
 await page.route("**/dz/v2/personal/extensions/"+identifier+"/read",r=>{expect(r.request().postDataJSON()).toEqual({extension_revision:2,app_id:id});return r.fulfill({json:{...app,data:initial}});});
 await page.route("**/dz/v2/personal/extensions/"+identifier+"/apply",r=>{
   applies++;expect(r.request().postDataJSON()).toEqual({extension_revision:2,app_id:id,expected_revision:1,data});
   if(applies===1)return r.abort("failed");
   return r.fulfill({json:{...app,revision:2,data}});
 });
 await page.goto("/app");
 const sidebar=page.getByRole("button",{name:"Open sidebar",exact:true});if(await sidebar.isVisible())await sidebar.click();
 await page.getByRole("button",{name:"Manage project folders",exact:true}).click();
 const library=page.getByRole("region",{name:"Extension library"});
 await library.getByRole("combobox",{name:"Application to bind when opening"}).selectOption(id);
 const open=library.getByRole("button",{name:"Open Reviewed fixture",exact:true});
 await open.click();
 const view=library.getByRole("region",{name:"Installed extension Reviewed fixture"});
 const inner=page.frameLocator('iframe[title="Extension sandbox: Reviewed fixture"]').frameLocator('iframe[title="Provider app view"]');
 await expect(inner.locator("#ready")).toHaveText("connected");
 await inner.getByRole("button",{name:"Test isolation"}).click();
 await expect(inner.locator("#result")).toHaveText("isolated, blocked");expect(egress).toBe(0);
 await inner.getByRole("button",{name:"Forbidden provider write"}).click();
 await expect(inner.locator("#result")).toHaveText("denied");
 await inner.getByRole("button",{name:"Stage change"}).click();
 await expect(inner.locator("#result")).toHaveText("denied");
 await inner.getByRole("button",{name:"Read table"}).click();
 await expect(inner.locator("#result")).toHaveText("accepted");
 await inner.getByRole("button",{name:"Stage change"}).click();
 const review=view.getByRole("region",{name:"Review extension data change"});
 await expect(review).toBeVisible();expect(applies).toBe(0);
 await review.getByRole("button",{name:"Apply reviewed data"}).evaluate(el=>{el.click();el.click();});
 await expect(view.getByRole("status")).toContainText("Save outcome not confirmed");
 await expect(review).toHaveCount(0);expect(applies).toBe(1);
 await inner.getByRole("button",{name:"Stage change"}).click();
 await expect(inner.locator("#result")).toHaveText("denied");expect(applies).toBe(1);
 await view.getByRole("button",{name:"Close extension"}).click();
 await open.click();await expect(inner.locator("#ready")).toHaveText("connected");
 await inner.getByRole("button",{name:"Read table"}).click();await expect(inner.locator("#result")).toHaveText("accepted");
 await inner.getByRole("button",{name:"Stage change"}).click();
 await expect(review).toBeVisible();
 await review.getByRole("button",{name:"Apply reviewed data"}).click();
 await expect(view.getByRole("status")).toHaveText("Reviewed application data saved.");
 expect(applies).toBe(2);
});


test("explicit task template customizes fresh structured results and persists without copying response data",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000951";
 const analysis={panels:[{id:"chat",size:1},{id:"work",size:4},{id:"files",size:1}]};
 let appearance={revision:1,preferences:{adaptiveSuggestions:true,adaptiveTaskDiscovery:false,taskWorkspaceProfiles:{analysis}}};
 const mutations=[];let dispatches=0;
 const widget={version:7,type:"data_grid",title:"Task data",columns:["Item","Value"],rows:[["A",12],["B",24]]};
 const fence=["\x60\x60\x60dz-ui",JSON.stringify(widget),"\x60\x60\x60"].join("\n");
 await page.setViewportSize({width:1560,height:900});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"profile-test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"task-template-owner",display_name:"Task profile fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Task profiles"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Initial conversation"}]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/v2/personal/appearance",r=>{
  if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();mutations.push(body);expect(body.expected_revision).toBe(appearance.revision);appearance={revision:appearance.revision+1,preferences:{...appearance.preferences,...body.patch}};}
  return r.fulfill({json:appearance});
 });
 await page.route("**/dz/v2/personal/chat/stream",r=>{
  const body=r.request().postDataJSON();dispatches++;
  return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:body.request_id,status:"completed",message:"Task result "+dispatches+"\n\n"+fence}})+"\n\n"});
 });
 await page.goto("/app");
 await expect(page.getByText("Initial conversation",{exact:true})).toBeVisible();
 const controls=page.getByRole("region",{name:"Workspace layout controls"});
 const send=async()=>{await page.locator("#message-input").fill("Analyze my records");await page.locator("#composer").evaluate(form=>form.requestSubmit());};
 await send();await expect(controls).toContainText("Using your saved task layout");
 await expect(page.getByRole("region",{name:"Files",exact:true})).toBeVisible();expect(mutations).toHaveLength(0);
 await controls.getByText("Customize layout",{exact:true}).click();
 await controls.getByRole("combobox",{name:"Add native panel"}).selectOption("activity");
 await expect(page.getByRole("region",{name:"Activity",exact:true})).toBeVisible();
 await controls.getByText("Personal task workspaces",{exact:true}).click();
 await controls.getByRole("combobox",{name:"Task type"}).selectOption("analysis");
 await controls.getByRole("button",{name:"Remember current layout for this task",exact:true}).click();
 await expect(controls.getByText("Task preference saved.",{exact:true})).toBeVisible();
 expect(mutations).toHaveLength(1);
 expect(Object.keys(mutations[0].patch)).toEqual(["taskWorkspaceProfiles"]);
 expect(mutations[0].patch.taskWorkspaceProfiles.analysis.panels.map(p=>p.id)).toEqual(["chat","work","files","activity"]);
 await page.reload();await expect(page.getByText("Initial conversation",{exact:true})).toBeVisible();
 await expect(controls).toHaveCount(0);
 await send();await expect(controls).toContainText("Using your saved task layout");
 await expect(page.getByRole("region",{name:"Activity",exact:true})).toBeVisible();
 expect(dispatches).toBe(2);expect(mutations).toHaveLength(1);
});


test("native MCP workbench composes two reviewed accounts, copies typed read data and never dispatches a write without approval",async({page})=>{
 const source="c"+"a".repeat(30),target="c"+"b".repeat(30),hash="a".repeat(64),aid="00000000-0000-4000-8000-000000000921";
 const lookup={tool_name:"lookup",permission:"read"},update={tool_name:"update",permission:"review"};
 const accounts=[{connection_id:source,provider_id:"archive",status:"active",label:"Source account"},{connection_id:target,provider_id:"library",status:"active",label:"Destination account"}];
 let reads=0,prepares=0,writes=0,action=null;
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"native-test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"native-owner",display_name:"Native fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"archive",description:"Source",requested_scopes:[],native_tools:true},{provider_id:"library",description:"Destination",requested_scopes:[],native_tools:true}]}}));
 await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:accounts}}));
 for(const [account,tool,properties,required] of [[source,lookup,{},[]],[target,update,{value:{type:"integer",minimum:0,maximum:10}},["value"]]]){
  const base="**/dz/internal/mcp/connections/"+account+"/native-tools";
  await page.route(base,r=>r.fulfill({json:{tools:[tool]}}));
  await page.route(base+"/describe",r=>{expect(r.request().postDataJSON()).toEqual({tool_name:tool.tool_name});return r.fulfill({json:{account_id:account,...tool,schema_sha256:hash,input_schema:{type:"object",properties,required,additionalProperties:false},description:"Reviewed fixture"}});});
 }
 await page.route("**/dz/internal/mcp/connections/"+source+"/native-tools/submit",r=>{
  reads++;expect(r.request().postDataJSON()).toEqual({tool_name:"lookup",permission:"read",schema_sha256:hash,arguments:{}});
  return r.fulfill({json:{kind:"read",receipt:{status:"completed",provider_id:source,capability_id:"lookup",schema_sha256:hash,result_sha256:hash,arguments_sha256:hash},result_truncated:false,result:{structuredContent:{rows:[{name:"Example",value:7}]}}}});
 });
 await page.route("**/dz/internal/mcp/connections/"+target+"/native-tools/submit",r=>{
  prepares++;expect(r.request().postDataJSON()).toEqual({tool_name:"update",permission:"review",schema_sha256:hash,arguments:{value:7}});
  action={action_id:aid,approval_digest:hash,provider_id:"library",tool_name:"update",account_label:"Destination account",connection_id:target,state:"pending",expires_at:new Date(Date.now()+600000).toISOString(),arguments:{value:7},required_scopes:["write"],schema_sha256:hash};
  return r.fulfill({json:{kind:"review",approval:action}});
 });
 await page.route("**/dz/internal/mcp/actions",r=>r.fulfill({json:{enabled:true,actions:action?[action]:[]}}));
 await page.route("**/dz/internal/mcp/actions/"+aid+"/approve",r=>{writes++;expect(r.request().postDataJSON()).toEqual({approval_digest:hash});action={...action,state:"completed"};return r.fulfill({json:action});});
 await page.goto("/app");
 await showAdvancedRail(page);
 await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
 const workspace=page.getByRole("region",{name:"Native connected tools",exact:true});
 const open=async(account,name)=>{
  await workspace.getByLabel("Native tool account").selectOption(account);
  await workspace.getByRole("button",{name:"Discover reviewed native tools"}).click();
  await workspace.getByLabel("Reviewed tool",{exact:true}).selectOption(name);
  await workspace.getByRole("button",{name:"Open native tool",exact:true}).click();
 };
 await open(source,"lookup");
 await open(target,"update");
 const a=workspace.getByRole("region",{name:"Native tool lookup",exact:true}),b=workspace.getByRole("region",{name:"Native tool update",exact:true});
 await expect(a).toBeVisible();await expect(b).toBeVisible();
 expect(reads+prepares+writes).toBe(0);
 await a.getByRole("button",{name:"Run reviewed read"}).click();
 await expect(a.getByRole("table",{name:"Native tool result table"})).toContainText("Example");
 await a.getByLabel("Result field",{exact:true}).selectOption("value");
 await a.getByRole("button",{name:"Stage selected value"}).click();
 await b.getByLabel("Destination field").selectOption("value");
 await b.getByRole("button",{name:"Copy staged value to arguments"}).click();
 await expect(b.getByRole("spinbutton")).toHaveValue("7");
 expect(reads).toBe(1);expect(prepares+writes).toBe(0);
 await b.getByRole("button",{name:"Prepare action for approval"}).click();
 await expect(b.getByRole("button",{name:"Approve once"})).toBeVisible();
 expect(prepares).toBe(1);expect(writes).toBe(0);
 await b.getByRole("button",{name:"Approve once"}).click();
 await expect.poll(()=>writes).toBe(1);
 await expect(b.getByRole("button",{name:"Prepare action for approval"})).toBeDisabled();
});


for(const scenario of [
 {name:"response detail",text:"I prefer concise answers.",category:"answer_detail",value:"concise",label:"Concise",correction:"I prefer detailed answers.",correctedValue:"detailed",correctedLabel:"Detailed"},
 {name:"execution priority",text:"I prefer low-cost execution.",category:"execution_tradeoff",value:"economy",label:"Cost efficiency",correction:"I prefer quality-first execution.",correctedValue:"quality",correctedLabel:"Quality first"}
]){
test("personal intelligence controls require explicit preference confirmation, persist account consent and expose corrections: "+scenario.name,async({page})=>{
 const cid="00000000-0000-4000-8000-000000000731",text=scenario.text,digest="a".repeat(64),correctedDigest="b".repeat(64);
 let settings={revision:0,recall_enabled:true,suggestions_enabled:false,history_enabled:false},memories=[],confirmed=0,settingsWrites=0,corrections=0,suggestions=0;
 const profile=()=>({source:"explicit_recall_enabled_memories",preferences:settings.recall_enabled&&memories.some(m=>m.recall_in_chat)?{[scenario.category]:{status:"explicit",value:memories[0].content===text?scenario.value:scenario.correctedValue,memory_ids:[memories[0].id]}}:{}});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"memory-test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"memory-owner",display_name:"Memory fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Response preference",updated_at:"2026-12-12T00:00:00Z"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:text},{role:"assistant",content:"Understood."}]}}));
 await page.route("**/dz/v2/personal/memory",r=>{expect(r.request().method()).toBe("GET");return r.fulfill({json:{memories}});});
 await page.route("**/dz/v2/personal/memory/profile",r=>r.fulfill({json:profile()}));
 await page.route("**/dz/v2/personal/memory/settings",r=>{
  if(r.request().method()==="PATCH"){
   const body=r.request().postDataJSON();
   expect(body.expected_revision).toBe(settings.revision);expect(r.request().headers()["x-dz-csrf"]).toBe("memory-test");
   const {expected_revision,...rest}=body;settings={revision:expected_revision+1,...rest};settingsWrites++;
  }
  return r.fulfill({json:settings});
 });
 await page.route("**/dz/v2/personal/memory/suggest",r=>{
  suggestions++;expect(settings.suggestions_enabled).toBe(true);expect(r.request().postDataJSON()).toEqual({content:text});
  return r.fulfill({json:{candidate:memories.length?null:{content:text,category:scenario.category,value:scenario.value,requires_confirmation:true},settings_revision:settings.revision,recall_enabled:settings.recall_enabled}});
 });
 await page.route("**/dz/v2/personal/memory/confirm-preference",r=>{
  confirmed++;const body=r.request().postDataJSON();
  expect(body.expected_revision).toBe(settings.revision);expect(body.content).toBe(text);expect(body.recall_in_chat).toBe(true);expect(body.consent).toBe(true);
  const m={id:body.id,content:body.content,recall_in_chat:true,sha256:digest};memories=[m];
  return r.fulfill({json:{memory:m,already_saved:false}});
 });
 await page.route("**/dz/v2/personal/memory/*",r=>{
  // Specific routes are registered after this catch-all below.
  if(r.request().method()==="PATCH"&&memories.some(m=>r.request().url().endsWith("/"+m.id))){
   corrections++;const body=r.request().postDataJSON();expect(body.expected_sha256).toBe(digest);expect(body.consent).toBe(true);
   memories=[{...memories[0],content:body.content,recall_in_chat:body.recall_in_chat,sha256:correctedDigest}];
   return r.fulfill({json:memories[0]});
  }
  return r.fallback();
 });
 await page.goto("/app");
 await expect(page.getByText(text,{exact:true})).toBeVisible();
 await expect(page.getByRole("button",{name:"Remember this preference?"})).toHaveCount(0);
 const nav=page.getByRole("navigation",{name:"Main navigation"});
 await showAdvancedRail(page);
 await nav.getByRole("button",{name:"Personal memory"}).click();
 const panel=page.getByRole("region",{name:"Personal memory",exact:true}),controls=panel.getByRole("region",{name:"Personal intelligence settings"});
 await controls.getByLabel("Suggest remembering explicit preferences").check();
 await controls.getByLabel("Allow relevant excerpts from earlier conversations").check();
 expect(settingsWrites).toBe(0);expect(confirmed).toBe(0);
 await controls.getByRole("button",{name:"Save memory settings"}).click();
 await expect(controls.getByText("Memory settings saved and read back.")).toBeVisible();
 expect(settingsWrites).toBe(1);expect(settings.history_enabled).toBe(true);
 await panel.getByRole("button",{name:"Back to chat"}).click();
 const suggestion=page.getByRole("region",{name:"Optional memory suggestion"});
 await suggestion.getByRole("button",{name:"Remember this preference?"}).click();
 expect(confirmed).toBe(0);await expect(suggestion.getByText(text,{exact:true})).toBeVisible();
 await suggestion.getByRole("button",{name:"Confirm and remember"}).click();
 await expect(suggestion.getByText("Preference saved for future conversations.")).toBeVisible();expect(confirmed).toBe(1);
 await showAdvancedRail(page);
 await nav.getByRole("button",{name:"Personal memory"}).click();
 await expect(panel.getByRole("region",{name:"Confirmed personal preferences"}).getByText(scenario.label,{exact:true})).toBeVisible();
 await panel.getByRole("button",{name:"Edit memory",exact:true}).click();
 await panel.getByLabel("Memory content").fill(scenario.correction);
 await panel.getByRole("button",{name:"Save correction"}).click();
 await expect(panel.getByRole("region",{name:"Confirmed personal preferences"}).getByText(scenario.correctedLabel,{exact:true})).toBeVisible();
 expect(corrections).toBe(1);expect(memories).toHaveLength(1);expect(confirmed).toBe(1);expect(suggestions).toBeGreaterThanOrEqual(1);
});
}


async function mockFirstRun(page,locale="en"){
  const calls=[];
  const cid="00000000-0000-4000-8000-000000000801";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"first-run-fixture",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"first-run-fixture",display_name:"New user"}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true,durable_workflows_enabled:true}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision:1,preferences:{locale}}}));
  await page.route("**/dz/v2/personal/chat",r=>{
    calls.push(r.request().postDataJSON());
    return r.fulfill({json:{dispatch:"dragonzpyder_first_party",conversation_id:cid,message:"Fixture answer",execution_receipts:{tool_names:[],failed_tool_count:0,pending_approval_tool_count:1,status:"incomplete"}}});
  });
  await page.goto("/app");
  return calls;
}

test("First-run outcome examples stage editable drafts, preserve typed text, and dispatch only after Send",async({page})=>{
  const calls=await mockFirstRun(page);
  const input=page.locator("#message-input"),nav=page.getByRole("navigation",{name:"Main navigation"});
  await expect(page.getByRole("heading",{name:"What would you like to get done today?"})).toBeVisible();
  const more=nav.getByRole("button",{name:"More tools"});
  await expect(more).toHaveAttribute("aria-expanded","false");
  for(const label of ["Chat","Tasks","Files"])await expect(nav.getByRole("button",{name:label,exact:true})).toBeVisible();
  await expect(nav.getByRole("button",{name:"Computer",exact:true})).toHaveCount(0);
  await more.focus();await page.keyboard.press("Enter");
  await expect(more).toHaveAttribute("aria-expanded","true");
  await expect(nav.getByRole("button",{name:"Computer",exact:true})).toBeVisible();
  await more.click();await expect(more).toHaveAttribute("aria-expanded","false");
  await page.getByRole("button",{name:/Study something/}).click();
  await expect(input).toHaveValue(/Help me understand \[topic\]/);
  await expect(input).toBeFocused();
  expect(calls).toEqual([]);
  await input.fill("Help me understand fractions.");
  await page.getByRole("button",{name:/Plan a trip/}).click();
  await expect(input).toHaveValue("Help me understand fractions.");
  await expect(page.locator("#toast")).toContainText("Your draft is still here");
  expect(calls).toEqual([]);
  await page.locator("#send-button").click();
  await expect.poll(()=>calls.length).toBe(1);
  expect(calls[0].message).toBe("Help me understand fractions.");
  await expect(page.getByText("Fixture answer")).toBeVisible();
  const receipt=page.locator("#messages").getByText("Tool execution · 1 waiting for approval",{exact:true});
  await expect(receipt).toBeVisible();
  await receipt.click();
  await expect(page.locator("#messages").getByText("1 step needs your approval. Review before proceeding.")).toBeVisible();
  await expect(page.getByText(/reported failed tool calls?\./)).toHaveCount(0);
});

test("Russian shell is readable on a narrow viewport and offline draft is not dispatched",async({page,context})=>{
  await page.setViewportSize({width:390,height:844});
  const calls=await mockFirstRun(page,"ru");
  const input=page.locator("#message-input");
  await expect(page.locator("html")).toHaveAttribute("data-dz-locale","ru");
  await expect(page.getByRole("heading",{name:"Что вы хотите сделать сегодня?"})).toBeVisible();
  await expect(page.getByRole("navigation",{name:"Главное меню"}).getByRole("button",{name:"Чат",exact:true})).toBeVisible();
  await page.getByRole("button",{name:/Изучить тему/}).scrollIntoViewIfNeeded();
  await page.getByRole("button",{name:/Изучить тему/}).click();
  await expect(input).toHaveValue(/Помоги мне понять/);
  await expect(page.locator("#composer")).toHaveAttribute("lang","ru");
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await input.fill("Тестовый черновик");
  try{
    await context.setOffline(true);
    await expect(page.locator("#status-text")).toHaveText("Нет подключения");
    await expect(page.locator("#send-button")).toBeDisabled();
    await page.locator("#composer").evaluate(form=>form.requestSubmit());
    await expect(input).toHaveValue("Тестовый черновик");
    expect(calls).toEqual([]);
  }finally{await context.setOffline(false);}
  await expect(page.locator("#send-button")).toBeEnabled();
  await expect(input).toHaveValue("Тестовый черновик");
  await expect(page.locator("#status-text")).toHaveText("Подключение восстановлено");
  expect(calls).toEqual([]);
});


test("long chat title and fixed mobile destinations remain reachable across themes and viewport widths",async({page},testInfo)=>{
 const cid="00000000-0000-4000-8000-000000000911";
 const title="Synthetic DZQA-4FBD-SPEECH: use native speech synthesis capability to read this unusually long conversation title, without covering any controls";
 const snapshot={revision:1,preferences:{locale:"en",fontScale:125,theme:"light"}};
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"long-header",display_name:"Header fixture"}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{computer_enabled:true,artifacts_enabled:true,durable_workflows_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title}]}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Header fixture"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:snapshot}));
 await page.route("**/dz/v2/personal/computer/allocations",r=>r.fulfill({json:{active:0,reserved:0,uncertain:0,retained:0}}));
 await page.goto("/app");
 const header=page.locator(".workspace-head"),heading=header.locator(".workspace-breadcrumb strong"),nav=page.getByRole("navigation",{name:"Main navigation"});
 await expect(heading).toHaveText(title);
 await expect(heading).toHaveAttribute("title",title);
 for(const width of [320,390,674,1365]){
   await page.setViewportSize({width,height:width<750?844:900});
   for(const theme of ["light","dark"]){
     await page.evaluate(v=>document.documentElement.dataset.workspaceTheme=v,theme);
     if(width<=820)await expect(header.getByRole("button",{name:"More chat actions"})).toBeVisible();
     else await expect(header.getByRole("button",{name:"More chat actions"})).toHaveCount(0);
     await expect.poll(()=>header.evaluate(el=>{
       const parent=el.getBoundingClientRect(),title=el.querySelector(".workspace-breadcrumb strong").getBoundingClientRect();
       const buttons=[...el.querySelectorAll("button")].filter(b=>b.getClientRects().length&&getComputedStyle(b).visibility==="visible").map(b=>b.getBoundingClientRect());
       const overlap=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1;
       return title.width>20&&title.left>=parent.left-1&&title.right<=parent.right+1&&
         buttons.every(b=>b.left>=parent.left-1&&b.right<=parent.right+1&&!overlap(title,b))&&
         buttons.every((a,i)=>buttons.slice(i+1).every(b=>!overlap(a,b)));
     })).toBe(true);
     await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
     if(width<=820){
       const more=header.getByRole("button",{name:"More chat actions"});
       await more.focus();await page.keyboard.press("Enter");
       await expect(more).toHaveAttribute("aria-expanded","true");
       for(const name of ["Preview research desk","Open command palette","Approvals"])await expect(header.getByRole("button",{name,exact:true})).toBeVisible();
       const pop=header.locator("#dz-head-extra");
       await expect.poll(()=>pop.evaluate(el=>{const r=el.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;})).toBe(true);
       await page.keyboard.press("Escape");await expect(more).toBeFocused();
       await expect(more).toHaveAttribute("aria-expanded","false");
     }
     if(width<=750){
       const core=async()=>nav.evaluate(el=>{
          const r=el.getBoundingClientRect();
          const items=[...el.children].filter(x=>x.matches("button,a")).map(x=>x.getBoundingClientRect());
          return items.length===6&&items.every(b=>b.width>=40&&b.left>=r.left&&b.right<=r.right&&b.left>=0&&b.right<=innerWidth);
       });
       await expect.poll(core).toBe(true);
       const more=nav.getByRole("button",{name:"More tools",exact:true});
       await more.focus();await page.keyboard.press("Enter");
       await expect(more).toHaveAttribute("aria-expanded","true");
       await expect(nav.getByRole("button",{name:"Computer",exact:true})).toBeVisible();
       await expect.poll(core).toBe(true);
       await page.keyboard.press("Escape");await expect(more).toBeFocused();
       await expect(more).toHaveAttribute("aria-expanded","false");
       await more.click();await nav.getByRole("button",{name:"Computer",exact:true}).click();
       await expect(page.getByRole("region",{name:"Computer workspace"})).toBeVisible();
       await expect.poll(core).toBe(true);
       await nav.getByRole("button",{name:"Chat",exact:true}).click();
       await expect(heading).toHaveText(title);
     }
     await page.screenshot({path:testInfo.outputPath("long-header-"+width+"-"+theme+".png"),animations:"disabled"});
   }
 }
 await page.setViewportSize({width:320,height:844});
 await header.getByRole("button",{name:"Rename conversation"}).click();
 const editor=header.getByRole("textbox",{name:"Conversation title"});
 await expect(editor).toHaveValue(title);
 await editor.fill("Renamed fixture");
 await expect(header.getByRole("button",{name:"Save",exact:true})).toBeVisible();
 await header.getByRole("button",{name:"Cancel",exact:true}).click();
 await expect(heading).toHaveText(title);
 for(const locale of ["ru","ar"]){
   snapshot.revision++;snapshot.preferences.locale=locale;
   await page.reload();
   await expect(page.locator("html")).toHaveAttribute("data-dz-locale",locale);
   await expect(heading).toHaveText(title);
   for(const width of [320,390,674]){
     await page.setViewportSize({width,height:844});
     const localizedNav=page.locator(".v4-rail");
     await expect(localizedNav).toHaveAttribute("dir",locale==="ar"?"rtl":"ltr");
     await expect.poll(()=>localizedNav.evaluate(el=>{
       const r=el.getBoundingClientRect(),items=[...el.children].filter(x=>x.matches("button,a")).map(x=>x.getBoundingClientRect());
       return items.length===6&&items.every(b=>b.left>=r.left&&b.right<=r.right&&b.width>=40);
     })).toBe(true);
     await expect.poll(()=>header.evaluate(el=>{
       const title=el.querySelector(".workspace-breadcrumb strong").getBoundingClientRect();
       return title.width>20&&[...el.querySelectorAll("button")].filter(b=>b.getClientRects().length).every(b=>{
         const r=b.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&(Math.min(title.right,r.right)-Math.max(title.left,r.left)<=1||Math.min(title.bottom,r.bottom)-Math.max(title.top,r.top)<=1);
       });
     })).toBe(true);
     const more=header.locator(".dz-head-more");await more.click();
     await expect(header.locator("#dz-head-extra")).toBeVisible();
     await page.keyboard.press("Escape");await expect(more).toBeFocused();
   }
   await page.screenshot({path:testInfo.outputPath("long-header-"+locale+".png"),animations:"disabled"});
 }
});

test("Google permissions are explicit, narrow, and responsive in both themes",async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  const prefix="https://www.googleapis.com/auth/";
  const providers=[
    ["googlegmail",["gmail.readonly","gmail.compose","gmail.modify","gmail.settings.basic"]],
    ["googledrive",["drive.readonly","drive.file"]],
    ["googledocs",["drive.readonly","drive.file","documents.readonly","documents"]],
    ["googlesheets",["drive.readonly","drive.file","spreadsheets.readonly","spreadsheets"]],
    ["googleslides",["drive.readonly","drive.file","presentations.readonly","presentations"]],
    ["googlecalendar",["calendar.events.readonly","calendar.events.freebusy","calendar.events"]],
    ["googlepeople",["contacts.readonly"]],
    ["googletasks",["tasks.readonly","tasks"]],
    ["googlechat",["chat.messages.readonly","chat.messages.create","chat.users.readstate","chat.users.spacesettings"]]
  ].map(([provider_id,scopes])=>({provider_id,requested_scopes:scopes.map(x=>prefix+x)}));
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"consent-fixture-owner",display_name:"Consent fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[]}}));
  const requests=[];
  await page.route("**/dz/internal/mcp/connections/*/start",r=>{
    requests.push({path:new URL(r.request().url()).pathname,payload:r.request().postDataJSON()});
    return r.fulfill({status:400,json:{detail:"Synthetic authorization stopped"}});
  });
  await page.addInitScript(()=>{
    // No external popup or live authorization is performed in this fixture.
    window.open=()=>({closed:false,opener:null,location:{replace(){}},close(){this.closed=true;}});
  });
  await page.goto("/account?section=connected-apps#dz-connections");
  const setup=page.getByRole("region",{name:"Google Workspace setup"});
  const gmail=setup.locator('[data-workspace-provider="googlegmail"]');
  const chat=setup.locator('[data-workspace-provider="googlechat"]');
  await expect(setup.locator("[data-workspace-provider]")).toHaveCount(9);
  await expect(setup.getByRole("button",{name:"Review selected permissions"})).toBeDisabled();
  await gmail.getByRole("checkbox",{name:"Gmail",exact:true}).focus();
  await page.keyboard.press("Space");
  await expect(gmail.getByRole("radio",{name:/Read only/})).toBeChecked();
  await expect(gmail.getByRole("checkbox",{name:/gmail\.compose/})).toHaveCount(0);
  await gmail.getByRole("radio",{name:/Read and make/}).check();
  await expect(gmail.getByRole("checkbox",{name:/gmail\.compose/})).not.toBeChecked();
  await gmail.getByRole("checkbox",{name:/gmail\.compose/}).check();
  await gmail.getByRole("radio",{name:/Read only/}).check();
  await gmail.getByRole("radio",{name:/Read and make/}).check();
  await expect(gmail.getByRole("checkbox",{name:/gmail\.compose/})).not.toBeChecked();
  await gmail.getByRole("radio",{name:/Read only/}).check();
  await chat.getByRole("checkbox",{name:"Google Chat",exact:true}).check();
  await chat.getByText("Advanced: exact read permissions (1)",{exact:true}).click();
  await expect(chat.getByRole("checkbox",{name:/chat\.messages\.readonly/})).toBeChecked();
  await expect(chat.getByRole("checkbox",{name:/chat\.users\.readstate/})).toHaveCount(0);
  for(const theme of ["light","dark"]){
    await page.evaluate(value=>document.documentElement.dataset.workspaceTheme=value,theme);
    for(const width of [1365,390,320]){
      await page.setViewportSize({width,height:850});
      expect(await setup.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
      expect(await gmail.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
      const logo=await gmail.locator("[data-provider-brand]").boundingBox();
      expect(logo.width).toBeGreaterThanOrEqual(30);
      expect(logo.height).toBeGreaterThanOrEqual(30);
    }
  }
  await chat.getByRole("checkbox",{name:"Google Chat",exact:true}).uncheck();
  await setup.getByRole("button",{name:"Review selected permissions"}).click();
  const review=setup.getByRole("region",{name:"Review Google permissions"});
  await expect(review.getByText("Gmail · Read only")).toBeVisible();
  expect(requests).toHaveLength(0);
  await review.getByRole("button",{name:"Continue to Google"}).click();
  await expect.poll(()=>requests.length).toBe(1);
  expect(requests[0]).toEqual({path:"/dz/internal/mcp/connections/googlegmail/start",payload:{label:"",automatic_chat:true,automatic_actions:false,requested_scopes:[prefix+"gmail.readonly"]}});
  const progress=page.getByRole("region",{name:"Google connection progress"});
  await expect(progress.getByRole("button",{name:"Retry Gmail"})).toBeEnabled();
  await progress.getByRole("button",{name:"Edit remaining permissions"}).click();
  await gmail.getByRole("radio",{name:/Read and make/}).check();
  await gmail.getByRole("checkbox",{name:/gmail\.compose/}).check();
  await setup.getByRole("button",{name:"Review selected permissions"}).click();
  await expect(review.getByText("Gmail · Selected changes")).toBeVisible();
  await expect(review.getByText("gmail.compose", {exact:true})).toBeVisible();
  await expect(review.getByText("gmail.modify", {exact:true})).toHaveCount(0);
  expect(requests).toHaveLength(1);
  await review.getByRole("button",{name:"Continue to Google"}).click();
  await expect.poll(()=>requests.length).toBe(2);
  expect(requests[1].payload).toEqual({label:"",automatic_chat:true,automatic_actions:true,requested_scopes:[prefix+"gmail.readonly",prefix+"gmail.compose"]});
});

test("inline Google connection reviews exact scopes before starting and rejects broader redirects",async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  const cid="00000000-0000-4000-8000-000000000297",resumeId="00000000-0000-5000-8000-000000000298";
  const prefix="https://www.googleapis.com/auth/",requests=[],starts=[];
  await page.addInitScript(()=>{
    window.googleFixtureNavigations=[];
    window.open=()=>({closed:false,opener:null,location:{replace(url){window.googleFixtureNavigations.push(url);}},close(){this.closed=true;}});
  });
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true,request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Google consent fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Google consent test"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[]}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/workflow-results",r=>r.fulfill({json:{workflow_results:[],mcp_action_updates:[]}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[{provider_id:"googlegmail",requested_scopes:[prefix+"gmail.readonly",prefix+"gmail.compose",prefix+"gmail.modify"]}]}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[]}}));
  await page.route("**/dz/internal/mcp/connections/googlegmail/start",r=>{
    starts.push(r.request().postDataJSON());
    return r.fulfill({json:{authorization_url:"https://accounts.google.com/o/oauth2/v2/auth?scope="+encodeURIComponent(prefix+"gmail.readonly "+prefix+"gmail.compose "+prefix+"gmail.modify")}});
  });
  await page.route("**/dz/v2/personal/chat/stream",r=>{
    requests.push(r.request().postDataJSON());
    const response={dispatch:"dragonzpyder_first_party",conversation_id:cid,message:"Connect Gmail to continue.",status:"incomplete",termination_reason:"external_connection_required",mcp_connection_request:{provider_id:"googlegmail",mode:"connect",resume_id:resumeId}};
    return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response})+"\n\n"});
  });
  await page.goto("/app");
  await page.getByRole("button",{name:"Google consent test",exact:true}).click();
  await page.locator("#message-input").fill("Find recent emails.");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  const card=page.getByRole("region",{name:"Connect app to continue"});
  await expect(card.getByRole("button",{name:"Review app permissions"})).toBeVisible();
  expect(starts).toHaveLength(0);
  await card.getByRole("button",{name:"Review app permissions"}).click();
  await expect(card.getByRole("radio",{name:/Read only/})).toBeChecked();
  await card.getByRole("radio",{name:/Read and make/}).check();
  await expect(card.getByRole("checkbox",{name:/gmail\.compose/})).not.toBeChecked();
  await card.getByRole("radio",{name:/Read only/}).check();
  expect(starts).toHaveLength(0);
  await card.getByRole("button",{name:"Continue to Google"}).click();
  await expect(card.getByText("Invalid provider authorization URL.")).toBeVisible();
  expect(starts).toEqual([{label:"",automatic_chat:true,automatic_actions:false,requested_scopes:[prefix+"gmail.readonly"]}]);
  expect(await page.evaluate(()=>window.googleFixtureNavigations)).toEqual([]);
  expect(requests).toHaveLength(1);
});

test("Google batch preserves reviewed scopes across reload, detached popup, cancellation and retry",async({page})=>{
  const prefix="https://www.googleapis.com/auth/";
  const owner="google-batch-owner";
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.addInitScript(()=>{
    window.googleBatchNavigations=[];
    window.open=()=>({closed:false,opener:null,location:{replace(url){window.googleBatchNavigations.push(url);}},close(){this.closed=true;}});
    // A real cross-origin popup may look closed to its initiator. Simulate
    // that immediately; service completion must depend only on owner receipts.
    const oldOpen=window.open;window.open=()=>{const win=oldOpen();const replace=win.location.replace;win.location.replace=url=>{replace(url);win.closed=true;};return win;};
  });
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:owner,display_name:"Google batch fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  const providers=[
    {provider_id:"googlegmail",requested_scopes:[prefix+"gmail.readonly",prefix+"gmail.compose"]},
    {provider_id:"googledrive",requested_scopes:[prefix+"drive.readonly",prefix+"drive.file"]},
    {provider_id:"googletasks",requested_scopes:[prefix+"tasks.readonly",prefix+"tasks"]}];
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers}}));
  const starts=[],cancels=[],accounts=[];
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:accounts}}));
  await page.route("**/dz/internal/mcp/connections/*/start",r=>{
    const provider=new URL(r.request().url()).pathname.split("/").at(-2);
    const payload=r.request().postDataJSON(),attempt_id=starts.length.toString(16).padStart(64,"a");
    starts.push({provider,payload,attempt_id});
    return r.fulfill({json:{attempt_id,authorization_url:"https://accounts.google.com/o/oauth2/v2/auth?scope="+encodeURIComponent(payload.requested_scopes.join(" "))}});
  });
  await page.route("**/dz/internal/mcp/connections/*/cancel-attempt",r=>{
    cancels.push(r.request().postDataJSON());
    return r.fulfill({json:{cancelled:true}});
  });
  const finish=i=>{
    const {provider,payload}=starts[i];
    accounts.push({provider_id:provider,connection_id:"c"+String(i+1).repeat(30),status:"active",automatic_chat:true,automatic_actions:payload.automatic_actions,scopes:payload.requested_scopes});
  };
  const openApps=async()=>{
    await showAdvancedRail(page);
    await page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Apps",exact:true}).click();
  };
  await page.goto("/app");await openApps();
  const setup=page.getByRole("region",{name:"Google Workspace setup"});
  for(const label of ["Gmail","Google Drive","Google Tasks"])await setup.getByRole("checkbox",{name:label,exact:true}).check();
  const drive=setup.locator('[data-workspace-provider="googledrive"]');
  await drive.getByRole("radio",{name:/Read and make/}).check();
  await drive.getByRole("checkbox",{name:/drive\.file/}).check();
  await setup.getByRole("button",{name:"Review selected permissions"}).click();
  expect(starts).toHaveLength(0);
  await setup.getByRole("button",{name:"Continue to Google"}).click();
  const progress=page.getByRole("region",{name:"Google connection progress"});
  await expect(progress.getByText("Waiting for Gmail.",{exact:false})).toBeVisible();
  await expect.poll(()=>starts.length).toBe(1);
  await expect(progress.getByRole("button",{name:"Continue to Google Drive"})).toHaveCount(0);
  finish(0);
  await expect(progress.getByText("1 of 3 services connected")).toBeVisible();
  expect(starts).toHaveLength(1);
  // Preserve exact remaining scopes and receipt state after browser reload.
  await page.goto("/account?section=connected-apps#dz-connections");
  await expect(progress.getByText("1 of 3 services connected")).toBeVisible();
  await progress.getByRole("button",{name:"Continue to Google Drive"}).click();
  await expect.poll(()=>starts.length).toBe(2);
  expect(starts[1].payload).toEqual({label:"",automatic_chat:true,automatic_actions:true,requested_scopes:[prefix+"drive.readonly",prefix+"drive.file"]});
  await expect(progress.getByRole("button",{name:"Cancel pending authorization"})).toBeEnabled();
  // Denied/closed provider window: no automatic retry or duplicate launch.
  await progress.getByRole("button",{name:"Check connection"}).click();
  expect(starts).toHaveLength(2);
  await progress.getByRole("button",{name:"Cancel pending authorization"}).click();
  await expect(progress.getByRole("button",{name:"Retry Google Drive"})).toBeEnabled();
  expect(cancels).toEqual([{attempt_id:starts[1].attempt_id}]);
  await progress.getByRole("button",{name:"Retry Google Drive"}).click();
  await expect.poll(()=>starts.length).toBe(3);
  expect(starts[2].payload).toEqual(starts[1].payload);
  finish(2);
  await expect(progress.getByText("2 of 3 services connected")).toBeVisible();
  await progress.getByRole("button",{name:"Continue to Google Tasks"}).click();
  await expect.poll(()=>starts.length).toBe(4);
  expect(starts[3].payload).toEqual({label:"",automatic_chat:true,automatic_actions:false,requested_scopes:[prefix+"tasks.readonly"]});
  finish(3);
  await expect(progress.getByText("3 of 3 services connected")).toBeVisible();
  expect(starts.map(x=>x.provider)).toEqual(["googlegmail","googledrive","googledrive","googletasks"]);
  await progress.getByRole("button",{name:"Done"}).click();
  await expect(progress).toHaveCount(0);
  expect(accounts).toHaveLength(3);
});


for(const claim of ["new-before-identity","attachment-during-history","new-no-attachment"])test("delayed hydration preserves fresh chat and exact attachment: "+claim,async({page})=>{
  const old="00000000-0000-4000-8000-000000000231",fresh="00000000-0000-4000-8000-000000000232",fileId="00000000-0000-4000-8000-000000000233",recovery="00000000-0000-4000-8000-000000000234";
  const owner="synthetic-hydration-owner",payload=Buffer.from("exact fresh attachment bytes");
  let releaseIdentity,releaseHistory,releaseUpload;
  const identityGate=new Promise(r=>releaseIdentity=r),historyGate=new Promise(r=>releaseHistory=r),uploadGate=new Promise(r=>releaseUpload=r);
  let identityRequested=false,historyRequested=false,uploadRequested=false,oldReads=0;
  const chats=[];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"synthetic-hydration-csrf",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.addInitScript(({owner,recovery,claim})=>{
    sessionStorage.setItem("dz-v3-active-request",recovery);
    if(claim!=="attachment-during-history")sessionStorage.setItem("dz.personal.drafts.v1",JSON.stringify({owner,entries:[["new","Stale saved draft"]]}));
  },{owner,recovery,claim});
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{artifacts_enabled:true,request_ledger_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",async r=>{identityRequested=true;await identityGate;return r.fulfill({json:{id:owner,display_name:"Hydration fixture"}});});
  await page.route("**/dz/v2/personal/conversations",async r=>{historyRequested=true;await historyGate;return r.fulfill({json:{conversations:[{id:old,title:"Previous conversation"}]}});});
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+old+"/messages",r=>{oldReads++;return r.fulfill({json:{messages:[{role:"assistant",content:"Previous private transcript"}]}});});
  await page.route("**/dz/v2/personal/requests/"+recovery,r=>r.fulfill({json:{request_id:recovery,status:"accepted",conversation_id:old}}));
  await page.route("**/dz/v2/personal/files?filename=*",async r=>{
    expect(r.request().method()).toBe("POST");
    expect(r.request().postDataBuffer()).toEqual(payload);
    expect(new URL(r.request().url()).searchParams.get("filename")).toBe("fresh.txt");
    uploadRequested=true;await uploadGate;return r.fulfill({json:{id:fileId}});
  });
  await page.route("**/dz/v2/personal/chat",r=>{
    chats.push(r.request().postDataJSON());
    return r.fulfill({json:{dispatch:"dragonzpyder_first_party",conversation_id:fresh,message:"Fresh attachment handled",status:"completed"}});
  });
  await page.goto("/app");
  await expect.poll(()=>identityRequested).toBeTruthy();
  if(claim!=="attachment-during-history"){
    await page.getByRole("button",{name:"New chat",exact:true}).click();
    await expect(page.getByRole("navigation",{name:"Main navigation"}).getByRole("button",{name:"Tasks",exact:true})).toBeDisabled();
  }
  releaseIdentity();
  await expect.poll(()=>historyRequested).toBeTruthy();
  await expect(page.locator("#message-input")).toHaveValue("");
  if(claim!=="new-no-attachment"){
    await page.locator("#mesh-upload").setInputFiles({name:"fresh.txt",mimeType:"text/plain",buffer:payload});
    await expect(page.getByText("fresh.txt",{exact:true})).toBeVisible();
  }
  // Let history and tracked request recovery finish before submitting. Neither
  // may overwrite this draft or auto-select the previously active chat.
  releaseHistory();
  await expect(page.getByRole("button",{name:"Previous conversation",exact:true})).toBeVisible();
  await expect(page.getByText(/Unresolved request/).first()).toBeVisible();
  expect(oldReads).toBe(0);
  await expect(page.getByText("Previous private transcript")).toHaveCount(0);
  if(claim!=="new-no-attachment")await expect(page.getByText("fresh.txt",{exact:true})).toBeVisible();
  await page.locator("#message-input").fill("Inspect only this attachment");
  await page.getByRole("button",{name:"Send message",exact:true}).click();
  if(claim!=="new-no-attachment"){await expect.poll(()=>uploadRequested).toBeTruthy();releaseUpload();}
  await expect(page.getByText("Fresh attachment handled",{exact:true})).toBeVisible();
  expect(chats).toHaveLength(1);
  expect(chats[0]).not.toHaveProperty("conversation_id");
  if(claim==="new-no-attachment")expect(chats[0]).not.toHaveProperty("attachment_ids");
  else expect(chats[0].attachment_ids).toEqual([fileId]);
  expect(chats[0].message).toBe("Inspect only this attachment");
  expect(oldReads).toBe(0);
});


test("confirmed native platform project receipt refreshes the chat sidebar without a second write",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000071",pid="00000000-0000-4000-8000-000000000072";
 let projects=[],reads=0,writes=0,chats=0;
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true,request_ledger_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada",id:"fixture-owner"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/v2/personal/projects",r=>{
  if(r.request().method()!=="GET"){writes++;return r.fulfill({status:405});}
  reads++;return r.fulfill({json:{projects}});
 });
 await page.route("**/dz/v2/personal/chat",r=>{
  chats++;
  const body=r.request().postDataJSON();
  projects=[{id:pid,name:"Temporary QA Test",conversations:[]}];
  return r.fulfill({json:{conversation_id:cid,request_id:body.request_id,dispatch:"dragonzpyder_first_party",status:"completed",
    message:"Added Temporary QA Test in your Personal Projects.",
    platform_receipts:[{capability:"personal.projects.create",effect_certainty:"confirmed",project_id:pid,name:"Temporary QA Test",created:true}]}});
 });
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
 await page.goto("/app");
 const sidebar=page.getByRole("button",{name:"Open sidebar",exact:true});
 if(await sidebar.isVisible())await sidebar.click();
 await expect(page.getByRole("button",{name:"Manage project folders"})).toBeVisible();
 await expect.poll(()=>reads).toBeGreaterThan(0);
 const initialReads=reads;
 await expect(page.locator(".v4-sidebar-folder")).toHaveCount(0);
 await page.locator("#message-input").fill("Create a project named Temporary QA Test");
 await page.locator("#composer").evaluate(form=>form.requestSubmit());
 await expect(page.getByText("Added Temporary QA Test in your Personal Projects.",{exact:true})).toBeVisible();
 await expect(page.locator(".v4-sidebar-folder").getByText("Temporary QA Test",{exact:true})).toBeVisible();
 expect(reads).toBeGreaterThan(initialReads);
 expect(chats).toBe(1);
 expect(writes).toBe(0);
});

test("owner-authorized history link opens exact chat and highlights unique matching message",async({page})=>{
  const cid="00000000-0000-4000-8000-000000000071",other="00000000-0000-4000-8000-000000000072",mid="00000000-0000-4000-8000-000000000073";
  const calls=[];
  await page.route("**/api/**",r=>r.fulfill({status:410,body:"legacy disabled"}));
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,runtime:"dragonzpyder"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:other,title:"Most recent"},{id:cid,title:"Recovered discussion"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/*/messages",r=>{
    const path=new URL(r.request().url()).pathname;calls.push(path);
    return r.fulfill({json:{messages:[{role:"user",content:"Earlier exact match",message_id:mid},{role:"assistant",content:"Historical answer"},{role:"user",content:"Other message"}]}});
  });
  await page.goto("/app?conversation="+cid+"&message="+mid);
  const match=page.locator('[data-history-match="true"]');
  await expect(match).toHaveCount(1);
  await expect(match).toContainText("Earlier exact match");
  await expect(match).toBeFocused();
  expect(calls).toEqual(["/dz/v2/personal/conversations/"+cid+"/messages"]);
  const absent="00000000-0000-4000-8000-000000000074";
  await page.route("**/dz/v2/personal/conversations/"+absent+"/locator",r=>r.fulfill({status:404,json:{detail:"Conversation not found"}}));
  await page.goto("/app?conversation="+absent+"&message="+mid);
  await expect(page.getByText("This conversation is not available to your current account. Search your chats again.")).toBeVisible();
  expect(calls).not.toContain("/dz/v2/personal/conversations/"+absent+"/messages");
});

test("natural mixed workflow request shows pinned graph scope and actual bound data before confirmation",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000287",alias="c"+"1".repeat(30);
 const phases=[
   {id:"mail",objective:"Read email",depends_on:[],required_artifact_names:[],required_tool_steps:["read"],
    tool_chain:{steps:[{id:"read",tool:"invoke_tool",arguments:{provider_id:alias,tool_name:"list",schema_sha256:"b".repeat(64),arguments:{}}}],result:{source:"read",path:["result"]}}},
   {id:"events",objective:"Read calendar",depends_on:[],required_artifact_names:[],required_tool_steps:["read"],
    tool_chain:{steps:[{id:"read",tool:"invoke_tool",arguments:{provider_id:alias,tool_name:"calendar",schema_sha256:"b".repeat(64),arguments:{}}}],result:{source:"read",path:["result"]}}},
   {id:"analyse",objective:"Analyze both with Python",depends_on:["mail","events"],required_artifact_names:[],required_tool_steps:["python"],
    tool_chain:{steps:[
      {id:"mail_json",tool:"workflow_json",bindings:{value:{source:"phase:mail",path:["output"]}}},
      {id:"event_json",tool:"workflow_json",bindings:{value:{source:"phase:events",path:["output"]}}},
      {id:"python",tool:"computer_python",arguments:{code:"print(1)"}}],result:{source:"python",path:["result"]}}}
 ];
 const stored=[];
 let sent=[];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true,durable_workflows_enabled:true,durable_dag_preview_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"mixed-dag-owner",display_name:"Workflow fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Mixed workflow"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:stored}}));
 await page.route("**/dz/v2/personal/chat/stream",r=>{
   const body=r.request().postDataJSON();sent.push(body);
   const record={kind:"finite",cron:null,digest:"a".repeat(64),expires_at:new Date(Date.now()+600000).toISOString(),
     plan:{request_id:body.request_id,conversation_id:cid,objective:"Analyze email and calendar",execution_mode:"dag_v1",start_after_minutes:1,
       phases,attachment_ids:[],mcp_connection_ids:[alias],allow_computer:true,capability_contracts:{
         invoke_tool:"c".repeat(64),workflow_json:"d".repeat(64),computer_python:"e".repeat(64)}}};
   stored.push({role:"user",content:body.message},{role:"assistant",content:"Review the workflow",widget_request_id:body.request_id,workflow_draft:record});
   return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response:{dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:body.request_id,status:"completed",message:"Review the workflow",workflow_draft:record}})+"\n\n"});
 });
 await page.goto("/app");
 await page.locator("#message-input").fill("Read my latest email and calendar at the same time, then analyze them with Python tomorrow.");
 await page.locator("#composer").evaluate(form=>form.requestSubmit());
 const review=page.getByRole("region",{name:"Review workflow proposal"});
 await expect(review).toBeVisible();
 await expect(review.getByText("Uses actual output from Step 1, Step 2",{exact:true})).toBeVisible();
 await expect(review.getByText(/1 selected app connections · Computer allowed/)).toBeVisible();
 await expect(review.getByRole("region",{name:"Workflow dependency graph"}).locator(".fe15-graph-node")).toHaveCount(3);
 await expect(review.getByRole("button",{name:"Confirm schedule"})).toBeEnabled();
 expect(sent).toHaveLength(1);expect(sent[0].message).not.toContain("confirm workflow");
 expect(sent[0].mcp_connection_ids||[]).toEqual([]);
});
for(const mode of ["confirmed","wrong-request","arbitrary-destination"]){
 test("native chat Settings navigation respects exact receipt: "+mode,async({page})=>{
  const cid="00000000-0000-4000-8000-000000000071";
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true,request_ledger_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada",id:"fixture-owner"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
  await page.route("**/dz/v2/personal/chat",r=>{
    const body=r.request().postDataJSON();
    expect(body.message).toBe("Take me to my settings");
    return r.fulfill({json:{conversation_id:cid,request_id:body.request_id,dispatch:"dragonzpyder_first_party",status:"completed",
      message:"Your Personal navigation is ready: Settings.",
      platform_receipts:[{capability:"personal.surface.open",target:mode==="arbitrary-destination"?"https://evil.example":"settings",
         request_id:mode==="wrong-request"?cid:body.request_id,effect_certainty:"not_applicable",status:"navigation_requested"}]}});
  });
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
  await page.goto("/app");
  await expect(page.locator("#message-input")).toBeEditable();
  await page.locator("#message-input").fill("Take me to my settings");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  if(mode==="confirmed")await expect(page).toHaveURL(/\/account$/);
  else {
    await expect(page.getByText("Your Personal navigation is ready: Settings.",{exact:true})).toBeVisible();
    await expect(page).toHaveURL(/\/app$/);
  }
 });
}
test.describe("recorded Gmail and Calendar presentation",()=>{
 test.use({timezoneId:"America/Chicago"});
 async function setupWorkspace(page,fixture,options={}){
  const cid="00000000-0000-4000-8000-000000000759",calls=[];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"workspace-card-fixture",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true,request_ledger_enabled:true,agent_stream_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,agent_stream_enabled:true,automatic_tools_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Workspace result fixture",id:"workspace-result-fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Workspace result fixture"}]}}));
  let appearance={revision:1,preferences:{theme:"light",accent:"#ed7a3c"}};
  await page.route("**/dz/v2/personal/appearance",r=>{
    if(r.request().method()==="PATCH"){const body=r.request().postDataJSON();appearance={revision:appearance.revision+1,preferences:{...appearance.preferences,...body.patch}};}
    return r.fulfill({json:appearance});
  });
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[]}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/workflow-results",r=>r.fulfill({json:{workflow_results:[],mcp_action_updates:[]}}));
  await page.route("**/dz/internal/mcp/providers",r=>r.fulfill({json:{providers:[]}}));
  await page.route("**/dz/internal/mcp/connections",r=>r.fulfill({json:{connections:[]}}));
  await page.route("**/dz/v2/personal/chat/stream",async r=>{
   const body=r.request().postDataJSON();calls.push(body);
   if(options.wait)await options.wait;
   const response={dispatch:"dragonzpyder_first_party",conversation_id:cid,request_id:body.request_id,message:"Recorded provider results fixture.",status:"completed",execution_receipts:{status:"completed",objective_verified:false,tool_names:["invoke_tool"],failed_tool_count:0},workspace_cards:fixture,...options.response};
   return r.fulfill({contentType:"text/event-stream",body:"data: "+JSON.stringify({type:"done",response})+"\n\n"});
  });
  await page.goto("/app");
  await page.getByRole("button",{name:"Workspace result fixture",exact:true}).click();
  await page.locator("#message-input").fill("Show my latest emails and calendar events.");
  await page.locator("#composer").evaluate(form=>form.requestSubmit());
  return calls;
 }
 test("compact provider inbox and agenda use only recorded results with local filters",async({page},testInfo)=>{
  const mail=Array.from({length:6},(_,i)=>({kind:"email",title:i===5?"Sixth returned email":"Fixture subject "+(i+1),detail:"Synthetic sender "+(i+1)+" <fixture"+i+"@example.test>",when:"2026-12-28T23:00:00Z",preview:i===0?"<img src=x onerror=alert(1)>\nSynthetic preview content":"Short preview",preview_kind:"snippet",url:i===1?"https://mail.google.com.evil.example/#bad":"https://mail.google.com/mail/u/0/#inbox/fake"+i}));
  const calendar=[
   {kind:"event",title:"All-day meeting",when:"2026-12-28",end:"2026-12-29",detail:"Room 4",url:"https://calendar.google.com/calendar/event?eid=one"},
   {kind:"event",title:"Evening call",when:"2026-12-29T01:00:00Z",end:"2026-12-29T02:00:00Z",url:"https://calendar.google.com/calendar/event?eid=two"},
   {kind:"event",title:"Multi-day workshop",when:"2026-12-31",end:"2027-01-02",url:"https://calendar.google.com/calendar/event?eid=three"},
   {kind:"event",title:"Unzoned fixture",when:"2026-12-29T10:00:00",end:"2026-12-29T11:00:00",url:"javascript:alert(1)"}
  ];
  let release;const wait=new Promise(resolve=>release=resolve);
  const outbound=[];await page.route("https://mail.google.com/**",r=>{outbound.push("mail");return r.fulfill({status:200,body:"fixture"});});
  await page.route("https://calendar.google.com/**",r=>{outbound.push("calendar");return r.fulfill({status:200,body:"fixture"});});
  const calls=await setupWorkspace(page,[...mail,...calendar],{wait});
  await expect.poll(()=>calls.length).toBe(1);
  await expect(page.getByRole("region",{name:"Google Workspace results"})).toHaveCount(0);
  release();
  const panel=page.getByRole("region",{name:"Google Workspace results"});
  await expect(panel).toBeVisible();
  const inbox=panel.getByRole("region",{name:"Gmail results"}),agenda=panel.getByRole("region",{name:"Calendar results"});
  await expect(inbox.getByText("6 returned messages",{exact:true})).toBeVisible();
  await expect(inbox.getByRole("button",{name:/Sixth returned email/})).toHaveCount(0);
  const first=inbox.getByRole("button",{name:/Fixture subject 1/});
  await first.click();
  await expect(first).toHaveAttribute("aria-expanded","true");
  await expect(inbox.getByText("Returned snippet")).toBeVisible();
  await expect(inbox.getByText("<img src=x onerror=alert(1)>",{exact:false})).toBeVisible();
  await expect(inbox.locator(".dz-workspace-result-preview img")).toHaveCount(0);
  await expect(inbox.getByRole("link",{name:"Open in Gmail"})).toHaveAttribute("href","https://mail.google.com/mail/u/0/#inbox/fake0");
  await inbox.getByRole("button",{name:/Fixture subject 2/}).click();
  await expect(first).toHaveAttribute("aria-expanded","false");
  await expect(inbox.getByText("No source link returned")).toBeVisible();
  await expect(inbox.getByRole("link",{name:"Open in Gmail"})).toHaveCount(0);
  await inbox.getByRole("button",{name:"Show all 6 returned messages"}).click();
  await expect(inbox.getByRole("button",{name:/Sixth returned email/})).toBeVisible();
  await inbox.getByRole("searchbox",{name:"Filter returned emails"}).fill("sixth");
  await expect(inbox.getByRole("button",{name:/Sixth returned email/})).toBeVisible();
  await expect(inbox.getByRole("button",{name:/Fixture subject/})).toHaveCount(0);
  await inbox.getByRole("searchbox",{name:"Filter returned emails"}).fill("nothing matches");
  await expect(inbox.getByText("No matching returned messages.")).toBeVisible();
  await inbox.getByRole("searchbox",{name:"Filter returned emails"}).clear();
  await inbox.getByRole("button",{name:"Show fewer messages"}).click();
  await expect(agenda.getByText("All day",{exact:true})).toBeVisible();
  await expect(agenda.getByText(/7:00 PM.*8:00 PM/i)).toBeVisible();
  await expect(agenda.getByText("Unzoned fixture",{exact:true})).toBeVisible();
  await expect(agenda.getByText(/zone not confirmed/)).toBeVisible();
  await expect(agenda.getByRole("link",{name:"Open event"})).toHaveCount(3);
  await agenda.getByRole("button",{name:"Day",exact:true}).click();
  await expect(agenda.getByText("All-day meeting")).toBeVisible();
  await expect(agenda.getByText("Evening call")).toBeVisible();
  await expect(agenda.getByText("Multi-day workshop")).toHaveCount(0);
  await expect(agenda.getByText("Unzoned fixture",{exact:true})).toHaveCount(0);
  await agenda.getByRole("button",{name:"Next day"}).click();
  await expect(agenda.getByText(/No returned events in this selected range/)).toBeVisible();
  await agenda.getByRole("button",{name:"Week",exact:true}).click();
  await expect(agenda.getByText("Multi-day workshop")).toBeVisible();
  await agenda.getByRole("button",{name:"Next week"}).click();
  await expect(agenda.getByText(/No returned events in this selected range/)).toBeVisible();
  await agenda.getByRole("button",{name:"Agenda",exact:true}).click();
  await expect(agenda.getByText("Unzoned fixture",{exact:true})).toBeVisible();
  for(const width of [1365,390,320]){
   await page.setViewportSize({width,height:850});
   await inbox.scrollIntoViewIfNeeded();
   expect(await panel.evaluate(el=>{const rect=el.getBoundingClientRect();return rect.left>=-1&&rect.right<=innerWidth+1&&el.scrollWidth<=el.clientWidth+1;})).toBe(true);
   await page.screenshot({path:testInfo.outputPath("workspace-results-"+width+".png"),animations:"disabled"});
   await agenda.scrollIntoViewIfNeeded();
   await page.screenshot({path:testInfo.outputPath("calendar-results-"+width+".png"),animations:"disabled"});
  }
  await page.setViewportSize({width:1365,height:850});
  await page.locator("#workspace-theme-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("data-workspace-theme","dark");
  await inbox.scrollIntoViewIfNeeded();
  await page.screenshot({path:testInfo.outputPath("workspace-results-dark.png"),animations:"disabled"});
  await agenda.scrollIntoViewIfNeeded();
  await page.screenshot({path:testInfo.outputPath("calendar-results-dark.png"),animations:"disabled"});
  expect(calls).toHaveLength(1);
  expect(outbound).toEqual([]);
 });
 test("explicit empty and denied notices are not represented as successful records",async({page})=>{
  const calls=await setupWorkspace(page,[{kind:"notice",service:"gmail",state:"empty"},{kind:"notice",service:"calendar",state:"denied"},{kind:"notice",service:"calendar",state:"private provider failure text"}]);
  const results=page.getByRole("region",{name:"Google Workspace results"});
  await expect(results.getByText("The provider returned no records in this result page.")).toBeVisible();
  await expect(results.getByText("A read was denied. Check the connected account’s access.")).toBeVisible();
  await expect(results.getByText("private provider failure text",{exact:false})).toHaveCount(0);
  await expect(results.getByRole("link")).toHaveCount(0);
  expect(calls).toHaveLength(1);
 });
 test("recorded item controls prepare only exact source action and show uncertain receipt",async({page})=>{
  const emailRef="a".repeat(64),eventRef="b".repeat(64),aid="12345678-1234-4123-8123-123456789abc",digest="c".repeat(64);
  const mailbox={kind:"email",title:"Selected mail",preview:"Snippet",source_ref:emailRef},event={kind:"event",title:"Original title",when:"2026-12-28",end:"2026-12-29",source_ref:eventRef};
  const submitted=[];let writes=0,action=null;
  await page.route("**/dz/internal/mcp/workspace-card-action",r=>{
   const body=r.request().postDataJSON();submitted.push(body);
   expect(Object.keys(body).sort()).toEqual((body.action==="read_message"?["action","conversation_id","request_id","source_ref"]:["action","conversation_id","request_id","source_ref","title"]).sort());
   if(body.action==="read_message"){
    expect(body.source_ref).toBe(emailRef);
    return r.fulfill({json:{kind:"read",card:{...mailbox,preview:"Exact returned text"},receipt:{result_sha256:"d".repeat(64)}}});
   }
   expect(body.source_ref).toBe(eventRef);expect(body.title).toBe("Updated title");
   action={action_id:aid,approval_digest:digest,provider_id:"googlecalendar",tool_name:"update_event",connection_id:"c"+"a".repeat(30),account_label:"Selected calendar",state:"pending",expires_at:"2099-12-30T00:00:00Z",arguments:{calendarId:"fixture-calendar",eventId:"event-a",summary:body.title},required_scopes:["calendar.events"]};
   return r.fulfill({json:{kind:"review",approval:action}});
  });
  await page.route("**/dz/internal/mcp/actions",r=>r.fulfill({json:{enabled:true,actions:action?[action]:[]}}));
  await page.route("**/dz/internal/mcp/actions/"+aid+"/approve",r=>{
   writes++;expect(r.request().postDataJSON()).toEqual({approval_digest:digest});action={...action,state:"uncertain"};return r.fulfill({json:action});
  });
  const calls=await setupWorkspace(page,[mailbox,event,{kind:"event",title:"Unbound event",when:"2026-12-28"}]);
  const panel=page.getByRole("region",{name:"Google Workspace results"});
  await panel.getByRole("button",{name:/Selected mail/}).click();
  await panel.getByRole("button",{name:"Read selected message"}).click();
  await expect(panel.getByText("Exact returned text")).toBeVisible();
  expect(submitted).toHaveLength(1);expect(submitted[0].request_id).toBe(calls[0].request_id);expect(writes).toBe(0);
  await expect(panel.getByRole("button",{name:"Edit event title"})).toHaveCount(1);
  await panel.getByRole("button",{name:"Edit event title"}).click();
  await panel.getByRole("textbox",{name:"New event title"}).fill("Updated title");
  await panel.getByRole("button",{name:"Prepare title change"}).click();
  await expect(panel.getByText("Title change prepared, not applied. Review the exact action.")).toBeVisible();
  await expect(panel.getByText(/"eventId": "event-a"/)).toBeVisible();
  expect(writes).toBe(0);expect(submitted).toHaveLength(2);
  await panel.getByRole("button",{name:"Approve once"}).click();
  await expect(panel.getByText("Outcome uncertain. Inspect the provider before requesting another action.")).toBeVisible();
  await expect(panel.getByRole("button",{name:"Approve once"})).toHaveCount(0);
  await expect(panel.getByRole("button",{name:"Prepare title change"})).toBeDisabled();
  expect(writes).toBe(1);
 });
 test("confirmed Gmail records and unconfirmed Calendar data remain distinct",async({page})=>{
  await setupWorkspace(page,[
    {kind:"email",title:"Fixture mail",detail:"Fixture sender",url:"https://mail.google.com/mail/u/0/#inbox/fixture"},
    {kind:"notice",service:"calendar",state:"events_unconfirmed"},
    {kind:"notice",service:"gmail",state:"events_unconfirmed"}
  ]);
  const result=page.getByRole("region",{name:"Google Workspace results"});
  await expect(result.getByRole("region",{name:"Gmail results"}).getByText("Fixture mail")).toBeVisible();
  const calendar=result.getByRole("region",{name:"Calendar results"});
  await expect(calendar.getByText("Calendar did not return an event list. Your schedule is unconfirmed; this does not mean you are free.")).toBeVisible();
  await expect(calendar.getByText("The provider returned no records in this result page.")).toHaveCount(0);
  await expect(result.locator('[data-result-state="events_unconfirmed"]')).toHaveCount(1);
  await expect(calendar.getByRole("link")).toHaveCount(0);
 });
 test("blocked final response never attaches fabricated provider results",async({page})=>{
  await setupWorkspace(page,[{kind:"email",title:"Should not be displayed",url:"https://mail.google.com/"}],{response:{error_code:"mcp_policy_denied",status:"incomplete",message:"Read not authorized."}});
  await expect(page.getByText(/Read not authorized/)).toBeVisible();
  await expect(page.getByRole("region",{name:"Google Workspace results"})).toHaveCount(0);
 });
});

test("Mobile memory separates saved records from verified consent even when profile is unavailable",async({page})=>{
 const id="00000000-0000-4000-8000-000000000081";
 let memories=[{id,content:"Fixture stored fact",recall_in_chat:true,sha256:"a".repeat(64)}],settings={revision:1,recall_enabled:false,suggestions_enabled:false,history_enabled:true},writes=0,deletes=0;
 await page.setViewportSize({width:390,height:844});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"fixture",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"owner-a",display_name:"Fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/memory",r=>r.fulfill({json:{memories}}));
 await page.route("**/dz/v2/personal/memory/profile",r=>r.fulfill({status:503,json:{detail:"fixture unavailable"}}));
 await page.route("**/dz/v2/personal/memory/settings",r=>{
  if(r.request().method()==="PATCH"){writes++;expect(r.request().postDataJSON()).toEqual({expected_revision:1,recall_enabled:true,suggestions_enabled:false,history_enabled:true});settings={...settings,revision:2,recall_enabled:true};}
  return r.fulfill({json:settings});
 });
 await page.route("**/dz/v2/personal/memory/"+id,r=>{expect(r.request().method()).toBe("DELETE");deletes++;memories=[];return r.fulfill({json:{deleted:true,id}});});
 await page.goto("/app?panel=memory");
 const panel=page.getByRole("region",{name:"Personal memory"}),controls=panel.getByRole("region",{name:"Personal intelligence settings"});
 await expect(panel.getByText("Recall is paused for the account.",{exact:false})).toBeVisible();
 await expect(controls.getByText("Preference summary unavailable.",{exact:false})).toBeVisible();
 const master=controls.getByRole("checkbox",{name:/Allow saved memories in future chats/});
 await expect(master).not.toBeChecked();await master.focus();await page.keyboard.press("Space");
 await controls.getByRole("button",{name:"Discard changes"}).click();await expect(master).not.toBeChecked();expect(writes).toBe(0);
 await master.check();await controls.getByRole("button",{name:"Save memory settings"}).click();
 await expect(controls.getByText("Memory settings saved and read back.")).toBeVisible();expect(writes).toBe(1);
 await panel.getByRole("button",{name:"Remove",exact:true}).click();await panel.getByRole("button",{name:"Cancel removal"}).click();expect(deletes).toBe(0);
 await panel.getByRole("button",{name:"Remove",exact:true}).click();await panel.getByRole("button",{name:"Confirm remove"}).click();
 await expect(panel.getByText("Saved memory removed. Earlier chats are unchanged.")).toBeVisible();expect(deletes).toBe(1);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
});

test("Project folder deletion reviews impact, blocks dependencies, rejects stale review, and keeps chat",async({page})=>{
 const id="00000000-0000-4000-8000-000000000099",other="00000000-0000-4000-8000-000000000098",cid="00000000-0000-4000-8000-000000000097";
 const chat={id:cid,title:"Retained conversation",updated_at:"2026-12-05T19:32:00Z"};
 let projects=[{id,name:"Research",conversations:[chat]},{id:other,name:"Dependent",conversations:[]}],blocked=true,stale=true,writes=0,previews=0,enabled=true;
 let preview=()=>({id,name:"Research",preview_digest:(stale?"a":"b").repeat(64),can_delete:!blocked,detached_membership_count:1,preserved_conversation_count:1,removed_plan:true,removed_layout:true,dependent_projects:blocked?[{id:other,name:"Dependent"}]:[]});
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"fixture",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"owner-a",display_name:"Fixture"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[chat]}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Retained chat content"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects,project_deletion_preview_enabled:enabled}}));
 await page.route("**/dz/v2/personal/projects/"+id+"/deletion-preview",r=>{previews++;return r.fulfill({json:preview()});});
 await page.route("**/dz/v2/personal/projects/"+id,r=>{
  writes++;expect(r.request().method()).toBe("DELETE");expect(r.request().postDataJSON()).toEqual({confirm:true,expected_digest:preview().preview_digest});
  if(stale){stale=false;return r.fulfill({status:409,json:{detail:"stale fixture"}});}
  projects=projects.filter(p=>p.id!==id);return r.fulfill({json:{...preview(),deleted:true,conversations_preserved:true}});
 });
 await page.goto("/app");
 await page.getByRole("button",{name:"Manage project folders"}).click();
 const panel=page.getByRole("region",{name:"Project folders"}),del=panel.getByRole("button",{name:"Delete folder Research"}),review=panel.getByRole("region",{name:"Delete project review"});
 await del.click();await expect(review.getByText("Deletion is blocked")).toBeVisible();await expect(review.getByRole("button",{name:"Confirm delete folder"})).toBeDisabled();expect(writes).toBe(0);
 await page.keyboard.press("Escape");await expect(review).toHaveCount(0);await expect(del).toBeFocused();
 blocked=false;await del.click();await expect(review.getByText("Conversations kept")).toBeVisible();await review.getByRole("button",{name:"Confirm delete folder"}).click();
 await expect(review.getByText("Project changed or another folder depends on it.",{exact:false})).toBeVisible();expect(writes).toBe(1);
 await review.getByRole("button",{name:"Review again"}).click();await review.getByRole("button",{name:"Confirm delete folder"}).click();
 await expect(panel.getByText("Folder deleted. 1 conversations kept.")).toBeVisible();await expect(del).toHaveCount(0);expect(writes).toBe(2);expect(previews).toBe(3);
 await panel.getByRole("button",{name:"Back to chat"}).click();await expect(page.getByText("Retained chat content",{exact:true})).toBeVisible();
});

for(const mode of ["verified","wrong-request","verified-html"]){
 test("native named file offers real revision editor: "+mode,async({page})=>{
  const cid="00000000-0000-4000-8000-000000000071",id="00000000-0000-4000-8000-000000000081",copy="00000000-0000-4000-8000-000000000082";
  const {createHash}=await import("node:crypto");
  const digest=text=>createHash("sha256").update(text).digest("hex");
  const html=mode==="verified-html",filename=html?"monthly_budget.html":"notes.txt",body=html?"<p>hello</p>":"hello",edited=html?"<p>world</p>":"world",prompt=html?"Open the monthly_budget.html file I just made so I can edit it here.":"edit notes.txt";
  const original={id,filename,direction:html?"generated":"upload",size:Buffer.byteLength(body),content_type:html?"text/html":"text/plain",sha256:digest(body),integrity_verified:true,editable_source:false};
  let copies=[],writes=0;
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true,request_ledger_enabled:true,artifacts_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada",id:"fixture-owner"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
  await page.route("**/dz/v2/personal/files",r=>r.fulfill({json:{files:[original,...copies],next_offset:null}}));
  await page.route("**/dz/v2/personal/files/"+id,r=>r.fulfill({body,contentType:original.content_type}));
  await page.route("**/dz/v2/personal/files/"+id+"/revisions",r=>{
    writes++;const b=r.request().postDataJSON();
    expect(b.expected_parent_sha256).toBe(original.sha256);
    expect(b.text).toBe(edited);
    const revision={...original,id:copy,filename:b.filename,size:Buffer.byteLength(edited),content_type:"text/plain",sha256:digest(edited),parent_artifact_id:id};
    copies.push(revision);return r.fulfill({json:revision});
  });
  await page.route("**/dz/v2/personal/chat",r=>{
    const b=r.request().postDataJSON();expect(b.message).toBe(prompt);
    return r.fulfill({json:{conversation_id:cid,request_id:b.request_id,dispatch:"dragonzpyder_first_party",status:"completed",
      message:"Verified your file.",platform_receipts:[{capability:"personal.files.open",request_id:mode==="wrong-request"?cid:b.request_id,
          status:"read_verified",effect_certainty:"not_applicable",file:original,editor_available:true}]}});
  });
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
  await page.goto("/app");await expect(page.locator("#message-input")).toBeEditable();
  await page.locator("#message-input").fill(prompt);await page.locator("#composer").evaluate(f=>f.requestSubmit());
  await expect(page.getByText("Verified your file.",{exact:true})).toBeVisible();
  if(mode==="wrong-request"){await expect(page.getByRole("button",{name:"Open editor for "+filename})).toHaveCount(0);expect(writes).toBe(0);return;}
  await page.getByRole("button",{name:"Open editor for "+filename}).click();
  if(html){const frame=page.locator("iframe[title=\"monthly_budget.html preview\"]");await expect(frame).toHaveAttribute("sandbox","");}
  await page.getByRole("button",{name:"Edit a copy",exact:true}).click();
  await page.getByRole("textbox",{name:"Edit text copy"}).fill(edited);
  expect(writes).toBe(0);
  await page.getByRole("button",{name:"Save edited copy",exact:true}).click();
  await expect(page.getByText(/Saved a separate copy:/)).toBeVisible();
  expect(writes).toBe(1);
  expect(copies[0].parent_artifact_id).toBe(id);
 });
}

test("native budget workbench edits categories and scenarios, previews atomic save, and restores only its conversation",async({page},testInfo)=>{
 const cid="00000000-0000-4000-8000-000000000951",other="00000000-0000-4000-8000-000000000952",rid="00000000-0000-4000-8000-000000000953";
 const data={version:7,type:"budget_workspace",title:"Monthly budget workspace",currency:"USD",rows:[
   {label:"Salary",kind:"income",planned_minor:150000,scenario_minor:150000},
   {label:"Rent",kind:"expense",planned_minor:70000,scenario_minor:70000},
   {label:"Groceries",kind:"expense",planned_minor:25000,scenario_minor:30000}
 ]};
 const fence=value=>"\x60\x60\x60dz-ui\n"+JSON.stringify(value)+"\n\x60\x60\x60";
 const saved=new Map(),writes=[];let modelCalls=0,foreignReads=0;
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"budget-owner",display_name:"Budget fixture"}}));
 await page.route("**/dz/v2/personal/appearance",r=>r.fulfill({json:{revision:0,preferences:{workspacePreset:"auto"}}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Budget conversation"},{id:other,title:"Other conversation"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],conversation_layouts_enabled:true}}));
 await page.route("**/dz/v2/personal/conversations/*/layout",r=>r.fulfill({json:{revision:0,layout:null,previous_layout:null}}));
 await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence(data)+"\n\n"+fence({...data,title:"Invalid budget",script:"alert(1)"})}]}}));
 await page.route("**/dz/v2/personal/conversations/"+other+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",content:"Other conversation only."}]}}));
 await page.route("**/dz/v2/personal/conversations/*/widgets/**",r=>{
   const url=new URL(r.request().url()),parts=url.pathname.split("/");
   if(!url.pathname.includes(cid)){foreignReads++;return r.fulfill({status:404,json:{detail:"Not found"}});}
   expect(r.request().method()).toBe("GET");
   return r.fulfill({json:saved.get(parts.at(-2))||{revision:0,values:null}});
 });
 await page.route("**/dz/v2/personal/conversations/"+cid+"/workspace-values/batch",r=>{
   const body=r.request().postDataJSON(),datasets=body.datasets;
   expect(datasets).toHaveLength(4);expect(datasets.map(d=>d.path)).toEqual(["0.0","0.1","0.2","0.3"]);
   for(const d of datasets){expect(d.request_id).toBe(rid);expect(d.values).toHaveLength(16);expect(d.expected_revision).toBe((saved.get(d.path)||{revision:0}).revision);expect(createHash("sha256").update(d.schema_json).digest("hex")).toBe(d.digest);}
   expect(datasets.map(d=>d.value_kind)).toEqual(["text","text","numeric","numeric"]);
   writes.push(datasets);
   const receipts=datasets.map(d=>{const prior=saved.get(d.path)||{revision:0,values:null};const next={revision:JSON.stringify(prior.values)===JSON.stringify(d.values)?prior.revision:prior.revision+1,values:d.values};saved.set(d.path,next);return {request_id:d.request_id,path:d.path,digest:d.digest,...next};});
   return r.fulfill({json:{datasets:receipts}});
 });
 await page.route("**/dz/v2/personal/chat",r=>{modelCalls++;return r.fulfill({status:500,json:{detail:"No model should be called"}});});
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.goto("/app");
 const widget=page.getByRole("region",{name:data.title,exact:true});
 await expect(widget.getByLabel("Planned balance")).toHaveText("$550.00");
 await expect(widget.getByLabel("Scenario balance")).toHaveText("$500.00");
 await expect(page.getByRole("region",{name:"Invalid budget",exact:true})).toHaveCount(0);
 await widget.getByLabel("Plan amount 3").fill("300");
 await expect(widget.getByLabel("Planned balance")).toHaveText("$500.00");
 await widget.getByRole("button",{name:"+ Add expense"}).click();
 await widget.getByRole("textbox",{name:"Category 4",exact:true}).fill("Internet");
 await widget.getByLabel("Plan amount 4").fill("50");
 await widget.getByLabel("Scenario amount 4").fill("60");
 await expect(widget.getByLabel("Planned balance")).toHaveText("$450.00");
 await expect(widget.getByLabel("Scenario balance")).toHaveText("$440.00");
 await expect(widget.getByLabel("Internet scenario expense")).toHaveAttribute("value","6000");
 await widget.getByRole("button",{name:"+ Add income"}).click();
 await widget.getByRole("button",{name:"Remove category 5"}).click();
 await expect(widget.getByRole("textbox",{name:"Category 5",exact:true})).toHaveCount(0);
 await widget.getByLabel("Plan amount 4").fill("");
 await expect(widget.getByLabel("Planned balance")).toHaveText("Unavailable");
 await expect(widget.getByRole("button",{name:"Review budget save"})).toBeDisabled();
 await widget.getByLabel("Plan amount 4").fill("50");
 await widget.getByRole("button",{name:"Review budget save"}).click();
 await expect(widget.getByText(/Save exactly these 4 rows/)).toBeVisible();
 expect(writes).toHaveLength(0);
 await widget.getByRole("button",{name:"Confirm budget save"}).click();
 await expect(widget.getByText(/Saved to this conversation · confirmed revisions/)).toBeVisible();
 expect(writes).toHaveLength(1);
 expect(writes[0][0].values.slice(0,5)).toEqual(["Salary","Rent","Groceries","Internet",""]);
 expect(writes[0][2].values.slice(0,4)).toEqual(["1500","700","300","50"]);
 await widget.getByLabel("Plan amount 4").fill("60");
 await widget.getByRole("button",{name:"Review budget save"}).click();
 await widget.getByRole("button",{name:"Confirm budget save"}).click();
 await expect(widget.getByText(/confirmed revisions 1 \/ 1 \/ 2 \/ 1/)).toBeVisible();
 expect(writes).toHaveLength(2);expect(writes[1]).toHaveLength(4);
 await page.setViewportSize({width:390,height:844});
 await expect(widget.getByLabel("Planned balance")).toHaveText("$440.00");
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
 await widget.screenshot({path:testInfo.outputPath("budget-workspace-mobile.png"),animations:"disabled"});
 await page.setViewportSize({width:1365,height:850});
 await page.locator("#sidebar").getByRole("button",{name:"Other conversation",exact:true}).click();
 await expect(page.getByText("Other conversation only.",{exact:true})).toBeVisible();
 await expect(widget).toHaveCount(0);
 await page.locator("#sidebar").getByRole("button",{name:"Budget conversation",exact:true}).click();
 await expect(widget.getByLabel("Plan amount 4")).toHaveValue("60");
 await page.reload();
 await expect(widget.getByLabel("Plan amount 4")).toHaveValue("60");
 await expect(widget.getByLabel("Scenario balance")).toHaveText("$440.00");
 await widget.getByRole("button",{name:"Open in workspace",exact:true}).click();
 const work=page.locator(".dz-application-pane[aria-label=\"Monthly budget workspace\"]");
 const inline=page.locator(".v4-generated-ui[aria-label=\"Monthly budget workspace\"]").filter({has:page.getByRole("button",{name:"Open in workspace",exact:true})});
 await expect(work.getByLabel("Plan amount 4",{exact:true})).toHaveValue("60");
 await work.getByLabel("Plan amount 4",{exact:true}).fill("65");
 await expect(inline.getByLabel("Plan amount 4",{exact:true})).toHaveValue("65");
 expect(foreignReads).toBe(0);expect(modelCalls).toBe(0);expect(writes).toHaveLength(2);
});

test("history locator opens exact owned chat outside recent list, never another owner's chat",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000071",recent="00000000-0000-4000-8000-000000000072",mid="00000000-0000-4000-8000-000000000073";
 const foreign="00000000-0000-4000-8000-000000000074",calls=[];
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"fixture",display_name:"Ada"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:recent,title:"Recent chat"}]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/conversations/*/locator",r=>{
  const path=new URL(r.request().url()).pathname;
  return path.includes(cid)?r.fulfill({json:{id:cid,title:"Planetary gearbox",updated_at:"2026-12-20T10:00:00Z"}}):r.fulfill({status:404,json:{detail:"Conversation not found"}});
 });
 await page.route("**/dz/v2/personal/conversations/*/messages",r=>{
  const path=new URL(r.request().url()).pathname;calls.push(path);
  return r.fulfill({json:{messages:[{role:"user",content:"Planetary gearbox exact source",message_id:mid},{role:"assistant",content:"Verified existing answer"}]}});
 });
 await page.addInitScript(()=>{Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:async value=>{window.__copiedChatLink=value;}}});});
 await page.goto("/app?conversation="+cid+"&message="+mid);
 await expect(page.locator('[data-history-match="true"]')).toContainText("Planetary gearbox exact source");
 expect(calls).toEqual(["/dz/v2/personal/conversations/"+cid+"/messages"]);
 const copy=page.getByRole("button",{name:"Copy chat link",exact:true});
 await expect(copy).toBeVisible();await copy.click();
 await expect(copy.getByRole("status")).toHaveText("Chat link copied");
 const copied=await page.evaluate(()=>window.__copiedChatLink);
 expect(new URL(copied).pathname).toBe("/app");expect(new URL(copied).search).toBe("?conversation="+cid);
 await page.goto(copied);await expect(page.getByText("Planetary gearbox exact source")).toBeVisible();
 await page.setViewportSize({width:390,height:844});await expect(copy).toBeVisible();
 await page.goto("/app?conversation="+foreign+"&message="+mid);
 await expect(page.getByText("This conversation is not available to your current account. Search your chats again.").first()).toBeVisible();
 await expect(copy).toHaveCount(0);
 expect(calls).not.toContain("/dz/v2/personal/conversations/"+foreign+"/messages");
});

test("native chat project deletion review requires exact current impact and explicit confirmation",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000071",project="00000000-0000-4000-8000-000000000081";
 const preview={id:project,name:"TEST_3",preview_digest:"a".repeat(64),can_delete:true,detached_membership_count:2,preserved_conversation_count:2,removed_layout:false,removed_plan:true,dependent_projects:[]};
 let deletes=[];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true,request_ledger_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada",id:"fixture-owner"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[],project_deletion_preview_enabled:true}}));
 await page.route("**/dz/v2/personal/projects/"+project+"/deletion-preview",r=>r.fulfill({json:preview}));
 await page.route("**/dz/v2/personal/projects/"+project,r=>{expect(r.request().method()).toBe("DELETE");deletes.push(r.request().postDataJSON());return r.fulfill({json:{...preview,deleted:true,conversations_preserved:true}});});
 await page.route("**/dz/v2/personal/chat",r=>{
   const b=r.request().postDataJSON();expect(b.message).toBe("delete project test three");
   return r.fulfill({json:{request_id:b.request_id,conversation_id:cid,dispatch:"dragonzpyder_first_party",status:"completed",message:"Review deletion; nothing was deleted.",platform_receipts:[{capability:"personal.projects.deletion_preview",request_id:b.request_id,status:"review_available",effect_certainty:"not_applicable",project:{id:project,name:"TEST_3"}}]}});
 });
 await page.goto("/app");await expect(page.locator("#message-input")).toBeEditable();
 await page.locator("#message-input").fill("delete project test three");await page.locator("#composer").evaluate(f=>f.requestSubmit());
 const review=page.getByRole("region",{name:"Delete project review"});
 await expect(review.getByText("Review deletion: TEST_3")).toBeVisible();
 await expect(review.getByText(/Scheduled tasks and triggers are not cancelled/)).toBeVisible();
 expect(deletes).toHaveLength(0);
 await review.getByRole("button",{name:"Confirm delete folder"}).click();
 await expect(page.getByText("Folder deleted. 2 conversations kept.")).toBeVisible();
 expect(deletes).toEqual([{confirm:true,expected_digest:preview.preview_digest}]);
});

test("review file and connected-account lifecycle only changes exact explicitly confirmed selection",async({page})=>{
 const cid="00000000-0000-4000-8000-000000000071",file="00000000-0000-4000-8000-000000000081",another="00000000-0000-4000-8000-000000000082",digest="a".repeat(64),alias="c"+"a".repeat(30),other="c"+"b".repeat(30);
 const usage={files:2,bytes:2048,file_limit:100,byte_limit:1048576};
 let writes=[];
 await page.context().addCookies([{name:"__Host-dz_csrf",value:"test-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
 await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
 await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{native_chat_enabled:true,request_ledger_enabled:true,artifacts_enabled:true}}));
 await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
 await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Ada",id:"fixture-owner"}}));
 await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
 await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
 await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[]}}));
 await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
 await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
 await page.route("**/dz/v2/personal/files/*?*",r=>{const u=new URL(r.request().url()); expect(r.request().method()).toBe("DELETE");expect(u.pathname.endsWith(file)).toBe(true);expect(u.searchParams.get("confirm")).toBe("true");expect(u.searchParams.get("expected_sha256")).toBe(digest);writes.push(file);return r.fulfill({json:{deleted:file,integrity_verified:true,usage:{...usage,files:1,bytes:1024}}});});
 await page.route("**/dz/internal/mcp/connections/*?*",r=>{const u=new URL(r.request().url());expect(r.request().method()).toBe("DELETE");expect(u.pathname.endsWith(alias)).toBe(true);expect(u.searchParams.get("expected_digest")).toBe(digest);writes.push(alias);return r.fulfill({json:{disconnected:true}});});
 await page.route("**/dz/v2/personal/chat",r=>{
  const b=r.request().postDataJSON(), cleanup=b.message.includes("files");
  const receipt=cleanup?{capability:"personal.files.cleanup_review",files:[{id:file,filename:"old file.txt",size:1024,sha256:digest,direction:"upload"},{id:another,filename:"keep.txt",size:1024,sha256:digest,direction:"upload"}],usage,more_available:false}:{capability:"personal.connections.review",action:"disconnect",provider:"googlepeople",accounts:[{connection_id:alias,provider_id:"googlepeople",label:"Home",status:"active",scopes:["contacts.read"],review_digest:digest},{connection_id:other,provider_id:"googlepeople",label:"Work",status:"active",scopes:["contacts.read"],review_digest:digest}]};
  return r.fulfill({json:{request_id:b.request_id,conversation_id:cid,dispatch:"dragonzpyder_first_party",status:"completed",message:"Nothing changed. Review exact selection.",platform_receipts:[{request_id:b.request_id,status:"review_available",effect_certainty:"not_applicable",...receipt}]}});
 });
 await page.goto("/app");await expect(page.locator("#message-input")).toBeEditable();
 await page.locator("#message-input").fill("can you clear the unwanted files please?");await page.locator("#composer").evaluate(f=>f.requestSubmit());
 const review=page.getByRole("region",{name:"Review Library cleanup"});
 await expect(review.getByText(/2 of 100 files/)).toBeVisible();
 await expect(review.getByRole("button",{name:"Review selected files"})).toBeDisabled();
 await review.getByRole("checkbox",{name:/old file.txt/}).check(); await review.getByRole("button",{name:"Review selected files"}).click();expect(writes).toHaveLength(0);
 await review.getByRole("button",{name:"Confirm selected file deletion"}).click();
 await expect(review.getByText("1 selected files deleted and verified.")).toBeVisible();expect(writes).toEqual([file]);
 await page.locator("#message-input").fill("Please disconnect my Google Contacts");await page.locator("#composer").evaluate(f=>f.requestSubmit());
 const cr=page.getByRole("region",{name:"Review account disconnection"});
 await expect(cr.getByText("Home (aaaaaa)")).toBeVisible();
 await cr.getByRole("radio",{name:/Home/}).check();await cr.getByRole("button",{name:"Review disconnection"}).click();expect(writes).toEqual([file]);
 await cr.getByRole("button",{name:"Confirm disconnect"}).click();
 await expect(cr.getByText(/Local connection revoked and verified/)).toBeVisible();expect(writes).toEqual([file,alias]);
});

for(const preset of ["developer","developer_light"]){
 test(`developer appearance recipe ${preset}: real preview before explicit revision-checked Save`,async({page})=>{
  const cid="00000000-0000-4000-8000-000000000231",rid="00000000-0000-4000-8000-000000000232";
  const dark=preset==="developer",theme=dark?"dark":"light",initial=dark?"light":"dark",accent=dark?"#59d8c6":"#08766b",ambient=dark?"#173e45":"#add9d2";
  const fence=d=>["\x60\x60\x60dz-ui",JSON.stringify(d),"\x60\x60\x60"].join("\n");
  let snapshot={revision:3,preferences:{theme:initial,accent:"#ed7a3c",ambient:null,font:"system",fontScale:100,density:"comfortable",glow:100,cornerRadius:24,glassBlur:12,navPosition:"top",locale:"ne",adaptiveSuggestions:false,adaptiveLearning:false,adaptiveTaskDiscovery:false,workspacePreset:"chat"}},writes=[];
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"test",secure:true,sameSite:"Lax",url:"https://127.0.0.1:5189"}]);
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{request_ledger_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"appearance-preset-owner",display_name:"Appearance fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:"Developer aesthetic"}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"assistant",widget_request_id:rid,content:fence({version:7,type:"appearance_editor",title:"Appearance preview",preset})}]}}));
  await page.route("**/dz/v2/personal/appearance",r=>{if(r.request().method()==="PATCH"){const b=r.request().postDataJSON();writes.push(b);expect(b.expected_revision).toBe(snapshot.revision);snapshot={revision:snapshot.revision+1,preferences:{...snapshot.preferences,...b.patch}};}return r.fulfill({json:snapshot});});
  await page.goto("/app");
  const widget=page.getByRole("region",{name:"Appearance preview",exact:true}).first(), sample=widget.locator(".dz-appearance-sample");
  await expect(widget.getByText("Developer workbench preview",{exact:true})).toBeVisible();
  await expect(sample).toHaveAttribute("data-preview-theme",theme);
  await expect(sample).toHaveCSS("--sample-accent",accent);
  await expect(sample).toHaveCSS("--sample-ambient",ambient);
  await expect(widget.getByRole("combobox",{name:"Typography",exact:true})).toHaveValue("google_jetbrainsmono");
  await expect(widget.getByRole("combobox",{name:"Density",exact:true})).toHaveValue("compact");
  await expect(widget.getByRole("slider",{name:/Font size/})).toHaveValue("115");
  const contrast=await sample.evaluate(el=>{
   const rgb=rgba=>rgba.match(/\d+/g).slice(0,3).map(Number),lum=a=>a.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((acc,v,i)=>acc+v*[.2126,.7152,.0722][i],0);
   const style=getComputedStyle(el),bg=lum(rgb(style.backgroundColor)),fg=lum(rgb(style.color)),hex=style.getPropertyValue("--sample-accent").trim(),icon=lum([1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)));
   const ratio=(a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05);return {text:ratio(fg,bg),accent:ratio(icon,bg)};
  });
  expect(contrast.text).toBeGreaterThan(4.5);expect(contrast.accent).toBeGreaterThan(4.5);
  expect(writes).toHaveLength(0);
  await expect(page.locator("html")).toHaveAttribute("data-workspace-theme",initial);
  await expect(page.locator("html")).toHaveAttribute("data-v4-font","system");
  await expect.poll(()=>page.locator("html").evaluate(el=>el.style.getPropertyValue("--v4-pref-accent"))).toBe("#ed7a3c");
  await widget.getByRole("button",{name:"Save appearance"}).click();
  await expect.poll(()=>writes.length).toBe(1);
  expect(writes[0]).toEqual({expected_revision:3,patch:{theme,accent,ambient,font:"google_jetbrainsmono",fontScale:115,density:"compact",glow:22,cornerRadius:12,glassBlur:0}});
  await expect(page.locator("html")).toHaveAttribute("data-workspace-theme",theme);
  await expect(page.locator("html")).toHaveAttribute("data-v4-font","google_jetbrainsmono");
  expect(snapshot.preferences.locale).toBe("ne");expect(snapshot.preferences.navPosition).toBe("top");expect(snapshot.preferences.workspacePreset).toBe("chat");expect(snapshot.preferences.adaptiveLearning).toBe(false);
 });
}


for(const preflightBlocked of [true,false]){
 test("native voice daily admission is explicit without retry: "+(preflightBlocked?"preflight":"race"),async({page})=>{
  await page.context().addCookies([{name:"__Host-dz_csrf",value:"native-voice-csrf",url:"https://127.0.0.1:5189",secure:true,sameSite:"Lax"}]);
  await page.addInitScript(()=>{
    window.__voiceAdmissionFixture={mic:0,stopped:0};
    const track={enabled:true,stop(){window.__voiceAdmissionFixture.stopped++;}};
    Object.defineProperty(navigator,"mediaDevices",{configurable:true,value:{getUserMedia:async()=>{
      window.__voiceAdmissionFixture.mic++;
      return {getTracks:()=>[track],getAudioTracks:()=>[track]};
    }}});
    Object.defineProperty(window,"AudioContext",{configurable:true,value:class {}});
    Object.defineProperty(window,"AudioWorkletNode",{configurable:true,value:class {}});
  });
  let starts=0,availability=0,ends=0;const denied={available:false,code:"voice_owner_daily_limit",outcome:"not_submitted",retry_after_seconds:3600};
  await page.route("**/dz/status",r=>r.fulfill({json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{openrouter_voice_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true,voice_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{display_name:"Test User"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/voice/availability",r=>{availability++;return r.fulfill({json:preflightBlocked?denied:{available:true,code:"voice_admission_available"}})});
  await page.route("**/dz/v2/personal/voice/sessions",r=>{starts++;return r.fulfill({status:429,headers:{"Retry-After":"3600"},json:{detail:denied}})});
  await page.route("**/dz/v2/personal/voice/sessions/*/end",r=>{ends++;return r.fulfill({status:404})});
  await page.goto("/app");
  await page.locator("#companion-open").click();
  const panel=page.getByRole("dialog",{name:"Live companion"});
  await expect(panel.getByRole("alert")).toContainText("Your daily voice-session limit is reached.");
  await expect(panel.getByRole("alert")).toContainText("Try again after");
  await expect(panel.getByRole("alert")).toContainText("You can keep using text chat.");
  await expect(panel.getByRole("button",{name:"Back to chat"})).toBeVisible();
  expect(availability).toBe(1);expect(starts).toBe(preflightBlocked?0:1);expect(ends).toBe(0);
  const fixture=await page.evaluate(()=>window.__voiceAdmissionFixture);
  expect(fixture.mic).toBe(preflightBlocked?0:1);
  expect(fixture.stopped).toBe(preflightBlocked?0:1);
  await panel.getByRole("button",{name:"Back to chat"}).click();
  await expect(panel).toBeHidden();
 });
}
