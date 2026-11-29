package xyz.dragonzpyder.android;

import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

/** Retains an in-flight first-party request across Activity recreation.
 * No Activity, View, credential, or automatic replay is retained here. */
public final class AgentRequestViewModel extends ViewModel {
    interface Call { JSONObject execute() throws Exception; }
    interface StreamCall { JSONObject execute(DragonApi.AgentProgress progress) throws Exception; }
    static final class Outcome {
        final String id;
        final boolean running;
        final JSONObject response;
        final Exception failure;
        final boolean streaming;
        final String partial,phase,activity;
        Outcome(String id,boolean running,JSONObject response,Exception failure,boolean streaming,String partial,String phase){
            this(id,running,response,failure,streaming,partial,phase,"");
        }
        Outcome(String id,boolean running,JSONObject response,Exception failure,boolean streaming,String partial,String phase,String activity){
            this.id=id;this.running=running;this.response=response;this.failure=failure;this.streaming=streaming;this.partial=partial;this.phase=phase;this.activity=activity;
        }
    }
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final MutableLiveData<Outcome> state=new MutableLiveData<>();
    private long generation;
    private final android.os.Handler main=new android.os.Handler(android.os.Looper.getMainLooper());
    LiveData<Outcome> outcomes(){return state;}
    Outcome current(){return state.getValue();}
    // Main-thread only; never automatically resubmit a lost request.
    void start(String id, Call work){startInternal(id,false,progress->work.execute());}
    void startStreaming(String id,StreamCall work){startInternal(id,true,work);}
    private void startInternal(String id,boolean streaming,StreamCall work){
        Outcome current=state.getValue();
        if(current!=null&&current.running)throw new IllegalStateException("Agent request already active");
        final long attempt=++generation;
        state.setValue(new Outcome(id,true,null,null,streaming,"",""));
        worker.execute(()->{
            JSONObject result=null;Exception error=null;
            StringBuilder partial=new StringBuilder();
            String[] phase={""};long[] last={0};
            java.util.LinkedHashMap<String,String> activity=new java.util.LinkedHashMap<>();
            String[] plan={""};
            long started=android.os.SystemClock.elapsedRealtime();
            try{result=work.execute((type,value)->{
                if("reset".equals(type))partial.setLength(0);
                else if("phase".equals(type))phase[0]=value;
                else if("delta".equals(type)&&partial.length()<100000)partial.append(value,0,Math.min(value.length(),100000-partial.length()));
                if("tool_status".equals(type)||"artifact_status".equals(type)||"plan_status".equals(type)){
                    try{
                        JSONObject event=new JSONObject(value);
                        if("tool_status".equals(type)){
                            String key=event.optString("id"),name=event.optString("name"),status=event.optString("status");
                            if(!key.isEmpty()&&!name.isEmpty()&&activity.size()<201){
                                String label="dispatched".equals(status)?"Dispatched":"returned".equals(status)?"Returned":"failed".equals(status)?"Failed":"Unconfirmed";
                                activity.put("tool:"+key,name+" · "+label);
                            }
                        }else if("artifact_status".equals(type)&&"integrity_verified".equals(event.optString("status"))){
                            JSONObject file=event.optJSONObject("artifact");
                            if(file!=null&&!file.optString("id").isEmpty()&&activity.size()<201)activity.put("file:"+file.optString("id"),file.optString("filename")+" · Integrity verified");
                        }else if("plan_status".equals(type)){
                            org.json.JSONArray items=event.optJSONArray("items");StringBuilder text=new StringBuilder();
                            if(items!=null)for(int i=0;i<Math.min(items.length(),40);i++){JSONObject item=items.optJSONObject(i);if(item!=null){String state=item.optString("status");text.append(item.optString("title")).append(" · ").append("completed".equals(state)?"Reported complete":"in_progress".equals(state)?"In progress":"Pending").append('\n');}}
                            plan[0]=text.toString();
                        }
                    }catch(org.json.JSONException ignored){}
                }
                long now=android.os.SystemClock.elapsedRealtime();
                if("delta".equals(type)&&now-last[0]<50)return;
                last[0]=now;
                final String draft=partial.toString(),label=phase[0];
                StringBuilder details=new StringBuilder();if(!plan[0].isEmpty())details.append("Reported task plan\n").append(plan[0]);
                for(String item:activity.values())details.append(item).append('\n');
                final String evidence=details.length()==0?"":((now-started)/1000)+"s elapsed\n"+details;
                main.post(()->{if(attempt==generation)state.setValue(new Outcome(id,true,null,null,streaming,draft,label,evidence));});
            });}catch(Exception failure){error=failure;}
            final JSONObject response=result;final Exception failure=error;
            main.post(()->{
                if(attempt==generation)state.setValue(new Outcome(id,false,response,failure,streaming,"",""));
            });
        });
    }
    void reset(){generation++;state.setValue(null);}
    @Override protected void onCleared(){generation++;worker.shutdown();super.onCleared();}
}
