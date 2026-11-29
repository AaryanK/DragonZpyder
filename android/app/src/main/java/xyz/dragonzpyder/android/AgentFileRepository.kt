package xyz.dragonzpyder.android

import android.content.ContentResolver
import android.net.Uri
import android.provider.OpenableColumns
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException

/** No Activity or view references. Call on a background dispatcher. */
internal class AgentFileRepository(private val resolver:ContentResolver,private val api:DragonApi) {
    companion object {
        const val MAX_BYTES=10*1024*1024
        @JvmStatic fun safeFilename(name:String?):Boolean =
            !name.isNullOrBlank() && name.length<=180 && name!="." && name!=".." &&
            name.none{it=='/'||it=='\\'||it.code<32||it.code==127||it.code in 0x202a..0x202e||it.code in 0x2066..0x2069}
        @JvmStatic fun validReceipt(file:JSONObject):Boolean =
            file.optString("id").matches(Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")) &&
            file.optString("sha256").matches(Regex("[0-9a-f]{64}")) &&
            safeFilename(file.optString("filename"))
    }

    @Throws(Exception::class)
    fun upload(uri:Uri):JSONObject = uploadPreview(uri).receipt

    @Throws(Exception::class)
    fun uploadPreview(uri:Uri):NativeChatView.AttachmentPreview {
        val mime=resolver.getType(uri)
        val name=resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use{
            if(it.moveToFirst())it.getString(0) else null
        }?:"attachment"
        if(!safeFilename(name))throw IOException("Unsupported filename")
        val bytes=resolver.openInputStream(uri)?.use{input->
            val out=ByteArrayOutputStream()
            val buffer=ByteArray(8192)
            while(true){
                val n=input.read(buffer)
                if(n<0)break
                if(out.size()+n>MAX_BYTES)throw IOException("File exceeds 10 MiB")
                out.write(buffer,0,n)
            }
            out.toByteArray()
        }?:throw IOException("Cannot read file")
        val receipt=api.uploadFile(name,mime,bytes)
        if(!validReceipt(receipt))throw IOException("Invalid file receipt")
        // Decode a bounded thumbnail from the exact bytes accepted by the API.
        // Never decode the full image, retain original bytes or fetch third-party URLs.
        val thumbnail=if(mime?.startsWith("image/")==true) try {
            val bounds=android.graphics.BitmapFactory.Options().apply{inJustDecodeBounds=true}
            android.graphics.BitmapFactory.decodeByteArray(bytes,0,bytes.size,bounds)
            if(bounds.outWidth !in 1..32768||bounds.outHeight !in 1..32768)null else {
                var sample=1
                while(maxOf(bounds.outWidth,bounds.outHeight)/sample>256)sample*=2
                android.graphics.BitmapFactory.decodeByteArray(bytes,0,bytes.size,android.graphics.BitmapFactory.Options().apply{inSampleSize=sample})
            }
        } catch(_:Exception){null} else null
        return NativeChatView.AttachmentPreview(receipt,thumbnail)
    }

    @Throws(Exception::class)
    fun inventory():List<JSONObject> {
        val files=linkedMapOf<String,JSONObject>()
        var offset=0
        repeat(101){
            val data=api.call("/dz/v2/personal/files"+(if(offset==0)"" else "?offset=$offset"),null) as? JSONObject ?:throw IOException("Invalid file inventory")
            val rows=data.optJSONArray("files")?:throw IOException("Invalid file inventory")
            for(i in 0 until rows.length())rows.optJSONObject(i)?.takeIf{validReceipt(it)}?.let{files[it.getString("id")]=it}
            if(data.isNull("next_offset"))return files.values.toList()
            val next=data.optInt("next_offset",-1)
            if(next<=offset||next>10000)throw IOException("File inventory exceeded pagination bounds")
            offset=next
        }
        throw IOException("File inventory exceeded pagination bounds")
    }

    @Throws(Exception::class)
    fun source(file:JSONObject):JSONObject {
        if(!validReceipt(file))throw IOException("Invalid file receipt")
        if(file.optBoolean("editable_source")){
            val data=api.call("/dz/v2/personal/files/"+file.getString("id")+"/editor",null) as? JSONObject ?:throw IOException("Invalid editor source")
            if(data.optString("kind") !in setOf("pdf","docx","xlsx","pptx")||data.optJSONObject("specification")==null)throw IOException("Structured source unavailable")
            return data
        }
        val suffix=file.optString("filename").substringAfterLast('.').lowercase()
        if(suffix !in setOf("txt","md","csv","json","py","js","ts","log","yaml","yml","xml","html","css"))throw IOException("This file is download-only")
        val bytes=api.downloadFile(file.getString("id"),file.getString("sha256"))
        if(bytes.size>65536)throw IOException("File exceeds the 64 KiB text editor limit")
        val text=Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(bytes)).toString()
        return JSONObject().put("text",text)
    }
    @Throws(Exception::class)
    fun revision(file:JSONObject,source:JSONObject,edited:String):JSONObject{
        if(!validReceipt(file))throw IOException("Invalid file receipt")
        val name=file.getString("filename")
        val suffix=name.substringAfterLast('.')
        val body=JSONObject().put("filename",name.substringBeforeLast('.').take(90)+"-edited-"+System.currentTimeMillis()+"."+suffix)
        if(source.has("specification"))body.put("specification",JSONObject(edited))
        else{
            if(edited.toByteArray(Charsets.UTF_8).size !in 1..65536)throw IOException("Text revision must be 1–65536 bytes")
            body.put("text",edited)
        }
        if(body.toString().toByteArray(Charsets.UTF_8).size>700000)throw IOException("Revision exceeds request bounds")
        val receipt=api.call("/dz/v2/personal/files/"+file.getString("id")+"/revisions",body) as? JSONObject ?:throw IOException("Revision unconfirmed")
        if(!validReceipt(receipt)||receipt.optString("parent_artifact_id")!=file.getString("id")||!receipt.optBoolean("integrity_verified"))throw IOException("Revision not confirmed; refresh Library before retrying")
        return receipt
    }

