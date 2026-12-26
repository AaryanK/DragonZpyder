import { test, expect } from "@playwright/test";

const id="22222222-2222-4222-8222-222222222222";
const record={request_id:id,conversation_id:"11111111-1111-4111-8111-111111111111",status:"completed",execution_status:"incomplete",created_at:"2026-12-13T10:00:00Z",updated_at:"2026-12-13T10:01:00Z"};
const available=rows=>({state:"available",rows,truncated:false});
async function mockAdmin(page){
  await page.route("**/admin/api/operations?**",route=>route.fulfill({json:{retrieved_at:"2026-12-13T10:01:00Z",checks:[]}}));
  await page.route("**/admin/api/evidence?**",route=>{
    const params=new URL(route.request().url()).searchParams,view=params.get("view"),request_id=params.get("request_id");
    const sources=view==="request"?{requests:available([record]),tool_events:available([{sequence:1,tool:"computer_python",status:"failed"}]),browser_delivery:available([]),failure_diagnostic:available([{failure_code:"computer_operation_unconfirmed"}]),workflows:available([]),callback_receipts:available([{source:"chat",termination_reason:"tool_call_limit",callback_observed_input_tokens:1234}]),
      diagnostic_coverage:available([{retained_receipts:1,with_tool_failure_details:1,with_termination_details:1,with_context_attribution:0,with_retry_history:1,with_deployed_revisions:1}]),
      tool_failure_details:available([{reason_code:"rate_limited",http_status:429,effect_certainty:"not_dispatched"}]),
      termination_details:available([{reason_code:"context_limit",configured:128000}]),
      context_attribution:available([]),
      callback_tool_failures:available([{family:"prepare_mcp_action",outcome:"failed",error_code:"http_auth_denied"}]),
      gateway_context_sizes:available([{model_call_id:"33333333-3333-4333-8333-333333333333",normalized_request_bytes:4321,provider_input_tokens:321,measurement:"gateway_normalized_json",deployed_sha:"c".repeat(40)}]),
      retry_history:available([{attempt:2,kind:"reconciliation",effect_certainty:"unconfirmed"}]),
      deployed_revisions:available([{service:"api",commit_sha:"b".repeat(40)}])}:view==="recent"?{requests:available([record])}:{};
    return route.fulfill({json:{view,request_id,observed_at:"2026-12-13T10:01:00Z",sources,note:"Recorded data only.",inference:view==="request"?{recorded_calls:0,observations:[]}:undefined}});
  });
}
test("admin home exposes the key operator tasks and every existing evidence view",async({page})=>{
  await mockAdmin(page);
  await page.goto("/admin.html");
  await expect(page.getByRole("heading",{name:"What do you want to do?"})).toBeVisible();
  const nav=page.getByRole("navigation",{name:"Admin navigation"});
  await expect(nav.getByRole("button",{name:"Inspect a request by ID",exact:true})).toHaveCount(0);
  for(const section of ["Request evidence","Automation and tools","People and costs","Infrastructure"]){
    const toggle=nav.getByRole("button",{name:section,exact:true});
    await expect(toggle).toHaveAttribute("aria-expanded","false");
    await toggle.focus();await page.keyboard.press("Enter");
    await expect(toggle).toHaveAttribute("aria-expanded","true");
  }
  for(const label of ["Find a request","What went wrong?","Live activity","Warnings","Inspect a request by ID","Tool performance","Did the response arrive?","Missing diagnostic data","Scheduled work & automations","Background workers","Files, computers, media & voice","Capability checks","Engagement & retention","Budgets & cost records","Compare invoices","Database inventory"]){
    await expect(nav.getByRole("button",{name:label,exact:true})).toHaveCount(1);
  }
  expect(await nav.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  const start=await nav.getByRole("button",{name:"Home",exact:true}).boundingBox(),frame=await nav.boundingBox();
  expect(start.x+start.width).toBeLessThanOrEqual(frame.x+frame.width+1);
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


test("admin assistant queries the authorized endpoint and opens recorded supporting requests",async({page})=>{
  await mockAdmin(page);
  const questions=[];
  await page.route("**/admin/api/assistant",route=>{
    questions.push(route.request().postDataJSON());
    return route.fulfill({json:{answer:"A recorded tool failed. Its external effect is not confirmed.",status:"completed",admin_reads:2,sources:[{label:"Request evidence",route:"#evidence/request/"+id}]}});
  });
  await page.goto("/admin.html");
  await page.getByRole("button",{name:/Ask the AI to investigate/}).click();
  await page.getByRole("button",{name:"What went wrong in recent requests? →"}).click();
  await expect(page.getByText("A recorded tool failed. Its external effect is not confirmed.",{exact:true})).toBeVisible();
  expect(questions[0]).toEqual({question:"What went wrong in recent requests?",history:[]});
  await page.getByRole("button",{name:"Request evidence ↗"}).click();
  await expect(page.getByRole("heading",{name:"Request at a glance"})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Recorded tool timeline"})).toBeVisible();
  await page.getByRole("button",{name:"Ask the AI about this request →"}).click();
  await expect(page.getByLabel("Your question")).toHaveValue(new RegExp(id));
  await expect(page.getByText("A recorded tool failed. Its external effect is not confirmed.",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Ask DragonZpyder",exact:true}).click();
  await expect.poll(()=>questions.length).toBe(2);
  expect(questions[1].question).toContain(id);
  expect(questions[1].history).toHaveLength(2);
});

test("admin assistant does not retry or present success after an unavailable investigation",async({page})=>{
  await mockAdmin(page);
  let requests=0;
  await page.route("**/admin/api/assistant",route=>{requests++;return route.fulfill({status:503,json:{detail:"Unavailable"}})});
  await page.goto("/admin.html#assistant");
  await page.getByLabel("Your question").fill("Check recent activity");
  await page.getByRole("button",{name:"Ask DragonZpyder",exact:true}).click();
  await expect(page.getByRole("alert")).toContainText("No automatic retry");
  await expect(page.getByLabel("Your question")).toHaveValue("Check recent activity");
  expect(requests).toBe(1);
});


test("founder dashboard presents recorded metrics, unknowns, and navigable MCP inventory",async({page})=>{
 await mockAdmin(page);
 await page.route("**/admin/api/evidence?view=analytics",r=>r.fulfill({json:{view:"analytics",observed_at:"2026-12-13T12:00:00Z",sources:{retained_token_totals:available([{total_tokens:9000,today_tokens:1000,model_calls:24,missing_token_calls:2}]),engagement:available([{active_owners_today:2,active_owners_30_calendar_days:8}]),daily_token_usage:available([{day:"2026-12-13",total_tokens:1000,input_tokens:700,output_tokens:300}]),daily_activity:available([{day:"2026-12-13",active_owners:2}]),attributed_daily_tokens:available([{day:"2026-12-13",average_known_tokens_per_attributed_owner:300}])}}}));
 await page.route("**/admin/api/evidence?view=mcp",r=>r.fulfill({json:{view:"mcp",sources:{reviewed_provider_catalog:available([{provider:"fixture",reviewed_read_tools:"list_items"}]),connection_counts:available([{provider_id:"fixture",connections:3}])}}}));
 await page.goto("/admin.html");
 await expect(page.getByRole("heading",{name:"Platform pulse"})).toHaveCount(0);
 await page.getByText("Platform metrics and trends",{exact:true}).click();
 await expect(page.getByRole("heading",{name:"Platform pulse"})).toBeVisible();
 await expect(page.getByRole("button",{name:/Recorded tokens to date/})).toContainText("9,000");
 await expect(page.getByRole("button",{name:/Active owners today/})).toContainText("2");
 await expect(page.getByText("Sampled HTTP requests, not unique users;",{exact:false})).toBeVisible();
 await page.getByRole("button",{name:"Pause automatic refresh"}).click();
 await expect(page.getByRole("button",{name:"Resume automatic refresh"})).toBeVisible();
 await page.getByRole("navigation",{name:"Admin navigation"}).getByRole("button",{name:"Automation and tools",exact:true}).click();
 await page.getByRole("navigation",{name:"Admin navigation"}).getByRole("button",{name:"MCP integrations",exact:true}).click();
 await expect(page.getByText("list_items",{exact:true})).toBeVisible();
});

test("saved admin investigations can be reopened after page navigation",async({page})=>{
 await mockAdmin(page);
 await page.route("**/admin/api/investigations",r=>r.fulfill({json:{investigations:[{id,question:"What failed?",created_at:"2026-12-13T10:00:00Z",status:"completed"}]}}));
 await page.route("**/admin/api/investigations?id=*",r=>r.fulfill({json:{id,question:"What failed?",created_at:"2026-12-13T10:00:00Z",report:{answer:"Historical finding.",sources:[{label:"Request evidence",route:"#evidence/request/"+id}]}}}));
 await page.goto("/admin.html#investigations");
 await page.getByRole("button",{name:/What failed/}).click();
 await expect(page.getByText("Historical finding.",{exact:true})).toBeVisible();
 await expect(page.getByText(/Historical answer, not refreshed evidence/)).toBeVisible();
 await page.getByRole("button",{name:"Request evidence ↗"}).click();
 await expect(page.getByRole("heading",{name:"Request at a glance"})).toBeVisible();
});

test("execution inspector displays exact safe evidence and missing coverage without guessing",async({page})=>{
 await mockAdmin(page);
 await page.goto("/admin.html#evidence/request/"+id);
 await page.getByText("Technical diagnostic inspector",{exact:true}).click();
 const inspector=page.getByRole("region",{name:"Execution diagnostic inspector"});
 await expect(inspector.getByRole("heading",{name:"Execution diagnostic inspector"})).toBeVisible();
 await expect(inspector.getByText("tool_call_limit",{exact:true})).toBeVisible();
 await expect(inspector.getByText("rate_limited",{exact:true})).toBeVisible();
 await expect(inspector.getByText("http_auth_denied",{exact:true})).toBeVisible();
 const category=inspector.getByLabel("Diagnostic category");
 await category.selectOption("context_attribution");
 await expect(page.getByText(/Receipt coverage: 0 of 1/)).toBeVisible();
 await expect(page.getByText("No detailed evidence was recorded for this category.")).toBeVisible();
 await expect(page.getByRole("heading",{name:"Gateway context sizes by model invocation"})).toBeVisible();
 await expect(inspector.getByText("4321",{exact:true})).toBeVisible();
 await expect(inspector.getByText("gateway_normalized_json",{exact:true})).toBeVisible();
 await category.selectOption("retry_history");
 await expect(inspector.getByText("reconciliation",{exact:true})).toBeVisible();
 await category.selectOption("deployed_revisions");
 await expect(inspector.getByText("b".repeat(40),{exact:true})).toBeVisible();
 await category.selectOption("termination_details");
 await expect(inspector.getByText("context_limit",{exact:true})).toBeVisible();
});


test("error history filters bounded returned records across sources without implying a complete incident count",async({page})=>{
  await mockAdmin(page);
  await page.route("**/admin/api/evidence?view=errors",route=>route.fulfill({json:{view:"errors",observed_at:"2026-12-13T10:01:00Z",sources:{
    recent_http_errors:available([{service:"api",failure_code:"http_auth_denied",deployed_sha:"a".repeat(40)}]),
    recent_callback_failure_groups:available([{family:"invoke_tool",error_code:"http_auth_denied",observed_callbacks:2},{family:"web_fetch",error_code:"transport_timeout",observed_callbacks:1}])
  }}}));
  await page.goto("/admin.html#evidence/errors");
  await page.getByRole("button",{name:"Pause automatic refresh"}).click();
  await expect(page.getByText(/3 matching rows from returned/)).toBeVisible();
  await page.getByLabel("Search returned error records").fill("http_auth_denied");
  await expect(page.getByText(/2 matching rows from returned/)).toBeVisible();
  await page.getByLabel("Error source").selectOption("recent_callback_failure_groups");
  await expect(page.getByText(/1 matching rows from returned/)).toBeVisible();
  await page.getByLabel("Search returned error records").fill("unrecorded_value");
  await expect(page.getByText(/0 matching rows from returned/)).toBeVisible();
  await page.getByRole("button",{name:"Clear error filters"}).click();
  await expect(page.getByText(/3 matching rows from returned/)).toBeVisible();
});

test("operator can drill directly from recurring tool failure counts into matching requests",async({page})=>{
  await mockAdmin(page);
  await page.route("**/admin/api/evidence?view=errors",route=>route.fulfill({json:{view:"errors",sources:{
    recent_callback_failure_groups:available([{family:"prepare_mcp_action",outcome:"failed",error_code:"http_auth_denied",observed_callbacks:3,affected_requests:1,correlated_operations:1,uncorrelated_callbacks:1}])
  }}}));
  await page.route("**/admin/api/evidence?view=error_group&**",route=>{
    const params=new URL(route.request().url()).searchParams;
    expect(params.get("family")).toBe("prepare_mcp_action");
    expect(params.get("outcome")).toBe("failed");
    expect(params.get("code")).toBe("http_auth_denied");
    return route.fulfill({json:{view:"error_group",group:{family:"prepare_mcp_action",outcome:"failed",error_code:"http_auth_denied"},sources:{affected_requests:available([{request_id:id,observed_callbacks:3,correlated_operations:1,uncorrelated_callbacks:1}])}}});
  });
  await page.goto("/admin.html#evidence/errors");
  const action=page.getByRole("button",{name:"Affected requests →"});
  await expect(action).toBeVisible();
  const box=await action.boundingBox();
  expect(box?.height).toBeLessThanOrEqual(64);
  await Promise.all([
    page.waitForResponse(response=>new URL(response.url()).searchParams.get("view")==="error_group"&&response.ok()),
    action.click()
  ]);
  const group=page.getByRole("region",{name:"Affected requests for failure group"});
  await expect(group.getByText("1 matching request records")).toBeVisible();
  await group.getByRole("button",{name:"Inspect →",exact:true}).click();
  await expect(page).toHaveURL(new RegExp("#evidence/request/"+id+"$"));
  await expect(page.getByRole("heading",{name:"Request checkpoint evidence"})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Railway log correlation context"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Copy log correlation context"})).toBeVisible();
});

test("request disposition separates client delivery, approval, and objective completion",async({page})=>{
  await mockAdmin(page);
  await page.route("**/admin/api/evidence?**",route=>{
    const view=new URL(route.request().url()).searchParams.get("view");
    if(view!=="request")return route.fallback();
    return route.fulfill({json:{view,request_id:id,sources:{
      requests:available([{...record,task_state:"awaiting_approval",response_stored:true,response_delivered:true,objective_completed:false}]),
      browser_delivery:available([{client_received_at:"2026-12-13T10:01:00Z"}]),
      operation_issue_summary:available([{correlated_operations:1,observed_failed_operations:0,
        observed_denied_operations:0,observed_approval_operations:1,observed_unconfirmed_operations:0,
        observed_cancelled_operations:0,diagnostic_only_operations:0,unlinked_callback_rows:0,unlinked_boundary_rows:0,
        unlinked_detail_rows:0,raw_issue_callback_rows:1,raw_issue_boundary_rows:0,raw_detail_rows:0}]),
      operation_issues:available([{operation_id:"a".repeat(32),outcome:"approval_required",callback_rows:1,boundary_rows:0,detail_rows:0}]),
      failure_diagnostic:available([]),tool_events:available([])
    },inference:{recorded_calls:0,observations:[]}}});
  });
  await page.goto("/admin.html#evidence/request/"+id);
  await expect(page.getByText("Awaiting approval",{exact:true})).toBeVisible();
  await expect(page.getByText("Received by client",{exact:true})).toBeVisible();
  await expect(page.getByText("Not completed in this response",{exact:true})).toBeVisible();
  await expect(page.getByText(/Waiting for user approval is not a failed execution/)).toBeVisible();
  const issues=page.getByRole("region",{name:"Correlated operation issues"});
  await expect(issues.getByText("Approval observations",{exact:true})).toBeVisible();
  await expect(issues.getByText("Failed operations",{exact:true}).locator("..")).toContainText("0");
  await expect(issues.getByText("Approval observations",{exact:true}).locator("..")).toContainText("1");
});

test("logical MCP denials are diagnosed even when the response ledger is complete",async({page})=>{
  await mockAdmin(page);
  await page.route("**/admin/api/evidence?**",route=>{
    const view=new URL(route.request().url()).searchParams.get("view");
    if(view!=="request")return route.fallback();
    return route.fulfill({json:{view,request_id:id,sources:{
      requests:available([{...record,execution_status:"completed",task_state:"response_returned_with_tool_issues",response_stored:true,objective_completed:null}]),
      failure_diagnostic:available([]),
      operation_issue_summary:available([{correlated_operations:8,observed_failed_operations:0,
        observed_denied_operations:8,observed_approval_operations:0,observed_unconfirmed_operations:0,
        observed_cancelled_operations:0,diagnostic_only_operations:0,unlinked_callback_rows:0,unlinked_boundary_rows:0,
        unlinked_detail_rows:0,raw_issue_callback_rows:16,raw_issue_boundary_rows:8,raw_detail_rows:32}]),
      operation_issues:available(Array.from({length:8},(_,i)=>({operation_id:String(i).padStart(32,"0"),outcome:"denied",checkpoint_stages:"mcp_describe",error_codes:"mcp_token_refresh_failed",callback_rows:2,boundary_rows:1,detail_rows:4}))),
      native_capability_admission:available([{family:"memory",outcome:"excluded",reason:"consent_denied"}]),
      tool_activity_summary:available([{observed_dispatch_ids:8,denied_dispatches:8,failed_dispatches:0,returned_dispatches:0,approval_required_dispatches:0,unknown_dispatches:0,cancelled_dispatches:0,native_dispatches:0,mcp_dispatches:8,computer_dispatches:0,mixed_or_unclassified_dispatches:0,unlinked_callback_rows:1,unlinked_dispatch_rows:0,correlated_without_dispatch_marker:0}]),
      tool_events:available([])
    },inference:{recorded_calls:0,observations:[]}}});
  });
  await page.goto("/admin.html#evidence/request/"+id);
  await expect(page.getByText("Response returned with tool issues",{exact:true})).toBeVisible();
  await expect(page.getByText("Not independently verified",{exact:true})).toBeVisible();
  await expect(page.getByText(/Failed or denied tool operations were recorded/)).toBeVisible();
  await expect(page.getByText(/8 observed · The connected account token could not be refreshed/)).toBeVisible();
  await expect(page.getByText(/8 MCP · 0 Computer/)).toBeVisible();
  await expect(page.getByText("Observed harness tool dispatch IDs",{exact:true}).locator("..")).toContainText("8");
  const issues=page.getByRole("region",{name:"Correlated operation issues"});
  await expect(issues.getByText("Denied operations",{exact:true}).locator("..")).toContainText("8");
  await expect(issues.getByText(/16 callback issue rows · 8 issue boundary rows · 32 detailed diagnostic rows/)).toBeVisible();
  await issues.getByText("Inspect exact operation IDs and original observation counts",{exact:true}).click();
  await expect(issues.getByRole("cell",{name:"mcp_token_refresh_failed",exact:true})).toHaveCount(8);
  await expect(page.getByRole("heading",{name:"Native capability admission decisions",exact:true})).toBeVisible();
});

test("triage search and checkpoint map remain usable with keyboard at desktop and mobile widths",async({page})=>{
 await mockAdmin(page);
 for(const width of [1365,390,320]){
   await page.setViewportSize({width,height:844});
   await page.goto("/admin.html#evidence/recent");
   const queue=page.getByRole("region",{name:"Recent request results"});
   await expect(queue).toBeVisible();
   await queue.getByLabel("Search returned requests").fill("not-a-request");
   await expect(queue.getByText("0 shown · 0 matching of 1 returned records",{exact:false})).toBeVisible();
   await queue.getByLabel("Search returned requests").fill(id);
   await queue.getByLabel("Request state").selectOption("attention");
   await expect(queue.getByRole("button",{name:"Inspect →",exact:true})).toBeVisible();
   await queue.getByRole("button",{name:"Inspect →",exact:true}).focus();
   await page.keyboard.press("Enter");
   const map=page.getByRole("group",{name:"Execution checkpoint map"});
   await expect(map).toBeVisible();
   const node=map.getByRole("button",{name:/Request admitted/});
   await node.focus();
   await page.keyboard.press("Enter");
   await expect(node).toHaveAttribute("aria-pressed","true");
   await expect(page.locator("#admin-stage-0")).toHaveAttribute("open","");
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 }
});

test("overview separates signup, active owner, traffic sample and owner request checkpoints",async({page})=>{
 await mockAdmin(page);
 const reference="a".repeat(24),other="b".repeat(24);
 await page.route("**/admin/api/operations?source=activity&days=30",r=>r.fulfill({json:{retrieved_at:"2026-12-13T12:00:00Z",activity:{identity:{state:"available",accounts:{total_accounts:100,active_accounts:80},daily_signups:available([{day:"2026-12-12",native_signups:4},{day:"2026-12-13",native_signups:7}])}}}}));
 await page.route("**/admin/api/evidence?view=analytics",r=>r.fulfill({json:{view:"analytics",observed_at:"2026-12-13T12:00:00Z",sources:{engagement:available([{active_owners_today:15,active_owners_30_calendar_days:50}]),daily_activity:available([{day:"2026-12-13",active_owners:15,requests:40}])}}}));
 await page.route("**/admin/api/operations?source=traffic",r=>r.fulfill({json:{traffic:{geo_state:"available",sample_requests:200,limit:200,countries:{US:90,NP:70,Unknown:40},campaign_sources:{google:15,"Untagged / unknown":185}}}}));
 await page.route("**/admin/api/evidence?view=owner_ops",r=>r.fulfill({json:{view:"owner_ops",observed_at:"2026-12-13T12:00:00Z",sources:{owner_operations:{...available([
   {owner_reference:reference,total_requests:42,sampled_requests:8,issue_observation_requests:7,retry_history_requests:2,failed_tasks:1,uncertain_requests:0,approval_requests:2,requests_with_observed_issues:2,observed_issue_operations:3,unlinked_issue_rows:2,observed_retry_chains:2,retry_chains_returned:1,retry_chains_without_return:1},
   {owner_reference:other,total_requests:5,sampled_requests:0,observed_issue_operations:null,retry_chains_returned:null}
 ]),total_active_owners:50,truncated:true,sample_truncated:true}}}}));
 const requests=[];
 await page.route("**/admin/api/evidence?view=owner_requests&**",r=>{
   requests.push(new URL(r.request().url()).searchParams.get("owner_reference"));
   return r.fulfill({json:{view:"owner_requests",observed_at:"2026-12-13T12:00:00Z",sources:{owner_requests:{...available([{...record,task_state:"response_returned_with_tool_issues",observed_issue_operations:3,unlinked_issue_rows:2,issue_operations_without_retry_receipt:3,retry_chains_returned:1,retry_chains_without_return:1,observed_retry_chains:2,has_telemetry:true,observation_complete:false}]),total_requests:42}}}});
 });
 await page.goto("/admin.html");
 await page.getByText("Platform metrics and trends",{exact:true}).click();
 const growth=page.getByRole("region",{name:"Onboarding and active request owners"});
 await expect(growth.getByRole("button",{name:/New native signups today/})).toContainText("7");
 await expect(growth.getByRole("button",{name:/Active request owners today/})).toContainText("15");
 const traffic=page.getByRole("region",{name:"Traffic source and geography"});
 await expect(traffic.getByText(/Sampled HTTP requests, not unique users/)).toBeVisible();
 await expect(traffic.getByRole("heading",{name:"Sampled requests by tagged source"})).toBeVisible();
 const owners=page.getByRole("region",{name:"Owner operations"});
 await expect(owners.getByText("Owner "+reference,{exact:true})).toBeVisible();
 await expect(owners.getByLabel("Owner activity filter")).toHaveValue("attention");
 await owners.getByLabel("Owner activity filter").selectOption("all");
 await expect(owners.getByText("Owner "+other,{exact:true})).toBeVisible();
 await owners.getByLabel("Owner activity filter").selectOption("attention");
 await expect(owners.getByText("Owner "+other,{exact:true})).toHaveCount(0);
 await expect(owners.getByText(/Sampled 8 of 42 requests/)).toBeVisible();
 await expect(owners.getByText(/A returned retry is a returned model retry, not verified recovery/)).toBeVisible();
 await page.setViewportSize({width:320,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 await owners.getByRole("button",{name:"Inspect owner requests →"}).click();
 await expect(page).toHaveURL(new RegExp("#evidence/owner_requests/"+reference+"$"));
 await expect(page.getByText(/Total requests over rolling 30 days: 42/)).toBeVisible();
 expect(requests).toEqual([reference]);
 await page.getByLabel("Filter owner requests").selectOption("retry");
 await expect(page.getByText("Issue ops without retry receipt",{exact:true})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 const inspect=page.getByRole("button",{name:"Inspect request checkpoints →"});
 await inspect.focus();await page.keyboard.press("Enter");
 await expect(page).toHaveURL(new RegExp("#evidence/request/"+id+"$"));
 await expect(page.getByRole("group",{name:"Execution checkpoint map"})).toBeVisible();
});

test("diagnosis names the journal's failed workflow callback and keeps IDs and retry receipts separate",async({page})=>{
 await mockAdmin(page);
 const attempt="44444444-4444-4444-8444-444444444444",op="a".repeat(32);
 await page.route("**/admin/api/evidence?**",route=>{
   const view=new URL(route.request().url()).searchParams.get("view");
   if(view!=="request")return route.fallback();
   return route.fulfill({json:{view,request_id:id,sources:{
     requests:available([{...record,task_state:"response_returned_with_tool_issues"}]),
     durable_execution_journal:available([{attempt_id:attempt,event:"callback_finished",family:"workflow",kind:"tool",outcome:"failed",duration_ms:179.728,recorded_at:"2026-12-13T10:00:20Z",deployed_sha:"b".repeat(40)},{attempt_id:attempt,event:"scope_ended",outcome:"incomplete",recorded_at:"2026-12-13T10:00:21Z"}]),
     callback_tool_failures:available([{source:"chat",operation_id:op,family:"workflow",outcome:"failed",error_code:"internal_error"}]),
     operation_issue_summary:available([{observed_failed_operations:1,observed_denied_operations:0}]),
     operation_issues:available([{source:"chat",operation_id:op,outcome:"failed",error_codes:"internal_error"}]),
     retry_history:available([]),tool_events:available([])
   },inference:{recorded_calls:0,observations:[]}}});
 });
 await page.goto("/admin.html#evidence/request/"+id);
 const brief=page.getByRole("region",{name:"Diagnostic evidence at a glance"});
 await expect(brief.getByText("workflow",{exact:true})).toBeVisible();
 await expect(brief.getByText(/179.728 ms/)).toBeVisible();
 await expect(brief.getByText("internal_error",{exact:true})).toBeVisible();
 await expect(brief.getByText("scope ended",{exact:true})).toBeVisible();
 await expect(brief.getByText(/Journal attempt 44444444/)).toBeVisible();
 await expect(brief.getByText("Operation ID "+op,{exact:true})).toBeVisible();
 await expect(brief.getByText(/different namespaces/)).toBeVisible();
 await expect(brief.getByText(/1 observed issue operation\(s\) lack a matching retry receipt/)).toBeVisible();
 await brief.getByRole("button",{name:"Jump to Railway log correlation →"}).click();
 await expect(page.getByRole("heading",{name:"Railway log correlation context"})).toBeFocused();
});

test("structured trace shows scoped exact event relationships and preserves the legacy checkpoint map",async({page})=>{
 await mockAdmin(page);
 const a="44444444-4444-4444-8444-444444444444",b="55555555-5555-4555-8555-555555555555",parent="b".repeat(32),child="c".repeat(32),other="d".repeat(32);
 await page.route("**/admin/api/evidence?**",route=>{
   const view=new URL(route.request().url()).searchParams.get("view");
   if(view!=="request")return route.fallback();
   return route.fulfill({json:{view,request_id:id,sources:{requests:available([record]),
     structured_request_trace:available([
      {event_id:"e1",attempt_id:a,ordinal:1,stage:"workflow.discovery_entered",outcome:"returned",tool_name:"workflow",operation_id:parent},
      {event_id:"e2",attempt_id:a,ordinal:2,stage:"tool_dispatch",outcome:"failed",tool_name:"workflow",operation_id:child,parent_operation_id:parent,reason_code:"internal_error",duration_ms:179.728,metadata_json:'{"message_bytes":42}',observed_at:"2026-12-13T10:00:20Z",recorded_at:"2026-12-13T10:00:21Z"},
      {event_id:"e3",attempt_id:b,ordinal:1,stage:"tool_dispatch",outcome:"failed",tool_name:"workflow",operation_id:other,parent_operation_id:parent},
      {event_id:"e4",attempt_id:"77777777-7777-4777-8777-777777777777",ordinal:1,stage:"title_generation",outcome:"retained",duration_ms:120, metadata_json:'{"title_outcome":"fallback","title_reason":"generic_or_length","title_candidate_state":"captured","title_candidate":"Gmail","title_fallback":"Customize chat appearance"}'},
      {event_id:"e5",attempt_id:"88888888-8888-4888-8888-888888888888",ordinal:1,stage:"title_generation",outcome:"retained",duration_ms:170, metadata_json:'{"title_outcome":"fallback","title_reason":"unsafe_shape","title_candidate_state":"redacted"}'}
     ]),tool_events:available([])},inference:{recorded_calls:0,observations:[]}}});
 });
 await page.goto("/admin.html#evidence/request/"+id);
 const trace=page.getByRole("region",{name:"Structured request trace"});
 const title=trace.getByRole("region",{name:"Conversation title diagnostics"});
 await expect(title.getByText("Gmail",{exact:true})).toBeVisible();
 await expect(title.getByText("generic_or_length",{exact:true})).toBeVisible();
 await expect(title.getByText("Customize chat appearance",{exact:true})).toBeVisible();
 await expect(title.getByText("Not captured · redacted",{exact:true})).toBeVisible();
 await expect(trace.getByLabel("Execution attempt").locator("option")).toHaveCount(2);
 await expect(trace.getByText("Recorded parent operation present in this attempt",{exact:true})).toBeVisible();
 await trace.getByLabel("Event disposition").selectOption("issue");
 await expect(trace.getByText(/1 of 1 matching records/)).toBeVisible();
 await trace.locator("summary").first().focus();
 await page.keyboard.press("Enter");
 await expect(trace.getByText("message_bytes",{exact:true})).toBeVisible();
 await expect(trace.getByText("42",{exact:true})).toBeVisible();
 await trace.getByLabel("Execution attempt").selectOption(b);
 await expect(trace.getByText("Recorded parent operation present in this attempt",{exact:true})).toHaveCount(0);
 await trace.locator("summary").first().click();
 await expect(trace.getByText(/Parent operation reference exists but its event is not in this returned attempt/)).toBeVisible();
 await page.setViewportSize({width:320,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 await expect(page.getByRole("group",{name:"Execution checkpoint map"})).toBeVisible();
});


test("causal brief shows exact first native validation and distinguishes response receipt from objective",async({page})=>{
 await mockAdmin(page);
 const attempt="99999999-9999-4999-8999-999999999999",op="e".repeat(32);
 await page.route("**/admin/api/evidence?**",route=>{
   const view=new URL(route.request().url()).searchParams.get("view");
   if(view!=="request")return route.fallback();
   return route.fulfill({json:{view,request_id:id,sources:{
     requests:available([{...record,response_stored:true,response_delivered:true,objective_completed:false}]),
     structured_request_trace:available([
      {event_id:"n1",attempt_id:attempt,ordinal:1,stage:"native_input_validation",outcome:"failed",tool_name:"user_history_search",operation_id:op,reason_code:"native_history_limit_invalid",effect_certainty:"not_dispatched",metadata_json:'{"validation_field":"limit","validation_rule":"out_of_range","validation_phase":"handler"}'},
      {event_id:"n2",attempt_id:attempt,ordinal:2,stage:"tool_callback",outcome:"failed",tool_name:"user_history_search",operation_id:op,reason_code:"invalid_arguments"}
     ]),subsystem_boundaries:available([{source:"chat",sequence:1,stage:"native_input_validation",outcome:"failed",operation_id:op,error_code:"native_history_limit_invalid"}]),
     native_capability_admission:available([{family:"history",outcome:"admitted",reason:"explicit_request"}])},inference:{recorded_calls:0,observations:[]}}});
 });
 await page.goto("/admin.html#evidence/request/"+id);
 const brief=page.getByRole("region",{name:"First observed request issue"});
 await expect(brief.getByText("History limit rejected",{exact:true})).toBeVisible();
 await expect(brief.getByText("Field: limit · Rule: out_of_range · Phase: handler",{exact:true})).toBeVisible();
 await expect(brief.getByText(/Client received.*Objective.*Not completed/)).toBeVisible();
 await expect(brief.getByText("history · admitted",{exact:true})).toBeVisible();
 await expect(brief.getByText(/Use an integer from 1 to 5/)).toBeVisible();
});

test("operational home loads only triage by default, preserves evidence navigation and keeps states distinct",async({page},testInfo)=>{
 await mockAdmin(page);
 const calls=[];
 page.on("request",request=>{const url=new URL(request.url());if(url.pathname.startsWith("/admin/api/"))calls.push(url.pathname+url.search);});
 const uncertain="33333333-3333-4333-8333-333333333333",unverified="44444444-4444-4444-8444-444444444444",verified="55555555-5555-4555-8555-555555555555";
 await page.route("**/admin/api/evidence?view=recent",r=>r.fulfill({json:{view:"recent",sources:{requests:available([
 {...record,task_state:"failed"},{...record,request_id:uncertain,task_state:"uncertain"},{...record,request_id:unverified,task_state:"response_returned_unverified"},{...record,request_id:verified,task_state:"objective_completed",objective_completed:true}
 ])}}}));
 await page.goto("/admin.html");
 const triage=page.getByRole("region",{name:"Recent request triage"});
 await expect(triage.getByText("Failed",{exact:true})).toBeVisible();
 await expect(triage.getByText("Uncertain",{exact:true})).toHaveClass(/tone-review/);
 await expect(triage.getByText("Failed",{exact:true})).toHaveClass(/tone-attention/);
 await expect(triage.getByText(unverified,{exact:true})).toHaveCount(0);
 await expect(triage.getByText(verified,{exact:true})).toHaveCount(0);
 await expect.poll(()=>calls.some(x=>x.includes("view=owner_ops"))).toBe(true);
 expect(calls.every(x=>/view=(recent|owner_ops)$/.test(x))).toBe(true);
 await page.screenshot({path:testInfo.outputPath("operator-home-desktop.png"),fullPage:true});
 await triage.getByLabel("Request state").selectOption("all");
 await expect(triage.getByText("Response returned; objective unverified",{exact:true})).toBeVisible();
 await expect(triage.getByText("Objective completed",{exact:true})).toBeVisible();
 await page.getByText("Platform metrics and trends",{exact:true}).click();
 await expect.poll(()=>calls.some(x=>x.includes("view=analytics"))).toBe(true);
 await page.getByText("Platform metrics and trends",{exact:true}).click();
 await expect(page.getByRole("heading",{name:"Platform pulse"})).toHaveCount(0);
 await page.getByText("Connected data sources",{exact:true}).click();
 await expect.poll(()=>calls.some(x=>x.includes("source=overview"))).toBe(true);
 await page.getByText("Connected data sources",{exact:true}).click();
 const nav=page.getByRole("navigation",{name:"Admin navigation"}),search=nav.getByRole("searchbox",{name:"Find a page or paste a request ID"});
 await page.setViewportSize({width:320,height:844});
 await expect(nav.getByRole("button",{name:"Browse admin pages"})).toBeVisible();
 await search.fill("MCP");
 await expect(nav.getByRole("button",{name:"MCP integrations",exact:true})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 await page.screenshot({path:testInfo.outputPath("operator-home-mobile.png"),fullPage:true});
 await search.fill(id);await search.press("Enter");
 await expect(page).toHaveURL(new RegExp("#evidence/request/"+id+"$"));
 await expect(page.getByRole("heading",{name:"Request at a glance"})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 await page.screenshot({path:testInfo.outputPath("request-evidence-mobile.png"),fullPage:true});
});
