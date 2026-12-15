package xyz.dragonzpyder.android;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONException;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class NativeMcpReadContractTest {
    private static final String ACCOUNT="c000000000000000000000000000000",HASH="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    @Test public void readInventoryExcludesAllActions()throws Exception{
        JSONArray tools=new JSONArray().put(new JSONObject().put("tool_name","read_mesh").put("permission","read"))
            .put(new JSONObject().put("tool_name","edit_mesh").put("permission","review"))
            .put(new JSONObject().put("tool_name","unknown").put("permission","dynamic_review"));
        JSONArray reads=NativeMcpReadContract.readInventory(new JSONObject().put("tools",tools));
        assertEquals(1,reads.length());assertEquals("read_mesh",reads.getString(0));
        tools.put(tools.getJSONObject(0));
        try{NativeMcpReadContract.readInventory(new JSONObject().put("tools",tools));fail("Duplicate inventory accepted");}catch(JSONException expected){}
    }
    @Test public void exactAccountToolSchemaAndReceiptRequired()throws Exception{
        JSONObject inspected=new JSONObject().put("account_id",ACCOUNT).put("tool_name","read_mesh").put("permission","read")
            .put("schema_sha256",HASH).put("description","Read mesh").put("input_schema",new JSONObject().put("type","object"));
        JSONObject request=NativeMcpReadContract.request(inspected,ACCOUNT,"read_mesh",new JSONObject());
        assertEquals("read",request.getString("permission"));assertEquals(HASH,request.getString("schema_sha256"));
        inspected.put("permission","review");
        try{NativeMcpReadContract.request(inspected,ACCOUNT,"read_mesh",new JSONObject());fail("Action accepted");}catch(JSONException expected){}
        JSONObject receipt=new JSONObject().put("provider_id",ACCOUNT).put("capability_id","read_mesh").put("status","completed")
            .put("schema_sha256",HASH).put("result_sha256",HASH).put("arguments_sha256",HASH);
        JSONObject result=new JSONObject().put("kind","read").put("receipt",receipt).put("result_truncated",false).put("result",new JSONObject());
        assertEquals(result,NativeMcpReadContract.result(result,ACCOUNT,"read_mesh",HASH));
        receipt.put("provider_id","c111111111111111111111111111111");
        try{NativeMcpReadContract.result(result,ACCOUNT,"read_mesh",HASH);fail("Wrong account accepted");}catch(JSONException expected){}
    }
}
