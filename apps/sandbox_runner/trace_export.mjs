// Optional bounded OTLP/HTTP JSON export. Only authenticated fixed-operation
// metadata reaches this module. Export failures never affect runner authority.
const hex=(v,n)=>typeof v==="string" && new RegExp("^[0-9a-f]{"+n+"}$").test(v) && !/^0+$/.test(v);
const operations=new Set(["allocation","cleanup","cancel","status","operation","reconciliation","mcp"]);
const outcomes=new Set(["response_finished","connection_closed"]);
const MAX_QUEUE=256, MAX_BATCH=32;
export function spanEnvelope({traceId,parentSpanId,spanId,flags,kind,outcome,status,startNs,endNs}){
  if(!hex(traceId,32)||!hex(parentSpanId,16)||!hex(spanId,16)||
     typeof flags!=="string"||!/^[0-9a-f]{2}$/.test(flags)||!(parseInt(flags,16)&1)||
     !operations.has(kind)||!outcomes.has(outcome)||
     !Number.isInteger(status)||status<100||status>599||
     typeof startNs!=="bigint"||typeof endNs!=="bigint"||startNs<=0n||endNs<startNs)return null;
  return {traceId,parentSpanId,spanId,name:"runner.computer."+kind,kind:2,
    startTimeUnixNano:String(startNs),endTimeUnixNano:String(endNs),
    attributes:[
      {key:"dragonzpyder.runner.operation",value:{stringValue:kind}},
      {key:"dragonzpyder.runner.outcome",value:{stringValue:outcome}},
      {key:"http.response.status_code",value:{intValue:String(status)}}
    ],
    status:{code:outcome==="connection_closed"||status>=400?2:1}};
}
export function makeTraceExporter(env=process.env,send=globalThis.fetch){
  const queue=[];
  const counters={queued:0,accepted:0,failed:0,dropped:0};
  let endpoint=null,auth=null,busy=false;
  try{
    const host=env.DRAGONZPYDER_LANGFUSE_HOST;
    const publicKey=env.DRAGONZPYDER_LANGFUSE_PUBLIC_KEY;
    const secret=env.DRAGONZPYDER_LANGFUSE_SECRET_KEY;
    if(host&&publicKey&&secret){
      const url=new URL(host);
      if(url.protocol==="https:"&&!url.username&&!url.password&&!url.search&&!url.hash&&url.pathname.replace(/\/+$/,"")===""){
        endpoint=new URL("/api/public/otel/v1/traces",url).href;
        auth="Basic "+Buffer.from(publicKey+":"+secret).toString("base64");
      }
    }
  }catch{}
  async function flush(){
    if(!endpoint||busy||queue.length===0)return;
    busy=true;
    const spans=queue.splice(0,MAX_BATCH);
    try{
      const response=await send(endpoint,{method:"POST",redirect:"error",
        headers:{authorization:auth,"content-type":"application/json","x-langfuse-ingestion-version":"4"},
        signal:AbortSignal.timeout(5000),
        body:JSON.stringify({resourceSpans:[{
          resource:{attributes:[{key:"service.name",value:{stringValue:"dragonzpyder-sandbox-runner"}}]},
          scopeSpans:[{scope:{name:"dragonzpyder.runner",version:"1.0"},spans}]
        }]})});
      if(!response.ok)throw Error("export rejected");
      // OTLP partial success may accompany HTTP 200. Do not count it as a
      // full batch acceptance; invalid or unreadable replies stay unconfirmed.
      const result=await response.json();
      const rejected=Number(result?.partialSuccess?.rejectedSpans??0);
      if(!Number.isInteger(rejected)||rejected<0||rejected>spans.length)throw Error("invalid acknowledgment");
      counters.accepted+=spans.length-rejected;
      counters.failed+=rejected;
    }catch{counters.failed+=spans.length;}
    finally{busy=false;}
  }
  const timer=endpoint?setInterval(()=>void flush(),1000):null;
  timer?.unref();
  return {
    enqueue(event){
      if(!endpoint)return false;
      const span=spanEnvelope(event);
      if(!span)return false;
      if(queue.length>=MAX_QUEUE){counters.dropped++;return false;}
      queue.push(span);counters.queued++;return true;
    },
    flush,
    health(){return {configured:!!endpoint,pending:queue.length,inflight:busy,...counters};},
    close(){if(timer)clearInterval(timer);}
  };
}
