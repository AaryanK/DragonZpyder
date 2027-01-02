import { startupObservation, parseProcessStat, memorySnapshot, observeNamespaceWorkload } from "./resource_telemetry.mjs";
// Railway-native namespace executor. No Docker socket/daemon, no nested VM,
// no writable host bind mounts. Bounded independent invocations per service replica.
// Personal processes bind only the authenticated owner's durable disk. Legacy snapshot mode is rollback-only.
import crypto from "node:crypto";
import fs from "node:fs/promises";
import {readFileSync} from "node:fs";
import path from "node:path";
import {spawn} from "node:child_process";
import {parseCreate,parseScope,parseToolArguments,SCOPED_TOOLS} from "./scope.mjs";
import {coordinationScopeHash} from "./coordination.mjs";

const MAX_PACKET=80*1024*1024, MAX_WORKSPACE=32_000_000, MAX_FILE=20_000_000, MAX_ENTRIES=1024;
const HOST=/^[0-9a-f]{32}$/;
export const OWNER_UID_MIN=2000000000, OWNER_UID_MAX=2000999999;
export function validPhysicalUid(uid){return Number.isInteger(uid)&&(uid===10001||uid>=OWNER_UID_MIN&&uid<=OWNER_UID_MAX);}
export async function qualifyOwnerUidRange(){
  // The image operator reserves this range for Computer owner identities.
  // Reject accidental host account collisions; do not modify OS accounts.
  for(const file of ["/etc/passwd","/etc/group"]){
    const raw=await fs.readFile(file,"utf8");
    for(const line of raw.split("\n")){
      const uid=Number(line.split(":")[2]);
      if(uid>=OWNER_UID_MIN&&uid<=OWNER_UID_MAX)throw fail("Reserved Computer UID range overlaps a host account");
    }
  }
}
const fail=(message,statusCode=503)=>Object.assign(new Error(message),{statusCode});
export function namespaceId(host,rawScope){
  if(!HOST.test(host||""))throw fail("Invalid namespace service identity");
  return "ns-"+host+"-"+coordinationScopeHash(parseScope(rawScope));
}
export function namespaceArgs(ownerDisk=null){
  if(ownerDisk!==null&&(typeof ownerDisk!=="string"||!/^\/dz-computer-data\/owners\/[0-9a-f]{64}\/work$/.test(ownerDisk)))throw fail("Invalid personal disk mount");
  // Only image-owned application paths are visible. Never bind /, /app,
  // /run, host /proc, the service environment, sockets or secret directories.
  return ["--unshare-user","--unshare-pid","--unshare-net","--unshare-ipc","--unshare-uts",
    "--disable-userns","--assert-userns-disabled","--as-pid-1","--die-with-parent","--new-session",
    "--uid","10001","--gid","10001","--cap-drop","ALL","--clearenv",
    "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/sbin","/sbin",
    "--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64",
    "--ro-bind","/etc/passwd","/etc/passwd","--ro-bind","/etc/group","/etc/group",
    "--ro-bind","/etc/ld.so.cache","/etc/ld.so.cache","--ro-bind-try","/etc/fonts","/etc/fonts",
    "--ro-bind-try","/etc/alternatives","/etc/alternatives",
    // Debian Chromium launcher sources its image-owned configuration scripts.
    "--ro-bind-try","/etc/chromium.d","/etc/chromium.d",
    // Debian office registry/configuration copied at image build, never host /etc.
    "--ro-bind-try","/opt/dz-libreoffice-config","/etc/libreoffice",
    // TeX formats and configuration are image-owned and read-only. No generic /etc or /var bind.
    "--ro-bind-try","/etc/texmf","/etc/texmf",
    "--ro-bind-try","/var/lib/texmf","/var/lib/texmf",
    "--ro-bind","/opt/operly-py","/opt/operly-py",
    "--ro-bind-try","/opt/dz-wheelhouse","/opt/dz-wheelhouse",
    "--ro-bind-try","/opt/dz-web","/opt/dz-web",
    "--ro-bind-try","/opt/dz-python-packages.json","/opt/dz-python-packages.json",
    "--ro-bind","/opt/operly-computer-tool.py","/opt/operly-computer-tool.py",
    "--ro-bind","/opt/dz-namespace-guest.py","/opt/dz-namespace-guest.py",
    "--ro-bind","/opt/dz-computer-public.json","/opt/dz-computer-public.json",
    "--proc","/proc","--dev","/dev","--size","100663296","--perms","0700","--tmpfs","/workspace",
    "--size","134217728","--perms","1777","--tmpfs","/tmp",
    "--size","67108864","--perms","1777","--tmpfs","/dev/shm",
    "--setenv","PATH","/usr/bin:/bin","--setenv","HOME","/workspace/work",
    "--setenv","LANG","C.UTF-8","--setenv","OPENBLAS_NUM_THREADS","1",
    "--setenv","OMP_NUM_THREADS","1","--setenv","MKL_NUM_THREADS","1",
    "--setenv","NUMEXPR_NUM_THREADS","1",
    ...(ownerDisk?["--dir","/workspace/work","--bind",ownerDisk,"/workspace/work"]:[]),
    "--remount-ro","/","--chdir","/workspace",
    "--","/usr/bin/python3","-I","-B","-S","/opt/dz-namespace-guest.py"];
}
export function validateSnapshot(entries){
  if(!Array.isArray(entries)||entries.length>MAX_ENTRIES)throw fail("Workspace entry bound exceeded");
  let bytes=0;const seen=new Set();
  for(const e of entries){
    if(!e||typeof e!=="object"||Array.isArray(e)||typeof e.path!=="string"||e.path.length>512||
       e.path.includes("\x00")||e.path.split("/").length>32||
       e.path.split("/").some(p=>!p||p==="."||p==="..")||seen.has(e.path)||
       Object.keys(e).some(k=>!["path","kind","data","executable"].includes(k)))throw fail("Invalid workspace snapshot");
    seen.add(e.path);
    if(e.kind==="dir"){if("data" in e||"executable" in e)throw fail("Invalid directory snapshot");continue;}
    if(e.kind!=="file"||typeof e.data!=="string"||typeof e.executable!=="boolean"||
       e.data.length>4*Math.ceil(MAX_FILE/3)||!/^[A-Za-z0-9+/]*={0,2}$/.test(e.data)||e.data.length%4)throw fail("Invalid file snapshot");
    const size=Buffer.from(e.data,"base64").length;bytes+=size;
    if(size>MAX_FILE||bytes>MAX_WORKSPACE)throw fail("Workspace byte bound exceeded");
  }
  return entries;
}
export async function runNamespace(input,{timeoutSeconds=90,ownerDisk=null,physicalUid=10001,onStart=null,onCancelReady=null}={}){
  if(Boolean(ownerDisk)!==(input?.persistent===true))throw fail("Namespace disk mode mismatch");
  if(!validPhysicalUid(physicalUid)||physicalUid!==10001&&!ownerDisk)throw fail("Invalid physical namespace identity");
  const raw=Buffer.from(JSON.stringify(input));
  if(raw.length>MAX_PACKET)throw fail("Namespace request exceeds bound");
  if(!Number.isInteger(timeoutSeconds)||timeoutSeconds<10||timeoutSeconds>515)throw fail("Invalid namespace deadline");
  return new Promise((resolve,reject)=>{
    // GNU timeout is a separate watchdog. bwrap ties guest PID 1 to its
    // parent's lifetime. Closing the PID namespace kills all descendants.
    const child=spawn("/usr/bin/python3",["-I","-B","-S","/opt/dz-namespace-launch.py",String(process.pid),String(timeoutSeconds),String(physicalUid),...namespaceArgs(ownerDisk)],
      {uid:physicalUid,gid:physicalUid,detached:true,shell:false,stdio:["pipe","pipe","pipe"],
       env:{PATH:"/usr/bin:/bin",LANG:"C.UTF-8"}});
    if(typeof onStart==="function"&&child.pid){
      try{const info=parseProcessStat(readFileSync("/proc/"+child.pid+"/stat","utf8"));if(info)onStart({pid:child.pid,start:info.start});}catch{}
    }
    let chunks=[],bytes=0,stderr=0,overflow=false,watchdog=false;
    // Only the fixed, credential-free startup probe may report launch diagnostics.
    const diagnostic=process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY==="1"&&input?.probe===true&&Object.keys(input).length===1;
    const diagnosticChunks=[];
    const kill=()=>{try{process.kill(-child.pid,"SIGKILL");}catch{}};
    const timer=setTimeout(()=>{watchdog=true;kill();},(timeoutSeconds+5)*1000);timer.unref();
    child.stdout.on("data",chunk=>{bytes+=chunk.length;if(bytes>MAX_PACKET){overflow=true;kill();return;}chunks.push(chunk);});
    child.stderr.on("data",chunk=>{stderr+=chunk.length;if(stderr>16384){overflow=true;kill();}else if(diagnostic){diagnosticChunks.push(chunk);}});
    child.stdin.on("error",()=>{});
    child.on("exit",()=>child.stdin.destroy());
    child.on("error",()=>{clearTimeout(timer);reject(fail("Namespace launch unavailable"));});
    child.on("close",(code,signal)=>{
      clearTimeout(timer);
      if(overflow||code!==0||signal){const error=fail("Namespace execution did not return a verified receipt");error.exited=true;error.exitCode=code;
        const allowedReasons=new Set(["helper_deadline","supervisor_memory_error","invalid_helper_receipt","invalid_or_oversized_packet","supervisor_os_error","supervisor_policy_or_cleanup","supervisor_failure"]);
        let reason=watchdog?"namespace_watchdog":overflow?"namespace_output_limit":signal?"namespace_signal":"namespace_exit";
        try{const payload=JSON.parse(Buffer.concat(chunks).toString("utf8"));if(payload.namespace_failure===true&&allowedReasons.has(payload.reason)&&!watchdog&&!overflow&&!signal)reason=payload.reason;}catch{}
        console.warn("DZ_NAMESPACE_FAILURE "+JSON.stringify({reason,exitCode:code,signal,overflow,watchdog}));
        if(diagnostic){const details=Buffer.concat(diagnosticChunks).toString("utf8").replace(/[\x00-\x1f\x7f]/g," ").slice(0,2000);console.error("DZ_NAMESPACE_SYNTHETIC_PROBE_FAILURE",JSON.stringify({code,signal,overflow,stderr:details}));}reject(error);return;}
      try{const result=JSON.parse(Buffer.concat(chunks).toString("utf8"));if(result?.cleanup!==true)throw fail("Missing namespace cleanup receipt");resolve(result);}
      catch{const error=fail("Namespace receipt invalid");error.exited=true;reject(error);}
    });
    // Private length-prefixed request and one-byte cancellation signal.
    // The guest never passes this control fd to user code.
    const header=Buffer.alloc(4);header.writeUInt32BE(raw.length);
    child.stdin.write(header);child.stdin.write(raw);
    let requested=false;
    if(typeof onCancelReady==="function")onCancelReady(()=>{
      if(requested)return true;
      if(child.exitCode!==null||child.signalCode!==null||!child.stdin.writable||child.stdin.destroyed)return false;
      requested=true;child.stdin.write(Buffer.from([1]));return true;
    });
  });
}
// Fixed startup stages only: no provider data, exception strings, user paths,
// workspace names or credentials may enter these timing records.
export async function qualifyStage(stage, check){
  const before=await memorySnapshot();
  const started=performance.now();
  let outcome="failed";
  try{const result=await check();outcome="pass";return result;}
  finally{
    const duration_ms=Math.round(performance.now()-started);
    startupObservation(stage,outcome,duration_ms);
    const after=await memorySnapshot();
    console.info("DZ_COMPUTER_STARTUP_STAGE "+JSON.stringify({stage,outcome,duration_ms,memory_before:before,memory_after:after}));
  }
}
export async function qualifyFreshBrowser(execute=runNamespace){
  return qualifyStage("fresh_guest_browser",async()=>{
    const browserCode = `from pathlib import Path
assert not Path('user-a.txt').exists(); assert not Path('/app').exists(); assert not Path('/var/run/docker.sock').exists()
print('isolated')
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
from playwright.sync_api import sync_playwright
from dz_runtime import launch_chromium
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(b'<html><body><script>document.body.textContent=String(6*7)</script></body></html>')
server=HTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=lambda: server.serve_forever(poll_interval=.05),daemon=True).start()
try:
    with sync_playwright() as p:
        browser=launch_chromium(p)
        page=browser.new_page()
        page.goto('http://127.0.0.1:'+str(server.server_port),timeout=10000)
        assert page.locator('body').inner_text()=='42'
        assert page.screenshot()[:8]==b'\\x89PNG\\r\\n\\x1a\\n'
        browser.close()
finally:
    server.shutdown()
print('browser-qualified')`;
    const browser=await execute({tool:"python.exec",arguments:{code:browserCode,timeout_seconds:30},workspace:[]},{timeoutSeconds:60});
    if(browser?.cleanup!==true||browser.packet?.ok!==true||browser.packet?.result?.stdout?.trim()!=="isolated\nbrowser-qualified"||browser.packet?.result?.exit_code!==0){
      if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY==="1")console.error("DZ_BROWSER_QUALIFICATION_FAILURE",JSON.stringify({
        exitCode:browser.packet?.result?.exit_code,reason:browser.packet?.result?.failure_reason,
        stderrTail:String(browser.packet?.result?.stderr||"").slice(-12000)}));
      throw fail("Fresh guest cross-user filesystem or Chromium/Playwright qualification failed");
    }
  });
}
// One single-flight receipt per boot. A failed qualification stays failed.
export function makeBrowserQualificationGate(check){
  let pending=null,state="deferred";
  return {get state(){return state;},ensure(){
    if(!pending){state="starting";pending=Promise.resolve().then(check).then(
      ()=>{state="ready";},error=>{state="failed";throw error;});}
    return pending;
  }};
}
export async function qualifyNamespace(execute=runNamespace,{fullPackages=true,deferBrowser=false}={}){
  if(fullPackages&&deferBrowser)throw fail("Full qualification cannot defer browser");
  // These synthetic inputs are fixed by source, not supplied by users.
  console.info("DZ_COMPUTER_QUALIFICATION_PROFILE "+(fullPackages?"full_image":"runtime_core"));
  await qualifyStage("namespace_network",async()=>{
    const probe=await execute({probe:fullPackages?true:"core"},{timeoutSeconds:40});
    if(probe?.probe!==true||probe.pid!==1||probe.uid!==10001||probe.cleanup!==true)throw fail("Namespace isolation qualification failed");
    for(const name of ["pid","mnt","net","ipc","user","uts"]){
      if(typeof probe.namespaces?.[name]!=="string"||probe.namespaces[name]===await fs.readlink("/proc/self/ns/"+name))throw fail("Namespace boundary readback failed");
    }
  });
  const run=(code,workspace=[])=>execute({tool:"python.exec",arguments:{code,timeout_seconds:15},workspace},{timeoutSeconds:35});
  const snapshot=await qualifyStage("python_workspace",async()=>{
    const a=await run("from pathlib import Path; import os; assert os.getuid()==10001; Path('user-a.txt').write_text('synthetic A'); print(123*456)");
    if(a?.cleanup!==true||a.packet?.ok!==true||a.packet?.result?.stdout?.trim()!=="56088"||a.packet?.result?.exit_code!==0)throw fail("Namespace Python qualification failed");
    return validateSnapshot(a.workspace);
  });
  // The fresh, empty guest independently proves cross-user isolation before
  // doing the real localhost/browser smoke test. This saves one guest launch
  // without skipping either policy check or reusing the first owner snapshot.
  if(deferBrowser){
    await qualifyStage("fresh_guest_isolation",async()=>{
      const result=await run("from pathlib import Path; assert not Path('user-a.txt').exists(); assert not Path('/app').exists(); assert not Path('/var/run/docker.sock').exists(); print('isolated')");
      if(result?.cleanup!==true||result.packet?.ok!==true||result.packet.result?.stdout?.trim()!=="isolated"||result.packet.result?.exit_code!==0)throw fail("Fresh guest isolation qualification failed");
    });
  }else await qualifyFreshBrowser(execute);
  const restoredSnapshot=await qualifyStage("descendant_cleanup",async()=>{
    const detached=await execute({tool:"terminal.exec",arguments:{command:"setsid bash -c 'exec -a dz-namespace-detached sleep 120' </dev/null >/dev/null 2>&1 & printf launched",timeout_seconds:10},workspace:snapshot},{timeoutSeconds:30});
    if(detached?.cleanup!==true||detached.packet?.ok!==true||detached.packet?.result?.stdout!=="launched"||detached.packet?.result?.exit_code!==0)throw fail("Detached process cleanup qualification failed");
    return validateSnapshot(detached.workspace);
  });
  await qualifyStage("workspace_handoff",async()=>{
    const restored=await run("from pathlib import Path; assert Path('user-a.txt').read_text()=='synthetic A'; print('restored')",restoredSnapshot);
    if(restored?.cleanup!==true||restored.packet?.ok!==true||restored.packet?.result?.stdout?.trim()!=="restored"||restored.packet?.result?.exit_code!==0)throw fail("Workspace handoff qualification failed");
  });
  await qualifyStage("snapshot_rollback",async()=>{
    const rejected=await run("from pathlib import Path; Path('bad-link').symlink_to('user-a.txt'); Path('user-a.txt').write_text('uncommitted')",snapshot);
    if(rejected?.cleanup!==true||rejected.packet?.ok!==false||rejected.packet.error_type!=="WorkspaceSnapshotRejected"||JSON.stringify(rejected.workspace)!==JSON.stringify(snapshot))throw fail("Snapshot rejection recovery qualification failed");
  });
  console.log("DZ_NAMESPACE_QUALIFIED python=pass cross_user=pass descendant_cleanup=pass workspace=pass browser="+(deferBrowser?"deferred":"pass")+" localhost=pass");
}
// Personal filesystem identity deliberately excludes conversation/run/worker IDs.
export function personalFilesIdentity(scope,key){
  const parsed=parseScope(scope);
  if(parsed.scopeKind!=="personal"||!Buffer.isBuffer(key)||key.length!==32)throw fail("Personal filesystem authority unavailable");
  return crypto.createHmac("sha256",crypto.createHmac("sha256",key).update("dz-personal-files-identity-v1").digest()).update(parsed.principalId).digest("hex");
}
// Only the controller prepares the root-owned directory chain. It never
// walks, parses or extracts guest files inside the writable work directory.
// One fixed mount path avoids accidental use of the ephemeral container disk.
const DISK_ROOT="/dz-computer-data", OWNERS=DISK_ROOT+"/owners";
async function trustedDirectory(dir,{create=false,uid=0,mode=0o711}={}){
  if(create){
    try{await fs.mkdir(dir,{mode});}catch(error){if(error.code!=="EEXIST")throw error;}
  }
  const info=await fs.lstat(dir);
  if(!info.isDirectory()||info.isSymbolicLink()||info.uid!==uid||(info.mode&0o022))throw fail("Personal disk directory authority invalid");
  return info;
}
export async function qualifyPersonalDisk(key){
  // A Railway volume must actually be mounted at the exact path.
  const mounts=(await fs.readFile("/proc/self/mountinfo","utf8")).split("\n");
  if(!mounts.some(line=>line.split(" ")[4]===DISK_ROOT))throw fail("Persistent Computer volume is not mounted");
  await trustedDirectory(DISK_ROOT);
  await fs.chmod(DISK_ROOT,0o711);
  await trustedDirectory(OWNERS,{create:true});
  const fingerprint=crypto.createHmac("sha256",key).update("dz-personal-disk-key-check-v1").digest("hex");
  const marker=DISK_ROOT+"/.identity";
  try{
    const f=await fs.open(marker,"wx",0o600);
    try{await f.writeFile(fingerprint);await f.sync();}finally{await f.close();}
  }catch(error){if(error.code!=="EEXIST")throw error;}
  const info=await fs.lstat(marker);
  if(!info.isFile()||info.isSymbolicLink()||info.uid!==0||(info.mode&0o077)||info.nlink!==1||info.size!==64||
      await fs.readFile(marker,"utf8")!==fingerprint)throw fail("Personal disk identity key mismatch");
}
export async function preparePersonalDisk(ownerKey,physicalUid=10001){
  if(!validPhysicalUid(physicalUid))throw fail("Invalid owner physical identity");
  if(!/^[0-9a-f]{64}$/.test(ownerKey))throw fail("Invalid personal disk identity");
  const parent=path.join(OWNERS,ownerKey),work=path.join(parent,"work");
  await trustedDirectory(parent,{create:true});
  // The parent is root-owned and not writable by the guest. In particular
  // the guest cannot replace its own mount source with a symlink.
  try{
    await fs.mkdir(work,{mode:0o700});
  }catch(error){if(error.code!=="EEXIST")throw error;}
  // The root-owned parent prevents replacement during initialization.
  // Concurrent first-use calls can safely finish the same directory setup.
  const before=await fs.lstat(work);
  if(!before.isDirectory()||before.isSymbolicLink())throw fail("Personal disk mount source invalid");
  if(before.uid===0&&before.gid===0)await fs.chown(work,physicalUid,physicalUid);
  const info=await fs.lstat(work);
  if(!info.isDirectory()||info.isSymbolicLink()||info.uid!==physicalUid||info.gid!==physicalUid||
      physicalUid!==10001&&(info.mode&0o077))throw fail("Personal disk owner mismatch; migration required");
  return work;
}