    @Throws(Exception::class)
    fun downloadToDownloads(file:JSONObject):Uri{
        if(android.os.Build.VERSION.SDK_INT<29)throw IOException("Choose a destination on this Android version")
        if(!validReceipt(file))throw IOException("Invalid file receipt")
        val bytes=api.downloadFile(file.getString("id"),file.getString("sha256"))
        val values=android.content.ContentValues().apply{
            put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME,file.getString("filename"))
            put(android.provider.MediaStore.MediaColumns.MIME_TYPE,file.optString("mime","application/octet-stream"))
            put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,android.os.Environment.DIRECTORY_DOWNLOADS+"/DragonZpyder")
            put(android.provider.MediaStore.MediaColumns.IS_PENDING,1)
        }
        val uri=resolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,values)?:throw IOException("Downloads unavailable")
        try{
            resolver.openOutputStream(uri,"w")?.use{it.write(bytes)}?:throw IOException("Cannot write download")
            val published=android.content.ContentValues().apply{put(android.provider.MediaStore.MediaColumns.IS_PENDING,0)}
            if(resolver.update(uri,published,null,null)!=1)throw IOException("Download publication not confirmed")
            return uri
        }catch(e:Exception){resolver.delete(uri,null,null);throw e}
    }

    @Throws(Exception::class)
    fun save(uri:Uri,file:JSONObject){
        if(!validReceipt(file))throw IOException("Invalid file receipt")
        val data=api.downloadFile(file.getString("id"),file.getString("sha256"))
        resolver.openOutputStream(uri,"w")?.use{it.write(data)}?:throw IOException("Cannot open destination")
    }
}
