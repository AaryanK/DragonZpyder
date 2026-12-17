import test from "node:test";
import assert from "node:assert/strict";
import {encodeWav,UtteranceDetector,voiceFailureMessage,connectOpenRouterVoice,readPcmSpeech,recognitionPcm,AcousticMonitor} from "../src/openrouter-voice.js";

test("resamples and emits canonical 16 kHz mono WAV",()=>{
  const bytes=encodeWav([new Float32Array(48000).fill(.25)],48000);
  const view=new DataView(bytes.buffer);
  assert.equal(bytes.length,32044);
  assert.equal(view.getUint32(24,true),16000);
  assert.equal(view.getUint16(22,true),1);
  assert.equal(view.getUint16(34,true),16);
  assert.equal(view.getUint32(40,true),32000);
  assert.equal(view.getInt16(44,true),8192);
  assert.throws(()=>encodeWav([new Float32Array(100)],16000));
});
test("local VAD ignores silence, preserves pre-roll and ends after pause",()=>{
  let starts=0,turns=[];
  const d=new UtteranceDetector(()=>starts++,frames=>turns.push(frames));
  const quiet=new Float32Array(320),loud=new Float32Array(320).fill(.2);
  for(let i=0;i<100;i++)d.push(quiet);
  assert.equal(starts,0);
  for(let i=0;i<15;i++)d.push(loud);
  assert.equal(starts,1);
  for(let i=0;i<30;i++)d.push(quiet);
  assert.equal(turns.length,1);
  assert.equal(turns[0][0],quiet);
  for(let i=0;i<30;i++)d.push(quiet);
  assert.equal(turns.length,1);
});
test("short noises do not submit utterances",()=>{
  let turns=0;const d=new UtteranceDetector(()=>{},()=>turns++);
  for(let i=0;i<3;i++)d.push(new Float32Array(320).fill(.1));
  for(let i=0;i<30;i++)d.push(new Float32Array(320));
  assert.equal(turns,0);
});

test("voice failures distinguish unsubmitted transcription from uncertain agent work",()=>{
  assert.match(voiceFailureMessage({code:"voice_transcription_quota_or_rate_limit",outcome:"not_submitted"}),/No agent task was submitted/);
  assert.match(voiceFailureMessage({code:"voice_transcription_provider_unavailable",outcome:"not_submitted"}),/Transcription unavailable/);
  assert.match(voiceFailureMessage({code:"voice_agent_unconfirmed",outcome:"unconfirmed"}),/Check your chat/);
  assert.match(voiceFailureMessage({code:"private upstream data",outcome:"not_submitted"}),/Check your chat/);
});

test("native audio lifecycle stops capture on rejected turn and controls actual playback gain",async()=>{
  let node,gain,posted=0,closed=false,states=[];
  const previous={window:globalThis.window,AudioWorkletNode:globalThis.AudioWorkletNode,fetch:globalThis.fetch,crypto:globalThis.crypto};
  const link=()=>({connect(){},disconnect(){}});
  class Context {
    constructor(){this.sampleRate=16000;this.destination={};this.audioWorklet={addModule:async()=>{}};}
    async resume(){}
    async close(){closed=true;}
    createMediaStreamSource(){return link();}
    createMediaStreamDestination(){return {...link(),stream:{}};}
    createGain(){gain={...link(),gain:{value:1}};return gain;}
  }
  class Worklet {constructor(){node=this;this.port={};}connect(){}disconnect(){}}
  try{
    globalThis.window={AudioContext:Context};globalThis.AudioWorkletNode=Worklet;
    globalThis.fetch=async()=>{posted++;return new Response(JSON.stringify({detail:{code:"voice_transcription_quota_or_rate_limit",outcome:"not_submitted"}}),{status:429,headers:{"Content-Type":"application/json"}});};
    const room=await connectOpenRouterVoice({stream:{},sessionId:"test",csrf:"test",onData(){assert.fail("unexpected agent answer");},onRemote(){},onState(m,k){states.push([m,k]);}});
    room.setPlaybackMuted(true);assert.equal(gain.gain.value,0);
    room.setPlaybackMuted(false);assert.equal(gain.gain.value,1);
    const utterance=()=>{for(let i=0;i<15;i++)node.port.onmessage({data:new Float32Array(320).fill(.2)});for(let i=0;i<30;i++)node.port.onmessage({data:new Float32Array(320)});};
    utterance();await new Promise(resolve=>setImmediate(resolve));
    assert.equal(posted,1);assert.equal(states.at(-1)[1],"error");assert.match(states.at(-1)[0],/No agent task was submitted/);
    utterance();room.setMuted(true);room.setMuted(false);utterance();
    await new Promise(resolve=>setImmediate(resolve));assert.equal(posted,1);
    await room.disconnect();assert.equal(closed,true);
  }finally{globalThis.window=previous.window;globalThis.AudioWorkletNode=previous.AudioWorkletNode;globalThis.fetch=previous.fetch;}
});


