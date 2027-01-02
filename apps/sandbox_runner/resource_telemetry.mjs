// Fixed numeric host observations, no PID names, command lines or user paths.
// Never polls from outside the running service; sampling cannot wake a sleeping replica.
import fs from "node:fs/promises";
import {execFile} from "node:child_process";
import {promisify} from "node:util";
import crypto from "node:crypto";
const epoch=crypto.randomUUID(), startup={},latestWorkloads={};
let latestReclaim=null;
const stages=new Set(["coordination","namespace_coordination","computer_qualification","namespace_network","python_workspace","fresh_guest_browser","fresh_guest_isolation","descendant_cleanup","workspace_handoff","snapshot_rollback","personal_disk","concurrent_guests"]);
export function startupObservation(stage,outcome,ms){
  if(stages.has(stage)&&Number.isFinite(ms)&&ms>=0)startup[stage]={ms:Math.round(ms),ok:outcome==="pass"};
}
const read=async p=>{try{return await fs.readFile(p,"utf8");}catch{return null;}};
const numeric=s=>s!==null&&/^\d+$/.test(s.trim())?Number(s.trim()):null;
export function parseMemoryStat(raw){
  const rows=Object.fromEntries((raw||"").split("\n").map(x=>x.split(" ")));
  return Object.fromEntries(["anon","file","inactive_file","active_file","slab","kernel","shmem"].map(k=>[k,numeric(rows[k]??null)]));
}
// Shared cgroup observations: not per-process attribution or a billing receipt.
export async function memorySnapshot(base="/sys/fs/cgroup"){
  const [current,stat]=await Promise.all([read(base+"/memory.current"),read(base+"/memory.stat")]);
  return {memory_current:numeric(current),...parseMemoryStat(stat)};
}

// CPU and block I/O counters are cgroup-wide, not individual process charges.
export async function resourceCounters(base="/sys/fs/cgroup"){
  const [memory,cpu,io]=await Promise.all([memorySnapshot(base),read(base+"/cpu.stat"),read(base+"/io.stat")]);
  const usage=numeric(cpu?.match(/^usage_usec (\d+)$/m)?.[1]??null);
  const sum=key=>io===null||!io.trim()?null:[...io.matchAll(new RegExp("(?:^|\\s)"+key+"=(\\d+)","g"))].reduce((a,m)=>a+Number(m[1]),0);
  return {...memory,cpu_usec:usage,io_read_bytes:sum("rbytes"),io_write_bytes:sum("wbytes")};
}

// Read only numeric identities and a bounded launcher descendant tree. This is
// sampled main-thread children, not a complete process census or unique RSS.
export async function workloadProcessSnapshot(root){
  if(!Number.isSafeInteger(root?.pid)||root.pid<=0)return null;
  const rootStat=await read("/proc/"+root.pid+"/stat");
  if(parseProcessStat(rootStat)?.start!==root.start)return null;
  const pending=[{pid:root.pid,parent:null}],seen=new Set();let rss=0,count=0;
  while(pending.length&&seen.size<64){
    const {pid,parent}=pending.shift();
    if(seen.has(pid))continue;seen.add(pid);
    const base="/proc/"+pid;
    const [stat,status,children]=await Promise.all([read(base+"/stat"),read(base+"/status"),read(base+"/task/"+pid+"/children")]);
    const identity=parseProcessStat(stat);
    if(!identity||(parent===null?identity.start!==root.start:identity.parent!==parent))continue;
    const value=status?.match(/^VmRSS:\s+(\d+)\s+kB/m);
    if(value){count++;rss+=Number(value[1])*1024;}
    for(const child of (children||"").split(/\s+/).slice(0,64)){
      const n=Number(child);if(Number.isSafeInteger(n)&&n>0&&!seen.has(n)&&pending.length<64)pending.push({pid:n,parent:pid});
    }
  }
  return count?{rss_sum:rss,processes:count}:null;
}

