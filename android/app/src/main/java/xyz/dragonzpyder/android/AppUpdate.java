package xyz.dragonzpyder.android;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Build;
import android.net.Uri;
import androidx.core.content.FileProvider;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Direct distribution only. No session cookies or provider credentials are used.
 * Downloaded APKs must match the installed package, version and signer.
 * Android's own installer remains the final authorization boundary. */
final class AppUpdate {
    static final String PACKAGE="xyz.dragonzpyder.android";
    static final String BASE="https://github.com/AaryanK/DragonZpyder/releases/";
    static final String MANIFEST=BASE+"latest/download/dragonzpyder-android.json";
    static final long MAX_APK=120L*1024*1024;
    private static final Set<String> HOSTS=new HashSet<>(Arrays.asList(
        "github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"));
    final String version, url, sha256, abi;
    final long code, size;
    private AppUpdate(String version,long code,String url,String sha256,long size,String abi){
        this.version=version;this.code=code;this.url=url;this.sha256=sha256;this.size=size;this.abi=abi;
    }
    static boolean fromPlay(Context context){
        try {
            PackageManager pm=context.getPackageManager();
            String installer=Build.VERSION.SDK_INT>=30?pm.getInstallSourceInfo(context.getPackageName()).getInstallingPackageName():pm.getInstallerPackageName(context.getPackageName());
            return "com.android.vending".equals(installer);
        } catch(Exception e){return false;}
    }
    static long installedVersion(Context context)throws Exception{
        return versionCode(context.getPackageManager().getPackageInfo(context.getPackageName(),0));
    }
    private static long versionCode(PackageInfo p){return Build.VERSION.SDK_INT>=28?p.getLongVersionCode():p.versionCode;}
    static AppUpdate select(JSONObject manifest,long installed,String[] abis)throws Exception{
        if(manifest.getInt("schema")!=1||!PACKAGE.equals(manifest.getString("package")))throw new IOException("Invalid release metadata");
        long code=manifest.getLong("version_code");
        String version=manifest.getString("version_name");
        if(code<=installed)return null;
        if(code>Integer.MAX_VALUE||!version.matches("[0-9]+\\.[0-9]+\\.[0-9]+"))throw new IOException("Invalid release version");
        JSONArray assets=manifest.getJSONArray("apks");
        if(assets.length()<1||assets.length()>5)throw new IOException("Invalid release inventory");
        Map<String,AppUpdate> options=new HashMap<>();
        for(int i=0;i<assets.length();i++){
            JSONObject a=assets.getJSONObject(i);
            String abi=a.getString("abi"),sha=a.getString("sha256"),url=a.getString("url");
            long size=a.getLong("size");
            if(!Arrays.asList("universal","arm64-v8a","armeabi-v7a","x86_64","x86").contains(abi)||options.containsKey(abi)
                ||!sha.matches("[a-f0-9]{64}")||size<=0||size>MAX_APK
                ||!url.equals(BASE+"download/android-v"+version+"/DragonZpyder-"+abi+".apk"))throw new IOException("Invalid release asset");
            options.put(abi,new AppUpdate(version,code,url,sha,size,abi));
        }
        for(String abi:abis)if(options.containsKey(abi))return options.get(abi);
        return options.get("universal");
    }
    static AppUpdate check(Context context)throws Exception{
        if(fromPlay(context))return null;
        HttpURLConnection c=open(MANIFEST);
        try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] buffer=new byte[4096];int n;
            while((n=in.read(buffer))!=-1){
                if(out.size()+n>16384)throw new IOException("Release metadata too large");
                out.write(buffer,0,n);
            }
            return select(new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8)),installedVersion(context),Build.SUPPORTED_ABIS);
        } finally {c.disconnect();}
    }
    private static HttpURLConnection open(String url)throws Exception{
        URI uri=URI.create(url);
        for(int i=0;i<5;i++){
            if(!"https".equals(uri.getScheme())||!HOSTS.contains(uri.getHost())||
                uri.getUserInfo()!=null||uri.getFragment()!=null||(uri.getPort()!=-1&&uri.getPort()!=443))
                throw new IOException("Unexpected release host");
            HttpURLConnection c=(HttpURLConnection)uri.toURL().openConnection();
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(10000);c.setReadTimeout(30000);
            c.setRequestProperty("Accept-Encoding","identity");
            c.setRequestProperty("Cache-Control","no-cache");
            int status=c.getResponseCode();
            if(status==200)return c;
            String location=c.getHeaderField("Location");c.disconnect();
            if(status>=300&&status<400&&location!=null){uri=uri.resolve(location);continue;}
            throw new IOException("Release is not available (HTTP "+status+")");
        }
        throw new IOException("Too many release redirects");
    }
    private static String hex(byte[] bytes){
        StringBuilder b=new StringBuilder(bytes.length*2);
        for(byte value:bytes)b.append(String.format(Locale.ROOT,"%02x",value&255));
        return b.toString();
    }
    File download(Context context)throws Exception{
        File dir=new File(context.getCacheDir(),"verified-update");
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Update cache unavailable");
        File temp=new File(dir,"candidate.partial.apk"),apk=new File(dir,"candidate.apk");
        if(apk.isFile())apk.delete();
        if(temp.isFile())temp.delete();
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        HttpURLConnection c=open(url);
        try {
            long declared=c.getContentLengthLong();
            if(declared>=0&&declared!=size)throw new IOException("Update size mismatch");
            try(InputStream in=c.getInputStream();FileOutputStream out=new FileOutputStream(temp)){
                byte[] buffer=new byte[65536];int n;long total=0;
                while((n=in.read(buffer))!=-1){
                    if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
                    total+=n;if(total>size)throw new IOException("Update exceeds declared size");
                    digest.update(buffer,0,n);out.write(buffer,0,n);
                }
                if(total!=size||!sha256.equals(hex(digest.digest())))throw new IOException("Update integrity check failed");
                out.getFD().sync();
            }
            verifyArchive(context,temp);
            if(!temp.renameTo(apk))throw new IOException("Cannot stage verified update");
            return apk;
        } finally {c.disconnect();if(temp.exists())temp.delete();}
    }
    @SuppressWarnings("deprecation")
    private void verifyArchive(Context context,File file)throws Exception{
        PackageManager pm=context.getPackageManager();
        int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
        PackageInfo current=pm.getPackageInfo(context.getPackageName(),flags);
        PackageInfo candidate=pm.getPackageArchiveInfo(file.getAbsolutePath(),flags);
        if(candidate==null||!PACKAGE.equals(candidate.packageName)||!current.packageName.equals(candidate.packageName)
            ||versionCode(candidate)!=code||versionCode(candidate)<=versionCode(current))throw new IOException("APK package or version mismatch");
        Signature[] installed=Build.VERSION.SDK_INT>=28?(current.signingInfo==null?null:current.signingInfo.getApkContentsSigners()):current.signatures;
        Signature[] next=Build.VERSION.SDK_INT>=28?(candidate.signingInfo==null?null:candidate.signingInfo.getApkContentsSigners()):candidate.signatures;
        if(installed==null||next==null||installed.length!=1||next.length!=1||!installed[0].equals(next[0]))
            throw new IOException("Signing certificate mismatch. Install only an officially signed compatible release.");
    }
    void install(Context context,File apk)throws Exception{
        if(fromPlay(context))throw new IOException("Manage this installation through Google Play");
        verifyArchive(context,apk);
        if(!context.getPackageManager().canRequestPackageInstalls())throw new IOException("Allow installation from DragonZpyder in Android settings first.");
        Uri uri=FileProvider.getUriForFile(context,context.getPackageName()+".camera",apk);
        Intent intent=new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        context.startActivity(intent);
    }
}