test("voice captures exactly one bounded follow-up during computation and submits only after commit",async()=>{
  const previous={window:globalThis.window,AudioWorkletNode:globalThis.AudioWorkletNode,fetch:globalThis.fetch};
  let node,resolveFirst,room;const requests=[],answers=[],states=[];
  const link=()=>({connect(){},disconnect(){}});
  class Context {
    constructor(){this.sampleRate=16000;this.destination={};this.audioWorklet={addModule:async()=>{}};}
    async resume(){}
    async close(){}
    createMediaStreamSource(){return link();}
    createMediaStreamDestination(){return {...link(),stream:{}};}
    createGain(){return {...link(),gain:{value:1}};}
  }
  class Worklet {constructor(){node=this;this.port={};}connect(){}disconnect(){}}
  const turnResponse=body=>new Response(JSON.stringify({event_id:body.event_id,conversation_id:"test-conversation",message:"Committed answer",speech_segments:0}),{status:200,headers:{"Content-Type":"application/json"}});
  const tick=()=>new Promise(resolve=>setImmediate(resolve));
  try{
    globalThis.window={AudioContext:Context};globalThis.AudioWorkletNode=Worklet;
    globalThis.fetch=async(url,options)=>{
      assert.match(url,/\/turn$/);
      const body=JSON.parse(options.body);requests.push(body);
      if(requests.length===1)return new Promise(resolve=>{resolveFirst=()=>resolve(turnResponse(body));});
      return turnResponse(body);
    };
    room=await connectOpenRouterVoice({stream:{},sessionId:"test",csrf:"test",onData(d){answers.push(d);},onRemote(){},onState(m){states.push(m);}});
    const utterance=()=>{
      for(let i=0;i<15;i++)node.port.onmessage({data:new Float32Array(320).fill(.2)});
      for(let i=0;i<30;i++)node.port.onmessage({data:new Float32Array(320)});
    };
    utterance();await tick();assert.equal(requests.length,1);
    utterance();assert.match(states.at(-1),/Follow-up queued/);
    utterance();assert.equal(requests.length,1);
    resolveFirst();await tick();await tick();
    assert.equal(requests.length,2);assert.equal(answers.length,2);
    assert.notEqual(requests[0].event_id,requests[1].event_id);
  }finally{await room?.disconnect();globalThis.window=previous.window;globalThis.AudioWorkletNode=previous.AudioWorkletNode;globalThis.fetch=previous.fetch;}
});


test("Fish PCM stream plays frames before terminal receipt, handles split UTF-8 reads and rejects missing receipt",async()=>{
  const payload=btoa(String.fromCharCode(0,0,0,128,255,127,0,64,0,0,0,0,0,0,0,0));
  const frame="data: "+JSON.stringify({type:"pcm",data:payload})+"\n\n";
  const done="data: "+JSON.stringify({type:"done"})+"\n\n";
  const enc=new TextEncoder();
  let streamController;const values=[];
  const response=new Response(new ReadableStream({start(c){streamController=c;}}),{headers:{"Content-Type":"text/event-stream","X-DZ-Voice-Stream":"pcm-v1"}});
  const received=readPcmSpeech(response,samples=>values.push([...samples]));
  streamController.enqueue(enc.encode(frame.slice(0,12)));
  streamController.enqueue(enc.encode(frame.slice(12)));
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(values.length,1);assert.equal(values[0][1],-1);assert.equal(values[0][2],32767/32768);
  streamController.enqueue(enc.encode(done));streamController.close();
  assert.equal(await received,true);
  const incomplete=new Response(frame,{headers:{"Content-Type":"text/event-stream","X-DZ-Voice-Stream":"pcm-v1"}});
  await assert.rejects(()=>readPcmSpeech(incomplete,()=>{}),/completion unconfirmed/);
  const failed=new Response(frame+"data: "+JSON.stringify({type:"error",code:"accounting_unavailable"})+"\n\n",{headers:{"Content-Type":"text/event-stream","X-DZ-Voice-Stream":"pcm-v1"}});
  await assert.rejects(()=>readPcmSpeech(failed,()=>{}),/stream failed/);
});


