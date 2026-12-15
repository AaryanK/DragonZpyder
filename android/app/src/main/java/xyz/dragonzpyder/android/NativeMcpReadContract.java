package xyz.dragonzpyder.android;

import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONException;
import java.util.HashSet;
import java.util.Set;
import java.nio.charset.StandardCharsets;

/** Read-only client of the existing authenticated MCP broker. */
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
    static JSONArray readInventory(JSONObject response)throws JSONException{
        JSONArray source=response.getJSONArray("tools"),reads=new JSONArray();
        if(source.length()>200)throw new JSONException("Tool inventory exceeds bound");
        Set<String> seen=new HashSet<>();
        for(int i=0;i<source.length();i++){
            JSONObject tool=source.getJSONObject(i);String n=name(tool),p=tool.getString("permission");
            if(!seen.add(n)||!("read".equals(p)||"review".equals(p)||"dynamic_review".equals(p)))throw new JSONException("Invalid inventory policy");
            if("read".equals(p))reads.put(n);
        }
        return reads;
    }
    static JSONObject description(JSONObject value,String alias,String tool)throws JSONException{
        route(alias,"/describe");
        if(!alias.equals(value.getString("account_id"))||!tool.equals(name(value))||
            !"read".equals(value.getString("permission")))throw new JSONException("Tool policy changed");
        digest(value,"schema_sha256");
        if(value.getJSONObject("input_schema").toString().getBytes(StandardCharsets.UTF_8).length>32000||
            value.getString("description").length()>2000)throw new JSONException("Tool description exceeds bound");
        return value;
    }
    static JSONObject request(JSONObject inspected,String alias,String tool,JSONObject arguments)throws JSONException{
        description(inspected,alias,tool);
        if(arguments==null||arguments.toString().getBytes(StandardCharsets.UTF_8).length>16000)throw new JSONException("Arguments exceed bound");
        return new JSONObject().put("tool_name",tool).put("permission","read")
            .put("schema_sha256",digest(inspected,"schema_sha256")).put("arguments",arguments);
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
