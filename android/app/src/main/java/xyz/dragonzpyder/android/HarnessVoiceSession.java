package xyz.dragonzpyder.android;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.media.AudioRecord;
import android.media.AudioFormat;
import android.media.MediaRecorder;
import android.media.MediaPlayer;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Base64;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** Foreground native half-duplex speech via the canonical owner-scoped voice API.
 * No provider credentials, persistent recordings or automatic turn retries. */
final class HarnessVoiceSession {
    interface Listener { void status(String text); void result(JSONObject data); }
    private final Context context;
    private final DragonApi api;
    private final Listener listener;
    private final boolean dictate;
    private final JSONObject offer;
    private final String id=UUID.randomUUID().toString();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private volatile boolean closed,muted;
    private volatile AudioRecord recording;
    private long deadline;
    HarnessVoiceSession(Context context,DragonApi api,String conversation,Collection<String> connections,boolean dictate,Listener listener)throws JSONException{
        this.context=context.getApplicationContext();this.api=api;this.listener=listener;this.dictate=dictate;
        offer=new JSONObject().put("session_id",id).put("source","android")
            .put("conversation_id",conversation.isEmpty()?JSONObject.NULL:conversation)
            .put("mcp_connection_ids",new JSONArray(connections));
    }
    void start(){io.execute(this::run);}
    private void status(String value){main.post(()->{if(!closed)listener.status(value);});}
    void mute(boolean value){muted=value;AudioRecord r=recording;if(value&&r!=null)try{r.stop();}catch(Exception ignored){}}
    void close(){closed=true;AudioRecord r=recording;if(r!=null)try{r.stop();}catch(Exception ignored){}io.shutdown();}
    private void run(){
        boolean attempted=false;
        try{
            if(context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED)
                throw new SecurityException("Microphone permission not granted");
            status("Connecting to DragonZpyder…");
            attempted=true;
            JSONObject grant=(JSONObject)api.call("/dz/v2/personal/voice/sessions",offer);
            if(!id.equals(grant.optString("session_id"))||!"openrouter".equals(grant.optString("transport")))throw new IOException("Voice grant invalid");
            deadline=SystemClock.elapsedRealtime()+Math.max(1,Math.min(300,grant.optInt("duration_seconds",300)))*1000L;
            while(!closed&&SystemClock.elapsedRealtime()<deadline){
                if(muted){Thread.sleep(100);continue;}
                status("Listening…");
                byte[] audio=capture();
                if(closed)break;
                if(audio==null||muted)continue;
                String event=UUID.randomUUID().toString();
                JSONObject body=new JSONObject().put("event_id",event).put("audio",Base64.encodeToString(audio,Base64.NO_WRAP))
                    .put("format","pcm_s16le").put("sample_rate",16000).put("channels",1);
                status(dictate?"Transcribing…":"Transcribing and working…");
                JSONObject data=(JSONObject)api.call("/dz/v2/personal/voice/sessions/"+id+(dictate?"/dictate":"/turn"),body);
                if(closed)break;
                if(!event.equals(data.optString("event_id")))throw new IOException("Voice event mismatch");
                if("no_speech".equals(data.optString("status")))continue;
                if(dictate){
                    if(!"transcribed".equals(data.optString("status")))throw new IOException("Dictation not confirmed");
                    main.post(()->{if(!closed)listener.result(data);});return;
                }
                if(data.optString("conversation_id").isEmpty()||data.optString("message").isEmpty())throw new IOException("Voice result unconfirmed");
                main.post(()->{if(!closed)listener.result(data);});
                for(int i=0;i<Math.min(4,data.optInt("speech_segments",0))&&!closed;i++){
                    status("Preparing speech…");
                    byte[] speech=api.voiceSpeech(id,event,i);
                    if(!closed){status("Speaking…");play(speech);}
                }
                Thread.sleep(350);
            }
            status("Voice session ended.");
        }catch(SecurityException e){status("Microphone permission unavailable. Grant microphone permission before restarting voice.");}
        catch(Exception|LinkageError e){status("Voice unavailable or outcome unconfirmed. Check chat before repeating.");}
        finally{
            if(attempted)try{api.call("/dz/v2/personal/voice/sessions/"+id+"/end",new JSONObject());}catch(Exception ignored){}
            io.shutdown();
        }
    }
    private byte[] capture()throws Exception{
        int min=AudioRecord.getMinBufferSize(16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT);
        if(min<1)throw new IOException("Microphone format unavailable");
        if(context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED)
            throw new SecurityException("Microphone permission not granted");
        AudioRecord r=new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION,16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT,Math.max(min,6400));
        recording=r;
        try{
            if(r.getState()!=AudioRecord.STATE_INITIALIZED)throw new IOException("Microphone unavailable");
            r.startRecording();
            ArrayDeque<byte[]> pre=new ArrayDeque<>();ByteArrayOutputStream out=null;
            short[] frame=new short[320];int hot=0,cold=0,voiced=0;double noise=.004;
            while(!closed&&!muted&&SystemClock.elapsedRealtime()<deadline){
                int n=r.read(frame,0,frame.length,AudioRecord.READ_BLOCKING);
                if(n<=0){if(closed||muted)return null;throw new IOException("Microphone read failed");}
                double sum=0;byte[] bytes=new byte[n*2];
                for(int i=0;i<n;i++){double x=frame[i]/32768.0;sum+=x*x;bytes[i*2]=(byte)frame[i];bytes[i*2+1]=(byte)(frame[i]>>8);}
                double rms=Math.sqrt(sum/n);boolean loud=rms>Math.max(.012,Math.min(.07,noise*3.5));
                if(out==null){
                    if(!loud)noise=.98*noise+.02*rms;
                    pre.add(bytes);if(pre.size()>12)pre.remove();
                    hot=loud?hot+1:0;
                    if(hot>=3){out=new ByteArrayOutputStream();for(byte[] b:pre)out.write(b);voiced=hot;}
                }else{
                    out.write(bytes);if(loud){voiced++;cold=0;}else cold++;
                    if(cold>=30||out.size()>=928000)return voiced>=8?out.toByteArray():null;
                }
            }
            return null;
        }finally{recording=null;try{r.stop();}catch(Exception ignored){}r.release();}
    }
    private void play(byte[] audio)throws Exception{
        File file=File.createTempFile("voice-",".mp3",context.getCacheDir());
        MediaPlayer player=new MediaPlayer();
        try{
            try(FileOutputStream out=new FileOutputStream(file)){out.write(audio);}
            player.setDataSource(file.getAbsolutePath());
            player.setAudioAttributes(new android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_MEDIA).setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH).build());
            player.prepare();player.start();long until=SystemClock.elapsedRealtime()+120000;
            while(!closed&&player.isPlaying()&&SystemClock.elapsedRealtime()<until)Thread.sleep(80);
        }finally{player.release();file.delete();}
    }
}