test("continuous recognition sends exact 20ms mono PCM frames",()=>{
  const samples=new Float32Array(960).fill(.5);
  const frame=recognitionPcm(samples);
  assert.equal(frame.length,640);
  const view=new DataView(frame.buffer);
  assert.equal(view.getInt16(0,true),16384);
  assert.equal(view.getInt16(638,true),16384);
  assert.equal(new DataView(recognitionPcm(new Float32Array(320).fill(-1)).buffer).getInt16(0,true),-32768);
  assert.throws(()=>recognitionPcm(new Float32Array(20)));
});

test("negotiated recognition sends frames continuously, mutes raw audio and never uses buffered STT",async()=>{
  const old={window:globalThis.window,AudioWorkletNode:globalThis.AudioWorkletNode,WebSocket:globalThis.WebSocket,fetch:globalThis.fetch};
  const link=()=>({connect(){},disconnect(){}});let node,socket,room;
  const answers=[],drafts=[],sent=[],ended=[];let trackStops=0;
  class Context {
    constructor(){this.sampleRate=48000;this.destination={};this.audioWorklet={addModule:async()=>{}};}
    async resume(){} async close(){}
    createMediaStreamSource(){return link();}
    createMediaStreamDestination(){return {...link(),stream:{}};}
    createGain(){return {...link(),gain:{value:1}};}
  }
  class Worklet {constructor(){node=this;this.port={};}connect(){}disconnect(){}}
  class WS {
    constructor(){socket=this;this.readyState=1;this.bufferedAmount=0;setImmediate(()=>this.onopen());}
    send(value){sent.push(value);if(typeof value==="string"&&JSON.parse(value).csrf)setImmediate(()=>this.emit({kind:"ready"}));}
    emit(value){this.onmessage({data:JSON.stringify(value)});}
    close(){this.readyState=3;this.onclose?.();}
  }
  try{
    globalThis.window={AudioContext:Context,location:{origin:"https://dragonzpyder.xyz"}};
    globalThis.AudioWorkletNode=Worklet;globalThis.WebSocket=WS;
    globalThis.fetch=async()=>{assert.fail("No buffered transcription or speech request expected");};
    room=await connectOpenRouterVoice({stream:{getAudioTracks:()=>[{getSettings:()=>({echoCancellation:false}),stop(){trackStops++;}}]},sessionId:"test",csrf:"test",recognitionStream:true,
      onRemote(){},onState(){},onData(d){answers.push(d);},onDraft(d){drafts.push(d);},onRecognitionEnd(e){ended.push(e);}});
    assert.equal(room.acousticDuplex,false);
    const frame=new Float32Array(960).fill(.5);
    node.port.onmessage({data:frame});assert.equal(sent.at(-1).length,640);assert.ok(sent.at(-1).some(Boolean));
    room.setMuted(true);assert.deepEqual(JSON.parse(sent.at(-1)),{muted:true});
    node.port.onmessage({data:frame});assert.ok(sent.at(-1).every(x=>x===0));
    room.setMuted(false);
    socket.emit({kind:"draft",text:"hello"});assert.equal(drafts.at(-1),"hello");assert.equal(answers.length,0);
    socket.emit({kind:"user_turn"});socket.emit({kind:"accepted",event_id:"one"});
    socket.emit({kind:"answer",data:{event_id:"one",conversation_id:"test",message:"Hello",speech_segments:0,preview_spoken:true}});
    assert.equal(answers.length,1);
    socket.emit({kind:"idle_timeout"});
    assert.equal(trackStops,1);assert.equal(ended.length,1);assert.deepEqual(ended[0].pending,[]);
    assert.equal(socket.readyState,3);
    const count=sent.length;node.port.onmessage({data:frame});assert.equal(sent.length,count);
  }finally{await room?.disconnect();Object.assign(globalThis,old);}
});

test("acoustic monitor ducks sustained input but not a brief acknowledgement and restores output",()=>{
  const m=new AcousticMonitor(),quiet=new Float32Array(320).fill(.003),speech=new Float32Array(320).fill(.07);
  for(let i=0;i<40;i++)assert.equal(m.update(quiet,false),false);
  for(let i=0;i<3;i++)assert.equal(m.update(speech,true),false);
  assert.equal(m.update(quiet,true),false);
  for(let i=0;i<4;i++)assert.equal(m.update(speech,true),false);
  assert.equal(m.update(speech,true),true);
  for(let i=0;i<7;i++)assert.equal(m.update(quiet,true),true);
  assert.equal(m.update(quiet,true),false);
});
