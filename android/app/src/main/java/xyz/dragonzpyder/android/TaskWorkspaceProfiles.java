package xyz.dragonzpyder.android;

import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Set;

/** Account templates contain only presentation. The authenticated server remains
 * authoritative; do not cache credentials, layout mutations or response bindings. */
final class TaskWorkspaceProfiles {
    static final String ROUTE="/dz/v2/personal/appearance";
    static final String[] TASKS={"research","authoring","analysis","engineering","business","learning","spatial","apps"};
    static final String[] TITLES={"Research and reading","Document and media authoring","Data analysis","Software and engineering","Business and no-code","Learning and simulation","Spatial design and CAD","Connected applications"};
    private static final Set<String> NATIVE=new HashSet<>(Arrays.asList("chat","work","sources","files","activity","apps"));
    private TaskWorkspaceProfiles(){}
    static boolean isTask(String task){return Arrays.asList(TASKS).contains(task);}
    static int revision(JSONObject receipt) throws JSONException {
        Object v=receipt.get("revision");
        if(!(v instanceof Integer)||((Integer)v)<0||((Integer)v)==Integer.MAX_VALUE)throw new JSONException("Invalid account revision");
        return (Integer)v;
    }
    static JSONObject profiles(JSONObject receipt) throws JSONException {
        revision(receipt);
        JSONObject p=receipt.getJSONObject("preferences").getJSONObject("taskWorkspaceProfiles");
        if(p.length()>TASKS.length)throw new JSONException("Invalid task profile count");
        for(Iterator<String> it=p.keys();it.hasNext();){
            String key=it.next();if(!isTask(key)||!validLayout(p.getJSONObject(key)))throw new JSONException("Invalid native task profile");
        }
        return new JSONObject(p.toString());
    }
    private static boolean exact(JSONObject o,String... keys){
        if(o==null||o.length()!=keys.length)return false;
        for(String k:keys)if(!o.has(k))return false;
        return true;
    }
    private static boolean collectTree(JSONObject node,Set<String> ids,int depth){
        if(node==null||depth>4)return false;
        String t=node.optString("type");
        if("panel".equals(t)){String id=node.optString("id");return exact(node,"type","id")&&NATIVE.contains(id)&&ids.add(id);}
        if("tabs".equals(t)){if(!exact(node,"type","children"))return false;}
        else if("split".equals(t)){if(!exact(node,"type","axis","children")||!Arrays.asList("horizontal","vertical").contains(node.optString("axis")))return false;}
        else return false;
        JSONArray c=node.optJSONArray("children");
        if(c==null||c.length()<2||c.length()>6)return false;
        for(int i=0;i<c.length();i++)if(!collectTree(c.optJSONObject(i),ids,depth+1))return false;
        return true;
    }
    static boolean validLayout(JSONObject o){
        if(o==null||o.toString().length()>8192||!(exact(o,"panels")||exact(o,"panels","columns")||exact(o,"panels","tree")))return false;
        JSONArray p=o.optJSONArray("panels");if(p==null||p.length()<2||p.length()>6)return false;
        Set<String> ids=new HashSet<>();
        for(int i=0;i<p.length();i++){
            JSONObject v=p.optJSONObject(i);if(v==null||!(exact(v,"id","size")||exact(v,"id","size","locked")&&v.opt("locked") instanceof Boolean))return false;
            String id=v.optString("id");Object size=v.opt("size");
            if(!NATIVE.contains(id)||!ids.add(id)||!(size instanceof Integer)||((Integer)size)<1||((Integer)size)>4)return false;
        }
        if(!ids.contains("chat"))return false;
        Set<String> flat=new HashSet<>();
        if(o.has("tree"))return collectTree(o.optJSONObject("tree"),flat,0)&&flat.equals(ids);
        if(o.has("columns")){
            JSONArray columns=o.optJSONArray("columns");if(columns==null||columns.length()<1||columns.length()>6)return false;
            for(int i=0;i<columns.length();i++){
                JSONArray c=columns.optJSONArray(i);if(c==null||c.length()<1||c.length()>6)return false;
                for(int j=0;j<c.length();j++){Object id=c.opt(j);if(!(id instanceof String)||!flat.add((String)id))return false;}
            }
            return flat.equals(ids);
        }
        return true;
    }
    static JSONObject builtin(String task) throws JSONException {
        String[] ids;int[] sizes;
        switch(task){
            case "research": ids=new String[]{"chat","work","sources"};sizes=new int[]{2,3,1};break;
            case "authoring": ids=new String[]{"chat","files","work"};sizes=new int[]{2,3,2};break;
            case "analysis": ids=new String[]{"chat","work","files"};sizes=new int[]{2,4,1};break;
            case "engineering": ids=new String[]{"chat","files","activity"};sizes=new int[]{2,3,2};break;
            case "business": ids=new String[]{"chat","work","activity"};sizes=new int[]{2,4,1};break;
            case "learning": ids=new String[]{"chat","work"};sizes=new int[]{2,4};break;
            case "spatial": ids=new String[]{"chat","files","work"};sizes=new int[]{1,4,2};break;
            case "apps": ids=new String[]{"chat","apps","activity"};sizes=new int[]{2,3,1};break;
            default:throw new JSONException("Unknown task type");
        }
        JSONArray panels=new JSONArray();
        for(int i=0;i<ids.length;i++)panels.put(new JSONObject().put("id",ids[i]).put("size",sizes[i]));
        return new JSONObject().put("panels",panels);
    }
    static JSONObject change(JSONObject receipt,String task,JSONObject layout) throws JSONException {
        if(!isTask(task)||layout!=null&&!validLayout(layout))throw new JSONException("Invalid task preference");
        JSONObject next=profiles(receipt);
        if(layout==null)next.remove(task);else next.put(task,new JSONObject(layout.toString()));
        return new JSONObject().put("expected_revision",revision(receipt)).put("patch",new JSONObject().put("taskWorkspaceProfiles",next));
    }
    static boolean equivalent(Object a,Object b){
        if(a instanceof JSONObject&&b instanceof JSONObject){
            JSONObject x=(JSONObject)a,y=(JSONObject)b;if(x.length()!=y.length())return false;
            for(Iterator<String> it=x.keys();it.hasNext();){String k=it.next();if(!y.has(k)||!equivalent(x.opt(k),y.opt(k)))return false;}return true;
        }
        if(a instanceof JSONArray&&b instanceof JSONArray){
            JSONArray x=(JSONArray)a,y=(JSONArray)b;if(x.length()!=y.length())return false;
            for(int i=0;i<x.length();i++)if(!equivalent(x.opt(i),y.opt(i)))return false;return true;
        }
        return a!=null&&a.equals(b);
    }
    static void verify(JSONObject prior,JSONObject request,JSONObject receipt) throws JSONException {
        JSONObject expected=request.getJSONObject("patch").getJSONObject("taskWorkspaceProfiles");
        boolean noChange=equivalent(profiles(prior),expected);
        if(revision(receipt)!=revision(prior)+(noChange?0:1)||!equivalent(profiles(receipt),expected))
            throw new JSONException("Task profile save not confirmed. Reload account preferences before another write.");
    }
}
