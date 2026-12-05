// Dedicated-host OCI runtime. The Docker socket belongs only to this trusted
// controller; never mount it, host paths, or control-plane credentials in a job.
// Scope and expiry are daemon-owned labels, not files inside a user workspace.
import crypto from "node:crypto";
import fs from "node:fs/promises";
import { spawn } from "node:child_process";
import { parseCreate, parseScope, parseToolArguments, SCOPED_TOOLS } from "./scope.mjs";
import { coordinationScopeHash } from "./coordination.mjs";

const HOST_ID=/^[a-f0-9]{32}$/;
const IMAGE_ID=/^sha256:[a-f0-9]{64}$/;
const HASH=/^[a-f0-9]{64}$/;
const PREFIX="com.dragonzpyder.";
const MEMORY=1024*1024*1024;
const PIDS=128;
const CPU=1000000000;
const MAX_RESULT=25*1024*1024;
const TMPFS=Object.freeze({
  "/workspace/work":"rw,nosuid,nodev,size=384m,mode=0700,uid=10001,gid=10001",
  "/workspace/.operly":"rw,nosuid,nodev,noexec,size=64m,mode=0700,uid=10001,gid=10001",
  "/tmp":"rw,nosuid,nodev,noexec,size=64m,mode=1777",
});
const USER="10001:10001";
const HELPER="/opt/operly-computer-tool.py";
const fail=(message,statusCode=503)=>Object.assign(new Error(message),{statusCode});
const hash=value=>crypto.createHash("sha256").update(value).digest("hex");
const caps=values=>(values||[]).map(v=>String(v).replace(/^CAP_/,"")).sort().join(",");
const cleanupScript='for i in 1 2 3 4 5; do pkill -KILL -u 10001; r=$?; [ "$r" -le 1 ] || exit 71; sleep 0.1; pgrep -u 10001 >/dev/null; r=$?; [ "$r" = 1 ] && exit 0; [ "$r" = 0 ] || exit 72; done; exit 73';
export function containerId(hostId,rawScope) {
  if (!HOST_ID.test(hostId)) throw fail("Invalid container host identity");
  return "ctr-"+hostId+"-"+coordinationScopeHash(parseScope(rawScope));
}
export function containerHostId(daemonId) {
  if (typeof daemonId!=="string"||!daemonId.trim()) throw fail("Docker daemon identity unavailable");
  return hash(daemonId).slice(0,32);
}
export function assertDockerHost(info,hostId) {
  const security=info?.SecurityOptions||[];
  if (containerHostId(info?.ID)!==hostId || info.CgroupVersion!=="2" ||
      info.CgroupDriver!=="systemd" || !security.some(x=>x==="name=rootless") ||
      !security.some(x=>x==="name=seccomp,profile=builtin") ||
      info.MemoryLimit!==true || info.SwapLimit!==true ||
      info.CpuCfsQuota!==true || info.PidsLimit!==true) {
    throw fail("Dedicated rootless Docker host policy unavailable");
  }
}
export function dockerCreateArgs({name,hostId,scopeHash,expiry,profile,image,ttl}) {
  const args=["container","create","--name",name,"--pull","never",
    "--label",PREFIX+"host="+hostId,"--label",PREFIX+"scope="+scopeHash,
    "--label",PREFIX+"expiry="+String(expiry),"--label",PREFIX+"profile="+profile,
    "--network","none","--read-only","--user","0:0","--init",
    "--cap-drop","ALL","--cap-add","KILL","--security-opt","no-new-privileges=true",
    "--pids-limit",String(PIDS),"--memory",String(MEMORY),"--memory-swap",String(MEMORY),
    "--cpus","1","--ipc","private","--cgroupns","private","--shm-size","64m",
    "--restart","no","--log-driver","none","--no-healthcheck",
    "--ulimit","nofile=1024:1024","--ulimit","core=0:0",
    "--env","HOME=/workspace/work","--env","LANG=C.UTF-8",
    "--env","PYTHONNOUSERSITE=1","--env","TMPDIR=/workspace/.operly/tmp"];
  for (const [target,options] of Object.entries(TMPFS)) args.push("--tmpfs",target+":"+options);
  return [...args,"--entrypoint","/usr/bin/sleep",image,String(ttl)];
}
function assertIsolation(record,image) {
  const h=record?.HostConfig||{}, c=record?.Config||{};
  if (record?.Image!==image || h.Privileged!==false || h.NetworkMode!=="none" ||
      h.ReadonlyRootfs!==true || h.PidMode || h.IpcMode!=="private" ||
      h.CgroupnsMode!=="private" || h.Memory!==MEMORY || h.MemorySwap!==MEMORY ||
      h.NanoCpus!==CPU || h.PidsLimit!==PIDS || h.RestartPolicy?.Name!=="no" ||
      h.LogConfig?.Type!=="none" || caps(h.CapDrop)!=="ALL" || caps(h.CapAdd)!=="KILL" ||
      !(h.SecurityOpt||[]).includes("no-new-privileges=true") ||
      (h.Binds||[]).length || (h.Mounts||[]).length ||
      (h.Devices||[]).length || (h.DeviceRequests||[]).length ||
      (record.Mounts||[]).some(m=>m.Type!=="tmpfs") ||
      Object.keys(c.Volumes||{}).length || c.User!=="0:0" ||
      Object.keys(h.Tmpfs||{}).length!==Object.keys(TMPFS).length ||
      Object.entries(TMPFS).some(([k,v])=>h.Tmpfs?.[k]!==v)) {
    throw fail("Container isolation readback rejected");
  }
}
function command(socket,args,{input,timeout=15000,maxBytes=MAX_RESULT}={}) {
  return new Promise((resolve,reject)=>{
    const child=spawn("/usr/bin/docker",args,{shell:false,stdio:["pipe","pipe","pipe"],
      env:{PATH:"/usr/bin:/bin",HOME:process.env.HOME||"/nonexistent",DOCKER_HOST:"unix://"+socket,LANG:"C.UTF-8"}});
    let stdout=[],stderr=[],size=0,failed=false;
    const stop=message=>{if(failed)return;failed=true;child.kill("SIGKILL");reject(fail(message));};
    const timer=setTimeout(()=>stop("Container engine deadline exceeded"),timeout);
    const append=(target,chunk)=>{size+=chunk.length;if(size>maxBytes){stop("Container engine output bound exceeded");return;}target.push(chunk);};
    child.stdout.on("data",chunk=>append(stdout,chunk));
    child.stderr.on("data",chunk=>append(stderr,chunk));
    child.on("error",()=>{clearTimeout(timer);stop("Container engine unavailable");});
    child.stdin.on("error",()=>{});
    child.on("close",(code,signal)=>{clearTimeout(timer);if(failed)return;if(signal||code===null){stop("Container engine outcome unconfirmed");return;}
      resolve({code,stdout:Buffer.concat(stdout).toString("utf8"),stderr:Buffer.concat(stderr).toString("utf8")});});
    child.stdin.end(input);
  });
}
export class DockerComputerBackend {
  constructor({socket,hostId,image,maxSessions=4,engine}={}) {
    if (!HOST_ID.test(hostId||"") || !IMAGE_ID.test(image||"") ||
        !/^\/run\/user\/\d+\/docker\.sock$/.test(socket||"") ||
        !Number.isInteger(maxSessions) || maxSessions<1 || maxSessions>8) throw fail("Invalid dedicated container host configuration");
    this.hostId=hostId;this.image=image;this.socket=socket;this.maxSessions=maxSessions;
    this.engine=engine||((args,options)=>command(socket,args,options));
    this.busy=new Set();this.creating=false;
  }
  static fromEnvironment() {
    return new DockerComputerBackend({socket:process.env.DRAGONZPYDER_DOCKER_SOCKET,
      hostId:process.env.DRAGONZPYDER_CONTAINER_HOST_ID,image:process.env.DRAGONZPYDER_CONTAINER_IMAGE_ID,
      maxSessions:Number(process.env.DRAGONZPYDER_CONTAINER_MAX_SESSIONS||4)});
  }
  async call(args,options) {
    const result=await this.engine(args,options);
    if (result.code!==0) throw fail("Container engine operation unconfirmed");
    return result.stdout;
  }
  async host() {
    assertDockerHost(JSON.parse(await this.call(["info","--format","{{json .}}"],{maxBytes:1024*1024})),this.hostId);
  }
  async init() {
    const uid=process.getuid?.();
    const socket=await fs.lstat(this.socket);
    if (!uid || this.socket!=="/run/user/"+uid+"/docker.sock" || !socket.isSocket() || socket.uid!==uid) throw fail("Rootless local Docker socket required");
    await this.host();
    const [image]=JSON.parse(await this.call(["image","inspect",this.image],{maxBytes:1024*1024}));
    if (image?.Id!==this.image || Object.keys(image.Config?.Volumes||{}).length) throw fail("Pinned job image unavailable or declares volumes");
    await this.reap();
  }
  expected(rawScope) {return containerId(this.hostId,rawScope);}
  checkId(id,scope) {if(id!==this.expected(scope))throw fail("Container scope rejected",403);}
  async inspect(id) {
    // Successful exact-name inventory is required. A generic inspect error
    // or disconnected engine is never a positive absence receipt.
    if (!new RegExp("^ctr-"+this.hostId+"-[a-f0-9]{64}$").test(id)) throw fail("Container host scope rejected",403);
    const names=(await this.call(["container","ls","--all","--filter","name=^/"+id+"$","--format","{{.Names}}"],{maxBytes:8192})).trim().split(/\s+/).filter(Boolean);
    if (!names.length) return null;
    if (names.length!==1 || names[0]!==id) throw fail("Container inventory ambiguous");
    const [record]=JSON.parse(await this.call(["container","inspect",id],{maxBytes:1024*1024}));
    if (record?.Name!=="/"+id) throw fail("Container identity unavailable");
    return record;
  }
  verify(record,id,scope,{allowExpired=false}={}) {
    this.checkId(id,scope);
    if (!record) throw fail("Container session absent",410);
    const labels=record.Config?.Labels||{};
    const expiry=Number(labels[PREFIX+"expiry"]);
    if (labels[PREFIX+"host"]!==this.hostId ||
        labels[PREFIX+"scope"]!==coordinationScopeHash(parseScope(scope)) ||
        !Number.isSafeInteger(expiry) || !["general","coding","data"].includes(labels[PREFIX+"profile"])) throw fail("Container scope rejected",403);
    if (!allowExpired && expiry<=Date.now()) throw fail("Container session expired",410);
    return {expiry,profile:labels[PREFIX+"profile"]};
  }
  receipt(id,meta,state) {
    return {id,session_id:id,state,expired:meta.expiry<=Date.now(),expires_at:new Date(meta.expiry).toISOString(),
      isolation:"rootless_oci_container_v1",provider:"docker",profile:meta.profile,
      network_policy:"off",private_network:false,tools:SCOPED_TOOLS};
  }
  async create(payload,{authorizeCreate=async()=>{}}={}) {
    const req=parseCreate(payload),id=this.expected(req.scope);
    if(this.creating)throw Object.assign(fail("Container allocation busy",409),{allocationId:id});
    this.creating=true;
    let attempted=false;
    try {
      await this.host();
      if(await this.inspect(id))throw fail("Container allocation already exists",409);
      const current=(await this.call(["container","ls","--all","--filter","label="+PREFIX+"host="+this.hostId,"--format","{{.Names}}"],{maxBytes:65536})).trim().split(/\s+/).filter(Boolean);
      if(current.length>=this.maxSessions)throw fail("Dedicated container host capacity exhausted",409);
      const expiry=Date.now()+req.ttlSeconds*1000;
      await authorizeCreate();
      attempted=true;
      await this.call(dockerCreateArgs({name:id,hostId:this.hostId,scopeHash:coordinationScopeHash(req.scope),
        expiry,profile:req.profile,image:this.image,ttl:req.ttlSeconds}));
      const record=await this.inspect(id);
      this.verify(record,id,req.scope);assertIsolation(record,this.image);
      await authorizeCreate();
      await this.call(["container","start",id]);
      // Execute the same nonroot Python helper used by real tools. Its
      // inherited syscall filter must deny sockets, and packages must load.
      const probe=await this.call(["container","exec","--user",USER,id,"/usr/bin/python3","-I","-B","-S",HELPER,"--offline-probe"],{timeout:25000,maxBytes:16384});
      if(probe.trim()!=="DZ_OFFLINE_KERNEL_PROBE_PASS")throw fail("Container isolation probe failed");
      const capsProbe=await this.call(["container","exec","--user",USER,id,"/bin/sh","-c","test \"$(id -u)\" = 10001 && grep -q '^CapEff:[[:space:]]*0000000000000000$' /proc/self/status && grep -q '^NoNewPrivs:[[:space:]]*1$' /proc/self/status && printf ok"],{maxBytes:4096});
      if(capsProbe!=="ok")throw fail("Container privilege probe failed");
      await authorizeCreate();
      const ready=await this.inspect(id);
      const meta=this.verify(ready,id,req.scope);
      assertIsolation(ready,this.image);
      if(ready.State?.Running!==true)throw fail("Container not running");
      return this.receipt(id,meta,"active");
    } catch(error) {
      // Keep the deterministic ID even if the create response was lost.
      // Never claim absence based on a timeout or a failed cleanup attempt.
      if(attempted){try{const r=await this.inspect(id);if(r){this.verify(r,id,req.scope,{allowExpired:true});await this.remove(id);}}catch{}}
      throw Object.assign(fail("Container allocation outcome unconfirmed"),{allocationId:id});
    } finally {this.creating=false;}
  }
  async status(id,scope) {
    await this.host();const r=await this.inspect(id);const meta=this.verify(r,id,scope,{allowExpired:true});
    assertIsolation(r,this.image);
    return this.receipt(id,meta,meta.expiry<=Date.now()?"expired":r.State?.Running===true?"active":"stopped");
  }
  async find(scope) {
    await this.host();const id=this.expected(scope),record=await this.inspect(id);
    if(!record)return {matches:[],inventory_truncated:false};
    this.verify(record,id,scope,{allowExpired:true});
    return {matches:[{id,state:record.State?.Running===true?"RUNNING":"STOPPED"}],inventory_truncated:false};
  }
  async absent(id,scope) {
    this.checkId(id,scope);await this.host();
    const record=await this.inspect(id);
    if(record){this.verify(record,id,scope,{allowExpired:true});return false;}
    await this.host();return true;
  }
  async remove(id) {
    await this.call(["container","rm","--force",id]);
    if(await this.inspect(id))throw fail("Container removal unconfirmed");
  }
  async destroy(id,scope) {
    this.checkId(id,scope);await this.host();
    if(this.busy.has(id))throw fail("Container operation busy",409);
    const r=await this.inspect(id);this.verify(r,id,scope,{allowExpired:true});
    await this.remove(id);await this.host();
    return {id,state:"stopped",destroyed:true};
  }
  async execute(id,scope,tool,rawArgs) {
    this.checkId(id,scope);
    if(this.busy.has(id))throw fail("Container operation busy",409);
    this.busy.add(id);
    let authorized=false;
    try{
      await this.host();const r=await this.inspect(id);this.verify(r,id,scope);assertIsolation(r,this.image);
      if(r.State?.Running!==true)throw fail("Container is not running",410);
      const args=parseToolArguments(tool,rawArgs);authorized=true;
      const timeout=Math.min(75,Math.max(20,Number(args.timeout_seconds||30)+15))*1000;
      // JSON only over stdin. Never interpolate user code into a host shell.
      const result=await this.engine(["container","exec","-i","--user",USER,"--workdir","/workspace/work",
        id,"/usr/bin/python3","-I","-B","-S",HELPER,tool,"/dev/stdin"],{input:JSON.stringify(args),timeout,maxBytes:MAX_RESULT});
      // This fixed root control operation runs ONLY inside this container's
      // PID namespace. Kill even double-forked or setsid descendants; failure
      // requires destruction rather than returning a reusable computer.
      await this.call(["container","exec","--user","0:0",id,"/bin/sh","-c",cleanupScript],{timeout:5000,maxBytes:16384});
      if(![0,1].includes(result.code))throw fail("Container tool outcome unconfirmed");
      let packet;try{packet=JSON.parse(result.stdout);}catch{throw fail("Invalid container tool output",502);}
      if(typeof packet?.ok!=="boolean" || (packet.ok&&result.code!==0) || (!packet.ok&&result.code!==1))throw fail("Invalid container tool receipt",502);
      if(!packet.ok)return {runtime_state:"active",ok:false,error:String(packet.error||"Computer tool failed").slice(0,2000),error_type:String(packet.error_type||"ToolError").slice(0,100)};
      if(!packet.result||typeof packet.result!=="object"||Array.isArray(packet.result))throw fail("Invalid container tool result",502);
      return {...packet.result,runtime_state:"active",ok:true};
    } catch(error) {
      if(authorized){try{await this.remove(id);}catch{console.warn("DZ_CONTAINER_TERMINATION_UNCONFIRMED");}}
      throw error;
    } finally {this.busy.delete(id);}
  }
  async reap() {
    await this.host();
    const names=(await this.call(["container","ls","--all","--filter","label="+PREFIX+"host="+this.hostId,"--format","{{.Names}}"],{maxBytes:65536})).trim().split(/\s+/).filter(Boolean);
    for(const id of names.slice(0,32)){
      if(this.busy.has(id)||!new RegExp("^ctr-"+this.hostId+"-[a-f0-9]{64}$").test(id))continue;
      try{
        const r=await this.inspect(id),labels=r?.Config?.Labels||{},expiry=Number(labels[PREFIX+"expiry"]);
        if(!r||labels[PREFIX+"host"]!==this.hostId||!HASH.test(labels[PREFIX+"scope"]||"")||
           id!=="ctr-"+this.hostId+"-"+labels[PREFIX+"scope"]||!Number.isSafeInteger(expiry))continue;
        if(expiry<=Date.now()||r.State?.Status==="exited"||r.State?.Status==="dead")await this.remove(id);
      }catch{console.warn("DZ_CONTAINER_REAPER_UNCONFIRMED");}
    }
  }
}
