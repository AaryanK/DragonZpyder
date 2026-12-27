// Browser-native capture and turn segmentation. No third-party audio transport.
// The browser retains no recordings; only bounded complete utterances are sent.
const TARGET_RATE=16000, FRAME_MS=20, PRE_FRAMES=12, START_FRAMES=3, END_FRAMES=30;
const MAX_FRAMES=1450, MIN_VOICED=8;
// Suppress only strongly coherent far-end residual, not arbitrary loud
// input. The ring contains <=260 ms of local playback reference, never
// transmitted or persisted. Browser AEC is still the primary canceller.
export class EchoResidual {
  constructor(){this.refs=[];}
  process(mic,reference){
    if(!reference||reference.length!==mic.length)return mic;
    this.refs.push(reference.slice());if(this.refs.length>13)this.refs.shift();
    const n=mic.length,stride=Math.max(1,Math.floor(n/160));
    let energy=0;for(let i=0;i<n;i+=stride)energy+=mic[i]*mic[i];
    if(energy<1e-7)return mic;
    let best=null,score=0,gain=0;
    for(const ref of this.refs){
      let rr=0,mr=0;
      for(let i=0;i<n;i+=stride){rr+=ref[i]*ref[i];mr+=mic[i]*ref[i];}
      if(rr<1e-6)continue;
      const c=mr*mr/(rr*energy);
      if(c>score){score=c;gain=mr/rr;best=ref;}
    }
    // Require >90% squared coherence and plausible gain. Double-talk and
    // uncertain delay are deliberately passed through without subtraction.
    if(!best||score<.90||Math.abs(gain)>.9||Math.abs(gain)<.005)return mic;
    const out=new Float32Array(n);
    for(let i=0;i<n;i++)out[i]=mic[i]-gain*best[i];
    return out;
  }
}
const WORKLET=`
${EchoResidual.toString()}
class Capture extends AudioWorkletProcessor {
  constructor(options){super();this.length=Math.round(sampleRate/50);this.frame=new Float32Array(this.length);this.reference=new Float32Array(this.length);this.offset=0;this.echo=options.processorOptions?.residualEcho?new EchoResidual():null;}
  process(inputs){
    const input=inputs[0]?.[0],ref=inputs[1]?.[0];
    if(input)for(let i=0;i<input.length;i++){
      this.reference[this.offset]=ref?.[i]||0;
      this.frame[this.offset++]=input[i];
      if(this.offset===this.length){
        const frame=this.echo?this.echo.process(this.frame,this.reference):this.frame;
        this.port.postMessage(frame,[frame.buffer]);
        this.frame=new Float32Array(this.length);this.reference=new Float32Array(this.length);this.offset=0;
      }
    }
    return true;
  }
}
registerProcessor("dz-voice-capture",Capture);
`;

export function encodeWav(frames,rate) {
  const total=frames.reduce((n,x)=>n+x.length,0);
  if(!Number.isFinite(rate)||rate<8000||rate>192000||total/rate>30||total/rate<0.15)throw Error("Invalid utterance length");
  const input=new Float32Array(total);let off=0;
  for(const frame of frames){input.set(frame,off);off+=frame.length;}
  const count=Math.floor(total*TARGET_RATE/rate),bytes=new Uint8Array(44+2*count),view=new DataView(bytes.buffer);
  const tag=(at,t)=>{for(let i=0;i<t.length;i++)bytes[at+i]=t.charCodeAt(i);};
  tag(0,"RIFF");view.setUint32(4,bytes.length-8,true);tag(8,"WAVE");tag(12,"fmt ");
  view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);
  view.setUint32(24,TARGET_RATE,true);view.setUint32(28,TARGET_RATE*2,true);
  view.setUint16(32,2,true);view.setUint16(34,16,true);tag(36,"data");view.setUint32(40,count*2,true);
  for(let i=0;i<count;i++){
    const start=i*rate/TARGET_RATE,end=(i+1)*rate/TARGET_RATE;
    let sample=0,n=0;
    for(let j=Math.floor(start);j<Math.min(total,Math.ceil(end));j++){
      const weight=Math.max(0,Math.min(end,j+1)-Math.max(start,j));
      sample+=input[j]*weight;n+=weight;
    }
    sample=Math.max(-1,Math.min(1,n?sample/n:0));
    view.setInt16(44+i*2,Math.round(sample*(sample<0?32768:32767)),true);
  }
  return bytes;
}
function base64(bytes){let str="";for(let i=0;i<bytes.length;i+=8192)str+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(str);}

