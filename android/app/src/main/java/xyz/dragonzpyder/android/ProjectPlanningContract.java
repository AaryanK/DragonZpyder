package xyz.dragonzpyder.android;

import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.time.LocalDate;

/** Native client of the canonical owner/revision-scoped project plan service.
 * A plan is user-authored metadata, not a tool grant or verified outcome. */
final class ProjectPlanningContract {
    static final String ROUTE="/dz/v2/personal/projects";
    static final String[] PRIORITIES={"low","normal","high","critical"};
    static final String[] STATES={"planned","active","paused","completed"};
    private static final long MAX_REV=9007199254740991L;
    private ProjectPlanningContract(){}
    static String id(Object v)throws JSONException{
        if(!(v instanceof String)||!((String)v).matches("[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"))throw new JSONException("Invalid project ID");
        return (String)v;
    }
    static String route(String id)throws JSONException{return ROUTE+"/"+id(id)+"/planning";}
    static long revision(JSONObject value)throws JSONException{
        Object v=value.get("revision");
        if(!(v instanceof Integer||v instanceof Long)||((Number)v).longValue()<0||((Number)v).longValue()>MAX_REV)throw new JSONException("Invalid project revision");
        return ((Number)v).longValue();
    }
    static JSONArray inventory(JSONObject value)throws JSONException{
        if(!Boolean.TRUE.equals(value.opt("project_plans_enabled")))throw new JSONException("Project planning unavailable");
        JSONArray rows=value.getJSONArray("projects");
        if(rows.length()>100)throw new JSONException("Project list exceeds bound");
        Set<String> ids=new HashSet<>();
        for(int i=0;i<rows.length();i++){
            JSONObject p=rows.getJSONObject(i);
            if(!ids.add(id(p.get("id")))||!(p.get("name") instanceof String)||p.getString("name").length()>80)throw new JSONException("Invalid project list");
        }
        return rows;
    }
    static JSONObject plan(JSONObject p)throws JSONException{
        if(p.length()!=5||!(p.get("objective") instanceof String)||p.getString("objective").length()>2000||
            !Arrays.asList(PRIORITIES).contains(p.get("priority"))||!Arrays.asList(STATES).contains(p.get("state")))throw new JSONException("Invalid planning fields");
        Object target=p.get("target_date");
        if(target!=JSONObject.NULL){
            if(!(target instanceof String)||!((String)target).matches("[0-9]{4}-[0-9]{2}-[0-9]{2}"))throw new JSONException("Use YYYY-MM-DD");
            try{if(!LocalDate.parse((String)target).toString().equals(target)||((String)target).startsWith("0000"))throw new IllegalArgumentException();}
            catch(RuntimeException invalid){throw new JSONException("Invalid calendar date");}
        }
        JSONArray deps=p.getJSONArray("dependencies");Set<String> seen=new HashSet<>();
        if(deps.length()>20)throw new JSONException("At most 20 dependencies");
        for(int i=0;i<deps.length();i++)if(!seen.add(id(deps.get(i))))throw new JSONException("Duplicate dependency");
        return p;
    }
    static JSONObject receipt(JSONObject r,String project)throws JSONException{
        if(!id(project).equals(id(r.get("project_id"))))throw new JSONException("Project receipt identity mismatch");
        revision(r);plan(r.getJSONObject("plan"));
        JSONArray deps=r.getJSONObject("plan").getJSONArray("dependencies");
        for(int i=0;i<deps.length();i++)if(project.equals(deps.getString(i)))throw new JSONException("Self dependency");
        return r;
    }
    static JSONObject request(JSONObject before,String project,JSONObject draft)throws JSONException{
        receipt(before,project);plan(draft);
        JSONArray deps=draft.getJSONArray("dependencies");
        for(int i=0;i<deps.length();i++)if(project.equals(deps.getString(i)))throw new JSONException("Self dependency");
        if(revision(before)>=MAX_REV)throw new JSONException("Revision exhausted");
        return new JSONObject(draft.toString()).put("expected_revision",revision(before));
    }
    static JSONObject verify(JSONObject before,String project,JSONObject draft,JSONObject saved,JSONObject after)throws JSONException{
        receipt(before,project);receipt(saved,project);receipt(after,project);plan(draft);
        long expected=revision(before)+(revision(before)>0&&TaskWorkspaceProfiles.equivalent(before.getJSONObject("plan"),draft)?0:1);
        if(revision(saved)!=expected||revision(after)!=expected||
            !TaskWorkspaceProfiles.equivalent(saved.getJSONObject("plan"),draft)||
            !TaskWorkspaceProfiles.equivalent(after.getJSONObject("plan"),draft))
            throw new JSONException("Project plan save unconfirmed. Reload before editing.");
        return after;
    }
    static JSONArray attention(JSONObject value)throws JSONException{
        JSONArray rows=value.getJSONArray("items");if(rows.length()>20)throw new JSONException("Invalid project attention");
        Set<String> seen=new HashSet<>();
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.getJSONObject(i);
            if(!seen.add(id(r.get("project_id")))||!(r.get("name") instanceof String)||r.getString("name").length()>80||
                !Boolean.TRUE.equals(r.get("requires_user_action")))throw new JSONException("Invalid project attention");
            JSONArray reasons=r.getJSONArray("reasons");if(reasons.length()<1||reasons.length()>3)throw new JSONException("Invalid attention reasons");
            for(int j=0;j<reasons.length();j++)reason(reasons.getString(j));
        }
        return rows;
    }
    static String reason(String v)throws JSONException{
        switch(v){
            case "target_date_passed":return "Target date passed";
            case "target_date_approaching":return "Target date approaching";
            case "pending_dependencies":return "Pending dependencies";
            case "high_priority":return "High priority";
            case "workflow_requires_review":return "Recorded workflow requires review";
            case "blocking_other_projects":return "Blocking other project goals";
            default:throw new JSONException("Unknown attention reason");
        }
    }
}
