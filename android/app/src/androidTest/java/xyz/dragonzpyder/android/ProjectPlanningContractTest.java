package xyz.dragonzpyder.android;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONException;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class ProjectPlanningContractTest {
    private static final String A="00000000-0000-0000-0000-000000000001",B="00000000-0000-0000-0000-000000000002";
    private JSONObject plan()throws Exception{
        return new JSONObject().put("objective","Complete report").put("priority","high").put("state","active")
            .put("target_date","2026-12-20").put("dependencies",new JSONArray().put(B));
    }
    private JSONObject receipt(String id,int revision,JSONObject plan)throws Exception{
        return new JSONObject().put("project_id",id).put("revision",revision).put("plan",plan);
    }
    @Test public void verifiesRevisionAndExactReadback()throws Exception{
        JSONObject p=plan(),before=receipt(A,0,p),saved=receipt(A,1,p);
        assertEquals(0,ProjectPlanningContract.request(before,A,p).getLong("expected_revision"));
        assertEquals(saved,ProjectPlanningContract.verify(before,A,p,saved,saved));
        try{ProjectPlanningContract.verify(before,A,p,saved,receipt(A,2,p));fail("Stale revision accepted");}catch(JSONException expected){}
        try{ProjectPlanningContract.verify(before,A,p,saved,receipt(B,1,p));fail("Foreign receipt accepted");}catch(JSONException expected){}
        try{ProjectPlanningContract.verify(before,A,p,saved,receipt(A,1,plan().put("objective","different")));fail("Different content accepted");}catch(JSONException expected){}
    }
    @Test public void rejectsInvalidDateAndSelfDependency()throws Exception{
        JSONObject p=plan(),before=receipt(A,1,p);
        try{ProjectPlanningContract.request(before,A,plan().put("target_date","2026-02-30"));fail("Invalid date");}catch(JSONException expected){}
        try{ProjectPlanningContract.request(before,A,plan().put("dependencies",new JSONArray().put(A)));fail("Self dependency");}catch(JSONException expected){}
    }
}
