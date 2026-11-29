package xyz.dragonzpyder.android;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/** No network, package installs, or signing secrets in these tests. */
@RunWith(AndroidJUnit4.class)
public final class AppUpdateTest {
    private JSONObject asset(String abi)throws Exception{
        return new JSONObject().put("abi",abi)
            .put("url",AppUpdate.BASE+"download/android-v0.9.3/DragonZpyder-"+abi+".apk")
            .put("sha256","aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa").put("size",1000);
    }
    private JSONObject manifest()throws Exception{
        return new JSONObject().put("schema",1).put("package",AppUpdate.PACKAGE)
            .put("version_code",14).put("version_name","0.9.3")
            .put("apks",new JSONArray().put(asset("universal")).put(asset("arm64-v8a")));
    }
    @Test public void prefersDeviceAbiAndNeverDowngrades()throws Exception{
        assertEquals("arm64-v8a",AppUpdate.select(manifest(),13,new String[]{"arm64-v8a","armeabi-v7a"}).abi);
        assertEquals("universal",AppUpdate.select(manifest(),13,new String[]{"x86_64"}).abi);
        assertNull(AppUpdate.select(manifest(),14,new String[]{"arm64-v8a"}));
        assertNull(AppUpdate.select(manifest(),15,new String[]{"arm64-v8a"}));
    }
    @Test public void rejectsUnsafeManifest()throws Exception{
        JSONObject bad=manifest();
        bad.getJSONArray("apks").getJSONObject(0).put("url","https://evil.example/DragonZpyder-universal.apk");
        try{AppUpdate.select(bad,13,new String[]{"arm64-v8a"});fail("untrusted host accepted");}catch(java.io.IOException expected){}
        bad=manifest();bad.getJSONArray("apks").getJSONObject(0).put("size",AppUpdate.MAX_APK+1);
        try{AppUpdate.select(bad,13,new String[]{"arm64-v8a"});fail("oversized APK accepted");}catch(java.io.IOException expected){}
        bad=manifest();bad.put("package","other.app");
        try{AppUpdate.select(bad,13,new String[]{"arm64-v8a"});fail("other package accepted");}catch(java.io.IOException expected){}
    }
}
