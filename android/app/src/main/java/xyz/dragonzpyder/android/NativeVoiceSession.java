package xyz.dragonzpyder.android;

import android.content.Context;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import java.util.Collections;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import org.json.JSONObject;
import org.json.JSONArray;
import java.util.HashSet;
import java.util.ArrayDeque;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import org.webrtc.*;

/** One foreground-only audio session. Provider secrets never enter Android. */
final class NativeVoiceSession {
    interface Listener { void status(String value); default void result(String transcript, JSONObject response){} }
    private final DragonApi api;
    private final Context context;
    private final Listener listener;
    private final String conversationId;
    private final JSONArray selectedConnections;
    private final HashSet<String> seen=new HashSet<>();
    private final ArrayDeque<JSONObject> pending=new ArrayDeque<>();
    private boolean agentBusy, userSpeaking;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private final String id=UUID.randomUUID().toString();
    private PeerConnectionFactory factory;
    private PeerConnection peer;
    private AudioSource source;
    private AudioTrack track;
    private DataChannel channel;
    private AudioManager audio;
    private int previousMode;
    private boolean audioChanged,closed,offered,muted,connected;
    private volatile boolean startAttempted;
    NativeVoiceSession(Context context,DragonApi api,String conversationId,JSONArray selectedConnections,Listener listener){
        this.context=context.getApplicationContext();this.api=api;this.listener=listener;
        this.conversationId=conversationId;this.selectedConnections=selectedConnections;
    }
    private void status(String s){if(!closed)listener.status(s);}
    private final Runnable timeout=()->{if(!closed){status("Voice timed out.");close();}};
    void start(){
        try{
            status("Connecting…");
            main.postDelayed(timeout,60000);
            audio=(AudioManager)context.getSystemService(Context.AUDIO_SERVICE);
            previousMode=audio.getMode();audio.setMode(AudioManager.MODE_IN_COMMUNICATION);audioChanged=true;
            PeerConnectionFactory.initialize(PeerConnectionFactory.InitializationOptions.builder(context).createInitializationOptions());
            factory=PeerConnectionFactory.builder().createPeerConnectionFactory();
            PeerConnection.RTCConfiguration config=new PeerConnection.RTCConfiguration(Collections.emptyList());
            config.sdpSemantics=PeerConnection.SdpSemantics.UNIFIED_PLAN;
            peer=factory.createPeerConnection(config,new PeerConnection.Observer(){
                public void onSignalingChange(PeerConnection.SignalingState state){}
                public void onIceConnectionChange(PeerConnection.IceConnectionState state){main.post(()->{
                    if(closed)return;
                    if(state==PeerConnection.IceConnectionState.CONNECTED||state==PeerConnection.IceConnectionState.COMPLETED){connected=true;status(muted?"Microphone muted":"Ready · microphone live");}
                    else if(state==PeerConnection.IceConnectionState.FAILED||state==PeerConnection.IceConnectionState.CLOSED){status("Voice connection ended.");close();}
                });}
                public void onIceConnectionReceivingChange(boolean receiving){}
                public void onIceGatheringChange(PeerConnection.IceGatheringState state){if(state==PeerConnection.IceGatheringState.COMPLETE)main.post(()->sendOffer());}
                public void onIceCandidate(IceCandidate c){}
                public void onIceCandidatesRemoved(IceCandidate[] candidates){}
                public void onAddStream(MediaStream stream){}
                public void onRemoveStream(MediaStream stream){}
                public void onDataChannel(DataChannel data){}
                public void onRenegotiationNeeded(){}
            });
            if(peer==null)throw new IllegalStateException("Peer unavailable");
            source=factory.createAudioSource(new MediaConstraints());
            track=factory.createAudioTrack("dragon-mic",source);
            peer.addTrack(track,Collections.singletonList("audio"));
            channel=peer.createDataChannel("oai-events",new DataChannel.Init());
            if(channel!=null)channel.registerObserver(new DataChannel.Observer(){
                public void onBufferedAmountChange(long previousAmount){}
                public void onStateChange(){}
                public void onMessage(DataChannel.Buffer buffer){
                    if(buffer.binary||buffer.data.remaining()>65536)return;
                    try{
                        byte[] bytes=new byte[buffer.data.remaining()];buffer.data.get(bytes);
                        JSONObject event=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
                        main.post(()->onProviderEvent(event));
                    }catch(Exception malformed){/* Never log provider payloads. */}
                }
            });
            peer.createOffer(new Sdp(){
                @Override public void onCreateSuccess(SessionDescription offer){main.post(()->{
                    if(!closed&&peer!=null)peer.setLocalDescription(new Sdp(){
                        @Override public void onSetSuccess(){main.post(()->{if(!closed&&peer!=null&&peer.iceGatheringState()==PeerConnection.IceGatheringState.COMPLETE)sendOffer();});}
                    },offer);
                });}
            },new MediaConstraints());
        }catch(Exception|LinkageError failure){status("Native voice initialization failed.");close();}
    }
    private abstract class Sdp implements SdpObserver {
        public void onCreateSuccess(SessionDescription s){}
        public void onSetSuccess(){}
        public void onCreateFailure(String error){main.post(()->{status("Voice negotiation failed.");close();});}
        public void onSetFailure(String error){onCreateFailure(error);}
    }
    private void sendOffer(){
        if(closed||offered||peer==null||peer.getLocalDescription()==null)return;
        offered=true;
        String sdp=peer.getLocalDescription().description;
        io.execute(()->{
            try{
                startAttempted=true;
                JSONObject offer=new JSONObject().put("session_id",id).put("sdp",sdp).put("agent_mode",true).put("mcp_connection_ids",selectedConnections);
                if(!conversationId.isEmpty())offer.put("conversation_id",conversationId);
                JSONObject response=(JSONObject)api.call("/dz/v2/personal/voice/start",offer);
                if(!response.optBoolean("agent_mode"))throw new IllegalStateException("Canonical agent unavailable");
                if(!id.equals(response.optString("session_id")))throw new IllegalStateException("Voice session mismatch");
                String answer=response.getString("sdp");
                int duration=Math.max(1,Math.min(600,response.optInt("duration_seconds",300)));
                main.post(()->{
                    if(closed||peer==null)return;
                    peer.setRemoteDescription(new Sdp(){
                        @Override public void onSetSuccess(){main.post(()->{if(!closed){main.removeCallbacks(timeout);main.postDelayed(timeout,duration*1000L);status("Audio negotiated · connecting");}});}
                    },new SessionDescription(SessionDescription.Type.ANSWER,answer));
                });
            }catch(Exception failure){main.post(()->{status("Voice setup failed or unconfirmed. No automatic retry.");close();});}
        });
    }
    private void onProviderEvent(JSONObject event){
        if(closed||!connected)return;
        switch(event.optString("type")){
            case "conversation.item.input_audio_transcription.completed":
                acceptTranscript(event);break;
            case "input_audio_buffer.speech_started":userSpeaking=true;if(!muted)status("Listening…");break;
            case "input_audio_buffer.speech_stopped":userSpeaking=false;if(!muted)status("Thinking…");break;
            case "output_audio_buffer.started":status("Speaking…");break;
            case "output_audio_buffer.stopped":
            case "output_audio_buffer.cleared":status(muted?"Microphone muted":"Ready · microphone live");break;
            case "error":status("Voice provider reported an error.");break;
            default:break;
        }
    }
    private void acceptTranscript(JSONObject event){
        String eventId=event.optString("item_id"), text=event.optString("transcript").trim();
        if(!eventId.matches("[A-Za-z0-9_-]{1,180}")||text.isEmpty()||text.length()>12000||seen.contains(eventId))return;
        if(pending.size()>=8){status("Voice queue full. Please wait.");return;}
        seen.add(eventId);
        try{pending.add(new JSONObject().put("event_id",eventId).put("transcript",text));}catch(Exception invalid){return;}
        drain();
    }
    private void drain(){
        if(closed||agentBusy||pending.isEmpty())return;
        JSONObject turn=pending.removeFirst();
        agentBusy=true;status("Working through DragonZpyder…");
        io.execute(()->{
            try{
                JSONObject result=(JSONObject)api.call("/dz/v2/personal/voice/"+id+"/turn",turn);
                if(result.optString("conversation_id").isEmpty()||!result.has("message"))throw new IllegalStateException("Unconfirmed response");
                main.post(()->{
                    if(closed)return;
                    agentBusy=false;
                    listener.result(turn.optString("transcript"),result);
                    if(pending.isEmpty()&&!userSpeaking)playAnswer(result.optString("spoken_message",result.optString("message")));
                    drain();
                });
            }catch(Exception failure){main.post(()->{
                if(closed)return;
                agentBusy=false;pending.clear();
                status("Request outcome unconfirmed. Check chat before repeating.");
            });}
        });
    }
    private void playAnswer(String answer){
        if(channel==null||channel.state()!=DataChannel.State.OPEN||answer.isEmpty())return;
        try{
            JSONObject message=new JSONObject().put("type","message").put("role","user")
                .put("content",new JSONArray().put(new JSONObject().put("type","input_text").put("text",answer.substring(0,Math.min(10000,answer.length())))));
            JSONObject response=new JSONObject().put("conversation","none")
                .put("instructions","Read the supplied answer naturally. Do not add facts, claims or actions.")
                .put("input",new JSONArray().put(message));
            JSONObject command=new JSONObject().put("type","response.create").put("response",response);
            if(!channel.send(new DataChannel.Buffer(ByteBuffer.wrap(command.toString().getBytes(StandardCharsets.UTF_8)),false)))status("Answer saved in chat; playback unavailable.");
        }catch(Exception failure){status("Answer saved in chat; playback unavailable.");}
    }
    void mute(boolean value){if(!closed&&track!=null){muted=value;track.setEnabled(!value);status(value?"Microphone muted":connected?"Ready · microphone live":"Connecting…");}}
    void close(){
        if(closed)return;closed=true;main.removeCallbacks(timeout);
        if(track!=null)track.setEnabled(false);
        if(channel!=null){channel.unregisterObserver();channel.close();channel.dispose();channel=null;}
        if(peer!=null){peer.close();peer.dispose();peer=null;}
        if(track!=null){track.dispose();track=null;}
        if(source!=null){source.dispose();source=null;}
        if(factory!=null){factory.dispose();factory=null;}
        if(audioChanged&&audio!=null)audio.setMode(previousMode);
        // Queue behind an in-flight start; the server also reconciles expired calls.
        io.execute(()->{if(startAttempted){try{api.call("/dz/v2/personal/voice/"+id+"/end",new JSONObject());}catch(Exception unconfirmed){main.post(()->listener.status("Microphone closed; server hangup not confirmed."));}}});
        io.shutdown();
    }
}
