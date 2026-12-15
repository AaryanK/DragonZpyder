package xyz.dragonzpyder.android;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.json.JSONObject;
import org.json.JSONArray;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class TaskWorkspaceProfilesTest {
    private JSONObject receipt(int rev,JSONObject profiles) throws Exception {
        return new JSONObject().put("revision",rev).put("preferences",new JSONObject().put("taskWorkspaceProfiles",profiles));
    }
    @Test public void allNativeTaskTemplatesAreValid() throws Exception {
        for(String task:TaskWorkspaceProfiles.TASKS)assertTrue(TaskWorkspaceProfiles.validLayout(TaskWorkspaceProfiles.builtin(task)));
        assertFalse(TaskWorkspaceProfiles.validLayout(new JSONObject("{\"panels\":[{\"id\":\"chat\",\"size\":1},{\"id\":\"work\",\"size\":4}],\"application\":{}}")));
        assertFalse(TaskWorkspaceProfiles.validLayout(new JSONObject("{\"panels\":[{\"id\":\"chat\",\"size\":1},{\"id\":\"chat\",\"size\":2}]}")));
        assertFalse(TaskWorkspaceProfiles.validLayout(new JSONObject("{\"panels\":[{\"id\":\"chat\",\"size\":1},{\"id\":\"c_response\",\"size\":2}]}")));
    }
    @Test public void changePreservesOtherProfilesAndRequiresExactReadback() throws Exception {
        JSONObject original=new JSONObject().put("research",TaskWorkspaceProfiles.builtin("research"));
        JSONObject prior=receipt(4,original);
        JSONObject request=TaskWorkspaceProfiles.change(prior,"spatial",TaskWorkspaceProfiles.builtin("spatial"));
        JSONObject next=request.getJSONObject("patch").getJSONObject("taskWorkspaceProfiles");
        assertEquals(4,request.getInt("expected_revision"));
        assertTrue(TaskWorkspaceProfiles.equivalent(original.get("research"),next.get("research")));
        assertFalse(original.has("spatial"));
        TaskWorkspaceProfiles.verify(prior,request,receipt(5,next));
        for(int rev:new int[]{4,6}){
            try {TaskWorkspaceProfiles.verify(prior,request,receipt(rev,next));fail("Wrong revision accepted");}
            catch(org.json.JSONException expected){}
        }
        try {TaskWorkspaceProfiles.verify(prior,request,receipt(5,original));fail("Different content accepted");}
        catch(org.json.JSONException expected){}
        JSONObject deletion=TaskWorkspaceProfiles.change(receipt(5,next),"spatial",null);
        assertTrue(TaskWorkspaceProfiles.equivalent(original,deletion.getJSONObject("patch").getJSONObject("taskWorkspaceProfiles")));
    }
    @Test public void retainsNestedWebLayoutWithoutRewritingIt() throws Exception {
        JSONObject layout=new JSONObject("{\"panels\":[{\"id\":\"chat\",\"size\":2},{\"id\":\"work\",\"size\":3,\"locked\":true}],\"tree\":{\"type\":\"tabs\",\"children\":[{\"type\":\"panel\",\"id\":\"chat\"},{\"type\":\"panel\",\"id\":\"work\"}]}}");
        assertTrue(TaskWorkspaceProfiles.validLayout(layout));
        JSONObject prior=receipt(2,new JSONObject().put("research",layout));
        JSONObject patch=TaskWorkspaceProfiles.change(prior,"apps",TaskWorkspaceProfiles.builtin("apps"));
        assertTrue(TaskWorkspaceProfiles.equivalent(layout,patch.getJSONObject("patch").getJSONObject("taskWorkspaceProfiles").getJSONObject("research")));
        layout.getJSONObject("tree").getJSONArray("children").put(new JSONObject().put("type","panel").put("id","work"));
        assertFalse(TaskWorkspaceProfiles.validLayout(layout));
    }
}
