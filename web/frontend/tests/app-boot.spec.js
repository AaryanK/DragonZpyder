import {test,expect} from "@playwright/test";

test.describe.configure({timeout:60_000});

const cid="00000000-0000-4000-8000-000000000701";
const goal="00000000-0000-4000-8000-000000000702";
const fixtureTitle="Example workspace conversation";
const fixtureWorkflow="Review a sample report";
async function mockBoot(page,{theme="dark",holdAppearance=false,appearanceUnavailable=false,authUnavailable=false}={}){
  let release,appearanceReads=0;
  const gate=holdAppearance?new Promise(resolve=>{release=resolve;}):Promise.resolve();
  await page.route("**/api/**",r=>r.fulfill({status:410,json:{detail:"Legacy unavailable"}}));
  await page.route("**/dz/**",r=>r.fulfill({json:{}}));
  await page.route("**/dz/status",r=>r.fulfill(authUnavailable?{status:503,json:{detail:"Fixture runtime unavailable"}}:{json:{web_cutover_enabled:true}}));
  await page.route("**/dz/v2/personal/status",r=>r.fulfill({json:{durable_workflows_enabled:true}}));
  await page.route("**/dz/v2/personal/session",r=>r.fulfill({json:{authenticated:true,native_chat_enabled:true}}));
  await page.route("**/dz/identity/v1/me",r=>r.fulfill({json:{id:"boot-fixture-owner",display_name:"Boot fixture"}}));
  await page.route("**/dz/v2/personal/conversations",r=>r.fulfill({json:{conversations:[{id:cid,title:fixtureTitle}]}}));
  await page.route("**/dz/v2/personal/archive/conversations?*",r=>r.fulfill({json:{conversations:[],next_offset:null}}));
  await page.route("**/dz/v2/personal/conversations/"+cid+"/messages",r=>r.fulfill({json:{messages:[{role:"user",content:"Fixture question"},{role:"assistant",content:"Restored fixture conversation"}]}}));
  await page.route("**/dz/v2/personal/projects",r=>r.fulfill({json:{projects:[]}}));
  await page.route("**/dz/v2/personal/goals",r=>r.fulfill({json:{goals:[]}}));
  await page.route("**/dz/v2/personal/workflows",r=>r.fulfill({json:{workflows:[{goal_id:goal,objective:fixtureWorkflow,state:"completed",completed_phases:1,total_phases:1,updated_at:"2026-12-20T10:00:00Z"}]}}));
  await page.route("**/dz/v2/personal/appearance",async r=>{
    expect(r.request().method()).toBe("GET");appearanceReads++;
    await gate;
    return r.fulfill(appearanceUnavailable?{status:503,json:{detail:"Unavailable"}}:{json:{revision:1,preferences:{theme,font:"system",accent:"#14804a"}}});
  });
  return {release:()=>release?.(),get reads(){return appearanceReads;}};
}

