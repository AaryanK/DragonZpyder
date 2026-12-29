// Fixed numeric host observations, no PID names, command lines or user paths.
// Never polls from outside the running service; sampling cannot wake a sleeping replica.
import fs from "node:fs/promises";
import crypto from "node:crypto";
const epoch=crypto.randomUUID(), startup={};
const stages=new Set(["coordination","namespace_coordination","computer_qualification","namespace_network","python_workspace","fresh_guest_browser","descendant_cleanup","workspace_handoff","snapshot_rollback","personal_disk","concurrent_guests"]);
export function startupObservation(stage,outcome,ms){
  if(stages.has(stage)&&Number.isFinite(ms)&&ms>=0)startup[stage]={ms:Math.round(ms),ok:outcome==="pass"};
}
const read=async p=>{try{return await fs.readFile(p,"utf8");}catch{return null;}};
const numeric=s=>s!==null&&/^\d+$/.test(s.trim())?Number(s.trim()):null;
export function parseMemoryStat(raw){
  const rows=Object.fromEntries((raw||"").split("\n").map(x=>x.split(" ")));
  return Object.fromEntries(["anon","file","inactive_file","slab","kernel","shmem"].map(k=>[k,numeric(rows[k]??null)]));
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
  const [current,limit,stat,pids]=await Promise.all(["memory.current","memory.max","memory.stat","pids.current"].map(x=>read(base+"/"+x)));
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
      const family=["python","python3","node","chromium","chrome","ffmpeg","bwrap","Xvfb","soffice.bin"].includes(comm)?comm:"other";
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
    memory_current:numeric(current),memory_limit:numeric(limit),...parseMemoryStat(stat),
    pids_current:numeric(pids),runner_rss:mem.rss,runner_heap_used:mem.heapUsed,
    largest_visible_processes:processes.sort((a,b)=>b.rss-a.rss).slice(0,8).map(({family,rss,pid})=>({family,rss,descendant:descendant(pid)})),
    descendant_rss_sum:children.reduce((sum,p)=>sum+p.rss,0),descendant_processes:children.length,other_visible_process_rss_sum:childRss,other_visible_processes:seen,process_reads_missing:missing,
    process_scan_complete:complete,...ownerProcessGroups(processes,runtime?.activeRoots?.values()),local_allocations:runtime?.sessions.size??null,
    local_busy:runtime?.busy.size??null,local_creating:runtime?.creating.size??null,
    local_idle:runtime?[...runtime.sessions.keys()].filter(id=>!runtime.busy.has(id)).length:null,
    startup:{...startup},external_export:exporter.health()}};
}
