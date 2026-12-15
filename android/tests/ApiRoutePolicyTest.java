package xyz.dragonzpyder.android;

public final class ApiRoutePolicyTest {
    private static void require(boolean condition){if(!condition)throw new AssertionError("Route isolation failed");}
    public static void main(String[] args){
        require("/dz/v2/personal/chat".equals(ApiRoutePolicy.route(true,"/api/personal-agent/chat")));
        require("/dz/v2/personal/conversations".equals(ApiRoutePolicy.route(true,"/api/personal-agent/conversations")));
        require("/dz/v2/personal/conversations/00000000-0000-0000-0000-000000000001/messages".equals(ApiRoutePolicy.route(true,"/api/personal-agent/conversations/00000000-0000-0000-0000-000000000001/messages")));
        require(ApiRoutePolicy.route(true,"/api/auth/login")==null);
        require(ApiRoutePolicy.route(true,"/mesh/chat-stream")==null);
        require(ApiRoutePolicy.route(true,"/dz/internal/v1/chat/completions")==null);
        require(ApiRoutePolicy.route(true,"/dz/identity/v1/token")==null);
        require(ApiRoutePolicy.route(true,"/api/personal-agent/conversations/../../messages")==null);
        require(ApiRoutePolicy.route(true,"/api/personal-agent/conversations/not-a-uuid/messages")==null);
        require(ApiRoutePolicy.route(false,"/dz/v2/personal/chat")==null);
        require("/api/auth/login".equals(ApiRoutePolicy.route(false,"/api/auth/login")));
        require(ApiRoutePolicy.nativePreauth(true,"/dz/identity/v1/password/login"));
        require(ApiRoutePolicy.nativePreauth(true,"/dz/identity/v1/provider/google/complete"));
        require(!ApiRoutePolicy.nativePreauth(true,"/dz/identity/v1/logout"));
        require(!ApiRoutePolicy.nativePreauth(false,"/dz/identity/v1/password/login"));
        require("X-DZ-CSRF".equals(ApiRoutePolicy.csrfHeader(true)));
        require("X-CSRF-Token".equals(ApiRoutePolicy.csrfHeader(false)));
        for(String provider:new String[]{"discord"}){
            String redeem="/dz/identity/v1/mobile/"+provider+"/redeem";
            require(redeem.equals(ApiRoutePolicy.route(true,redeem)));
            require(ApiRoutePolicy.nativePreauth(true,redeem));
            require(!ApiRoutePolicy.nativePreauth(false,redeem));
            require(ApiRoutePolicy.route(false,redeem)==null);
            require(ApiRoutePolicy.route(true,redeem+"/extra")==null);
            require(ApiRoutePolicy.route(true,redeem+"?redirect=https://evil.example")==null);
            require(ApiRoutePolicy.route(true,redeem+"#fragment")==null);
            require(ApiRoutePolicy.route(true,redeem.replace("/redeem","/callback"))==null);
        }
        require(ApiRoutePolicy.route(true,"/dz/identity/v1/mobile/google/redeem")==null);
        require(!ApiRoutePolicy.nativePreauth(true,"/dz/identity/v1/mobile/google/redeem"));
        require(ApiRoutePolicy.nativePreauth(true,"/dz/identity/v1/provider/google/start"));
        require(ApiRoutePolicy.nativePreauth(true,"/dz/identity/v1/provider/google/signup"));
        require("/dz/identity/v1/mobile/capabilities".equals(ApiRoutePolicy.route(true,"/dz/identity/v1/mobile/capabilities")));
        require(!ApiRoutePolicy.nativePreauth(true,"/dz/identity/v1/mobile/capabilities"));
        require(ApiRoutePolicy.route(true,"/dz/identity/v1/mobile/unknown/redeem")==null);
        require(ApiRoutePolicy.route(true,"/dz/identity/v1/mobile/google/%72edeem")==null);
        require(ApiRoutePolicy.route(true,"//evil.example/dz/identity/v1/mobile/google/redeem")==null);
        String appearance="/dz/v2/personal/appearance";
        require(appearance.equals(ApiRoutePolicy.route(true,appearance)));
        require(!ApiRoutePolicy.nativePreauth(true,appearance));
        require(ApiRoutePolicy.route(false,appearance)==null);
        require(ApiRoutePolicy.route(true,appearance+"/other-owner")==null);
        require(ApiRoutePolicy.route(true,appearance+"?owner=other")==null);
        String memory="/dz/v2/personal/memory";
        for(String path:new String[]{memory,memory+"/settings",memory+"/profile",memory+"/suggest",memory+"/confirm-preference",memory+"/00000000-0000-0000-0000-000000000001"}){
            require(path.equals(ApiRoutePolicy.route(true,path)));require(ApiRoutePolicy.route(false,path)==null);require(!ApiRoutePolicy.nativePreauth(true,path));
        }
        require(ApiRoutePolicy.route(true,memory+"?owner=other")==null);
        require(ApiRoutePolicy.route(true,memory+"/other-owner")==null);
        require(ApiRoutePolicy.route(true,memory+"/settings/extra")==null);
        String nativeTools="/dz/internal/mcp/connections/c000000000000000000000000000000/native-tools";
        for(String path:new String[]{nativeTools,nativeTools+"/describe",nativeTools+"/submit"}){
            require(path.equals(ApiRoutePolicy.route(true,path)));require(ApiRoutePolicy.route(false,path)==null);require(!ApiRoutePolicy.nativePreauth(true,path));
        }
        require(ApiRoutePolicy.route(true,nativeTools+"/approve")==null);
        require(ApiRoutePolicy.route(true,nativeTools+"?owner=other")==null);
        String actions="/dz/internal/mcp/actions", action=actions+"/00000000-0000-0000-0000-000000000001";
        for(String path:new String[]{actions,action+"/approve",action+"/cancel"}){
            require(path.equals(ApiRoutePolicy.route(true,path)));require(ApiRoutePolicy.route(false,path)==null);require(!ApiRoutePolicy.nativePreauth(true,path));
        }
        require(ApiRoutePolicy.route(true,action+"/execute")==null);
        require(ApiRoutePolicy.route(true,action+"/approve?owner=other")==null);
        String projects="/dz/v2/personal/projects";
        for(String path:new String[]{projects,projects+"/attention",projects+"/00000000-0000-0000-0000-000000000001/planning"}){
            require(path.equals(ApiRoutePolicy.route(true,path)));require(ApiRoutePolicy.route(false,path)==null);require(!ApiRoutePolicy.nativePreauth(true,path));
        }
        require(ApiRoutePolicy.route(true,projects+"/other/planning")==null);
        require(ApiRoutePolicy.route(true,projects+"/attention?owner=other")==null);
        String workflows="/dz/v2/personal/workflows";
        require(workflows.equals(ApiRoutePolicy.route(true,workflows)));
        String detail=workflows+"/00000000-0000-0000-0000-000000000001";
        require(detail.equals(ApiRoutePolicy.route(true,detail)));
        require((detail+"/cancel").equals(ApiRoutePolicy.route(true,detail+"/cancel")));
        require(ApiRoutePolicy.route(true,detail+"/resume")==null);
        require(ApiRoutePolicy.route(true,detail+"?x=1")==null);
        require(ApiRoutePolicy.route(false,detail)==null);
        require(!ApiRoutePolicy.nativePreauth(true,detail));
        System.out.println("Identity route contract passed");
    }
}