// Sample actual rendering frames before and after hydration. DOM presence
// alone is not visibility: the accessible anonymous SSR document is retained.
async function recordFrames(page){
  await page.addInitScript(()=>{
    const frames=window.__dzBootTestFrames=[];
    let previous="";
    function sample(){
      const shell=document.getElementById("app-shell"),boot=document.getElementById("dz-app-boot");
      if(shell&&frames.length<200){
        const visible=getComputedStyle(shell).visibility==="visible"&&shell.getClientRects().length>0;
        const showing=boot&&getComputedStyle(boot).display!=="none";
        const welcome=shell.querySelector(".empty-state");
        const frame={visible,showing,v4:shell.classList.contains("dz-luminous-v4"),theme:document.documentElement.dataset.workspaceTheme,
          welcome:!!(visible&&welcome&&!welcome.hidden&&getComputedStyle(welcome).display!=="none")};
        const key=JSON.stringify(frame);
        if(key!==previous){frames.push(frame);previous=key;}
      }
      if(frames.length<200)requestAnimationFrame(sample);
    }
    requestAnimationFrame(sample);
  });
}
async function expectScaffold(page,theme){
  await expect(page.locator("#dz-app-boot")).toBeVisible();
  await expect(page.locator("#dz-app-boot-status")).toHaveText(/(?:Still opening|Opening) your workspace[.…]/);
  if((await page.locator("#dz-app-boot-status").textContent()).startsWith("Still"))await expect(page.getByRole("button",{name:"Show available workspace"})).toBeVisible();
  await expect(page.locator("#root")).toBeHidden();
  await expect(page.locator("#root")).toHaveAttribute("inert","");
  await expect(page.locator("#app-shell")).toHaveClass(/dz-luminous-v4/);
  await expect(page.locator(".sidebar-navigation")).toHaveCount(0);
  await expect(page.locator("html")).toHaveAttribute("data-dz-boot-theme",theme);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
}
async function expectNoLegacyFrames(page,theme){
  // Wait for at least one real rendered workspace frame after the handoff.
  await expect.poll(()=>page.evaluate(()=>window.__dzBootTestFrames.some(f=>f.visible))).toBe(true);
  const frames=await page.evaluate(()=>window.__dzBootTestFrames);
  expect(frames.some(f=>f.showing&&!f.visible)).toBe(true);
  expect(frames.filter(f=>!f.v4)).toEqual([]); // even hidden DOM is canonical V4
  expect(frames.filter(f=>f.visible&&(f.theme!==theme||f.welcome))).toEqual([]);
}
for(const [theme,viewport] of [["dark",{width:1365,height:850}],["light",{width:390,height:844}]]){
  test("boot scaffold prevents legacy shell and theme flash, then restores Activity on reload: "+theme,async({page},testInfo)=>{
    await page.setViewportSize(viewport);
    await page.emulateMedia({colorScheme:theme});
    let fixture=await mockBoot(page,{theme,holdAppearance:true});
    await recordFrames(page);
    // Hold the compiled React entry separately, proving the canonical V4
    // prerender/loading state exists before any client bootstrap runs.
    let releaseBundle;
    const bundle=new Promise(resolve=>{releaseBundle=resolve;});
    await page.route("**/assets/main-*.js",async r=>{await bundle;return r.continue();});
    try{
      try{
        await page.goto("/app",{waitUntil:"commit"});
        await expectScaffold(page,theme);
        expect(fixture.reads).toBe(0);
        await page.screenshot({path:testInfo.outputPath("prerender-"+theme+".png")});
      }finally{releaseBundle();}
      await expect.poll(()=>fixture.reads,{timeout:20000}).toBe(1);
      await expectScaffold(page,theme);
      await page.screenshot({path:testInfo.outputPath("pending-"+theme+".png")});
    }finally{fixture.release();}
    await page.unroute("**/assets/main-*.js");
    await expect(page.locator("#dz-app-boot")).toBeHidden();
    await expect(page.locator("#root")).not.toHaveAttribute("inert","");
    await expect(page.getByText("Restored fixture conversation",{exact:true})).toBeVisible();
    await expect(page.locator("#app-shell")).toHaveClass(/dz-luminous-v4/);
    await expect(page.locator("html")).toHaveAttribute("data-workspace-theme",theme);
    await expectNoLegacyFrames(page,theme);
    const advanced=page.locator(".v4-more-tools");
    if(await advanced.getAttribute("aria-expanded")!=="true")await advanced.click();
    await page.getByRole("button",{name:"Activity",exact:true}).click();
    await expect(page.getByText(fixtureWorkflow,{exact:true})).toBeVisible();
    await expect(page).toHaveURL(/\/app\?panel=activity$/);
    // A changed OS preference must not reintroduce the opposite theme into
    // this tab's scaffold. The authoritative account read still follows.
    await page.emulateMedia({colorScheme:theme==="dark"?"light":"dark"});
    await page.unroute("**/dz/v2/personal/appearance");
    fixture=await mockBoot(page,{theme,holdAppearance:true});
    try{
      await page.reload();
      await expect.poll(()=>fixture.reads,{timeout:20000}).toBe(1);
      await expectScaffold(page,theme);
    }finally{fixture.release();}
    await expect(page.locator("#dz-app-boot")).toBeHidden();
    await expect(page.getByRole("heading",{name:"Activity",exact:true})).toBeVisible();
    await expect(page.getByText(fixtureWorkflow,{exact:true})).toBeVisible();
    await expectNoLegacyFrames(page,theme);
    await page.getByRole("button",{name:"Chat",exact:true}).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByText("Restored fixture conversation",{exact:true})).toBeVisible();
    await page.screenshot({path:testInfo.outputPath("ready-"+theme+".png")});
  });
}

