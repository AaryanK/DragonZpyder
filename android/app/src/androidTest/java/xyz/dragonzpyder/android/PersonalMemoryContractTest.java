package xyz.dragonzpyder.android;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.json.JSONObject;
import org.json.JSONArray;
import org.json.JSONException;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class PersonalMemoryContractTest {
    private JSONObject settings(int revision,boolean recall,boolean suggestions,boolean history)throws Exception{
        return new JSONObject().put("revision",revision).put("recall_enabled",recall).put("suggestions_enabled",suggestions).put("history_enabled",history);
    }
    private JSONObject memory(String id,String content,boolean recall,String digest)throws Exception{
        return new JSONObject().put("id",id).put("content",content).put("recall_in_chat",recall).put("sha256",digest);
    }
    @Test public void accountConsentRequiresExactSuccessorAndValues()throws Exception{
        JSONObject before=settings(4,true,false,false);
        JSONObject patch=PersonalMemoryContract.changeSettings(before,true,true,true);
        PersonalMemoryContract.verifySettings(before,patch,settings(5,true,true,true));
        for(JSONObject wrong:new JSONObject[]{settings(4,true,true,true),settings(6,true,true,true),settings(5,true,true,false)}){
            try{PersonalMemoryContract.verifySettings(before,patch,wrong);fail("Unconfirmed settings accepted");}
            catch(JSONException expected){}
        }
        JSONObject noChange=PersonalMemoryContract.changeSettings(before,true,false,false);
        PersonalMemoryContract.verifySettings(before,noChange,before);
    }
    @Test public void confirmedProfileValidatesExecutionValuesAndRecallSources()throws Exception{
        String id="00000000-0000-4000-8000-000000000001",digest="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        JSONArray records=new JSONArray().put(memory(id,"I prefer low-cost execution.",true,digest));
        JSONObject entry=new JSONObject().put("status","explicit").put("value","economy").put("memory_ids",new JSONArray().put(id));
        JSONObject receipt=new JSONObject().put("source","explicit_recall_enabled_memories").put("preferences",new JSONObject().put("execution_tradeoff",entry));
        assertEquals("Cost efficiency",PersonalMemoryContract.valueLabel("execution_tradeoff",PersonalMemoryContract.profile(receipt,records).getJSONObject("execution_tradeoff").getString("value")));
        entry.put("value","concise");
        try{PersonalMemoryContract.profile(receipt,records);fail("Cross-category choice accepted");}catch(JSONException expected){}
        entry.put("value","economy");
        records=new JSONArray().put(memory(id,"I prefer low-cost execution.",false,digest));
        try{PersonalMemoryContract.profile(receipt,records);fail("Disabled recall source accepted");}catch(JSONException expected){}
    }
    @Test public void correctionsBindExactRecordAndDigestWithoutCoercion()throws Exception{
        String id="00000000-0000-4000-8000-000000000001",digest="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        JSONObject prior=memory(id,"I prefer concise answers.",true,digest);
        JSONObject edit=PersonalMemoryContract.changeMemory(prior,"I prefer detailed answers.",false);
        assertEquals(digest,edit.getString("expected_sha256"));assertTrue(edit.getBoolean("consent"));
        JSONObject after=memory(id,"I prefer detailed answers.",false,"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");
        PersonalMemoryContract.verifyMemory(prior,edit,after);
        try{PersonalMemoryContract.verifyMemory(prior,edit,prior);fail("Old memory accepted as correction");}catch(JSONException expected){}
        JSONArray rows=PersonalMemoryContract.memories(new JSONObject().put("memories",new JSONArray().put(after)));
        assertEquals(after,PersonalMemoryContract.find(rows,id));
        try{PersonalMemoryContract.memories(new JSONObject().put("memories",new JSONArray().put(after).put(after)));fail("Duplicate memory accepted");}catch(JSONException expected){}
        JSONObject add=PersonalMemoryContract.changeMemory(null,"A new preference",true);
        assertNotNull(PersonalMemoryContract.id(add.getString("id")));
        try{PersonalMemoryContract.changeMemory(prior," ",false);fail("Empty memory accepted");}catch(JSONException expected){}
    }

    @Test public void preferenceSuggestionBindsCurrentConsentAndExactSource()throws Exception{
        String prompt="I prefer concise answers.";
        JSONObject before=settings(4,true,true,false);
        JSONObject candidate=new JSONObject().put("content",prompt).put("category","answer_detail").put("value","concise").put("requires_confirmation",true);
        JSONObject response=new JSONObject().put("candidate",candidate).put("settings_revision",4).put("recall_enabled",true);
        assertTrue(PersonalMemoryContract.possiblePreference(prompt));
        assertFalse(PersonalMemoryContract.possiblePreference("Other message"));
        assertNull(PersonalMemoryContract.suggestion(settings(4,true,false,false),response,prompt));
        JSONObject reviewed=PersonalMemoryContract.suggestion(before,response,prompt);
        JSONObject request=PersonalMemoryContract.confirmSuggestion(reviewed);
        assertEquals(4,request.getInt("expected_revision"));assertTrue(request.getBoolean("consent"));
        JSONObject saved=memory(request.getString("id"),prompt,true,"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
        assertEquals(saved,PersonalMemoryContract.confirmedSuggestion(request,new JSONObject().put("memory",saved).put("already_saved",false)));
        try{PersonalMemoryContract.suggestion(before,response,"I prefer detailed answers.");fail("Different source accepted");}catch(JSONException expected){}
        response.put("settings_revision",5);
        try{PersonalMemoryContract.suggestion(before,response,prompt);fail("Changed settings accepted");}catch(JSONException expected){}
    }
    @Test public void consolidatedViewCannotReferenceDisabledOrWrongSources()throws Exception{
        String first="00000000-0000-4000-8000-000000000001",second="00000000-0000-4000-8000-000000000002",hash="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        JSONObject a=memory(first,"Same fact",true,hash),b=memory(second,"Same fact",true,hash);
        JSONArray records=new JSONArray().put(a).put(b);
        JSONObject group=new JSONObject().put("kind","exact_text").put("representative","Same fact").put("representative_id",first).put("source_ids",new JSONArray().put(first).put(second));
        JSONObject summary=new JSONObject().put("policy","non_destructive_explicit_equivalence").put("source_count",2).put("distinct_count",1).put("equivalent_groups",new JSONArray().put(group));
        JSONObject receipt=new JSONObject().put("consolidation",summary);
        assertEquals(summary,PersonalMemoryContract.consolidation(receipt,records));
        b.put("recall_in_chat",false);
        try{PersonalMemoryContract.consolidation(receipt,records);fail("Disabled source accepted");}catch(JSONException expected){}
        b.put("recall_in_chat",true).put("content","Different fact");
        try{PersonalMemoryContract.consolidation(receipt,records);fail("Wrong equivalence accepted");}catch(JSONException expected){}
    }
}