export class UtteranceDetector {
  constructor(onStart,onEnd){this.onStart=onStart;this.onEnd=onEnd;this.noise=.004;this.reset();}
  reset(){this.pre=[];this.frames=null;this.hot=0;this.cold=0;this.voiced=0;}
  push(frame){
    let sum=0;for(const x of frame)sum+=x*x;
    const rms=Math.sqrt(sum/frame.length),threshold=Math.max(.012,Math.min(.07,this.noise*3.5));
    const hot=rms>threshold;
    if(!this.frames){
      if(!hot)this.noise=.98*this.noise+.02*rms;
      this.pre.push(frame);if(this.pre.length>PRE_FRAMES)this.pre.shift();
      this.hot=hot?this.hot+1:0;
      if(this.hot>=START_FRAMES){
        this.frames=this.pre.slice();this.voiced=this.hot;this.cold=0;this.onStart();
      }
      return;
    }
    this.frames.push(frame);
    if(hot){this.voiced++;this.cold=0;}else this.cold++;
    if(this.cold>=END_FRAMES||this.frames.length>=MAX_FRAMES){
      const frames=this.frames,voiced=this.voiced;this.reset();
      if(voiced>=MIN_VOICED)this.onEnd(frames);
    }
  }
}

// Stable, allowlisted error messages; do not display provider error bodies.
export function voiceFailureMessage(detail){
  const code=typeof detail?.code==="string"?detail.code:"";
  if(code.startsWith("voice_transcription_")&&detail.outcome==="not_submitted"){
    if(code.endsWith("quota_or_rate_limit"))return "Voice usage limit reached. No agent task was submitted.";
    return "Transcription unavailable. No agent task was submitted.";
  }
  return "Request outcome unconfirmed. Check your chat before repeating.";
}
// Parse only our bounded SSE envelope; provider credentials and raw errors
// never reach the browser. A terminal receipt is required for completion.
export async function readPcmSpeech(response,onPcm,valid=()=>true){
  if(response.headers.get("x-dz-voice-stream")!=="pcm-v1"||!response.headers.get("content-type")?.startsWith("text/event-stream")||!response.body)throw Error("Invalid PCM stream");
  const reader=response.body.getReader(),decoder=new TextDecoder("utf-8",{fatal:true});
  let pending="",total=0,done=false;
  try{
    while(valid()){
      const part=await reader.read();
      pending+=decoder.decode(part.value,{stream:!part.done});
      // The relay emits small SSE records. Bound incomplete records, not
      // the number of records a network read may coalesce.
      let end;
      while((end=pending.indexOf("\n\n"))>=0){
        const line=pending.slice(0,end);pending=pending.slice(end+2);
        if(!valid())return false;
        if(done||!line.startsWith("data: ")||line.length>8192)throw Error("Invalid speech frame");
        const event=JSON.parse(line.slice(6));
        if(event.type==="done"){if(total<16)throw Error("Empty speech");done=true;continue;}
        if(event.type!=="pcm"||typeof event.data!=="string"||event.data.length>6400)throw Error("Speech stream failed");
        const raw=atob(event.data);
        if(!raw.length||raw.length%2||raw.length>4800)throw Error("Invalid PCM frame");
        total+=raw.length;if(total>5*1024*1024)throw Error("Speech stream exceeds bound");
        const samples=new Float32Array(raw.length/2);
        for(let i=0;i<samples.length;i++){const n=raw.charCodeAt(i*2)|(raw.charCodeAt(i*2+1)<<8);samples[i]=(n>=32768?n-65536:n)/32768;}
        await onPcm(samples);
      }
      if(pending.length>8192)throw Error("Speech frame exceeds bound");
      if(part.done){if(!done||pending)throw Error("Speech completion unconfirmed");return true;}
    }
    return false;
  }finally{try{await reader.cancel();}catch{}reader.releaseLock();}
}
// The capture worklet emits 20 ms frames. Convert to exactly 320 signed
// little-endian samples per frame for Fish. No WAV or audio history retained.
export function recognitionPcm(frame){
  if(!(frame instanceof Float32Array)||frame.length<160||frame.length>3840)throw Error("Invalid microphone frame");
  const bytes=new Uint8Array(640),view=new DataView(bytes.buffer);
  for(let i=0;i<320;i++){
    const start=i*frame.length/320,end=(i+1)*frame.length/320;
    let sum=0,weight=0;
    for(let j=Math.floor(start);j<Math.min(frame.length,Math.ceil(end));j++){
      const w=Math.max(0,Math.min(end,j+1)-Math.max(start,j));sum+=frame[j]*w;weight+=w;
    }
    const value=Math.max(-1,Math.min(1,weight?sum/weight:0));
    view.setInt16(i*2,Math.round(value*(value<0?32768:32767)),true);
  }
  return bytes;
}
// A bounded acoustic monitor complements browser AEC. It never authorizes a
// turn; the provider's user_turn signal remains the interruption authority.
export class AcousticMonitor {
  constructor(){this.noise=.004;this.hot=0;this.cold=0;this.ducked=false;}
  update(frame,playing){
    let energy=0;for(const x of frame)energy+=x*x;
    const rms=Math.sqrt(energy/Math.max(1,frame.length));
    if(!playing){
      if(rms<Math.max(.012,this.noise*3))this.noise=.96*this.noise+.04*rms;
      this.hot=0;this.cold=0;this.ducked=false;return false;
    }
    if(rms>Math.max(.025,Math.min(.12,this.noise*5))){
      this.hot++;this.cold=0;
      if(this.hot>=5)this.ducked=true;
    }else{
      this.hot=0;this.cold++;
      if(this.cold>=8)this.ducked=false;
    }
    return this.ducked;
  }
}