test("new tab honors only an allowlisted panel after native session, without a prior account snapshot",async({page,context})=>{
  await mockBoot(page,{theme:"dark"});
  await page.goto("/app?panel=activity");
  await expect(page.getByRole("heading",{name:"Activity",exact:true})).toBeVisible();
  const fresh=await context.newPage();
  try{
    await fresh.bringToFront();
    await fresh.emulateMedia({colorScheme:"light"});
    const fixture=await mockBoot(fresh,{theme:"dark",holdAppearance:true});
    await recordFrames(fresh);
    try{
      await fresh.goto("/app?panel=activity");
      await expect.poll(()=>fixture.reads,{timeout:20000}).toBe(1);
      await expectScaffold(fresh,"light"); // no account hint in a newly created tab
    }finally{fixture.release();}
    await expect(fresh.getByRole("heading",{name:"Activity",exact:true})).toBeVisible();
    await expectNoLegacyFrames(fresh,"dark");
    expect(await fresh.evaluate(()=>Object.keys(localStorage).filter(k=>k.includes("appearance")||k.includes("boot-theme")))).toEqual([]);
    await fresh.goto("/app?panel=activity&panel=memory");
    await expect(fresh.getByText("Restored fixture conversation",{exact:true})).toBeVisible();
    await expect(fresh.getByRole("region",{name:"Product workspace"})).toHaveCount(0);
  }finally{await fresh.close();}
});

test("appearance failure releases the native workspace without changing local preferences",async({page})=>{
  await mockBoot(page,{appearanceUnavailable:true});
  await page.goto("/app");
  await expect(page.locator("#dz-app-boot")).toBeHidden();
  await expect(page.getByText("Restored fixture conversation",{exact:true})).toBeVisible();
  expect(await page.evaluate(()=>localStorage.getItem("dragonzpyder:workspace-theme"))).toBeNull();
});

test("routing failure releases the accessible session recovery UI",async({page})=>{
  await mockBoot(page,{authUnavailable:true});
  await page.goto("/app?panel=activity");
  await expect(page.locator("#dz-app-boot")).toBeHidden();
  await expect(page.getByRole("dialog",{name:"Unable to connect"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Try again"})).toBeFocused();
  await expect(page.getByRole("region",{name:"Product workspace"})).toHaveCount(0);
});

test("explicit V3 rollback and no-JS prerender remain available",async({page,browser})=>{
  await mockBoot(page);
  await page.goto("/app?ui=v3&panel=activity");
  await expect(page.locator("#dz-app-boot")).toBeHidden();
  await expect(page.locator("#app-shell")).not.toHaveClass(/dz-luminous-v4/);
  await expect(page.getByText("Restored fixture conversation",{exact:true})).toBeVisible();
  const context=await browser.newContext({javaScriptEnabled:false});
  try{
    const fallback=await context.newPage();
    // Use the canonical user entry; the prerender remains usable with JS off.
    await fallback.goto(new URL("/app",page.url()).href);
    await expect(fallback.locator("#dz-app-boot")).toBeHidden();
    await expect(fallback.locator("#sidebar")).toBeVisible();
    await expect(fallback.locator("#app-shell")).toHaveClass(/dz-luminous-v4/);
    await expect(fallback.getByRole("navigation",{name:"Main navigation"}).getByRole("link",{name:"Settings",exact:true})).toBeVisible();
  }finally{await context.close();}
});
