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
    private JSONObject actionFixture()throws Exception{
        return new JSONObject().put("action_id","00000000-0000-0000-0000-000000000001").put("approval_digest",HASH)
            .put("schema_sha256",HASH).put("provider_id","fixture").put("tool_name","edit_mesh").put("connection_id",ACCOUNT)
            .put("account_label","Fixture").put("state","pending").put("expires_at","2099-01-01T00:00:00Z")
            .put("arguments",new JSONObject().put("name","sample")).put("required_scopes",new JSONArray()).put("question",JSONObject.NULL);
    }
    @Test public void exactReviewPreparationAndDecisionFences()throws Exception{
        JSONObject a=actionFixture(),inspected=new JSONObject().put("account_id",ACCOUNT).put("tool_name","edit_mesh")
            .put("permission","review").put("schema_sha256",HASH).put("description","Edit mesh").put("input_schema",new JSONObject().put("type","object"));
        JSONObject req=NativeMcpReadContract.submitRequest(inspected,ACCOUNT,"edit_mesh","review",a.getJSONObject("arguments"));
        assertEquals("review",req.getString("permission"));
        assertEquals(a,NativeMcpReadContract.prepared(new JSONObject().put("kind","review").put("approval",a),ACCOUNT,"edit_mesh",HASH));
        assertTrue(NativeMcpReadContract.decisionRoute(a,true).endsWith("/approve"));
        JSONObject changed=new JSONObject(a.toString()).put("arguments",new JSONObject().put("name","changed"));
        try{NativeMcpReadContract.sameReview(a,changed);fail("Changed review accepted");}catch(JSONException expected){}
        JSONObject question=new JSONObject(a.toString()).put("question",new JSONObject());
        try{NativeMcpReadContract.decisionRoute(question,true);fail("Unanswered continuation accepted");}catch(JSONException expected){}
        assertTrue(NativeMcpReadContract.decisionRoute(question,false).endsWith("/cancel"));
        JSONObject completed=new JSONObject(a.toString()).put("state","completed");
        assertEquals(completed,NativeMcpReadContract.decisionReceipt(a,completed,true));
        try{NativeMcpReadContract.decisionReceipt(a,completed,false);fail("Wrong cancellation receipt accepted");}catch(JSONException expected){}
        JSONObject wrong=new JSONObject(a.toString()).put("connection_id","c111111111111111111111111111111");
        try{NativeMcpReadContract.prepared(new JSONObject().put("kind","review").put("approval",wrong),ACCOUNT,"edit_mesh",HASH);fail("Wrong account accepted");}catch(JSONException expected){}
    }
    @Test public void providerAnswersAreBoundedAndQuestionCannotChange()throws Exception{
        JSONObject props=new JSONObject().put("ok",new JSONObject().put("type","boolean"))
            .put("count",new JSONObject().put("type","integer").put("minimum",1).put("maximum",4))
            .put("choice",new JSONObject().put("type","string").put("enum",new JSONArray().put("once").put("never")));
        JSONObject q=new JSONObject().put("round",1).put("message","Choose")
            .put("schema",new JSONObject().put("type","object").put("additionalProperties",false).put("properties",props)
                .put("required",new JSONArray().put("ok").put("count").put("choice")));
        JSONObject a=actionFixture().put("question",q),answers=new JSONObject().put("ok",true).put("count",2).put("choice","once");
        assertTrue(NativeMcpReadContract.decisionRoute(a,true,answers).endsWith("/approve"));
        for(JSONObject bad:new JSONObject[]{new JSONObject(),new JSONObject(answers.toString()).put("count",5),
            new JSONObject(answers.toString()).put("ok","true"),new JSONObject(answers.toString()).put("choice","other"),
            new JSONObject(answers.toString()).put("extra",false)}){
            try{NativeMcpReadContract.decisionRoute(a,true,bad);fail("Invalid answers accepted");}catch(JSONException expected){}
        }
        JSONObject fresh=new JSONObject(a.toString());fresh.getJSONObject("question").put("round",2);
        try{NativeMcpReadContract.sameReview(a,fresh);fail("Changed question accepted");}catch(JSONException expected){}
    }
}
