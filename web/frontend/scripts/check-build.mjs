import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";

const dist = resolve(import.meta.dirname, "../../dist");
for (const page of ["index", "app", "account", "admin"]) {
  const html = readFileSync(resolve(dist, page + ".html"), "utf8");
  assert.match(html, /id="(?:root|admin-root)"/, page + ": missing React root");
  assert.match(html, /assets\//, page + ": no compiled React entry");
  assert.doesNotMatch(html, /<script[^>]+src="\/(?:app|account|mesh|home|dictation|companion)\.js"/,
    page + ": legacy modules executed before React mount");
  if (page !== "admin") assert.ok(html.match(/id="root"[\s\S]{500,}/), page + ": no React prerender");
}
const home = readFileSync(resolve(dist, "index.html"), "utf8");
const app = readFileSync(resolve(dist, "app.html"), "utf8");
const account = readFileSync(resolve(dist, "account.html"), "utf8");
assert.match(home, /Think\. Create\. Get things done\./i);
assert.match(home, /Live in production/i);
assert.match(home, /DragonZpyder Personal/);
assert.match(home, /DragonZpyder Developer/);
assert.match(home, /In development/i);
assert.match(home, /No automatic paid conversion/i);
assert.doesNotMatch(home, /\bOperly\b|operly\.dragonzpyder\.xyz|brand-operly\.png/i, "Public landing must not cross-promote another product");
assert.doesNotMatch(home, /AI Mesh|Project IC|AI Credits|Early access/i, "Retired product positioning must not appear on the public homepage");
for (const id of ["personal", "capabilities", "workflows", "ecosystem"]) {
  assert.ok(home.includes(`id="${id}"`) && home.includes(`href="#${id}"`), `Missing landing section or navigation: ${id}`);
}
assert.match(home, /runtime-dot/);
assert.match(home, /href="\/app"/, "Marketing CTA must link to the canonical React page");
for (const [name, markup] of [["home", home], ["app", app], ["account", account]]) {
  assert.doesNotMatch(markup, /href="\/(?:app|account)\.html(?:[?"#])/,
    name + ": found old static-template navigation");
}
assert.match(app, /id="composer"/);
for (const section of ["new-chat", "conversation-search", "workspace-breadcrumb", "v4-welcome-content"]) {
  assert.ok(app.includes('class="' + section + '"') || app.includes('id="' + section + '"'),
    "Redesigned Personal workspace missing: " + section);
}
// Normal /app must prerender the same V4 layout the hydrated client uses.
assert.match(app,/class="app-shell dz-luminous-v4"/,"V4 must be the default server shell");
assert.doesNotMatch(app,/class="sidebar-navigation"|What shall we work on\?/,"V3 must not render on the ordinary prerender path");
assert.match(app,/id="dz-app-boot-status"/,"A readable pre-hydration status is required");
// The old workspace switcher and duplicate login form are deliberately removed.
assert.doesNotMatch(app, /class="workspace-switcher"/);
assert.doesNotMatch(app, /id="login-form"/);
assert.match(app, /id="retry-session"/);
assert.match(account, /id="login-form"/);
assert.doesNotMatch(account, /class="intro"/);
assert.doesNotMatch(account, /id="(?:legacy-login-link|dragonzpyder-central-signin|signup-form|verify-form)"/);
assert.doesNotMatch(account, /Use an existing Operly account/);
assert.match(app, /workspace\.css/, "Personal workspace stylesheet missing");
assert.match(app, /ui-v1\.css/, "UI 1.0 design-system stylesheet missing");
const ui=readFileSync(resolve(dist,"ui-v1.css"),"utf8");
assert.match(ui,/dz-sidebar-collapsed/, "Desktop sidebar styling missing");
assert.match(ui,/dz-confirm-panel/, "Attachment confirmation styling missing");
assert.match(app, /data-workspace-theme="light"/, "Quiet workspace appearance should be the default");
assert.match(app, /id="workspace-theme-toggle"/, "Dark/light theme control missing");
assert.match(app, /id="camera-capture-toggle"/, "Camera capture control must be present");
for (const [id, description] of [
  ["dz-add-toggle", "progressive attachment menu"],
  ["dz-add-menu", "hidden attachment options"],
  ["dz-workspace-trigger", "workspace drawer"],
  ["dz-command-trigger", "command shortcut trigger"],
  ["screen-capture-toggle", "local screen capture"],
]) {
  assert.ok(app.includes('id="' + id + '"'), "Missing " + description);
}
assert.equal((app.match(/id="mesh-upload"/g) || []).length, 1,
  "The existing Mesh uploader must be reused rather than duplicated");
assert.equal((app.match(/id="mesh-file-label"/g) || []).length, 1,
  "Attachment input label must remain unique");
assert.equal((app.match(/id="camera-capture-toggle"/g) || []).length, 1,
  "Camera button must remain available only through the input menu");

assert.match(app, /id="mesh-model"/, "Model selection must remain connected");

assert.equal((app.match(/id="companion-open"/g) || []).length, 1,
  "Live voice should have exactly one launch button");
const voice = app.indexOf('id="companion-open"');
const mic = app.indexOf('id="dictation-toggle"');
const send = app.indexOf('id="send-button"');
assert.ok(mic !== -1 && mic < voice && voice < send,
  "Composer action order must be microphone, Live voice, then conditional Send");
assert.match(app, /id="send-button"[^>]*hidden/,
  "Send starts hidden until the composer has something to send");

assert.match(account, /id="login-form"/);
const admin = readFileSync(resolve(dist, "admin.html"), "utf8");
assert.match(admin, /noindex,nofollow/);
assert.match(admin, /admin-root/);
assert.match(home, /runtime-text/);
for (const id of ["composer","auth-modal","mesh-switch","conversation-list",
                   "companion-open","dictation-toggle","message-input"]) {
  assert.ok(app.includes('id="' + id + '"'), "Lost Personal UI element: " + id);
}
for (const id of ["login-form","mode-tabs","signup-panel","reset-panel",
                   "linked-identities","profile-panel"]) {
  assert.ok(account.includes('id="' + id + '"'), "Lost account UI element: " + id);
}
assert.ok(readdirSync(resolve(dist, "assets")).some(name => name.endsWith(".js")));
console.log("React JSX pages, prerendered SEO, legacy controller IDs and styles verified");

// Verify the curated font catalog and backend vocabulary agree, and every
// font is emitted by Vite rather than fetched from a third-party service.
const catalog=readFileSync(resolve(import.meta.dirname,'../src/FontCatalog.js'),'utf8');
const curated=[...catalog.matchAll(/id:"(google_[a-z0-9]+)"/g)].map(m=>m[1]);
assert.equal(curated.length,19);
assert.equal(new Set(curated).size,curated.length);
// The production Web Docker build has web/ as its root. Full-repository CI
// checks the cross-service contract; the container still validates every local asset.
if(process.env.DZ_WEB_BUILD_CONTEXT==="web-only"){
  console.log("Web-only image context: cross-service font enum is checked in repository CI.");
}else{
  const appearance=readFileSync(resolve(import.meta.dirname,'../../../api/agent_platform/product_appearance.py'),'utf8');
  const fontEnum=appearance.match(/font: Literal\[(.*?)\]/)?.[1]||'';
  assert.deepEqual([...fontEnum.matchAll(/"(google_[a-z0-9]+)"/g)].map(m=>m[1]).sort(),curated.slice().sort());
}
const assets=readdirSync(resolve(dist,'assets'));
for(const id of curated){const stem=id.slice(7);assert.ok(assets.some(name=>name.startsWith(stem+'-')&&name.endsWith('.ttf')),id+': bundled asset missing');assert.match(catalog,new RegExp(stem+'-OFL\\.txt'));}

const vision=resolve(dist,"assets/vision-0.10.21-fbc2a300");
for(const name of ["vision_wasm_internal.js","vision_wasm_internal.wasm","vision_wasm_nosimd_internal.js","vision_wasm_nosimd_internal.wasm","hand_landmarker.task","NOTICE.txt"])assert.ok(readFileSync(resolve(vision,name)).length>0,"Missing local hand tracking asset: "+name);

const cad=resolve(dist,"assets/cad-occt-0.0.23");
for(const name of ["occt-import-js.js","occt-import-js.wasm","license.occt-import-js.txt","license.occt.txt","dz-cad-worker-v1.js","NOTICE.txt"])assert.ok(readFileSync(resolve(cad,name)).length>0,"Missing local CAD asset: "+name);
