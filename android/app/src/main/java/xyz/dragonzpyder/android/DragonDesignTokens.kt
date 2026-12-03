package xyz.dragonzpyder.android

import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Shared brand palette for Compose and the transitional Java host. */
class DragonDesignTokens private constructor(val dark:Boolean) {
    val background=if(dark)Color(0xFF101013) else Color(0xFFF9F7F4)
    val surface=if(dark)Color(0xFF222126) else Color(0xFFFFFCF9)
    val ink=if(dark)Color(0xFFF4F3F1) else Color(0xFF202022)
    val muted=if(dark)Color(0xFFA1A1AA) else Color(0xFF64646B)
    val accent=if(dark)Color(0xFFFF985A) else Color(0xFFAD3C16)
    val onAccent=if(dark)Color(0xFF1B130E) else Color.White
    val outline=if(dark)Color(0xFF92796E) else Color(0xFF8F7C70)
    val divider=if(dark)Color(0xFF413A3B) else Color(0xFFDED4CA)
    val sidebar=if(dark)Color(0xFF141416) else Color(0xFFF3F1EE)
    val chip=if(dark)Color(0xFF1A191C) else Color(0xFFF6F3EF)
    val bubble=if(dark)Color(0xFF33241F) else Color(0xFFF8E5D8)
    val code=if(dark)Color(0xFF353034) else Color(0xFFECE7E2)
    val danger=if(dark)Color(0xFFFFB4AB) else Color(0xFFB3261E)
    // Glass material is a bounded gradient, not a device-dependent backdrop blur.
    val glassTop=if(dark)Color(0xFF373138) else Color(0xFFFFFDFB)
    val glassBottom=if(dark)Color(0xFF1D1D23) else Color(0xFFF0E9E3)
    val glassEdge=if(dark)Color(0xFF68504A) else Color(0xFFCFB9A9)
    val glow=accent.copy(alpha=if(dark).25f else .12f)
    val canvasTop=if(dark)Color(0xFF1B1416) else Color(0xFFFFF3E9)
    fun glassBrush(translucent:Boolean=false)=Brush.verticalGradient(listOf(
        glassTop.copy(alpha=if(translucent).94f else 1f),
        glassBottom.copy(alpha=if(translucent).96f else 1f)))
    fun canvasBrush()=Brush.verticalGradient(listOf(canvasTop,background,background))
    fun legacyGlassColors():IntArray=intArrayOf(glassTop.toArgb(),glassBottom.toArgb(),glassEdge.toArgb(),canvasTop.toArgb())
    fun legacyColors():IntArray=listOf(background,surface,ink,muted,accent,divider,sidebar,chip,bubble,surface).map{it.toArgb()}.toIntArray()
    companion object {
        private val lightTokens=DragonDesignTokens(false)
        private val darkTokens=DragonDesignTokens(true)
        @JvmStatic fun of(dark:Boolean)=if(dark)darkTokens else lightTokens
    }
}
internal object DragonSizes {
    val touch=48.dp
    val icon=24.dp
    val compactGap=8.dp
    val gap=16.dp
    val contentMax=810.dp
    val body=16.sp
    val bodyLine=24.sp
}
@Composable internal fun DragonTheme(dark:Boolean,content:@Composable ()->Unit){
    val t=DragonDesignTokens.of(dark)
    val scheme=if(dark)darkColorScheme(primary=t.accent,onPrimary=t.onAccent,background=t.background,surface=t.surface,onSurface=t.ink,onBackground=t.ink,onSurfaceVariant=t.muted,outline=t.outline,outlineVariant=t.divider,surfaceVariant=t.glassTop,secondaryContainer=t.bubble,onSecondaryContainer=t.ink,error=t.danger)
        else lightColorScheme(primary=t.accent,onPrimary=t.onAccent,background=t.background,surface=t.surface,onSurface=t.ink,onBackground=t.ink,onSurfaceVariant=t.muted,outline=t.outline,outlineVariant=t.divider,error=t.danger)
    MaterialTheme(colorScheme=scheme,content=content)
}
