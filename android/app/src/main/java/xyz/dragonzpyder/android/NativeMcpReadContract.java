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
    private static boolean boundedText(Object v){return v instanceof String&&((String)v).length()<=1024;}
    private static long integer(Object v)throws JSONException{
        if(!(v instanceof Integer)&&!(v instanceof Long))throw new JSONException("Expected integer");
        return ((Number)v).longValue();
    }
    static JSONObject questionProperties(JSONObject q)throws JSONException{
        long round=integer(q.get("round"));JSONObject schema=q.getJSONObject("schema"),props=schema.getJSONObject("properties");
        JSONArray required=schema.getJSONArray("required");
        if(round<1||round>3||!boundedText(q.get("message"))||!"object".equals(schema.get("type"))||
            !Boolean.FALSE.equals(schema.get("additionalProperties"))||props.length()<1||props.length()>8||required.length()>8)
            throw new JSONException("Unsupported provider question");
        Set<String> seen=new HashSet<>();
        for(int i=0;i<required.length();i++){
            Object key=required.get(i);
            if(!(key instanceof String)||!props.has((String)key)||!seen.add((String)key))throw new JSONException("Invalid required field");
        }
        for(java.util.Iterator<String> it=props.keys();it.hasNext();){
            String name=it.next();JSONObject spec=props.getJSONObject(name);
            if(!name.matches("[A-Za-z][A-Za-z0-9_.-]{0,63}"))throw new JSONException("Invalid question field");
            for(String k:new String[]{"title","description"})if(spec.has(k)&&!boundedText(spec.get(k)))throw new JSONException("Invalid question label");
            String type=spec.getString("type");
            if("integer".equals(type)){
                long min=integer(spec.get("minimum")),max=integer(spec.get("maximum"));
                if(min< -1000000||max>1000000||min>max)throw new JSONException("Invalid integer bounds");
            }else if("string".equals(type)){
                JSONArray values=spec.getJSONArray("enum");Set<String> unique=new HashSet<>();
                if(values.length()<1||values.length()>20)throw new JSONException("Invalid choices");
                for(int j=0;j<values.length();j++)if(!boundedText(values.get(j))||!unique.add(values.getString(j)))throw new JSONException("Invalid choice");
                if(spec.has("enumNames")){
                    JSONArray labels=spec.getJSONArray("enumNames");
                    if(labels.length()!=values.length())throw new JSONException("Invalid choice labels");
                    for(int j=0;j<labels.length();j++)if(!boundedText(labels.get(j)))throw new JSONException("Invalid choice label");
                }
            }else if(!"boolean".equals(type))throw new JSONException("Unsupported question field");
        }
        return props;
    }
    static void validateAnswers(JSONObject before,JSONObject answers)throws JSONException{
        JSONObject q=before.getJSONObject("question"),props=questionProperties(q);
        if(answers==null||answers.length()>8)throw new JSONException("Answers required");
        JSONArray required=q.getJSONObject("schema").getJSONArray("required");
        for(int i=0;i<required.length();i++)if(!answers.has(required.getString(i)))throw new JSONException("Complete required fields");
        for(java.util.Iterator<String> it=answers.keys();it.hasNext();){
            String name=it.next();JSONObject spec=props.getJSONObject(name);Object value=answers.get(name);
            switch(spec.getString("type")){
                case "boolean":if(!(value instanceof Boolean))throw new JSONException("Choose yes or no");break;
                case "integer":long n=integer(value);if(n<integer(spec.get("minimum"))||n>integer(spec.get("maximum")))throw new JSONException("Number outside bounds");break;
                case "string":boolean match=false;JSONArray choices=spec.getJSONArray("enum");
                    for(int i=0;i<choices.length();i++)if(choices.get(i).equals(value))match=true;
                    if(!match)throw new JSONException("Choose a listed option");break;
                default:throw new JSONException("Unsupported answer");
            }
        }
    }
    static String decisionRoute(JSONObject before,boolean approve)throws JSONException{return decisionRoute(before,approve,null);}
    static String decisionRoute(JSONObject before,boolean approve,JSONObject answers)throws JSONException{
        action(before);
        if(!"pending".equals(before.getString("state")))throw new JSONException("Action is no longer pending");
        if(approve){
            if(!java.time.Instant.parse(before.getString("expires_at")).isAfter(java.time.Instant.now()))throw new JSONException("Action expired");
            if(!before.isNull("question"))validateAnswers(before,answers);
            else if(answers!=null)throw new JSONException("Unexpected answers");
        }else if(answers!=null)throw new JSONException("Unexpected answers");
        return ACTIONS+"/"+actionId(before)+(approve?"/approve":"/cancel");
    }
    static void sameReview(JSONObject before,JSONObject fresh)throws JSONException{
        action(before);action(fresh);
        if(!actionId(before).equals(actionId(fresh))||!digest(before,"approval_digest").equals(digest(fresh,"approval_digest"))||
            !"pending".equals(fresh.getString("state"))||!before.getString("connection_id").equals(fresh.getString("connection_id"))||
            !name(before).equals(name(fresh))||!digest(before,"schema_sha256").equals(digest(fresh,"schema_sha256"))||
            !TaskWorkspaceProfiles.equivalent(before.getJSONObject("arguments"),fresh.getJSONObject("arguments"))||
            !(before.isNull("question")&&fresh.isNull("question")||!before.isNull("question")&&!fresh.isNull("question")&&TaskWorkspaceProfiles.equivalent(before.getJSONObject("question"),fresh.getJSONObject("question"))))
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