export async function connectOpenRouterVoice({stream,sessionId,csrf,onData,onState,onRemote,speechStream=false,recognitionStream=false,enhancedVoice=false,onDraft=()=>{},onRecognitionEnd=()=>{},onTaskStatus=()=>{},onDiscussion=()=>{}}){
  const Audio=window.AudioContext||window.webkitAudioContext;
  if(!Audio)throw Error("Browser audio unavailable");
  const ctx=new Audio();
  if(!ctx.audioWorklet){await ctx.close();throw Error("AudioWorklet required for live voice");}
  const source=ctx.createMediaStreamSource(stream),sink=ctx.createMediaStreamDestination();
  const url=URL.createObjectURL(new Blob([WORKLET],{type:"text/javascript"}));
  let worklet;
  try{await ctx.resume();await ctx.audioWorklet.addModule(url);worklet=new AudioWorkletNode(ctx,"dz-voice-capture",{numberOfInputs:2,numberOfOutputs:1,outputChannelCount:[1],processorOptions:{residualEcho:enhancedVoice}});}
  catch(error){await ctx.close();throw error;}
  finally{URL.revokeObjectURL(url);}
  source.connect(worklet);worklet.connect(ctx.destination);
  onRemote(sink.stream);
  const playback=ctx.createGain();playback.connect(ctx.destination);
  if(enhancedVoice)playback.connect(worklet,0,1);
  let closed=false,muted=false,busy=false,failed=false,speech=null,playing=null,speechVersion=0,resumeAfter=0,queued=null;
  const life=new AbortController(),streamNodes=new Set();
  let recognition=null,recognitionReady=false,reportedSpeaking=false,awaitingVoiceTurn=false;
  const activeTurns=new Set(),interruptedTurns=new Set();
  let statusId=null,discussionId=null,canonicalId=null,deferredAnswer=null;
  const acoustic=new AcousticMonitor();let playbackMuted=false,ducked=false;
  function setOutputGain(duck){
    ducked=duck;const value=playbackMuted?0:(duck?0.25:1);
    if(typeof playback.gain.setTargetAtTime==="function")playback.gain.setTargetAtTime(value,ctx.currentTime,.025);
    else playback.gain.value=value;
  }
  function finishAudioLane(){
    if(closed||failed)return;
    if(!discussionId&&!canonicalId&&!previewId&&deferredAnswer&&!awaitingVoiceTurn){
      const data=deferredAnswer;deferredAnswer=null;void speak(data);return;
    }
    if(!previewId)onState(activeTurns.size||discussionId?"Working — listening for your follow-up…":"Listening — speak naturally",activeTurns.size||discussionId?"working":"listening");
  }
  // Unknown/disabled browser AEC is not a safe full-duplex audio path.
  // Keep recognition connected but suppress mic frames during playback in
  // that case; the existing explicit interruption button remains available.
  const captureTracks=stream.getAudioTracks?.()||[];
  const acousticDuplex=captureTracks.length>0&&captureTracks.every(t=>t.getSettings?.().echoCancellation===true);
  let recognitionEnded=false;
  function endRecognition(message,resumable=false,recovery="manual") {
    if(closed||recognitionEnded)return;
    recognitionEnded=true;recognitionReady=false;failed=true;
    interruptPreview(false);stopSpeech();onDraft("");
    for(const track of captureTracks){try{track.stop()}catch{}}
    recognition?.close();
    onState(message,"error");onRecognitionEnd({message,pending:[...activeTurns],resumable:resumable&&(!activeTurns.size||enhancedVoice),recovery:enhancedVoice?recovery:"manual"});
  }
  let previewId=null,previewNext=0,previewComplete=false;
  function interruptPreview(notify=true){
    if(previewId&&activeTurns.has(previewId))interruptedTurns.add(previewId);
    const target=discussionId||canonicalId||previewId||statusId;
    if(discussionId)onDiscussion({id:discussionId,state:"interrupted"});
    discussionId=null;statusId=null;canonicalId=null;deferredAnswer=null;
    if(notify&&target&&recognition?.readyState===1&&recognitionReady)recognition.send(JSON.stringify({interrupt_event:target}));
  }
  function reportSpeaking(value){
    if(recognition?.readyState!==1||!recognitionReady||reportedSpeaking===value)return;
    reportedSpeaking=value;recognition.send(JSON.stringify({speaking:value}));
  }
  const root="/dz/v2/personal/voice/sessions/"+sessionId;
  async function post(path,body,signal,pcm=false){
    const response=await fetch(root+path,{method:"POST",credentials:"same-origin",redirect:"error",cache:"no-store",
      headers:{"Content-Type":"application/json","X-DZ-CSRF":csrf,...(pcm?{"X-DZ-Voice-Stream":"pcm-v1"}:{}),"X-DZ-Client-Timezone":Intl.DateTimeFormat().resolvedOptions().timeZone||""},body:JSON.stringify(body),signal});
    if(!response.ok){
      const result=await response.json().catch(()=>null);
      const error=Error("Voice request unavailable ("+response.status+")");
      error.voiceDetail=result?.detail;throw error;
    }
    return response;
  }
  function stopSpeech(){
    const hadOutput=Boolean(playing)||streamNodes.size>0||reportedSpeaking;
    speechVersion++;speech?.abort();speech=null;
    previewComplete=false;
    if(playing){try{playing.stop()}catch{}playing=null;}
    for(const entry of streamNodes){try{entry.node.stop();}catch{}entry.finish();}
    streamNodes.clear();previewId=null;previewComplete=false;previewNext=0;reportSpeaking(false);setOutputGain(false);
    if(hadOutput)resumeAfter=performance.now()+350;
  }
  async function speak(data){
    stopSpeech();detector.reset();const v=speechVersion;const controller=new AbortController();speech=controller;
    onState("Preparing spoken answer…","working");
    const valid=()=>!closed&&v===speechVersion&&!controller.signal.aborted;
    const load=async i=>{
      const res=await post("/speech/"+data.event_id+"/"+i,{},controller.signal);
      if(!res.headers.get("content-type")?.startsWith("audio/"))throw Error("Invalid voice audio");
      const bytes=await res.arrayBuffer();
      if(bytes.byteLength>5*1024*1024)throw Error("Voice audio exceeds bound");
      return await ctx.decodeAudioData(bytes);
    };
    try{
      const count=Math.min(4,Math.max(0,Number(data.speech_segments)||0));
      if(!count){onState("Answer is in chat — listening","listening");return;}
      reportSpeaking(true);
      if(speechStream){
        for(let i=0;i<count&&valid();i++){
          const res=await post("/speech/"+data.event_id+"/"+i,{},controller.signal,true);
          let nextAt=ctx.currentTime+.04;
          const complete=await readPcmSpeech(res,async samples=>{
            // Backpressure: keep no more than five 100ms chunks scheduled.
            while(streamNodes.size>=5&&valid())await streamNodes.values().next().value.ended;
            if(!valid())return;
            const buffer=ctx.createBuffer(1,samples.length,24000);
            buffer.copyToChannel(samples,0);
            const node=ctx.createBufferSource();node.buffer=buffer;node.connect(playback);node.connect(sink);
            let resolve;const ended=new Promise(r=>{resolve=r;});
            const entry={node,ended,finish:()=>{streamNodes.delete(entry);node.disconnect();resolve();}};
            streamNodes.add(entry);node.onended=entry.finish;
            nextAt=Math.max(nextAt,ctx.currentTime+.015);
            reportSpeaking(true);onState("Speaking…","speaking");node.start(nextAt);nextAt+=buffer.duration;
          },valid);
          await Promise.all([...streamNodes].map(x=>x.ended));
          if(!complete||!valid())return;
          void post("/playback/"+data.event_id+"/"+i,{},life.signal).catch(()=>{});
        }
        if(valid())onState("Listening — speak naturally","listening");
        return;
      }
      let next=load(0);
      for(let i=0;i<count&&valid();i++){
        const buffer=await next;if(!valid())return;
        // Only one segment ahead. Attach a rejection handler immediately so
        // interruption or provider failure cannot leak an unhandled promise.
        if(i+1<count){next=load(i+1);next.catch(()=>{});}
        const node=ctx.createBufferSource();node.buffer=buffer;
        node.connect(playback);node.connect(sink);playing=node;
        reportSpeaking(true);onState("Speaking…","speaking");
        await new Promise(resolve=>{node.onended=resolve;node.start();});
        if(playing===node)playing=null;
        node.disconnect();
        // stopSpeech invalidates this version before stopping the node. Do not
        // count interruption as a natural completion or block audio on receipt.
        if(valid())void post("/playback/"+data.event_id+"/"+i,{},life.signal).catch(()=>{});
      }
      if(valid())onState("Listening — speak naturally","listening");
    }catch(error){if(valid()){
      if(recognitionStream)endRecognition("Speech unavailable. The completed answer is in chat. Start a new voice session when ready.");
      else{stopSpeech();failed=true;onState("Speech unavailable. The completed answer is in chat. Return to chat to continue.","error");}
    }}
    finally{if(speech===controller){speech=null;reportSpeaking(false);detector.reset();resumeAfter=performance.now()+350;}}
  }
  async function submit(frames){
    if(closed||muted||busy||failed||speech)return;
    busy=true;stopSpeech();detector.reset();
    const id=crypto.randomUUID();
    onState("Transcribing and working…","working");
    try{
      const encoded=base64(encodeWav(frames,ctx.sampleRate));
      const res=await post("/turn",{event_id:id,audio:encoded},life.signal);
      const data=await res.json();
      if(closed)return;
      if(data.event_id!==id)throw Error("Invalid voice response");
      if(data.status==="no_speech"){onState("Listening — speak naturally","listening");return;}
      if(typeof data.message!=="string"||typeof data.conversation_id!=="string")throw Error("Invalid voice answer");
      onData(data);
      // A follow-up captured during computation takes precedence over
      // reading the previous answer aloud, but only after it is committed.
      // An unfinished utterance also takes precedence; do not reset it.
      if(!queued&&!detector.frames)void speak(data);
      else if(!queued)onState("Listening — speak naturally","listening");
     }catch(error){
      if(!closed && error.voiceDetail?.outcome!=="not_submitted"){
        try{
          onState("Checking the existing voice request…","working");
          for(let attempt=0;attempt<16&&!closed;attempt++){
            const receipt=await fetch(root+"/turn/"+id,{credentials:"same-origin",headers:{"X-DZ-CSRF":csrf},cache:"no-store",redirect:"error",signal:life.signal});
            if(!receipt.ok)break;
            const data=await receipt.json();
            if(!closed && data.event_id===id && typeof data.message==="string" && typeof data.conversation_id==="string"){
              onData(data);if(!queued&&!detector.frames)void speak(data);else if(!queued)onState("Listening — speak naturally","listening");return;
            }
            if(data.status!=="accepted")break;
            await new Promise(resolve=>setTimeout(resolve,2000));
          }
        }catch{}
      }
      if(!closed){
        queued=null;detector.reset();
        if(error.voiceDetail?.outcome==="not_submitted" && error.voiceDetail?.code!=="voice_transcription_quota_or_rate_limit"){
          onState(voiceFailureMessage(error.voiceDetail),"listening");
        }else{
          queued=null;failed=true;onState(voiceFailureMessage(error.voiceDetail),"error");
        }
      }
    }
    finally{
      busy=false;
      const pending=queued;queued=null;
      if(pending&&!closed&&!muted&&!failed&&!speech)void submit(pending);
    }
  }
  const detector=new UtteranceDetector(()=>{
    if(closed||muted||speech||failed)return;
    onState(busy?"Working — listening to your follow-up…":"Listening…",busy?"working":"listening");
  },frames=>{
    if(closed||muted||speech||failed)return;
    if(busy){
      // Bounded queue: never replay or submit in parallel. While a follow-up
      // waits, additional audio is ignored and the UI explains that boundary.
      if(!queued){queued=frames;onState("Follow-up queued — waiting for current task…","working");}
    }else void submit(frames);
  });
  if(recognitionStream){
    try{
      const target=new URL(root+"/recognition",window.location.origin);
      target.protocol=target.protocol==="https:"?"wss:":"ws:";
      recognition=new WebSocket(target);
      await new Promise((resolve,reject)=>{
        const timeout=setTimeout(()=>reject(Error("Streaming recognition not ready")),12000);
        const fail=()=>{clearTimeout(timeout);reject(Error("Streaming recognition unavailable"));};
        recognition.onopen=()=>recognition.send(JSON.stringify({csrf}));
        recognition.onerror=fail;recognition.onclose=fail;
        recognition.onmessage=e=>{
          try{
            const event=JSON.parse(e.data);
            if(event.kind!=="ready")throw Error("Invalid recognition grant");
            clearTimeout(timeout);recognitionReady=true;resolve();
          }catch{fail();}
        };
      });
      recognition.onmessage=e=>{
        if(closed||failed)return;
        try{
          const event=JSON.parse(e.data);
          if(event.kind==="draft"||event.kind==="preview"){
            if(!muted)onDraft(String(event.text||"").slice(0,12000));
          }else if(event.kind==="resume"){
            onDraft("");
          }else if(event.kind==="recognition_retry"){
            onDraft("");awaitingVoiceTurn=false;
            onState("Recognition recovering — please repeat if needed","listening");
          }else if(event.kind==="idle_timeout"||event.kind==="media_window_ended"){
            endRecognition(event.kind==="idle_timeout"?"Voice paused after inactivity to save usage. Tap the microphone to continue.":"Voice connection rotating…",event.resumable===true,event.kind==="media_window_ended"?"automatic":"manual");
          }else if(event.kind==="recoverable_disconnect"){
            endRecognition("Recognition interrupted. Recovering the existing voice session…",event.resumable===true,"automatic");
          }else if(event.kind==="user_turn"){
            if(!muted){awaitingVoiceTurn=true;interruptPreview(false);stopSpeech();onState("Listening…","listening");}
          }else if(event.kind==="ignored"){
            awaitingVoiceTurn=false;onDraft("");
          }else if(event.kind==="accepted"){
            awaitingVoiceTurn=false;for(const id of activeTurns)interruptedTurns.add(id);activeTurns.add(event.event_id);statusId=null;onDraft("");
            onState("Working — listening for your follow-up…","working");
          }else if(event.kind==="task_status"){
            if(typeof event.event_id!=="string"||typeof event.text!=="string"||event.state!=="in_progress")throw Error("Invalid task status");
            awaitingVoiceTurn=false;statusId=event.event_id;onDraft("");
            onTaskStatus({id:event.event_id,text:event.text.slice(0,240),elapsed:event.elapsed_seconds,activeTools:event.active_tools});
            onState(event.text.slice(0,240),"working");
          }else if(event.kind==="follow_up_rejected"){
            awaitingVoiceTurn=false;onDraft("");onState("One follow-up is already waiting. Please repeat after it is processed.","working");
          }else if(event.kind==="discussion_started"){
            if(typeof event.event_id!=="string"||typeof event.topic!=="string")throw Error("Invalid discussion event");
            awaitingVoiceTurn=false;statusId=null;discussionId=event.event_id;stopSpeech();onDraft("");
            onDiscussion({id:discussionId,state:"started",topic:event.topic.slice(0,2000)});
            onState("Discussing — independent of the active task","working");
          }else if(event.kind==="discussion_delta"){
            if(discussionId!==event.event_id||typeof event.text!=="string")return;
            onDiscussion({id:discussionId,state:"delta",text:event.text.slice(0,1200)});
          }else if(event.kind==="discussion_unavailable"){
            awaitingVoiceTurn=false;onDraft("");onState("Discussion unavailable — no task was dispatched","listening");
          }else if(event.kind==="preview_pcm"||event.kind==="status_pcm"||event.kind==="discussion_pcm"||event.kind==="canonical_pcm"){
            const status=event.kind==="status_pcm",discussion=event.kind==="discussion_pcm",canonical=event.kind==="canonical_pcm";
            if((canonical?canonicalId!==event.event_id:discussion?discussionId!==event.event_id:status?statusId!==event.event_id:!activeTurns.has(event.event_id)||interruptedTurns.has(event.event_id))||awaitingVoiceTurn)return;
            if(typeof event.data!=="string"||event.data.length>6400)throw Error("Invalid preview frame");
            if(previewId!==event.event_id){
              stopSpeech();previewId=event.event_id;previewNext=ctx.currentTime+.04;
            }
            if(streamNodes.size>=100||previewNext-ctx.currentTime>10){
              interruptPreview();stopSpeech();return;
            }
            const raw=atob(event.data);
            if(!raw.length||raw.length%2||raw.length>4800)throw Error("Invalid preview PCM");
            const samples=new Float32Array(raw.length/2);
            for(let i=0;i<samples.length;i++){const n=raw.charCodeAt(i*2)|(raw.charCodeAt(i*2+1)<<8);samples[i]=(n>=32768?n-65536:n)/32768;}
            const buffer=ctx.createBuffer(1,samples.length,24000);buffer.copyToChannel(samples,0);
            const node=ctx.createBufferSource();node.buffer=buffer;node.connect(playback);node.connect(sink);
            let resolve;const ended=new Promise(r=>{resolve=r;});
            const entry={node,ended,finish:()=>{if(!streamNodes.delete(entry))return;node.disconnect();resolve();
              if(previewComplete&&!streamNodes.size){previewId=null;reportSpeaking(false);finishAudioLane();}}};
            streamNodes.add(entry);node.onended=entry.finish;
            previewNext=Math.max(previewNext,ctx.currentTime+.015);
            reportSpeaking(true);onState("Speaking…","speaking");node.start(previewNext);previewNext+=buffer.duration;
            // Server-issued one-time observation acknowledges scheduling, not
            // audible playback. Older servers do not attach this field.
            if(typeof event.audio_receipt==="string"&&/^[a-f0-9]{32}$/.test(event.audio_receipt)&&recognition.readyState===1){
              try{recognition.send(JSON.stringify({audio_receipt:event.audio_receipt}));}catch{}
            }
          }else if(event.kind==="discussion_done"||event.kind==="discussion_reset"){
            if(discussionId!==event.event_id)return;
            onDiscussion({id:discussionId,state:event.kind==="discussion_done"?"done":"interrupted",text:typeof event.text==="string"?event.text.slice(0,1200):undefined,spoken:event.spoken===true});
            discussionId=null;
            if(event.kind==="discussion_done"&&event.spoken===true&&previewId===event.event_id&&streamNodes.size){previewComplete=true;}
            else{if(previewId===event.event_id)stopSpeech();finishAudioLane();}
          }else if(event.kind==="canonical_done"||event.kind==="canonical_reset"){
            if(canonicalId!==event.event_id)return;
            canonicalId=null;
            if(event.kind==="canonical_done"&&previewId===event.event_id&&streamNodes.size)previewComplete=true;
            else{if(previewId===event.event_id)stopSpeech();finishAudioLane();}
            if(event.kind==="canonical_reset")onState("Answer is in chat — speech unavailable","listening");
          }else if(event.kind==="preview_reset"||event.kind==="status_reset"){
            if(statusId===event.event_id)statusId=null;
            if(previewId===event.event_id)stopSpeech();
          }else if(event.kind==="preview_done"||event.kind==="status_done"){
            if(statusId===event.event_id)statusId=null;
            if(previewId===event.event_id){previewComplete=true;if(!streamNodes.size){previewId=null;reportSpeaking(false);onState(activeTurns.size?"Working — listening for your follow-up…":"Listening — speak naturally",activeTurns.size?"working":"listening");}}
          }else if(event.kind==="answer"){
            const data=event.data;
            if(!activeTurns.has(data?.event_id)||typeof data.message!=="string"||typeof data.conversation_id!=="string")throw Error("Unmatched voice result");
            activeTurns.delete(data.event_id);if(statusId){statusId=null;stopSpeech();}onData(data);
            const interrupted=interruptedTurns.delete(data.event_id);
            if(data.canonical_audio_pending===true){
              if(!interrupted&&!awaitingVoiceTurn&&!discussionId){canonicalId=data.event_id;onState("Preparing spoken answer…","working");}
              else if(recognition?.readyState===1)recognition.send(JSON.stringify({interrupt_event:data.event_id}));
            }else if(!data.preview_spoken&&!interrupted&&!activeTurns.size&&!awaitingVoiceTurn){
              if(discussionId||(previewId&&previewComplete&&streamNodes.size))deferredAnswer=data;
              else void speak(data);
            }
            else if(!previewId&&!activeTurns.size&&!awaitingVoiceTurn)onState("Listening — speak naturally","listening");
          }else if(event.kind==="error"){
            throw Error("Recognition stream closed");
          }
        }catch{
          endRecognition("Live recognition stopped. Check chat before repeating any instruction.");
        }
      };
      recognition.onclose=event=>{
        recognitionReady=false;onDraft("");
        const transient=enhancedVoice&&[1001,1006,1011,1012,1013].includes(event?.code);
        if(!closed&&!failed)endRecognition(transient?"Recognition connection lost. Recovering the existing voice session…":"Live recognition ended. Check chat before repeating any instruction.",transient,transient?"automatic":"manual");
      };
      recognition.onerror=()=>recognition.close();
    }catch(error){recognition?.close();source.disconnect();worklet.disconnect();playback.disconnect();await ctx.close();throw error;}
  }
  worklet.port.onmessage=e=>{
    if(closed||failed||!(e.data instanceof Float32Array))return;
    if(recognitionStream){
      if(!recognitionReady||recognition.readyState!==1)return;
      // Fail closed rather than buffer microphone audio indefinitely.
      if(recognition.bufferedAmount>640*25){recognition.close();return;}
      // A muted microphone sends silence only; no raw user audio.
      const suppress=muted||(!acousticDuplex&&(Boolean(speech)||Boolean(previewId)||reportedSpeaking||performance.now()<resumeAfter));
      if(enhancedVoice&&acousticDuplex&&!muted){
        const duck=acoustic.update(e.data,reportedSpeaking);
        if(duck!==ducked)setOutputGain(duck);
      }
      recognition.send(suppress?new Uint8Array(640):recognitionPcm(e.data));
      return;
    }
    if(muted||queued||speech||performance.now()<resumeAfter)return;
    detector.push(e.data);
  };
  return {
    acousticDuplex,
    interruptSpeech(){
      if(closed||failed||(!speech&&!previewId&&!canonicalId&&!discussionId))return false;
      interruptPreview();stopSpeech();detector.reset();
      // Do not submit the speaker's residual echo as a new utterance.
      resumeAfter=performance.now()+350;
      onState(muted?"Microphone muted":"Listening — speak naturally","listening");
      return true;
    },
    setMuted(value){
      muted=Boolean(value);queued=null;detector.reset();
      if(recognition?.readyState===1&&recognitionReady)recognition.send(JSON.stringify({muted}));
      if(muted){awaitingVoiceTurn=false;onDraft("");}
    },
    setPlaybackMuted(value){playbackMuted=Boolean(value);setOutputGain(ducked);},
    async disconnect(){if(closed)return;closed=true;queued=null;life.abort();interruptPreview(false);stopSpeech();recognition?.close();detector.reset();worklet.port.onmessage=null;
      source.disconnect();worklet.disconnect();playback.disconnect();await ctx.close();}
  };
}