// Optional profiling of the actual namespace invocation. Never delay it by an
// idle settling interval, never log arguments/output/PIDs or change its result.
export async function observeNamespaceWorkload(tool,invoke,{enabled=false,snapshot=resourceCounters,
  processSnapshot=workloadProcessSnapshot,intervalMs=250,emit=row=>console.info("DZ_COMPUTER_WORKLOAD_RESOURCE "+JSON.stringify(row))}={}){
  if(!enabled||!["python.exec","terminal.exec"].includes(tool))return invoke(null);
  let root=null,peakRSS=null,peakProcesses=null,samples=0,pending=null,stopped=false;
  const safe=async()=>{try{return await snapshot()||{};}catch{return {};}};
  const before=await safe(),peak={...before},started=performance.now();
  const tick=async()=>{
    const row=await safe();if(stopped)return;
    for(const k of ["memory_current","anon","file"])if(Number.isFinite(row[k]))peak[k]=Math.max(peak[k]??0,row[k]);
    samples++;
    try{
      const proc=await processSnapshot(root);
      if(proc&&!stopped){peakRSS=Math.max(peakRSS??0,proc.rss_sum);peakProcesses=Math.max(peakProcesses??0,proc.processes);}
    }catch{}
  };
  const timer=setInterval(()=>{if(!pending)pending=tick().catch(()=>{}).finally(()=>{pending=null;});},intervalMs);timer.unref();
  let receipt;
  try{receipt=await invoke(value=>{root=value;});return receipt;}
  finally{
    const duration_ms=Math.round(performance.now()-started);
    stopped=true;clearInterval(timer);
    try{
      const after=await safe(),delta=k=>Number.isFinite(before[k])&&Number.isFinite(after[k])?after[k]-before[k]:null;
      const peak_memory_bytes=Number.isFinite(peak.memory_current)?Math.max(peak.memory_current,after.memory_current??0):after.memory_current??null;
      const r=receipt?.packet?.result;
      const nonnegativeDelta=k=>{const n=delta(k);return n!==null&&n>=0?n:null;};
      const row={duration_ms,ok:receipt?.cleanup===true&&receipt?.packet?.ok===true&&r?.exit_code===0,cleanup:receipt?.cleanup===true,
        memory_before_bytes:before.memory_current??null,peak_memory_bytes,memory_after_bytes:after.memory_current??null,
        file_delta_bytes:delta("file"),anon_delta_bytes:delta("anon"),cpu_usec:nonnegativeDelta("cpu_usec"),read_bytes:nonnegativeDelta("io_read_bytes"),write_bytes:nonnegativeDelta("io_write_bytes"),
        peak_rss_sum_bytes:peakRSS,peak_processes:peakProcesses,samples};
      latestWorkloads[tool]=row;emit({tool,...row});
    }catch{} // Telemetry is never execution authority.
  }
}

// A fixed, bounded sample interval captures observed peaks, not an exact peak.
export async function measureMemory(action,{snapshot=memorySnapshot,intervalMs=100,settleMs=1000}={}){
  const before=await snapshot(),peak={...before};
  const absorb=row=>{for(const [key,value] of Object.entries(row))if(Number.isFinite(value))
    peak[key]=Number.isFinite(peak[key])?Math.max(peak[key],value):value;};
  const started=performance.now();
  let pending=null, result, error, failed=false;
  const timer=setInterval(()=>{if(!pending)pending=snapshot().then(absorb,()=>{}).finally(()=>{pending=null;});},intervalMs);
  try{result=await action();}catch(e){failed=true;error=e;}
  finally{clearInterval(timer);if(pending)await pending;}
  const duration_ms=Math.round(performance.now()-started),after=await snapshot();absorb(after);
  if(settleMs>0)await new Promise(resolve=>setTimeout(resolve,settleMs));
  const settled=await snapshot();absorb(settled);
  return {result,error,failed,measurement:{duration_ms,before,peak,after,settled}};
}

