// Railway-native namespace executor. No Docker socket/daemon, no nested VM,
// no writable host bind mounts. Bounded independent invocations per service replica.
// Controller holds bounded workspace snapshots, not persistent guest processes.
import crypto from "node:crypto";
import fs from "node:fs/promises";
import {spawn} from "node:child_process";
import {parseCreate,parseScope,parseToolArguments,SCOPED_TOOLS} from "./scope.mjs";
import {coordinationScopeHash} from "./coordination.mjs";

const MAX_PACKET=80*1024*1024, MAX_WORKSPACE=32_000_000, MAX_FILE=20_000_000, MAX_ENTRIES=1024;
const HOST=/^[0-9a-f]{32}$/;
const fail=(message,statusCode=503)=>Object.assign(new Error(message),{statusCode});
export function namespaceId(host,rawScope){
  if(!HOST.test(host||""))throw fail("Invalid namespace service identity");
  return "ns-"+host+"-"+coordinationScopeHash(parseScope(rawScope));
}
export function namespaceArgs(){
  // Only image-owned application paths are visible. Never bind /, /app,
  // /run, host /proc, the service environment, sockets or secret directories.
  return ["--unshare-user","--unshare-pid","--unshare-net","--unshare-ipc","--unshare-uts",
    "--disable-userns","--as-pid-1","--die-with-parent","--new-session",
    "--uid","10001","--gid","10001","--cap-drop","ALL","--clearenv",
    "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/sbin","/sbin",
    "--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64",
    "--ro-bind","/etc/passwd","/etc/passwd","--ro-bind","/etc/group","/etc/group",
    "--ro-bind","/etc/ld.so.cache","/etc/ld.so.cache","--ro-bind-try","/etc/fonts","/etc/fonts",
    "--ro-bind-try","/etc/alternatives","/etc/alternatives",
    "--ro-bind","/opt/operly-py","/opt/operly-py",
    "--ro-bind","/opt/operly-computer-tool.py","/opt/operly-computer-tool.py",
    "--ro-bind","/opt/dz-namespace-guest.py","/opt/dz-namespace-guest.py",
    "--ro-bind","/opt/dz-computer-public.json","/opt/dz-computer-public.json",
    "--proc","/proc","--dev","/dev","--size","100663296","--perms","0700","--tmpfs","/workspace",
    "--size","33554432","--perms","1777","--tmpfs","/tmp",
    "--size","16777216","--perms","1777","--tmpfs","/dev/shm",
    "--setenv","PATH","/usr/bin:/bin","--setenv","HOME","/workspace/work",
    "--setenv","LANG","C.UTF-8","--setenv","OPENBLAS_NUM_THREADS","1",
    "--setenv","OMP_NUM_THREADS","1","--setenv","MKL_NUM_THREADS","1",
    "--setenv","NUMEXPR_NUM_THREADS","1","--remount-ro","/","--chdir","/workspace",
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
export async function runNamespace(input,{timeoutSeconds=90}={}){
  const raw=Buffer.from(JSON.stringify(input));
  if(raw.length>MAX_PACKET)throw fail("Namespace request exceeds bound");
  if(!Number.isInteger(timeoutSeconds)||timeoutSeconds<10||timeoutSeconds>95)throw fail("Invalid namespace deadline");
  return new Promise((resolve,reject)=>{
    // GNU timeout is a separate watchdog. bwrap ties guest PID 1 to its
    // parent's lifetime. Closing the PID namespace kills all descendants.
    const child=spawn("/usr/bin/python3",["-I","-B","-S","/opt/dz-namespace-launch.py",String(process.pid),String(timeoutSeconds),...namespaceArgs()],
      {uid:10001,gid:10001,detached:true,shell:false,stdio:["pipe","pipe","pipe"],
       env:{PATH:"/usr/bin:/bin",LANG:"C.UTF-8"}});
    let chunks=[],bytes=0,stderr=0,overflow=false;
    const kill=()=>{try{process.kill(-child.pid,"SIGKILL");}catch{}};
    const timer=setTimeout(kill,(timeoutSeconds+5)*1000);timer.unref();
    child.stdout.on("data",chunk=>{bytes+=chunk.length;if(bytes>MAX_PACKET){overflow=true;kill();return;}chunks.push(chunk);});
    child.stderr.on("data",chunk=>{stderr+=chunk.length;if(stderr>16384){overflow=true;kill();}});
    child.stdin.on("error",()=>{});
    child.on("error",()=>{clearTimeout(timer);reject(fail("Namespace launch unavailable"));});
    child.on("close",(code,signal)=>{
      clearTimeout(timer);
      if(overflow||code!==0||signal){const error=fail("Namespace execution did not return a verified receipt");error.exited=true;error.exitCode=code;reject(error);return;}
      try{const result=JSON.parse(Buffer.concat(chunks).toString("utf8"));if(result?.cleanup!==true)throw fail("Missing namespace cleanup receipt");resolve(result);}
      catch{const error=fail("Namespace receipt invalid");error.exited=true;reject(error);}
    });
    child.stdin.end(raw);
  });
}
export async function qualifyNamespace(execute=runNamespace){
  // These synthetic inputs are fixed by source, not supplied by users.
  const probe=await execute({probe:true},{timeoutSeconds:40});
  if(probe?.probe!==true||probe.pid!==1||probe.uid!==10001||probe.cleanup!==true)throw fail("Namespace isolation qualification failed");
  for(const name of ["pid","mnt","net","ipc","user","uts"]){
    if(typeof probe.namespaces?.[name]!=="string"||probe.namespaces[name]===await fs.readlink("/proc/self/ns/"+name))throw fail("Namespace boundary readback failed");
  }
  const run=(code,workspace=[])=>execute({tool:"python.exec",arguments:{code,timeout_seconds:15},workspace},{timeoutSeconds:35});
  const a=await run("from pathlib import Path; import os; assert os.getuid()==10001; Path('user-a.txt').write_text('synthetic A'); print(123*456)");
  if(a.packet?.result?.stdout?.trim()!=="56088"||a.packet?.result?.exit_code!==0)throw fail("Namespace Python qualification failed");
  const snapshot=validateSnapshot(a.workspace);
  const b=await run("from pathlib import Path; assert not Path('user-a.txt').exists(); assert not Path('/app').exists(); assert not Path('/var/run/docker.sock').exists(); print('isolated')");
  if(b.packet?.result?.stdout?.trim()!=="isolated"||b.packet?.result?.exit_code!==0)throw fail("Cross-user filesystem qualification failed");
  const detached=await execute({tool:"terminal.exec",arguments:{command:"setsid bash -c 'exec -a dz-namespace-detached sleep 120' </dev/null >/dev/null 2>&1 & printf launched",timeout_seconds:10},workspace:snapshot},{timeoutSeconds:30});
  if(detached.packet?.result?.stdout!=="launched"||detached.packet?.result?.exit_code!==0||detached.cleanup!==true)throw fail("Detached process cleanup qualification failed");
  const restored=await run("from pathlib import Path; assert Path('user-a.txt').read_text()=='synthetic A'; print('restored')",validateSnapshot(detached.workspace));
  if(restored.packet?.result?.stdout?.trim()!=="restored"||restored.packet?.result?.exit_code!==0)throw fail("Workspace handoff qualification failed");
  console.log("DZ_NAMESPACE_QUALIFIED python=pass cross_user=pass descendant_cleanup=pass workspace=pass");
}
// Personal filesystem identity deliberately excludes conversation/run/worker IDs.
export function personalFilesIdentity(scope,key){
  const parsed=parseScope(scope);
  if(parsed.scopeKind!=="personal"||!Buffer.isBuffer(key)||key.length!==32)throw fail("Personal filesystem authority unavailable");
  return crypto.createHmac("sha256",crypto.createHmac("sha256",key).update("dz-personal-files-identity-v1").digest()).update(parsed.principalId).digest("hex");
}
export function sealPersonalFiles(snapshot,key,ownerKey){
  const raw=Buffer.from(JSON.stringify(validateSnapshot(snapshot)));
  if(raw.length>MAX_PACKET)throw fail("Personal filesystem exceeds storage bound");
  const nonce=crypto.randomBytes(12),cipher=crypto.createCipheriv("aes-256-gcm",crypto.createHmac("sha256",key).update("dz-personal-files-encryption-v1").digest(),nonce);
  cipher.setAAD(Buffer.from("dz-personal-files-v1:"+ownerKey));
  const body=Buffer.concat([cipher.update(raw),cipher.final()]);
  return Buffer.concat([nonce,cipher.getAuthTag(),body]);
}
export function openPersonalFiles(blob,key,ownerKey){
  if(blob===null)return [];
  if(!Buffer.isBuffer(blob)||blob.length<28||blob.length>MAX_PACKET+28)throw fail("Personal filesystem record invalid");
  const decipher=crypto.createDecipheriv("aes-256-gcm",crypto.createHmac("sha256",key).update("dz-personal-files-encryption-v1").digest(),blob.subarray(0,12));
  decipher.setAAD(Buffer.from("dz-personal-files-v1:"+ownerKey));decipher.setAuthTag(blob.subarray(12,28));
  return validateSnapshot(JSON.parse(Buffer.concat([decipher.update(blob.subarray(28)),decipher.final()]).toString("utf8")));
}

export class NamespaceComputerBackend{
  constructor({host,coordination,execute=runNamespace,maxSessions=1,personalFilesKey=null}={}){
    if(!HOST.test(host||"")||!coordination||!Number.isInteger(maxSessions)||maxSessions<1||maxSessions>8)throw fail("Namespace service configuration unavailable");
    this.host=host;this.db=coordination;this.executeNamespace=execute;this.boot=crypto.randomUUID();
    if(personalFilesKey!==null&&(!Buffer.isBuffer(personalFilesKey)||personalFilesKey.length!==32))throw fail("Personal filesystem key unavailable");
    this.personalFilesKey=personalFilesKey;
    this.maxSessions=maxSessions;this.sessions=new Map();this.busy=new Set();this.creating=new Set();
  }
  expected(scope){return namespaceId(this.host,scope);}
  identity(id,rawScope){const scope=parseScope(rawScope);if(id!==this.expected(scope))throw fail("Namespace scope rejected",403);return coordinationScopeHash(scope);}
  receipt(id,row,state){return {id,session_id:id,state,expired:new Date(row.expires_at).getTime()<=Date.now(),expires_at:new Date(row.expires_at).toISOString(),
    isolation:"railway_linux_namespace_v1",provider:"railway-service",profile:row.profile,network_policy:"off",private_network:false,personal_files:!!this.personalFilesKey,tools:SCOPED_TOOLS};}
  async init(){
    const bwrap=await fs.stat("/usr/bin/bwrap");
    if(process.getuid?.()!==0||!bwrap.isFile()||bwrap.uid!==0||(bwrap.mode&0o6022))throw fail("Unprivileged namespace launcher policy unavailable");
    await qualifyNamespace(this.executeNamespace);
    if(this.personalFilesKey)await this.db.initPersonalFiles(crypto.createHmac('sha256',this.personalFilesKey).update('dz-personal-files-key-check-v1').digest('hex'));
    // Qualify independent, simultaneous guests before enabling a larger host.
    if(this.maxSessions>1){
      await Promise.all(Array.from({length:this.maxSessions},(_,i)=>
        this.executeNamespace({tool:"python.exec",arguments:{code:"from pathlib import Path; p=Path('session-probe'); assert not p.exists(); p.write_text('"+i+"'); print(p.read_text())",timeout_seconds:15},workspace:[]},{timeoutSeconds:40})
          .then(result=>{
            if(result?.cleanup!==true||result.packet?.ok!==true||result.packet?.result?.exit_code!==0||result.packet.result.stdout.trim()!==String(i))throw fail("Concurrent namespace qualification failed");
            validateSnapshot(result.workspace);
          })));
    }
  }
  async create(payload){
    const req=parseCreate(payload),id=this.expected(req.scope),hash=this.identity(id,req.scope);
    if(Boolean(req.personalFiles)!==Boolean(this.personalFilesKey)||req.personalFiles&&req.scope.scopeKind!=="personal")throw fail("Personal filesystem mode mismatch",409);
    if(this.busy.has(id)||this.sessions.has(id)||this.creating.has(id)||this.sessions.size+this.creating.size>=this.maxSessions)
      throw Object.assign(fail("Computer service capacity occupied",409),{allocationId:id});
    this.creating.add(id);this.busy.add(id);
    try{
      const row=await this.db.createNamespace(id,hash,this.boot,req.profile,req.ttlSeconds,this.maxSessions);
      this.sessions.set(id,{id,hash,workspace:[],ownerKey:this.personalFilesKey?personalFilesIdentity(req.scope,this.personalFilesKey):null});
      return this.receipt(id,row,"active");
    }catch{throw Object.assign(fail("Namespace allocation unconfirmed"),{allocationId:id});}
    finally{this.creating.delete(id);this.busy.delete(id);}
  }
  async status(id,scope){
    const hash=this.identity(id,scope),row=await this.db.namespaceStatus(id,hash);
    if(!row)throw fail("Namespace absent",410);
    const active=this.sessions.has(id)&&row.boot_id===this.boot&&row.state==="idle"&&new Date(row.expires_at).getTime()>Date.now();
    return this.receipt(id,row,active?"active":row.state==="destroyed"?"stopped":"expired");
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
  async execute(id,scope,tool,rawArgs){
    const hash=this.identity(id,scope),args=parseToolArguments(tool,rawArgs),session=this.sessions.get(id);
    if(this.busy.has(id)||!session||session.hash!==hash)throw fail("Namespace operation unavailable",409);
    this.busy.add(id);let token=null,exited=false;
    try{
      token=await this.db.beginNamespaceTool(id,hash,this.boot);
      const run=async workspace=>{
        const result=await this.executeNamespace({tool,arguments:args,workspace});
        exited=true;
        if(result?.cleanup!==true||typeof result.packet?.ok!=="boolean"||
          result.packet.ok&&(!result.packet.result||typeof result.packet.result!=="object"||Array.isArray(result.packet.result)))throw fail("Invalid tool receipt");
        return {snapshot:validateSnapshot(result.workspace),packet:result.packet};
      };
      const started=performance.now();
      let packet;
      if(session.ownerKey){
        packet=await this.db.withPersonalFiles(session.ownerKey,async blob=>{
          const workspace=openPersonalFiles(blob,this.personalFilesKey,session.ownerKey);
          const result=await run(workspace);
          // Avoid rewriting an unchanged filesystem on reads or computations.
          const changed=JSON.stringify(workspace)!==JSON.stringify(result.snapshot);
          return {snapshot:changed?sealPersonalFiles(result.snapshot,this.personalFilesKey,session.ownerKey):null,result:result.packet};
        });
      }else{
        const result=await run(session.workspace);packet=result.packet;session.workspace=result.snapshot;
      }
      await this.db.finishNamespaceTool(id,hash,this.boot,token,true);
      token=null;
      console.info("DZ_COMPUTER_OPERATION_MS="+Math.round(performance.now()-started)+" persistent="+Boolean(session.ownerKey));
      if(!packet.ok)return {runtime_state:"active",ok:false,error:String(packet.error||"Computer tool failed").slice(0,2000),error_type:String(packet.error_type||"ToolError").slice(0,100)};
      if(!packet.result||typeof packet.result!=="object"||Array.isArray(packet.result))throw fail("Invalid tool result");
      return {...packet.result,runtime_state:"active",ok:true};
    }catch(error){
      if(token&&(exited||error?.exited===true)){try{await this.db.finishNamespaceTool(id,hash,this.boot,token,false);}catch{}}
      this.sessions.delete(id);
      throw error;
    }finally{this.busy.delete(id);}
  }
  async reap(){
    for(const [id,session] of this.sessions){
      if(this.busy.has(id))continue;
      this.busy.add(id);
      try{
        const row=await this.db.namespaceStatus(id,session.hash);
        if(!row||row.state==="destroyed"){this.sessions.delete(id);continue;}
        if(new Date(row.expires_at).getTime()<=Date.now()&&await this.db.destroyNamespace(id,session.hash,this.boot))this.sessions.delete(id);
      }finally{this.busy.delete(id);}
    }
  }
}
