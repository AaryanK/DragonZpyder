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
    static final String[] CATEGORIES={"answer_detail","explanation_level","presentation","interaction","execution_tradeoff","execution_visibility"};
    private static final String[][] VALUES={{"concise","detailed"},{"introductory","technical"},{"visual","text"},{"guided","direct"},{"economy","speed","quality"},{"progress","results"}};
    private static final String[] CATEGORY_LABELS={"Answer detail","Explanation level","Presentation","Interaction","Execution priorities","Execution updates"};
    private static final String[][] VALUE_LABELS={{"Concise","Detailed"},{"Introductory","Technical"},{"Visual","Text only"},{"Guided","Direct"},{"Cost efficiency","Speed","Quality first"},{"Visible progress","Final results"}};
    static String categoryLabel(String category)throws JSONException{
        for(int i=0;i<CATEGORIES.length;i++)if(CATEGORIES[i].equals(category))return CATEGORY_LABELS[i];
        throw new JSONException("Unknown preference category");
    }
    static String valueLabel(String category,String value)throws JSONException{
        for(int i=0;i<CATEGORIES.length;i++)if(CATEGORIES[i].equals(category))
            for(int j=0;j<VALUES[i].length;j++)if(VALUES[i][j].equals(value))return VALUE_LABELS[i][j];
        throw new JSONException("Invalid preference choice");
    }
    private static void checkSources(JSONObject choice,JSONArray records)throws JSONException{
        JSONArray ids=choice.getJSONArray("memory_ids");
        if(ids.length()<1||ids.length()>5)throw new JSONException("Invalid memory provenance");
        Set<String> unique=new HashSet<>();
        for(int i=0;i<ids.length();i++){
            String key=id(ids.getString(i));JSONObject row=find(records,key);
            if(!unique.add(key)||row==null||!row.getBoolean("recall_in_chat"))throw new JSONException("Preference source changed");
        }
    }
    static JSONObject profile(JSONObject receipt,JSONArray records)throws JSONException{
        if(!"explicit_recall_enabled_memories".equals(receipt.getString("source")))throw new JSONException("Invalid preference source");
        JSONObject p=receipt.getJSONObject("preferences"),result=new JSONObject();
        for(String category:CATEGORIES){
            if(!p.has(category))continue;
            JSONObject item=p.getJSONObject(category);String status=item.getString("status");
            if("explicit".equals(status)){
                valueLabel(category,item.getString("value"));checkSources(item,records);
            }else if("conflict".equals(status)){
                JSONArray choices=item.getJSONArray("choices");Set<String> unique=new HashSet<>();
                if(choices.length()<2||choices.length()>3)throw new JSONException("Invalid preference conflict");
                for(int i=0;i<choices.length();i++){
                    JSONObject choice=choices.getJSONObject(i);String value=choice.getString("value");
                    valueLabel(category,value);checkSources(choice,records);
                    if(!unique.add(value))throw new JSONException("Duplicate conflict choice");
                }
            }else throw new JSONException("Invalid preference status");
            result.put(category,item);
        }
        return result;
    }

    static JSONObject consolidation(JSONObject receipt,JSONArray records)throws JSONException{
        JSONObject value=receipt.getJSONObject("consolidation");
        if(!"non_destructive_explicit_equivalence".equals(value.getString("policy")))throw new JSONException("Invalid consolidation policy");
        Object count=value.get("source_count"),distinct=value.get("distinct_count");
        if(!(count instanceof Integer)||!(distinct instanceof Integer))throw new JSONException("Invalid consolidation counts");
        int active=0,duplicates=0;
        for(int i=0;i<records.length();i++)if(memory(records.getJSONObject(i)).getBoolean("recall_in_chat"))active++;
        if((Integer)count!=active||(Integer)distinct<0||(Integer)distinct>active)throw new JSONException("Consolidation sources changed");
        JSONArray groups=value.getJSONArray("equivalent_groups");Set<String> seen=new HashSet<>();
        if(groups.length()>100)throw new JSONException("Consolidation group bound");
        for(int i=0;i<groups.length();i++){
            JSONObject group=groups.getJSONObject(i);JSONArray ids=group.getJSONArray("source_ids");
            String kind=group.getString("kind"),representative=group.getString("representative"),representativeId=id(group.getString("representative_id"));
            if(!("preference".equals(kind)||"exact_text".equals(kind))||ids.length()<2||ids.length()>200||representative.length()>4000)
                throw new JSONException("Invalid consolidation group");
            boolean foundRepresentative=false;
            for(int j=0;j<ids.length();j++){
                String key=id(ids.getString(j));JSONObject source=find(records,key);
                if(!seen.add(key)||source==null||!source.getBoolean("recall_in_chat"))throw new JSONException("Consolidation source changed");
                if("exact_text".equals(kind)&&!representative.equals(source.getString("content")))throw new JSONException("Invalid exact equivalence");
                if(key.equals(representativeId)){
                    if(!representative.equals(source.getString("content")))throw new JSONException("Representative changed");
                    foundRepresentative=true;
                }
            }
            if(!foundRepresentative)throw new JSONException("Representative unavailable");
            duplicates+=ids.length()-1;
        }
        if(active-(Integer)distinct!=duplicates)throw new JSONException("Consolidation counts changed");
        return value;
    }
    static boolean possiblePreference(String content){
        return content!=null&&content.length()<=240&&!content.contains("\n")&&!content.contains("\r")&&
            content.trim().matches("(?i)^(?:i (?:prefer|like|want)|my preference is|please remember(?: that)? i prefer)\\s+.+$");
    }
    static JSONObject suggestion(JSONObject settings,JSONObject response,String content)throws JSONException{
        settings(settings);
        if(!settings.getBoolean("recall_enabled")||!settings.getBoolean("suggestions_enabled")||response.isNull("candidate"))return null;
        JSONObject candidate=response.getJSONObject("candidate");
        if(!possiblePreference(content)||!content.equals(candidate.getString("content"))||
            !Boolean.TRUE.equals(candidate.opt("requires_confirmation"))||!Boolean.TRUE.equals(response.opt("recall_enabled"))||
            !settings.get("revision").equals(response.get("settings_revision")))
            throw new JSONException("Memory suggestion changed");
        valueLabel(candidate.getString("category"),candidate.getString("value"));
        return new JSONObject(candidate.toString()).put("revision",settings.getInt("revision"));
    }
    static JSONObject confirmSuggestion(JSONObject candidate)throws JSONException{
        String content=candidate.getString("content");
        Object revision=candidate.get("revision");
        if(!possiblePreference(content)||!Boolean.TRUE.equals(candidate.opt("requires_confirmation"))||
            !(revision instanceof Integer)||(Integer)revision<0||(Integer)revision==Integer.MAX_VALUE)
            throw new JSONException("Invalid preference confirmation");
        valueLabel(candidate.getString("category"),candidate.getString("value"));
        return new JSONObject().put("id",UUID.randomUUID().toString()).put("expected_revision",revision)
            .put("content",content).put("recall_in_chat",true).put("consent",true);
    }
    static JSONObject confirmedSuggestion(JSONObject request,JSONObject result)throws JSONException{
        JSONObject m=memory(result.getJSONObject("memory"));
        Object existing=result.get("already_saved");
        if(!(existing instanceof Boolean)||!m.getBoolean("recall_in_chat")||!request.getString("content").equals(m.getString("content"))||
            (!((Boolean)existing)&&!request.getString("id").equals(m.getString("id"))))
            throw new JSONException("Preference confirmation not verified");
        return m;
    }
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
