package xyz.dragonzpyder.android;

import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONException;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

/** Presentation only. Server remains authoritative for account consent and data. */
final class PersonalMemoryContract {
    static final String ROUTE="/dz/v2/personal/memory";
    static final String[] FLAGS={"recall_enabled","suggestions_enabled","history_enabled"};
    private PersonalMemoryContract(){}
    static JSONObject settings(JSONObject value) throws JSONException {
        Object revision=value.get("revision");
        if(!(revision instanceof Integer)||((Integer)revision)<0||((Integer)revision)==Integer.MAX_VALUE)
            throw new JSONException("Invalid memory settings revision");
        for(String flag:FLAGS)if(!(value.get(flag) instanceof Boolean))throw new JSONException("Invalid memory settings");
        return value;
    }
    static JSONObject changeSettings(JSONObject before,boolean recall,boolean suggestions,boolean history) throws JSONException {
        settings(before);
        return new JSONObject().put("expected_revision",before.getInt("revision"))
            .put(FLAGS[0],recall).put(FLAGS[1],suggestions).put(FLAGS[2],history);
    }
    static void verifySettings(JSONObject before,JSONObject patch,JSONObject next) throws JSONException {
        settings(before);settings(next);
        boolean changed=false;
        for(String flag:FLAGS){
            if(!(patch.get(flag) instanceof Boolean)||next.getBoolean(flag)!=patch.getBoolean(flag))
                throw new JSONException("Memory settings save unconfirmed");
            changed|=before.getBoolean(flag)!=next.getBoolean(flag);
        }
        if(patch.getInt("expected_revision")!=before.getInt("revision")||next.getInt("revision")!=before.getInt("revision")+(changed?1:0))
            throw new JSONException("Unexpected memory settings revision");
    }
    static String id(String value) throws JSONException {
        if(value==null||!value.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"))
            throw new JSONException("Invalid memory identifier");
        return value;
    }
    static JSONObject memory(JSONObject item) throws JSONException {
        id(item.getString("id"));
        Object content=item.get("content"),digest=item.get("sha256");
        if(!(content instanceof String)||((String)content).trim().isEmpty()||((String)content).length()>4000||
           !(digest instanceof String)||!((String)digest).matches("[a-f0-9]{64}")||
           !(item.get("recall_in_chat") instanceof Boolean))throw new JSONException("Invalid memory record");
        return item;
    }
    static JSONArray memories(JSONObject receipt) throws JSONException {
        JSONArray rows=receipt.getJSONArray("memories");if(rows.length()>200)throw new JSONException("Memory list exceeds limit");
        Set<String> ids=new HashSet<>();
        for(int i=0;i<rows.length();i++)if(!ids.add(memory(rows.getJSONObject(i)).getString("id")))throw new JSONException("Duplicate memory");
        return rows;
    }
    static JSONObject changeMemory(JSONObject prior,String content,boolean recall) throws JSONException {
        if(content==null||content.trim().isEmpty()||content.codePointCount(0,content.length())>2000)
            throw new JSONException("Enter 1–2000 memory characters");
        JSONObject request=new JSONObject().put("content",content).put("recall_in_chat",recall).put("consent",true);
        if(prior==null)request.put("id",UUID.randomUUID().toString());
        else request.put("expected_sha256",memory(prior).getString("sha256"));
        return request;
    }
    static void verifyMemory(JSONObject prior,JSONObject request,JSONObject next) throws JSONException {
        memory(next);
        String expectedId=prior==null?request.getString("id"):memory(prior).getString("id");
        if(!expectedId.equals(next.getString("id"))||!request.getString("content").equals(next.getString("content"))||
            request.getBoolean("recall_in_chat")!=next.getBoolean("recall_in_chat"))throw new JSONException("Memory save not confirmed");
    }
    static JSONObject find(JSONArray rows,String id) throws JSONException {
        for(int i=0;i<rows.length();i++){JSONObject m=memory(rows.getJSONObject(i));if(id.equals(m.getString("id")))return m;}
        return null;
    }
}
