const launch=document.getElementById("companion-open"),panel=document.getElementById("companion-panel"),end=document.getElementById("companion-end"),mute=document.getElementById("companion-mute"),audio=document.getElementById("companion-audio");
let peer=null,channel=null,mic=null,controller=null,live=false,starting=false,silent=false,version=0;
const calls=new Set();
// Native voice reservations belong to the authenticated session, not the
// legacy companion. Let a submitted start settle even if the UI closes,
// so a late accepted provider call can be ended rather than orphaned.
let nativeCall=null,nativePending=null,nativeClosing=null,expiryTimer=null,nativeRoom=null,resumeGrant=null,resumeTimer=null,fallbackOffered=false;
function voiceContext(){return window.dragonzpyderVoiceContext?.()||{available:false,native:false}}
window.dragonzpyderVoiceBinding=()=>nativeCall&&!nativeCall.closed?{session:nativeCall.context?.session,conversationId:nativeCall.conversationId??null}:null;
function endNative(call){
  if(!call||call.ending)return call?.ending;
  call.ending=(async()=>{
    try{
      const res=await fetch("/dz/v2/personal/voice/sessions/"+call.id+"/end",{
        method:"POST",credentials:"same-origin",headers:{"X-DZ-CSRF":call.csrf},cache:"no-store",keepalive:true,redirect:"error"
      });
      if(!res.ok)throw Error("Voice hangup unconfirmed");
      const body=await res.json();
      if(body.session_id!==call.id||body.state!=="closed")throw Error("Voice hangup unconfirmed");
    }catch{
      // The server retains uncertain calls and reconciles expired sessions.
      // Never silently start another provider call to recover this one.
      browserEvent("voice-hangup-unconfirmed",{session_id:call.id});
    }
  })();
  nativeClosing=call.ending;
  void call.ending.finally(()=>{if(nativeClosing===call.ending)nativeClosing=null;});
  return call.ending;
}
// This is transcription only: browser speech recognition must not trigger agent calls.
const SpeechApi=window.SpeechRecognition||window.webkitSpeechRecognition;
let browserMode=false,recognition=null,recognitionRun=0,restartTimer=null;
function browserEvent(name,detail){window.dispatchEvent(new CustomEvent("dragonzpyder:"+name,{detail}))}
function stopRecognition(){
  clearTimeout(restartTimer);restartTimer=null;
  const instance=recognition;recognition=null;
  if(instance){try{instance.abort()}catch{}}
}
function browserPaused(message="Tap the microphone to resume transcription."){
  // SpeechRecognition uses its browser-managed capture. Explicitly mute the
  // separately held meter track too, so pausing transcription pauses visuals.
  for(const track of mic?.getAudioTracks?.()||[])track.enabled=false;
  silent=true;browserEvent("voice-mute",{muted:true});setStatus(message,"paused");
}
function listenInBrowser(){
  if(!browserMode||recognition||!SpeechApi)return;
  clearTimeout(restartTimer);restartTimer=null;
  let instance;
  try{instance=new SpeechApi()}catch{browserPaused("Browser transcription could not start. Tap the microphone to retry.");return}
  const v=version,run=++recognitionRun;
  recognition=instance;
  let failed=false,hadSpeech=false;
  for(const track of mic?.getAudioTracks?.()||[])track.enabled=true;
  silent=false;browserEvent("voice-mute",{muted:false});
  setStatus("Starting browser transcription…","transcribing");
  const current=()=>browserMode&&v===version&&recognition===instance;
  instance.lang=navigator.language||"en-US";
  instance.continuous=true;
  instance.interimResults=true;
  instance.onstart=()=>{if(current())setStatus("Listening — speak naturally","transcribing")};
  instance.onresult=event=>{
    if(!current()||silent)return;
    for(let i=event.resultIndex||0;i<event.results.length;i++){
      const result=event.results[i],value=result[0]?.transcript?.trim();
      if(!value)continue;
      hadSpeech=hadSpeech||Boolean(result.isFinal);
      browserEvent("voice-transcript",{id:"browser-"+run+"-"+i,label:"You",value,append:false,interim:!result.isFinal});
    }
  };
  instance.onerror=event=>{
    if(!current())return;
    failed=true;
    if(event.error==="aborted")return;
    if(event.error==="not-allowed"||event.error==="service-not-allowed"){
      browserPaused("Speech recognition permission denied. Check browser permissions, then tap the mic.");
    }else if(event.error==="no-speech"){
      browserPaused("No speech detected. Tap the microphone to try again.");
    }else{
      browserPaused("Browser transcription stopped. Tap the microphone to retry.");
    }
  };
  instance.onend=()=>{
    if(!current())return;
    recognition=null;
    // Mobile browsers may end after an utterance even with continuous=true.
    // Restart only following actual final speech; never loop on denied permissions,
    // unavailable services, silence, or an explicit pause.
    if(!failed&&hadSpeech&&!silent){
      restartTimer=setTimeout(()=>{if(browserMode&&v===version&&!silent)listenInBrowser()},250);
    }else if(!silent){browserPaused()}
  };
  try{instance.start()}catch{recognition=null;browserPaused("Tap the microphone to start browser transcription.")}
}
function beginBrowserFallback(){
  if(!SpeechApi)return false;
  // The WebRTC negotiation failed, not the user's granted microphone access.
  // Retain only the previously authorized *local* audio stream for the visual
  // meter; close the peer/data channel and abort the provider request as usual.
  // Without this, the fallback closes its microphone and has no actual audio
  // energy to drive the original canvas orb.
  const localMeterStream=mic;
  mic=null;
  cleanup();
  mic=localMeterStream;
  browserMode=true;panel.hidden=false;launch.setAttribute("aria-expanded","true");
  browserEvent("voice-mode",{mode:"browser"});
  if(mic?.getAudioTracks?.().some(track=>track.readyState!=="ended")){
    browserEvent("voice-input",{stream:mic});
  }
  listenInBrowser();
  return true;
}
function setStatus(message,kind="idle",retryable=false){
  panel.dataset.state=kind;panel.dataset.retryable=String(retryable);
  window.dispatchEvent(new CustomEvent("dragonzpyder:voice-state",{detail:{kind,message,retryable}}));
}
function csrf(native=false){for(const k of (native?["__Host-dz_csrf"]:["__Host-operly_csrf","operly_csrf"])){const c=document.cookie.split(";").map(s=>s.trim()).find(s=>s.startsWith(k+"="));if(c)return decodeURIComponent(c.slice(k.length+1))}return ""}
function row(id,label,value,append=false){
  if(!value)return;
  window.dispatchEvent(new CustomEvent("dragonzpyder:voice-transcript",{
    detail:{id,label,value,append}
  }));
}
function send(event){if(channel?.readyState==="open")channel.send(JSON.stringify(event))}
function cleanup({preserveAccepted=false}={}){
  fallbackOffered=false;version++;clearTimeout(expiryTimer);expiryTimer=null;clearTimeout(resumeTimer);resumeTimer=null;resumeGrant=null;
  const closing=nativeCall;nativeCall=null;
  const room=nativeRoom;nativeRoom=null;if(room)void room.disconnect();
  if(closing){closing.closed=true;if(closing.settled&&!preserveAccepted)void endNative(closing);}
  else controller?.abort();
  controller=null;
  browserMode=false;stopRecognition();
  browserEvent("voice-mode",{mode:"realtime"});
  for(const t of mic?.getTracks()||[])t.stop();mic=null;
  if(channel)channel.close();channel=null;if(peer)peer.close();peer=null;
  audio.pause();audio.srcObject=null;live=false;starting=false;silent=false;
  launch.setAttribute("aria-expanded","false");
  window.dispatchEvent(new CustomEvent("dragonzpyder:voice-session",{detail:{connected:false}}));
  window.dispatchEvent(new CustomEvent("dragonzpyder:voice-mute",{detail:{muted:false}}));
  window.dispatchEvent(new Event("dragonzpyder:voice-closed"));
}
function close(){cleanup();panel.hidden=true;setStatus("Ended");launch.focus()}
window.addEventListener("dragonzpyder:voice-playback-mute",event=>nativeRoom?.setPlaybackMuted?.(Boolean(event.detail?.muted)));
window.addEventListener("dragonzpyder:voice-interrupt",()=>nativeRoom?.interruptSpeech?.());
async function handleTool(item,v){
  if(!item.call_id||calls.has(item.call_id))return;
  calls.add(item.call_id);
  let output;
  try{
    const input=JSON.parse(item.arguments||"{}"),request=String(input.request||"").trim();
    if(!request||request.length>12000)throw Error("Invalid Personal task");
    if(typeof window.dragonzpyderDelegatePersonalTask!=="function")throw Error("Personal agent unavailable");
    setStatus("Working through Operly…","working");
    output=await window.dragonzpyderDelegatePersonalTask(request);
  }catch(error){output={error:String(error.message||error)}}
  if(v!==version)return;
  send({type:"conversation.item.create",item:{type:"function_call_output",call_id:item.call_id,output:JSON.stringify(output)}});
  send({type:"response.create"});setStatus("Listening — speak naturally","listening");
}
function onEvent(text,v){
  if(v!==version)return;
  let e;try{e=JSON.parse(text)}catch{return}
  if(e.type==="input_audio_buffer.speech_started")setStatus("Listening…","listening");
  if(e.type==="input_audio_buffer.speech_stopped")setStatus("Thinking…","thinking");
  if(e.type==="response.created")setStatus("Speaking…","speaking");
  if(["response.output_audio_transcript.delta","response.audio_transcript.delta"].includes(e.type))row(e.item_id||e.response_id||"agent","DragonZpyder",e.delta,true);
  if(["response.output_audio_transcript.done","response.audio_transcript.done"].includes(e.type))row(e.item_id||e.response_id||"agent","DragonZpyder",e.transcript);
  if(e.type==="conversation.item.input_audio_transcription.completed")row(e.item_id||"user","You",e.transcript);
  if(e.type==="response.output_item.done"&&e.item?.type==="function_call"&&e.item.name==="delegate_personal_task")handleTool(e.item,v);
  if(e.type==="response.done")setStatus("Listening — speak naturally","listening");
  if(e.type==="error")setStatus(String(e.error?.message||"Voice error"),"error");
}
function microphoneFailure(error){
  switch(error?.name){
    case "NotFoundError": case "DevicesNotFoundError":
      return "No microphone detected. Connect a microphone, then tap the microphone to retry.";
    case "NotAllowedError": case "PermissionDeniedError":
      return "Microphone permission denied. Allow microphone access in your browser and system settings, then retry.";
    case "NotReadableError": case "TrackStartError":
      return "Microphone unavailable or in use. Check your audio device and retry.";
    case "OverconstrainedError":
      return "Microphone settings are unsupported. Check your default input device and retry.";
    default:return null;
  }
}
async function attachNativeRoom(v,call,grant,context){
  const token=call.csrf;call.enhancedVoice=grant.enhanced_voice===true;
      const {connectOpenRouterVoice}=await import("./frontend/src/openrouter-voice.js");
      if(v!==version)return;
      const room=await connectOpenRouterVoice({stream:mic,sessionId:call.id,csrf:token,speechStream:grant.speech_stream==="pcm-v1",
        recognitionStream:grant.recognition_stream==="fish-asr-v1",enhancedVoice:grant.enhanced_voice===true,
        onDraft:text=>{if(v===version)browserEvent("voice-draft",{text});},
        onTaskStatus:report=>{if(v===version)row("status-"+report.id,"DragonZpyder · task status",report.text);},
        onDiscussion:report=>{
          if(v!==version)return;
          const id="discussion-"+report.id,label="DragonZpyder · discussion only";
          if(report.state==="started")row("topic-"+report.id,"You · discussion",report.topic);
          else if(report.state==="delta")row(id,label,report.text,true);
          else if(report.state==="done")row(id,label,report.text);
          else if(report.state==="interrupted")row(id,label," [Discussion interrupted]",true);
        },
        onRecognitionEnd:({message,pending,resumable,recovery})=>{
          if(v!==version)return;
          // A terminal recognition event owns microphone cleanup. Do not
          // automatically start a new provider connection or replay an agent turn.
          // Do not revoke a still-running accepted task on involuntary media
          // loss. The existing grant's bounded expiry and canonical request
          // ledger remain authoritative; no new provider session is opened.
          if(resumable&&grant.recognition_resume===true&&Date.parse(grant.expires_at)>Date.now()+12000){
            const old=nativeRoom;nativeRoom=null;if(old)void old.disconnect();
            for(const track of mic?.getTracks()||[])track.stop();mic=null;live=false;starting=false;
            resumeGrant={grant,call,context,pending:pending.slice(0,20),attempts:0,wasMuted:silent};
            browserEvent("voice-input",{stream:null});browserEvent("voice-output",{stream:null});
            browserEvent("voice-session",{connected:false});
            setStatus(pending.length?"Checking the accepted task before resuming voice.":message,"paused");
            if(recovery==="automatic"&&grant.recognition_auto_resume===true&&!silent)queueVoiceResume(resumeGrant);
            return;
          }
          cleanup({preserveAccepted:pending.length>0});panel.hidden=false;
          if(!pending.length&&grant.buffered_fallback_available===true){fallbackOffered=true;browserEvent("voice-fallback",{available:true});}
          setStatus(pending.length?"Voice disconnected during an accepted task. Check its outcome in chat before repeating.":message,"error");
        },
        onRemote:stream=>{if(v===version)browserEvent("voice-output",{stream});},
        onState:(message,kind)=>{if(v===version)setStatus(message,kind);},
        onData:data=>{
          if(v!==version||calls.has(data.event_id))return;
          calls.add(data.event_id);
          call.conversationId=data.conversation_id;
          row("user-"+data.event_id,"You",String(data.transcript||""));
          row("agent-"+data.event_id,"DragonZpyder",String(data.message||""));
          void window.dragonzpyderCanonicalVoiceResult?.(data,context);
        }});
      if(v!==version){await room.disconnect();return;}
      nativeRoom=room;room.setPlaybackMuted?.(audio.muted);room.setMuted?.(silent);live=true;starting=false;
      browserEvent("voice-mode",{mode:"openrouter"});
      browserEvent("voice-recognition",{streaming:grant.recognition_stream==="fish-asr-v1",enhanced:call.enhancedVoice});
      browserEvent("voice-session",{connected:true});setStatus("Listening — speak naturally","listening");return;
}
function queueVoiceResume(saved){
  clearTimeout(resumeTimer);
  if(!saved||saved!==resumeGrant||saved.attempts>=3||Date.parse(saved.grant.expires_at)<=Date.now()+15000)return;
  const v=version;
  resumeTimer=setTimeout(()=>{
    resumeTimer=null;
    if(v!==version||resumeGrant!==saved||panel.hidden)return;
    if(navigator.onLine===false||document.visibilityState==="hidden"){
      setStatus("Voice paused. Tap the microphone when you return online.","paused");return;
    }
    void resumeNative(true);
  },[1500,3500,7500][saved.attempts]);
}
async function reconcileVoiceReceipts(saved,v){
  for(const id of saved.pending||[]){
    if(!/^[a-f0-9-]{36}$/i.test(id))return false;
    let confirmed=false;
    for(let attempt=0;attempt<8;attempt++){
      if(v!==version||resumeGrant!==saved)return false;
      try{
        const response=await fetch("/dz/v2/personal/voice/sessions/"+saved.call.id+"/turn/"+id,
          {credentials:"same-origin",cache:"no-store",redirect:"error",headers:{"X-DZ-CSRF":saved.call.csrf}});
        if(response.status===401||response.status===403||response.status===404)return false;
        if(response.ok){
          const data=await response.json();
          if(data.event_id!==id)return false;
          if(typeof data.message==="string"&&typeof data.conversation_id==="string"){
            if(!calls.has(id)){
              calls.add(id);saved.call.conversationId=data.conversation_id;
              row("agent-"+id,"DragonZpyder",data.message);
              void window.dragonzpyderCanonicalVoiceResult?.(data,saved.context);
            }
            confirmed=true;break;
          }
          if(data.status==="unconfirmed")return false;
        }
      }catch{}
      if(attempt<7)await new Promise(r=>setTimeout(r,1800));
    }
    if(!confirmed)return false;
  }
  saved.pending=[];return true;
}
async function resumeNative(automatic=false){
  clearTimeout(resumeTimer);resumeTimer=null;
  const saved=resumeGrant;
  if(!saved||starting||live||nativePending||nativeClosing)return;
  if(Date.parse(saved.grant.expires_at)<=Date.now()+12000){cleanup();setStatus("Voice session ended. Tap the microphone to start again.","error");return;}
  const current=voiceContext();
  if(!current.available||current.session!==saved.context.session){cleanup();setStatus("Voice authority changed. Start a new session.","error");return;}
  const v=version;starting=true;setStatus("Resuming voice…","connecting");
  if(automatic)saved.attempts++;
  try{
    if(saved.pending?.length&&!await reconcileVoiceReceipts(saved,v)){
      if(v!==version)return;
      starting=false;setStatus("Task outcome unconfirmed. Check your chat before continuing; nothing was replayed.","paused");return;
    }
    if(v!==version||resumeGrant!==saved)return;
    const acquired=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}});
    if(v!==version||resumeGrant!==saved){acquired.getTracks().forEach(t=>t.stop());return;}
    mic=acquired;silent=Boolean(saved.wasMuted);
    for(const t of mic.getAudioTracks())t.enabled=!silent;
    for(const track of mic.getAudioTracks())track.addEventListener?.("ended",()=>{
      if(v!==version)return;cleanup();panel.hidden=false;setStatus("Microphone disconnected.","error");
    },{once:true});
    browserEvent("voice-input",{stream:mic});browserEvent("voice-mute",{muted:silent});
    resumeGrant=null;
    await attachNativeRoom(v,saved.call,saved.grant,saved.context);
  }catch(error){
    if(v!==version)return;
    for(const track of mic?.getTracks()||[])track.stop();mic=null;starting=false;live=false;
    resumeGrant=saved;setStatus(microphoneFailure(error)||"Voice could not resume. Tap the microphone to retry.","paused");
    if(automatic&&!microphoneFailure(error)&&saved.attempts<3)queueVoiceResume(saved);
  }
}
function voiceAdmissionMessage(detail,status=0){
  const code=typeof detail?.code==="string"?detail.code:"";
  const wait=detail?.retry_after_seconds;
  const resets=Number.isInteger(wait)&&wait>0&&wait<=86400?
    " Try again after "+new Date(Date.now()+wait*1000).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"})+".":"";
  if(code==="voice_owner_daily_limit")return "Your daily voice-session limit is reached. Ending a session does not reset the allowance."+resets+" You can keep using text chat.";
  if(code==="voice_service_daily_limit")return "Voice is temporarily at its daily service limit."+resets+" You can keep using text chat.";
  if(code==="voice_owner_session_active")return "Another voice session is still active. End that session or let it expire before starting a new one.";
  if(code==="voice_service_busy")return "Voice is busy right now. Try again later or keep using text chat.";
  if(status===429)return "Voice session allowance reached. No new session was started; continue in text or try later.";
  return "Voice availability could not be confirmed. No new session was started; continue in text chat.";
}
async function start(preference="auto"){
  preference=preference==="buffered"?"buffered":"auto";
  if(preference==="buffered"&&!fallbackOffered)return;
  if(resumeGrant){void resumeNative();return;}
  if(live||starting||browserMode)return;
  const context=voiceContext();
  if(!context.available||launch.disabled||nativePending||nativeClosing)return;
  const native=context.native===true;
  if(preference==="buffered"&&!native)return;
  fallbackOffered=false;browserEvent("voice-fallback",{available:false});
  window.dispatchEvent(new Event("dragonzpyder:live-start"));
  panel.hidden=false;launch.setAttribute("aria-expanded","true");
  window.dispatchEvent(new Event("dragonzpyder:voice-open"));
  // Native voice is transport-neutral and must not fall back to Operly.
  if(native&&!context.openrouterVoice){setStatus("Native voice is not available for this session.","error");return;}
  if(!navigator.mediaDevices?.getUserMedia||(!native&&!window.RTCPeerConnection)||(native&&(!(window.AudioContext||window.webkitAudioContext)||!window.AudioWorkletNode))){
    if(native||!beginBrowserFallback())setStatus("This browser cannot stream live audio. Use chat dictation instead.","error");
    return;
  }
  const v=++version;starting=true;controller=new AbortController();calls.clear();
  try{
    if(native){
      setStatus("Checking voice availability…","connecting");
      const check=await fetch("/dz/v2/personal/voice/availability",{credentials:"same-origin",cache:"no-store",
        redirect:"error",signal:controller.signal});
      const availability=await check.json().catch(()=>null);
      if(v!==version)return;
      if(!check.ok||availability?.available!==true)throw Error(voiceAdmissionMessage(availability?.detail||availability,check.status));
    }
    setStatus("Requesting microphone…","connecting");
    const acquired=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}});
    if(v!==version){ acquired.getTracks().forEach(track=>track.stop()); return; }
    mic=acquired;
    for(const track of mic.getAudioTracks()){
      track.addEventListener?.("ended",()=>{
        if(v!==version)return;
        cleanup();panel.hidden=false;
        setStatus("Microphone disconnected. Reconnect your input device, then tap the microphone to retry.","error",true);
      },{once:true});
    }
    window.dispatchEvent(new CustomEvent("dragonzpyder:voice-input",{detail:{stream:mic}}));
    if(native){
      const token=csrf(true);if(!token)throw Error("Secure session missing. Sign in again.");
      const call={id:crypto.randomUUID(),csrf:token,settled:false,closed:false,ending:null,context,conversationId:context.conversationId};
      nativeCall=call;nativePending=call;
      let response;
      try{response=await fetch("/dz/v2/personal/voice/sessions",{method:"POST",credentials:"same-origin",
        headers:{"Content-Type":"application/json","X-DZ-CSRF":token},cache:"no-store",redirect:"error",
        body:JSON.stringify({session_id:call.id,conversation_id:context.conversationId,mcp_connection_ids:context.mcpConnectionIds,...(preference==="buffered"?{provider_preference:"buffered"}:{})})});}
      catch(error){call.settled=true;void endNative(call);throw error;}
      finally{if(nativePending===call)nativePending=null;}
      call.settled=true;
      if(v!==version||call.closed){if(response.ok||response.status>=500)void endNative(call);return;}
      if(!response.ok){
        const failure=await response.json().catch(()=>null);
        if(failure?.detail?.code==="fish_recognition_unavailable"&&failure.detail.buffered_fallback===true){
          nativeCall=null;cleanup();panel.hidden=false;
          fallbackOffered=true;browserEvent("voice-fallback",{available:true});
          setStatus("Fish recognition is unavailable. You can explicitly choose metered buffered voice, or retry.","error",true);return;
        }
        if(response.status<500)nativeCall=null;
        if(response.status===429)throw Error(voiceAdmissionMessage(failure?.detail,response.status));
        throw Error("Voice unavailable ("+response.status+").");
      }
      const grant=await response.json(),expiry=Date.parse(grant.expires_at);
      if(grant.session_id!==call.id||grant.transport!=="openrouter"||!Number.isFinite(expiry)||expiry<=Date.now()||
         !Number.isFinite(grant.duration_seconds)||grant.duration_seconds<1||grant.duration_seconds>(grant.recognition_resume===true&&grant.recognition_stream==="fish-asr-v1"?3600:600))throw Error("Invalid voice grant.");
      if(v!==version)return;
      expiryTimer=setTimeout(()=>{if(v===version){cleanup();panel.hidden=false;setStatus("Voice session ended.","idle");}},Math.min(grant.duration_seconds*1000,expiry-Date.now()));
      await attachNativeRoom(v,call,grant,context);return;
    }
    peer=new RTCPeerConnection();peer.ontrack=e=>{
      if(v!==version)return;
      audio.srcObject=e.streams[0];
      window.dispatchEvent(new CustomEvent("dragonzpyder:voice-output",{detail:{stream:e.streams[0]}}));
      audio.play().catch(()=>setStatus("Tap to enable audio playback","error"));
    };
    for(const t of mic.getAudioTracks())peer.addTrack(t,mic);
    channel=peer.createDataChannel("oai-events");channel.onmessage=e=>onEvent(e.data,v);
    channel.onclose=()=>{if(v===version&&live)close()};
    const offer=await peer.createOffer();if(v!==version)return;
    await peer.setLocalDescription(offer);if(v!==version)return;
    setStatus("Connecting live voice…","connecting");
    const r=await fetch("/companion/realtime",{method:"POST",credentials:"same-origin",headers:{"content-type":"application/sdp","x-csrf-token":csrf()},body:peer.localDescription.sdp,signal:controller.signal});
    if(!r.ok){
      const data=await r.json().catch(()=>({}));
      if(v!==version)return;
      // Only provider availability failures can fall back; never bypass an
      // authentication error, CSRF rejection, or the provider rate limit.
      if((r.status===502||r.status===503)&&beginBrowserFallback())return;
      const error=Error(typeof data.detail==="string"?data.detail:data.detail?.message||"Connection failed: "+r.status);
      error.voiceRetryable=r.status===502||r.status===503;throw error;
    }
    const answer=await r.text();
    if(v!==version)return;
    await peer.setRemoteDescription({type:"answer",sdp:answer});if(v!==version)return;live=true;starting=false;
    window.dispatchEvent(new CustomEvent("dragonzpyder:voice-session",{detail:{connected:true}}));
    setStatus("Listening — speak naturally","listening");
  }catch(e){if(v!==version)return;cleanup();panel.hidden=false;setStatus(microphoneFailure(e)||String(e.message||"Connection failed"),"error",Boolean(microphoneFailure(e)||e.voiceRetryable===true))}
}
launch.addEventListener("click",start);end.addEventListener("click",close);
window.addEventListener("dragonzpyder:voice-clear-context",async()=>{
  const call=nativeCall,v=version;
  if(!call?.enhancedVoice||call.closed||!live)return;
  if(!window.confirm("Clear saved voice discussion context for this conversation? Canonical chat and execution records remain."))return;
  try{
    const res=await fetch("/dz/v2/personal/voice/sessions/"+call.id+"/context",{method:"DELETE",credentials:"same-origin",cache:"no-store",redirect:"error",headers:{"X-DZ-CSRF":call.csrf}});
    if(!res.ok||(await res.json()).cleared!==true)throw Error("Clear unconfirmed");
    if(v===version){browserEvent("voice-context-cleared",{});setStatus("Saved voice context cleared. Chat records remain.","listening");}
  }catch{if(v===version)setStatus("Could not confirm voice context clearing.","listening");}
});
window.addEventListener("dragonzpyder:voice-buffered-fallback",()=>{if(fallbackOffered&&!live&&!starting&&!nativeClosing&&!resumeGrant)void start("buffered");});
mute.addEventListener("click",()=>{
  if(browserMode){
    if(!silent){stopRecognition();browserPaused()}
    else{stopRecognition();listenInBrowser()}
    return;
  }
  if(!mic||!live){if(resumeGrant){void resumeNative();return;}if(panel.dataset.state==="error"&&panel.dataset.retryable==="true"&&!starting&&!nativePending&&!nativeClosing)void start();return;}
  silent=!silent;mic.getAudioTracks().forEach(t=>t.enabled=!silent);
  nativeRoom?.setMuted?.(silent);
  window.dispatchEvent(new CustomEvent("dragonzpyder:voice-mute",{detail:{muted:silent}}));
  if(panel.dataset.state!=="error"&&!(nativeCall&&["working","speaking"].includes(panel.dataset.state)))setStatus(silent?"Microphone muted":"Listening — speak naturally","listening");
});
window.addEventListener("keydown",e=>{if(e.ctrlKey&&e.code==="Space"&&!e.repeat&&!e.altKey&&!e.metaKey){e.preventDefault();if(panel.hidden){if(voiceContext().available&&!launch.disabled)start()}else close()}else if(e.key==="Escape"&&!panel.hidden&&(!panel.classList.contains("dz-voice-compact")||panel.contains(document.activeElement)))close()});
window.addEventListener("pagehide",()=>cleanup());window.addEventListener("dragonzpyder:logout",close);