const MiB=1024*1024;
const exec=promisify(execFile);
// Only image-owned paths with live Railway evidence. Never use a model-supplied
// pathname, guest workspace, directory sweep, or global kernel cache control.
// Blender removed from the image; never attempt an advisory syscall on it.
const cacheTargets=["chromium"];
const adviceProgram=String.raw`
import os, stat, sys
paths={"chromium":"/usr/lib/chromium/chromium"}
path=os.path.realpath(paths[sys.argv[1]])
if not path.startswith("/usr/"): raise ValueError("not image-owned")
fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
try:
    info=os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022:
        raise ValueError("unsafe file")
    page=os.sysconf("SC_PAGE_SIZE")
    size=min(info.st_size,64*1024*1024)//page*page
    if size<=0: raise ValueError("empty range")
    os.posix_fadvise(fd,0,size,os.POSIX_FADV_DONTNEED)
    print(size)
finally:
    os.close(fd)
`;
export async function adviseImageCache(app){
  if(!cacheTargets.includes(app))throw Error("Unknown cache target");
  const {stdout}=await exec("/usr/bin/python3",["-I","-S","-c",adviceProgram,app],{
    env:{PATH:"/usr/bin:/bin",LANG:"C.UTF-8"},cwd:"/",timeout:3000,maxBuffer:1024});
  const bytes=numeric(stdout);
  if(!Number.isSafeInteger(bytes)||bytes<=0||bytes>64*MiB)throw Error("Invalid advice receipt");
  return bytes;
}
// One range per idle sample; once per target per idle epoch. No repeated
// eviction while the same idle period persists. A request may arrive after
// the nonblocking advisory syscall has been dispatched; this is not a lock.
// Advice can affect shared image cache pages outside this replica.
export function makeIdleCacheReclaimer({enabled=false,isIdle=()=>false,idleEpoch=()=>0,
  snapshot=memorySnapshot,advise=adviseImageCache,emit=row=>console.info("DZ_COMPUTER_CACHE_RECLAIM "+JSON.stringify(row))}={}){
  let running=false,epoch=null,attempts=new Set();
  return async function reclaim(){
    if(!enabled||running||!isIdle())return null;
    running=true;
    try{
      const currentEpoch=idleEpoch();
      if(epoch!==currentEpoch){epoch=currentEpoch;attempts=new Set();}
      const app=cacheTargets.find(a=>!attempts.has(a));
      if(!app)return null;
      const before=await snapshot();
      if(!Number.isFinite(before.inactive_file)||before.inactive_file<128*MiB)return null;
      if(!isIdle()||idleEpoch()!==currentEpoch)return null;
      attempts.add(app);
      const started=performance.now();let outcome="accepted",requested_bytes=null;
      try{requested_bytes=await advise(app);}catch{outcome="failed";}
      const after=await snapshot();
      const row={app,outcome,requested_bytes,duration_ms:Math.round(performance.now()-started),before,after,
        file_cache_delta_bytes:Number.isFinite(before.file)&&Number.isFinite(after.file)?after.file-before.file:null};
      latestReclaim={app,outcome,requested_bytes,file_cache_delta_bytes:row.file_cache_delta_bytes};
      emit(row);return row;
    }finally{running=false;}
  };
}