export class NamespaceComputerBackend{
  constructor({host,coordination,execute=runNamespace,maxSessions=1,personalFilesKey=null,prepareDisk=preparePersonalDisk,ownerUids=false}={}){
    if(!HOST.test(host||"")||!coordination||!Number.isInteger(maxSessions)||maxSessions<1||maxSessions>8)throw fail("Namespace service configuration unavailable");
    this.host=host;this.db=coordination;this.executeNamespace=execute;this.boot=crypto.randomUUID();
    this.profileWorkloads=process.env.DRAGONZPYDER_COMPUTER_RESOURCE_PROFILING_ENABLED==="1";
    if(personalFilesKey!==null&&(!Buffer.isBuffer(personalFilesKey)||personalFilesKey.length!==32))throw fail("Personal filesystem key unavailable");
    this.personalFilesKey=personalFilesKey;this.prepareDisk=prepareDisk;
    if(typeof ownerUids!=="boolean"||ownerUids&&(!personalFilesKey||typeof coordination.ownerIdentity!=="function"))throw fail("Owner UID policy unavailable");
    this.ownerUids=ownerUids;
    this.longCommandsEnabled=process.env.DRAGONZPYDER_COMPUTER_DURABLE_LONG_COMMANDS_ENABLED==="1";
    this.maxDeadline=process.env.DRAGONZPYDER_COMPUTER_EXTENDED_COMMANDS_ENABLED==="1"?120:60;
    this.maxSessions=maxSessions;this.sessions=new Map();this.busy=new Set();this.creating=new Set();this.activeRoots=new Map();this.activeCommands=new Map();this.browserGate=null;
  }
  expected(scope){return namespaceId(this.host,scope);}
  identity(id,rawScope){const scope=parseScope(rawScope);if(id!==this.expected(scope))throw fail("Namespace scope rejected",403);return coordinationScopeHash(scope);}
  receipt(id,row,state){return {id,session_id:id,state,expired:new Date(row.expires_at).getTime()<=Date.now(),expires_at:new Date(row.expires_at).toISOString(),
    isolation:"railway_linux_namespace_v1",provider:"railway-service",profile:row.profile,network_policy:"off",private_network:false,personal_files:!!this.sessions.get(id)?.ownerKey,long_commands:this.sessions.get(id)?.longCommands===true,tools:SCOPED_TOOLS};}
  async init({fullPackages=process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY==="1",deferBrowser=!fullPackages&&process.env.DRAGONZPYDER_COMPUTER_DEFER_BROWSER_QUALIFICATION==="1"}={}){
    const bwrap=await fs.stat("/usr/bin/bwrap");
    if(process.getuid?.()!==0||!bwrap.isFile()||bwrap.uid!==0||(bwrap.mode&0o6022))throw fail("Unprivileged namespace launcher policy unavailable");
    // The exact image still receives full package qualification in CI.
    // The default boot retains the browser gate. Opt-in deferral keeps all
    // isolation gates at boot and the real browser gate before allocation.
    await qualifyNamespace(this.executeNamespace,{fullPackages,deferBrowser});
    if(deferBrowser)this.browserGate=makeBrowserQualificationGate(()=>qualifyFreshBrowser(this.executeNamespace));
    if(this.ownerUids){
      await qualifyOwnerUidRange();
      await this.db.initOwnerIdentities();
    }
    if(this.personalFilesKey)await qualifyStage("personal_disk",async()=>{
      await qualifyPersonalDisk(this.personalFilesKey);
      // Fixed synthetic qualification, not a user workload. Never inspect
      // guest files on the host. Test direct sharing and owner separation.
      const ids=[crypto.randomBytes(32).toString("hex"),crypto.randomBytes(32).toString("hex")];
      // Synthetic random owner directories share the allocator, but never
      // reuse an identity that could still have accessible files.
      const uids=await Promise.all(ids.map(id=>this.ownerUids?this.db.ownerIdentity(id):10001));
      if(this.ownerUids&&uids[0]===uids[1])throw fail("Distinct physical identities required");
      const disks=await Promise.all(ids.map((id,index)=>this.prepareDisk(id,uids[index])));
      const run=(disk,code)=>this.executeNamespace({tool:"python.exec",arguments:{code,timeout_seconds:15},persistent:true},{ownerDisk:disk,physicalUid:uids[disks.indexOf(disk)],timeoutSeconds:40});
      const verifyOutput=(result,expected)=>{
        if(result?.persistent!==true||result.cleanup!==true||result.packet?.ok!==true||
           result.packet.result?.exit_code!==0||result.packet.result.stdout.trim()!==expected)
          throw fail("Personal disk qualification failed");
      };
      verifyOutput(await run(disks[0],"from pathlib import Path; Path('probe.txt').write_text('dz-persistent-probe'); print('written')"),"written");
      const peerA=()=>run(disks[0],"from pathlib import Path; assert Path('probe.txt').read_text()=='dz-persistent-probe'; Path('peer-a.txt').write_text('a'); print('shared')");
      const peerB=()=>run(disks[0],"from pathlib import Path; assert Path('probe.txt').read_text()=='dz-persistent-probe'; Path('peer-b.txt').write_text('b'); print('shared')");
      const peers=this.maxSessions>1?await Promise.all([peerA(),peerB()]):[await peerA(),await peerB()];
      for(const result of peers)verifyOutput(result,"shared");
      verifyOutput(await run(disks[1],"from pathlib import Path; assert not Path('probe.txt').exists(); assert not Path('/dz-computer-data').exists(); print('isolated')"),"isolated");
      verifyOutput(await run(disks[0],"from pathlib import Path; assert Path('peer-a.txt').read_text()=='a' and Path('peer-b.txt').read_text()=='b'; [Path(n).unlink() for n in ('probe.txt','peer-a.txt','peer-b.txt')]; print('verified')"),"verified");
      // No recursive root deletion of guest-controlled content. Only empty
      // synthetic mount directories can be removed after confirmed exit.
      for(const disk of disks){await fs.rmdir(disk);await fs.rmdir(path.dirname(disk));}
      console.info("DZ_PERSONAL_DISK_QUALIFIED shared=pass isolation=pass");
    });
    // Qualify independent, simultaneous guests before enabling a larger host.
    if(this.maxSessions>1)await qualifyStage("concurrent_guests",async()=>{
      await Promise.all(Array.from({length:this.maxSessions},(_,i)=>
        this.executeNamespace({tool:"python.exec",arguments:{code:"from pathlib import Path; p=Path('session-probe'); assert not p.exists(); p.write_text('"+i+"'); print(p.read_text())",timeout_seconds:15},workspace:[]},{timeoutSeconds:40})
          .then(result=>{
            if(result?.cleanup!==true||result.packet?.ok!==true||result.packet?.result?.exit_code!==0||result.packet.result.stdout.trim()!==String(i))throw fail("Concurrent namespace qualification failed");
            validateSnapshot(result.workspace);
          })));
    });
  }
  async ensureBrowserQualified(){if(this.browserGate)await this.browserGate.ensure();}
  async create(payload){
    const req=parseCreate(payload,this.longCommandsEnabled),id=this.expected(req.scope),hash=this.identity(id,req.scope);
    if((this.personalFilesKey&&req.personalFiles===undefined)||
       (req.personalFiles===true&&(!this.personalFilesKey||req.scope.scopeKind!=="personal")))throw fail("Personal filesystem mode mismatch",409);
    if(this.busy.has(id)||this.sessions.has(id)||this.creating.has(id)||this.sessions.size+this.creating.size>=this.maxSessions)
      throw Object.assign(fail("Computer service capacity occupied",409),{allocationId:id});
    // The signed request has passed scope parsing. Do not claim a session
    // or allow user code before the real browser qualification passes.
    if(this.browserGate){
      try{await this.ensureBrowserQualified();}catch{
        throw Object.assign(fail("Browser qualification unavailable"),{allocationId:id});
      }
      // Capacity may have changed while simultaneous requests shared the gate.
      if(this.busy.has(id)||this.sessions.has(id)||this.creating.has(id)||this.sessions.size+this.creating.size>=this.maxSessions)
        throw Object.assign(fail("Computer service capacity occupied",409),{allocationId:id});
    }
    this.creating.add(id);this.busy.add(id);
    try{
      const row=await this.db.createNamespace(id,hash,this.boot,req.profile,req.ttlSeconds,this.maxSessions);
      this.sessions.set(id,{id,hash,workspace:[],longCommands:req.longCommands===true,ownerKey:req.personalFiles?personalFilesIdentity(req.scope,this.personalFilesKey):null});
      return this.receipt(id,row,"active");
    }catch{throw Object.assign(fail("Namespace allocation unconfirmed"),{allocationId:id});}
    finally{this.creating.delete(id);this.busy.delete(id);}
  }
  async runPersonalProcess(payload){
    if(!this.personalFilesKey||!payload||typeof payload!=="object"||Array.isArray(payload)||
       Object.keys(payload).some(k=>!["scope","tool","arguments"].includes(k)))throw fail("Personal process request rejected",422);
    const scope=parseScope(payload.scope),tool=payload.tool;
    if(scope.scopeKind!=="personal")throw fail("Personal process scope rejected",403);
    const args=parseToolArguments(tool,payload.arguments,this.maxDeadline);
    // The signed per-operation scope is an execution lease, not a computer.
    // Existing durable claims enforce the physical slot and no replay.
    const allocation=await this.create({scope,profile:"coding",ttlSeconds:240,personalFiles:true});
    let output;
    try{
      output=await this.execute(allocation.id,scope,tool,args);
    }finally{
      // A failed or ambiguous cleanup must not turn into a successful receipt.
      const ended=await this.destroy(allocation.id,scope);
      if(ended.destroyed!==true)throw fail("Personal process cleanup unconfirmed");
    }
    return {id:allocation.id,destroyed:true,personal_files:true,output};
  }
  async status(id,scope){
    const hash=this.identity(id,scope),row=await this.db.namespaceStatus(id,hash);
    if(!row)throw fail("Namespace absent",410);
    const local=this.sessions.has(id)&&row.boot_id===this.boot;
    const expired=new Date(row.expires_at).getTime()<=Date.now();
    const state=row.state==="destroyed"?"stopped":
      local&&row.state==="running"&&this.busy.has(id)?"running":
      local&&row.state==="idle"?(expired?"expired":this.busy.has(id)?"busy":"active"):"unknown";
    return this.receipt(id,row,state);
  }
  async find(scope){
    const id=this.expected(scope),hash=this.identity(id,scope),row=await this.db.namespaceStatus(id,hash);
    return {matches:row&&row.state!=="destroyed"?[{id,state:row.state==="idle"?"RUNNING":"UNKNOWN"}]:[],inventory_truncated:false};
  }
  async absent(id,scope){
    const hash=this.identity(id,scope);
    if(this.busy.has(id))return false;
    this.busy.add(id);
    try{
      const absent=await this.db.namespaceAbsent(id,hash,this.boot);
      if(absent)this.sessions.delete(id);
      return absent;
    }finally{this.busy.delete(id);}
  }
  async destroy(id,scope){
    const hash=this.identity(id,scope);
    if(this.busy.has(id))throw fail("Namespace operation busy",409);
    this.busy.add(id);
    try{
      if(!await this.db.destroyNamespace(id,hash,this.boot))throw fail("Namespace termination unconfirmed",409);
      this.sessions.delete(id);
      return {id,state:"stopped",destroyed:true};
    }finally{this.busy.delete(id);}
  }
  async cancelShell(id,rawScope,shellId){
    const hash=this.identity(id,rawScope);
    if(typeof shellId!=="string"||!(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/).test(shellId))
      throw fail("Invalid shell identifier",422);
    const active=this.activeCommands.get(id);
    // Never cancel across owners, replica boots, or execution leases. A
    // miss is not evidence that a previously dispatched command has stopped.
    if(!active)return {state:"not_active",cancelled:false,cleanup_confirmed:false};
    if(active.hash!==hash||active.shellId!==shellId)throw fail("Shell scope rejected",403);
    active.requested=true;
    if(active.requestCancel)active.requestCancel();
    let timer;
    try{
      return await Promise.race([active.settled,new Promise(resolve=>{
        timer=setTimeout(()=>resolve({state:"unconfirmed",cancelled:false,cleanup_confirmed:false,execution_id:active.executionId}),12000);
        timer.unref();
      })]);
    }finally{clearTimeout(timer);}
  }
  async execute(id,scope,tool,rawArgs){
    const hash=this.identity(id,scope),session=this.sessions.get(id);
    const args=parseToolArguments(tool,rawArgs,session?.longCommands===true&&this.longCommandsEnabled?480:this.maxDeadline);
    if(this.busy.has(id)){console.warn("DZ_NAMESPACE_CONFLICT stage=local_busy");throw fail("Namespace operation unavailable",409);}
    if(!session||session.hash!==hash){console.warn("DZ_NAMESPACE_CONFLICT stage=local_session_unavailable");throw fail("Namespace operation unavailable",409);}
    this.busy.add(id);let token=null,exited=false;
    const execution = ["terminal.exec","python.exec"].includes(tool)?{execution_id:crypto.randomUUID(),
      ...(args.shell_id?{shell_id:args.shell_id}:{})}:{};
    let commandState=null,settlement=null;

    try{
      let ownerDisk=null,physicalUid=10001;
      if(session.ownerKey){
        physicalUid=this.ownerUids?await this.db.ownerIdentity(session.ownerKey):10001;
        ownerDisk=await this.prepareDisk(session.ownerKey,physicalUid);
      }
      try{token=await this.db.beginNamespaceTool(id,hash,this.boot);}
      catch(error){if(error?.statusCode===409)console.warn("DZ_NAMESPACE_CONFLICT stage=coordination_begin");throw error;}
      if(tool==="terminal.exec"&&session.ownerKey&&args.shell_id){
        let resolve;
        const settled=new Promise(r=>{resolve=r;});
        commandState={hash,shellId:args.shell_id,executionId:execution.execution_id,requested:false,requestCancel:null,settled,resolve};
        this.activeCommands.set(id,commandState);
      }
      const started=performance.now();
      let result;
      const timeoutSeconds=Math.max(90,(args.timeout_seconds??30)+30);
      result=await observeNamespaceWorkload(tool,observeRoot=>{
        if(session.ownerKey){
          // No owner-wide lock, filesystem snapshot, or restore/capture cycle.
          // Each invocation has its own PID namespace and private temporary state.
          return this.executeNamespace({tool,arguments:args,persistent:true},{ownerDisk,physicalUid,timeoutSeconds,
            onStart:root=>{this.activeRoots.set(id,{...root,owner:session.ownerKey});observeRoot?.(root);},
            onCancelReady:requestCancel=>{
              if(commandState){commandState.requestCancel=requestCancel;if(commandState.requested)requestCancel();}
            }});
        }
        return this.executeNamespace({tool,arguments:args,workspace:session.workspace},{timeoutSeconds,onStart:observeRoot});
      },{enabled:this.profileWorkloads});
      exited=true;
      if(result?.cleanup!==true||typeof result.packet?.ok!=="boolean"||
          result.packet.ok&&(!result.packet.result||typeof result.packet.result!=="object"||Array.isArray(result.packet.result)))throw fail("Invalid tool receipt");
      if(session.ownerKey){
        if(result.persistent!==true||"workspace" in result)throw fail("Direct disk receipt missing");
      }else session.workspace=validateSnapshot(result.workspace);
      const packet=result.packet;
      let capabilities;
      if(!session.capabilitiesSent&&["terminal.exec","python.exec"].includes(tool)){
        try{
          const packages=JSON.parse(await fs.readFile("/opt/dz-python-packages.json","utf8"));
          if(Array.isArray(packages)&&packages.length<=500){
            capabilities={python:"/opt/operly-py/bin/python",web:"/opt/dz-web/node_modules",
              packages:packages.filter(p=>typeof p.name==="string"&&typeof p.version==="string").map(p=>({name:p.name,version:p.version})),
              workspace:session.ownerKey?"persistent":"snapshot",localNetwork:"loopback",
              perFileWriteLimitMiB:256,snapshotLimitBytes:session.ownerKey?null:MAX_WORKSPACE,
              nativeRuntime:{freecadModules:"/usr/lib/freecad-python3/lib",chromium:"/usr/bin/chromium",browserHelper:"from dz_runtime import launch_chromium",webgl:"launch_chromium(p, software_webgl=True)",qtPlatform:"offscreen"}};
            session.capabilitiesSent=true;
          }
        }catch{} // Rollback images need not have the new inventory manifest.
      }
      await this.db.finishNamespaceTool(id,hash,this.boot,token,true);
      token=null;
      if(commandState){
        const cancelled=packet.ok===false&&packet.error_type==="HelperCancelled"&&packet.cancelled===true&&packet.failure_evidence==="supervisor_cancel";
        settlement={state:cancelled?"cancelled":"already_completed",cancelled,cleanup_confirmed:true,execution_id:execution.execution_id};
      }
      console.info("DZ_COMPUTER_OPERATION_MS="+Math.round(performance.now()-started)+" persistent="+Boolean(session.ownerKey));
      if(["python.exec","terminal.exec"].includes(tool)&&packet.ok&&packet.result?.failure_reason){
        const r=packet.result;
        const reasons=new Set(["deadline","file_size_limit","cpu_limit","process_killed","process_signal","nonzero_exit","output_limit","launch_failed"]);
        const categories=new Set(["deadline","file_size_limit","cpu_limit","process_killed","process_signal","browser_binary_missing","headless_display","python_module_missing","native_library_error","workspace_capacity","offline_network","browser_launch_failed","permission_or_policy","memory_allocation","syntax_error","python_import_error","path_missing","command_missing","command_not_executable","unclassified_nonzero","output_limit","launch_failed","descriptor_limit","resource_unavailable"]);
        console.warn("DZ_COMPUTER_PROCESS_FAILURE "+JSON.stringify({operation:tool,reason:reasons.has(r.failure_reason)?r.failure_reason:"other",category:categories.has(r.failure_category)?r.failure_category:"unknown",classification:new Set(["supervisor_output_budget","supervisor_deadline","observed_signal","shell_signal_hint","output_hint","launch_errno"]).has(r.failure_evidence)?r.failure_evidence:"output_hint",
          exitCode:Number.isInteger(r.process_returncode)?r.process_returncode:null,signal:Number.isInteger(r.termination_signal)?r.termination_signal:null,
          shellSignalHint:Number.isInteger(r.shell_signal_hint)?r.shell_signal_hint:null}));
      }
      if(!packet.ok){
        const known=new Set(["WorkspaceSnapshotRejected","HelperDeadline","HelperReceiptUnavailable","HelperCancelled","FileNotFoundError","PermissionError","ValueError","TimeoutError","MemoryError","IsolationError"]);
        console.warn("DZ_COMPUTER_TOOL_FAILURE "+JSON.stringify({operation:tool,errorType:known.has(packet.error_type)?packet.error_type:"ToolError"}));
        return {...execution,...(capabilities?{capabilities}:{}),runtime_state:"active",ok:false,error:String(packet.error||"Computer tool failed").slice(0,2000),error_type:String(packet.error_type||"ToolError").slice(0,100),
          ...(settlement?.cancelled?{cancelled:true,cleanup_confirmed:true,failure_reason:"cancelled",failure_evidence:"supervisor_cancel"}:{})};
      }
      if(!packet.result||typeof packet.result!=="object"||Array.isArray(packet.result))throw fail("Invalid tool result");
      return {...packet.result,...(capabilities?{capabilities}:{}),
        ...execution,runtime_state:"active",ok:true};
    }catch(error){
      if(token&&(exited||error?.exited===true)){try{await this.db.finishNamespaceTool(id,hash,this.boot,token,false);}catch{}}
      this.sessions.delete(id);
      throw error;
    }finally{
      if(commandState){
        this.activeCommands.delete(id);
        commandState.resolve(settlement??{state:"unconfirmed",cancelled:false,cleanup_confirmed:false,execution_id:execution.execution_id});
      }
      this.activeRoots.delete(id);this.busy.delete(id);
    }
  }
  async reap(){
    for(const [id,session] of this.sessions){
      if(this.busy.has(id))continue;
      // A read-only liveness check must not reject an otherwise valid tool
      // request. Only take the exclusive lock when reclamation is necessary.
      const row=await this.db.namespaceStatus(id,session.hash);
      const gone=!row||row.state==="destroyed";
      if(!gone&&new Date(row.expires_at).getTime()>Date.now())continue;
      if(this.busy.has(id)||this.sessions.get(id)!==session)continue;
      this.busy.add(id);
      try{
        if(gone){this.sessions.delete(id);continue;}
        // DB transition still atomically fences running work and checks scope.
        if(await this.db.destroyNamespace(id,session.hash,this.boot))this.sessions.delete(id);
      }finally{this.busy.delete(id);}
    }
  }
}
