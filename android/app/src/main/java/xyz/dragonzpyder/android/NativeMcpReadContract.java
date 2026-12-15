package xyz.dragonzpyder.android;

import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONException;
import java.util.HashSet;
import java.util.Set;
import java.nio.charset.StandardCharsets;

/** Native client of the existing authenticated MCP broker; actions require separate server approval. */
final class NativeMcpReadContract {
    private NativeMcpReadContract(){}
    static String route(String alias,String suffix)throws JSONException{
        if(alias==null||!alias.matches("c[a-f0-9]{30}")||
            !("".equals(suffix)||"/describe".equals(suffix)||"/submit".equals(suffix)))
            throw new JSONException("Invalid native tool route");
        return "/dz/internal/mcp/connections/"+alias+"/native-tools"+suffix;
    }
    private static String name(JSONObject item)throws JSONException{
        Object value=item.get("tool_name");
        if(!(value instanceof String)||!((String)value).matches("[A-Za-z0-9_.:-]{1,160}"))throw new JSONException("Invalid tool name");
        return (String)value;
    }
    private static String digest(JSONObject item,String field)throws JSONException{
        Object value=item.get(field);
        if(!(value instanceof String)||!((String)value).matches("[a-f0-9]{64}"))throw new JSONException("Invalid tool digest");
        return (String)value;
    }
    static JSONArray inventory(JSONObject response)throws JSONException{
        JSONArray source=response.getJSONArray("tools"),checked=new JSONArray();
        if(source.length()>200)throw new JSONException("Tool inventory exceeds bound");
        Set<String> seen=new HashSet<>();
        for(int i=0;i<source.length();i++){
            JSONObject tool=source.getJSONObject(i);String n=name(tool),p=tool.getString("permission");
            if(!seen.add(n)||!("read".equals(p)||"review".equals(p)||"dynamic_review".equals(p)))throw new JSONException("Invalid inventory policy");
            checked.put(new JSONObject().put("tool_name",n).put("permission",p));
        }
        return checked;
    }
    static JSONArray readInventory(JSONObject response)throws JSONException{
        JSONArray rows=inventory(response),reads=new JSONArray();
        for(int i=0;i<rows.length();i++){JSONObject t=rows.getJSONObject(i);if("read".equals(t.getString("permission")))reads.put(name(t));}
        return reads;
    }
    static JSONObject inspect(JSONObject value,String alias,String tool,String permission)throws JSONException{
        route(alias,"/describe");
        if(!("read".equals(permission)||"review".equals(permission)||"dynamic_review".equals(permission))||
            !alias.equals(value.getString("account_id"))||!tool.equals(name(value))||
            !permission.equals(value.getString("permission")))throw new JSONException("Tool policy changed");
        digest(value,"schema_sha256");
        if(value.getJSONObject("input_schema").toString().getBytes(StandardCharsets.UTF_8).length>32000||
            value.getString("description").length()>2000)throw new JSONException("Tool description exceeds bound");
        return value;
    }
    static JSONObject description(JSONObject value,String alias,String tool)throws JSONException{
        return inspect(value,alias,tool,"read");
    }
    static JSONObject submitRequest(JSONObject inspected,String alias,String tool,String permission,JSONObject arguments)throws JSONException{
        inspect(inspected,alias,tool,permission);
        if(arguments==null||arguments.toString().getBytes(StandardCharsets.UTF_8).length>16000)throw new JSONException("Arguments exceed bound");
        return new JSONObject().put("tool_name",tool).put("permission",permission)
            .put("schema_sha256",digest(inspected,"schema_sha256")).put("arguments",arguments);
    }
    static JSONObject request(JSONObject inspected,String alias,String tool,JSONObject arguments)throws JSONException{
        return submitRequest(inspected,alias,tool,"read",arguments);
    }
    static final String ACTIONS="/dz/internal/mcp/actions";
    private static String actionId(JSONObject item)throws JSONException{
        String id=item.getString("action_id");
        if(!id.matches("[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"))throw new JSONException("Invalid action identity");
        return id;
    }
    static JSONObject action(JSONObject item)throws JSONException{
        actionId(item);digest(item,"approval_digest");digest(item,"schema_sha256");name(item);
        route(item.getString("connection_id"),"");
        for(String field:new String[]{"provider_id","account_label","state","expires_at"}){
            Object v=item.get(field);if(!(v instanceof String)||((String)v).length()>1024)throw new JSONException("Invalid review metadata");
        }
        try{java.time.Instant.parse(item.getString("expires_at"));}catch(RuntimeException invalid){throw new JSONException("Invalid action expiry");}
        if(!java.util.Arrays.asList("pending","executing","completed","cancelled","expired","rejected","uncertain").contains(item.getString("state")))throw new JSONException("Invalid action state");
        if(item.getJSONObject("arguments").toString().getBytes(StandardCharsets.UTF_8).length>131072)throw new JSONException("Review exceeds bound");
        JSONArray scopes=item.getJSONArray("required_scopes");
        if(scopes.length()>100)throw new JSONException("Review scopes exceed bound");
        for(int i=0;i<scopes.length();i++)if(!(scopes.get(i) instanceof String)||scopes.getString(i).length()>1024)throw new JSONException("Invalid scope");
        if(!item.isNull("question")&&item.optJSONObject("question")==null)throw new JSONException("Invalid provider question");
        return item;
    }
    static JSONArray actions(JSONObject value)throws JSONException{
        if(!Boolean.TRUE.equals(value.opt("enabled")))throw new JSONException("Action reviews unavailable");
        JSONArray rows=value.getJSONArray("actions");if(rows.length()>25)throw new JSONException("Action inventory exceeds bound");
        Set<String> ids=new HashSet<>();
        for(int i=0;i<rows.length();i++)if(!ids.add(actionId(action(rows.getJSONObject(i)))))throw new JSONException("Duplicate action identity");
        return rows;
    }
    static JSONObject findAction(JSONArray actions,String id)throws JSONException{
        for(int i=0;i<actions.length();i++){JSONObject a=action(actions.getJSONObject(i));if(id.equals(actionId(a)))return a;}
        throw new JSONException("Exact action is not available. Inspect account approvals.");
    }
    static JSONObject prepared(JSONObject value,String alias,String tool,String schema)throws JSONException{
        JSONObject a=action(value.getJSONObject("approval"));
        if(!"review".equals(value.getString("kind"))||!"pending".equals(a.getString("state"))||
            !alias.equals(a.getString("connection_id"))||!tool.equals(name(a))||!schema.equals(digest(a,"schema_sha256")))
            throw new JSONException("Action preparation not confirmed");
        return a;
    }
    static String decisionRoute(JSONObject before,boolean approve)throws JSONException{
        action(before);
        if(!"pending".equals(before.getString("state")))throw new JSONException("Action is no longer pending");
        if(approve&&(!before.isNull("question")||!java.time.Instant.parse(before.getString("expires_at")).isAfter(java.time.Instant.now())))
            throw new JSONException("Provider question or expired action requires fresh review");
        return ACTIONS+"/"+actionId(before)+(approve?"/approve":"/cancel");
    }
    static void sameReview(JSONObject before,JSONObject fresh)throws JSONException{
        action(before);action(fresh);
        if(!actionId(before).equals(actionId(fresh))||!digest(before,"approval_digest").equals(digest(fresh,"approval_digest"))||
            !"pending".equals(fresh.getString("state"))||!TaskWorkspaceProfiles.equivalent(before.getJSONObject("arguments"),fresh.getJSONObject("arguments")))
            throw new JSONException("Action changed; reopen the review");
    }
    static JSONObject decisionReceipt(JSONObject before,JSONObject result,boolean approve)throws JSONException{
        action(before);action(result);
        if(!actionId(before).equals(actionId(result))||!before.getString("connection_id").equals(result.getString("connection_id"))||
            !name(before).equals(name(result))||!digest(before,"schema_sha256").equals(digest(result,"schema_sha256"))||
            !approve&&!"cancelled".equals(result.getString("state")))
            throw new JSONException("Action outcome unconfirmed");
        return result;
    }
    static JSONObject result(JSONObject value,String alias,String tool,String schema)throws JSONException{
        JSONObject receipt=value.getJSONObject("receipt");
        if(!"read".equals(value.getString("kind"))||!"completed".equals(receipt.getString("status"))||
            !alias.equals(receipt.getString("provider_id"))||!tool.equals(receipt.getString("capability_id"))||
            !schema.equals(digest(receipt,"schema_sha256"))||
            !(value.get("result_truncated") instanceof Boolean)||!value.has("result"))
            throw new JSONException("Native read outcome not confirmed");
        digest(receipt,"result_sha256");digest(receipt,"arguments_sha256");
        if(value.get("result").toString().length()>40000)throw new JSONException("Result exceeds display bound");
        return value;
    }
}