// /proc stat names can contain spaces and parentheses; the trailing fields
// start after the last closing parenthesis. Return only numeric identity.
export function parseProcessStat(raw){
  if(typeof raw!=="string")return null;
  const end=raw.lastIndexOf(")");
  if(end<0)return null;
  const fields=raw.slice(end+2).trim().split(/\s+/);
  const parent=Number(fields[1]),cpu=Number(fields[11])+Number(fields[12]),start=Number(fields[19]);
  if(fields.length<20||![parent,cpu,start].every(x=>Number.isSafeInteger(x)&&x>=0)||!start)return null;
  return {parent,cpu,start};
}
// Partition samples internally by trusted active allocation roots. Never
// return the owner keys or numeric PIDs, and avoid PID-reuse attribution.
export function ownerProcessGroups(processes,roots){
  const byPid=new Map(processes.map(p=>[p.pid,p]));
  const verified=new Map();
  for(const root of roots||[]){
    if(root?.owner&&byPid.get(root.pid)?.start===root.start)verified.set(root.pid,root.owner);
  }
  const groups=new Map();
  for(const process of processes){
    let current=process;
    for(let depth=0;current&&depth<128;depth++){
      const owner=verified.get(current.pid);
      if(owner){
        const row=groups.get(owner)||{rss:0,count:0,cpu:0};
        row.rss+=process.rss;row.count++;row.cpu+=process.cpu??0;groups.set(owner,row);
        break;
      }
      if(current.parent===current.pid)break;
      current=byPid.get(current.parent);
    }
  }
  return {active_roots_observed:verified.size,owner_groups_observed:groups.size,
    largest_owner_rss_sum:Math.max(0,...[...groups.values()].map(x=>x.rss)),
    largest_owner_process_count:Math.max(0,...[...groups.values()].map(x=>x.count)),
    largest_owner_cpu_ticks:Math.max(0,...[...groups.values()].map(x=>x.cpu))};
}
export async function sampleResources(runtime,exporter,base="/sys/fs/cgroup"){
  const [limit,pids,counters]=await Promise.all([read(base+"/memory.max"),read(base+"/pids.current"),resourceCounters(base)]);
  // /proc snapshots race with process exit. Sum RSS is not unique physical memory.
  let seen=0,childRss=0,missing=0,complete=false;
  const processes=[];const parents=new Map();
  try{
    const ids=(await fs.readdir("/proc")).filter(x=>/^\d+$/.test(x));
    complete=ids.length<=512;
    for(const pid of ids.slice(0,512)){
      if(Number(pid)===process.pid)continue;
      const [status, rawStat]=await Promise.all([read("/proc/"+pid+"/status"),read("/proc/"+pid+"/stat")]);
      const identity=parseProcessStat(rawStat);
      const rss=status?.match(/^VmRSS:\s+(\d+)\s+kB/m);
      if(!rss){missing++;continue;}
      const bytes=Number(rss[1])*1024;
      const comm=status.match(/^Name:\s+([^\n]+)/m)?.[1]?.trim();
      const family=["python","python3","node","chromium","chrome","ffmpeg","bwrap","Xvfb","soffice.bin","blender","openscad"].includes(comm)?comm:"other";
      parents.set(Number(pid),Number(status.match(/^PPid:\s+(\d+)/m)?.[1]||0));
      processes.push({pid:Number(pid),family,rss:bytes,...(identity||{})});seen++;childRss+=bytes;
    }
  }catch{complete=false;}
  function descendant(pid){
    for(let depth=0;depth<128;depth++){
      pid=parents.get(pid);
      if(pid===process.pid)return true;
      if(!pid)return false;
    }
    return false;
  }
  const children=processes.filter(p=>descendant(p.pid));
  const mem=process.memoryUsage();
  return {epoch,observed_at:new Date().toISOString(),metrics:{
    ...counters,memory_limit:numeric(limit),
    pids_current:numeric(pids),runner_rss:mem.rss,runner_heap_used:mem.heapUsed,
    largest_visible_processes:processes.sort((a,b)=>b.rss-a.rss).slice(0,8).map(({family,rss,pid})=>({family,rss,descendant:descendant(pid)})),
    descendant_rss_sum:children.reduce((sum,p)=>sum+p.rss,0),descendant_processes:children.length,other_visible_process_rss_sum:childRss,other_visible_processes:seen,process_reads_missing:missing,
    process_scan_complete:complete,...ownerProcessGroups(processes,runtime?.activeRoots?.values()),local_allocations:runtime?.sessions.size??null,
    local_busy:runtime?.busy.size??null,local_creating:runtime?.creating.size??null,
    local_idle:runtime?[...runtime.sessions.keys()].filter(id=>!runtime.busy.has(id)).length:null,
    startup:{...startup},external_export:exporter.health(),latest_workloads:{...latestWorkloads},latest_cache_advice:latestReclaim}};
}
