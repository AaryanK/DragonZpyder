import { test, expect } from "@playwright/test";

const id="8e92dec4-2b70-4dc1-b7d3-c7bfce57aba8";
const record={request_id:id,conversation_id:"11111111-1111-4111-8111-111111111111",status:"completed",execution_status:"incomplete",created_at:"2026-12-13T10:00:00Z",updated_at:"2026-12-13T10:01:00Z"};
const available=rows=>({state:"available",rows,truncated:false});
async function mockAdmin(page){
  await page.route("**/admin/api/operations?**",route=>route.fulfill({json:{retrieved_at:"2026-12-13T10:01:00Z",checks:[]}}));
  await page.route("**/admin/api/evidence?**",route=>{
    const params=new URL(route.request().url()).searchParams,view=params.get("view"),request_id=params.get("request_id");
    const sources=view==="request"?{requests:available([record]),tool_events:available([{sequence:1,tool:"computer_python",status:"failed"}]),browser_delivery:available([]),failure_diagnostic:available([{failure_code:"computer_operation_unconfirmed"}]),workflows:available([]),callback_receipts:available([{source:"chat"}])}:view==="recent"?{requests:available([record])}:{};
    return route.fulfill({json:{view,request_id,observed_at:"2026-12-13T10:01:00Z",sources,note:"Recorded data only.",inference:view==="request"?{recorded_calls:0,observations:[]}:undefined}});
  });
}
test("admin home exposes the key operator tasks and every existing evidence view",async({page})=>{
  await mockAdmin(page);
  await page.goto("/admin.html");
  await expect(page.getByRole("heading",{name:"What do you want to do?"})).toBeVisible();
  const nav=page.getByRole("navigation",{name:"Admin navigation"});
  for(const label of ["Find a request","What went wrong?","Live activity","Warnings","Inspect a request by ID","Tool performance","Did the response arrive?","Missing diagnostic data","Scheduled work & automations","Background workers","Files, computers, media & voice","Capability checks","Engagement & retention","Budgets & cost records","Compare invoices","Database inventory"]){
    await expect(nav.getByRole("button",{name:label,exact:true})).toHaveCount(1);
  }
  await page.getByRole("button",{name:/Find a conversation request/}).click();
  await expect(page).toHaveURL(/#evidence\/recent$/);
  await page.getByRole("button",{name:"Inspect →",exact:true}).click();
  await expect(page).toHaveURL(new RegExp("#evidence/request/"+id+"$"));
  await expect(page.getByRole("heading",{name:"Request at a glance"})).toBeVisible();
  await expect(page.getByText("Not confirmed",{exact:true})).toBeVisible();
  await expect(page.getByText("computer_operation_unconfirmed",{exact:true})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Execution summaries"})).toBeHidden();
  await page.getByText("Detailed execution records and technical diagnostics",{exact:true}).click();
  await expect(page.getByRole("heading",{name:"Execution summaries"})).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading",{name:"Find a request",exact:true})).toBeVisible();
});
test("legacy evidence bookmark, request search, and direct request links work",async({page})=>{
  await mockAdmin(page);
  await page.goto("/admin.html#evidence");
  await expect(page.getByRole("heading",{name:"Find a request",exact:true})).toBeVisible();
  const search=page.getByRole("searchbox",{name:"Find a page or paste a request ID"});
  await search.fill(id);await search.press("Enter");
  await expect(page.getByRole("heading",{name:"Request at a glance"})).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading",{name:"Request at a glance"})).toBeVisible();
  await page.getByRole("navigation",{name:"Admin navigation"}).getByRole("button",{name:"Inspect a request by ID",exact:true}).click();
  await expect(page.getByText("Paste a request ID below, or browse recent requests if you do not know it.")).toBeVisible();
  await expect(page.getByRole("heading",{name:"Request at a glance"})).toHaveCount(0);
});
test("mobile admin home has no page-wide horizontal overflow",async({page})=>{
  await mockAdmin(page);
  await page.setViewportSize({width:390,height:844});
  await page.goto("/admin.html");
  await expect(page.getByRole("heading",{name:"What do you want to do?"})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
});
