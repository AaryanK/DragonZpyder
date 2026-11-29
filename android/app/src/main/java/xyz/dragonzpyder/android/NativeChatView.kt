package xyz.dragonzpyder.android

import android.content.Context
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.TextStyle
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.ViewCompositionStrategy
import androidx.compose.ui.res.painterResource
import kotlinx.coroutines.launch
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Native chat presentation state. Existing Java host owns the authenticated API actions. */
class NativeChatView(context: Context, private val dark: Boolean, private val actions: Actions) {
    interface Actions {
        fun menu()
        fun commands()
        fun theme()
        fun account()
        fun add()
        fun mode()
        fun dictate()
        fun send()
        fun stop()
        fun removeAttachment()
        fun copy(value: String)
        fun speak(value: String)
        fun newChat()
        fun connections()
        fun tasks()
        fun approvals()
        fun openConversation(id:String)
        fun voice()
        fun files()
        fun saveArtifact(metadata:String)
    }

    data class Message(val role: String, val content: String)
    data class AttachmentPreview(val receipt:org.json.JSONObject,val thumbnail:android.graphics.Bitmap?)
    private var attachmentPreviews by mutableStateOf<List<AttachmentPreview>>(emptyList())
    private var removePreview:java.util.function.IntConsumer?=null
    fun setAttachmentPreviews(items:List<AttachmentPreview>,remove:java.util.function.IntConsumer){
        attachmentPreviews=items.take(5).toList();removePreview=remove
    }
    private val rows = mutableStateListOf<Message>()
    private val presentation=ChatPresentationState()
    private var commands by mutableStateOf<List<CommandItem>?>(null)
    fun showCommands(names:Array<String>,icons:Array<String>,actions:Array<Runnable>){
        require(names.size==icons.size&&names.size==actions.size)
        commands=names.indices.map{CommandItem(names[it],icons[it],actions[it])}
    }
    private data class Conversation(val id:String,val title:String)
    private var conversations by mutableStateOf(listOf<Conversation>())
    private var selectedConversation by mutableStateOf("")
    private var drawerRequest by mutableIntStateOf(0)
    private var historyError by mutableStateOf(false)
    var voiceAvailable:Boolean
        get()=presentation.snapshot.voiceAvailable
        set(value){presentation.update{it.copy(voiceAvailable=value)}}
    var filesAvailable:Boolean
        get()=presentation.snapshot.filesAvailable
        set(value){presentation.update{it.copy(filesAvailable=value)}}
    var goalsAvailable:Boolean
        get()=presentation.snapshot.goalsAvailable
        set(value){presentation.update{it.copy(goalsAvailable=value)}}
    var legacyActionsAvailable:Boolean
        get()=presentation.snapshot.legacyActionsAvailable
        set(value){presentation.update{it.copy(legacyActionsAvailable=value)}}
    fun openDrawer(){drawerRequest++;historyError=false}
    fun setConversationHistory(history:org.json.JSONArray,selected:String){
        conversations=(0 until history.length()).mapNotNull{history.optJSONObject(it)?.let{row->
            val id=row.optString("id")
            if(id.isBlank())null else Conversation(id,row.optString("title").ifBlank{"Untitled conversation"})
        }}.distinctBy{it.id}
        selectedConversation=selected
    }
    fun markHistoryError(){historyError=true}
    var draft:String
        get()=presentation.snapshot.draft
        set(value){presentation.update{it.copy(draft=value)}}
    var statusText:String
        get()=presentation.snapshot.statusText
        set(value){presentation.update{it.copy(statusText=value)}}
    var busy:Boolean
        get()=presentation.snapshot.busy
        set(value){presentation.update{it.copy(busy=value)}}
    var streaming:Boolean
        get()=presentation.snapshot.streaming
        set(value){presentation.update{it.copy(streaming=value)}}
    var partialReply:String
        get()=presentation.snapshot.partialReply
        set(value){presentation.update{it.copy(partialReply=value)}}
    var modeLabel:String
        get()=presentation.snapshot.modeLabel
        set(value){presentation.update{it.copy(modeLabel=value)}}
    var modelLabel:String
        get()=presentation.snapshot.modelLabel
        set(value){presentation.update{it.copy(modelLabel=value)}}
    var attachmentLabel:String
        get()=presentation.snapshot.attachmentLabel
        set(value){presentation.update{it.copy(attachmentLabel=value)}}
    var profileInitial:String
        get()=presentation.snapshot.profileInitial
        set(value){presentation.update{it.copy(profileInitial=value)}}
    var executionActivity by mutableStateOf("")
    var profileName by mutableStateOf("")
    var profilePhoto by mutableStateOf<android.graphics.Bitmap?>(null)
    private val tokens=DragonDesignTokens.of(dark)
    private val bg=tokens.background
    private val panel=tokens.surface
    private val ink=tokens.ink
    private val muted=tokens.muted
    private val line=tokens.divider
    private val accent=tokens.accent
    private val userBubble=tokens.bubble

    val view = ComposeView(context).apply {
        setViewCompositionStrategy(ViewCompositionStrategy.DisposeOnDetachedFromWindowOrReleasedFromPool)
        setContent { Workspace() }
    }
    fun clearMessages() = rows.clear()
    fun append(role: String, content: String) { rows.add(Message(role, content)) }

    @Composable private fun Workspace() {
        DragonTheme(dark) {
            commands?.let{NativeCommandPalette(it,dark){commands=null}}
            val focus=LocalFocusManager.current
            val keyboard=LocalSoftwareKeyboardController.current
            fun dismissKeyboard(){focus.clearFocus(force=true);keyboard?.hide()}
            val drawer=rememberDrawerState(DrawerValue.Closed)
            val drawerScope=rememberCoroutineScope()
            LaunchedEffect(drawerRequest){if(drawerRequest>0){dismissKeyboard();drawer.open()}}
            ModalNavigationDrawer(drawerState=drawer,gesturesEnabled=!busy,drawerContent={
                ModalDrawerSheet(drawerState=drawer,modifier=Modifier.widthIn(max=360.dp).fillMaxWidth(.84f),drawerContainerColor=tokens.sidebar,drawerContentColor=ink){
                    NavigationDrawerContent(close={drawerScope.launch{drawer.close()}},select={action->dismissKeyboard();drawerScope.launch{drawer.close();action()}})
                }
            }){
            Column(Modifier.fillMaxSize().background(bg)) {
                Row(Modifier.fillMaxWidth().heightIn(min=50.dp).padding(horizontal=4.dp),verticalAlignment=Alignment.CenterVertically){
                    ToolButton("menu","Conversations"){dismissKeyboard();actions.menu()}
                    Column(Modifier.weight(1f).padding(horizontal=6.dp)){
                        Text("DragonZpyder",color=ink,fontWeight=FontWeight.SemiBold,fontSize=17.sp,maxLines=1,overflow=TextOverflow.Ellipsis,modifier=Modifier.semantics{heading()})
                        Text(statusText,color=muted,fontSize=11.sp,maxLines=1,overflow=TextOverflow.Ellipsis,modifier=Modifier.semantics{liveRegion=LiveRegionMode.Polite})
                    }
                    ToolButton("new","New chat"){dismissKeyboard();actions.newChat()}
                    ToolButton("more","More options"){dismissKeyboard();actions.commands()}
                }
                HorizontalDivider(color=line.copy(alpha=.55f))
                Column(Modifier.weight(1f).fillMaxWidth(),horizontalAlignment=Alignment.CenterHorizontally) {
                    val state=rememberLazyListState()
                    val scope=rememberCoroutineScope()
                    var followLatest by remember { mutableStateOf(true) }
                    LaunchedEffect(state) {
                        snapshotFlow { state.isScrollInProgress to state.canScrollForward }.collect { (scrolling,hasMore) ->
                            if(scrolling)followLatest=!hasMore
                        }
                    }
                    LaunchedEffect(rows.size,busy,partialReply.length,executionActivity.length) {
                        if(followLatest && state.layoutInfo.totalItemsCount>0)
                            state.scrollToItem(state.layoutInfo.totalItemsCount-1)
                    }
                    LazyColumn(
                        state=state,
                        modifier=Modifier.widthIn(max=DragonSizes.contentMax).fillMaxWidth().weight(1f),
                        contentPadding=PaddingValues(start=14.dp,end=14.dp,top=12.dp,bottom=12.dp),
                        verticalArrangement=Arrangement.spacedBy(8.dp)
                    ) {
                        if(rows.isEmpty())item { Welcome() }
                        items(rows){ message-> MessageRow(message) }
                        if(busy && rows.isNotEmpty())item {
                            Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
                                if(executionActivity.isNotBlank())Surface(shape=RoundedCornerShape(14.dp),color=panel,border=BorderStroke(1.dp,line),modifier=Modifier.fillMaxWidth()){
                                    Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(7.dp)){
                                        Text("Execution activity",fontSize=14.sp,fontWeight=FontWeight.SemiBold,color=ink)
                                        Text(executionActivity,color=muted,fontSize=12.sp,modifier=Modifier.semantics{liveRegion=LiveRegionMode.Polite})
                                    }
                                }
                                if(partialReply.isNotEmpty())MessageRow(Message("assistant",partialReply),ongoing=true)
                                Row(verticalAlignment=Alignment.CenterVertically){
                                    CircularProgressIndicator(Modifier.size(16.dp),strokeWidth=2.dp)
                                    Spacer(Modifier.width(10.dp))
                                    Text(statusText,color=muted,fontSize=13.sp,modifier=Modifier.semantics{liveRegion=LiveRegionMode.Polite})
                                }
                            }
                        }
                    }
                    if(!followLatest && rows.isNotEmpty() && state.canScrollForward)
                        OutlinedButton(
                            onClick={followLatest=true;scope.launch{state.animateScrollToItem((state.layoutInfo.totalItemsCount-1).coerceAtLeast(0))}},
                            modifier=Modifier.padding(bottom=5.dp).heightIn(min=40.dp),
                            colors=ButtonDefaults.outlinedButtonColors(containerColor=panel,contentColor=ink),
                            border=BorderStroke(1.dp,line)
                        ) { Text("↓ Latest messages",fontSize=12.sp) }
                }
                Box(Modifier.fillMaxWidth().padding(horizontal=8.dp,vertical=6.dp),contentAlignment=Alignment.Center) { Composer() }
            }
            }
        }
    }
    @Composable private fun ToolButton(symbol:String,label:String,click:()->Unit) {
        IconButton(onClick=click,enabled=!busy,modifier=Modifier.size(DragonSizes.touch).semantics{contentDescription=label}){
            NavigationGlyph(symbol,ink)
        }
    }
    @Composable private fun NavigationDrawerContent(close:()->Unit,select:(()->Unit)->Unit){
        var query by remember{mutableStateOf("")}
        val filtered=conversations.filter{it.title.contains(query.trim(),ignoreCase=true)}
        Column(Modifier.fillMaxSize().padding(horizontal=16.dp)){
            Row(Modifier.fillMaxWidth().heightIn(min=60.dp),verticalAlignment=Alignment.CenterVertically){
                Image(painterResource(R.drawable.brand_icon),null,Modifier.size(30.dp))
                Spacer(Modifier.width(10.dp))
                Text("DragonZpyder",color=ink,fontWeight=FontWeight.SemiBold,fontSize=20.sp,modifier=Modifier.weight(1f),maxLines=1,overflow=TextOverflow.Ellipsis)
                IconButton(onClick=close,modifier=Modifier.size(DragonSizes.touch).semantics{contentDescription="Close menu"}){NavigationGlyph("close",muted)}
            }
            OutlinedTextField(value=query,onValueChange={query=it},singleLine=true,placeholder={Text("Search conversations",fontSize=13.sp)},leadingIcon={NavigationGlyph("search",muted,20.dp)},modifier=Modifier.fillMaxWidth().semantics{contentDescription="Find conversations"},shape=RoundedCornerShape(24.dp),colors=OutlinedTextFieldDefaults.colors(unfocusedBorderColor=line,focusedBorderColor=accent))
            Spacer(Modifier.height(8.dp))
            LazyColumn(Modifier.weight(1f).fillMaxWidth(),contentPadding=PaddingValues(bottom=12.dp)){
                item{DrawerSection("Workspace")}
                item{DrawerRow("connections","Connections & tools",false){select(actions::connections)}}
                if(filesAvailable)item{DrawerRow("attach","Library",false){select(actions::files)}}
                if(goalsAvailable)item{DrawerRow("tasks","Activity",false){select(actions::tasks)}}
                if(legacyActionsAvailable)item{DrawerRow("approvals","Approvals",false){select(actions::approvals)}}
                item{DrawerSection("Conversations")}
                if(historyError)item{Text("Could not refresh history",color=muted,fontSize=12.sp,modifier=Modifier.padding(10.dp))}
                if(filtered.isEmpty())item{Text(if(query.isBlank())"No conversations yet" else "No matching conversations",color=muted,fontSize=13.sp,modifier=Modifier.padding(10.dp))}
                items(filtered,key={it.id}){item->
                    DragonNavigationRow(item.title,null,dark,selected=item.id==selectedConversation,enabled=!busy){select{actions.openConversation(item.id)}}
                }
            }
            HorizontalDivider(color=line.copy(alpha=.65f))
            Row(Modifier.fillMaxWidth().padding(top=10.dp,bottom=8.dp),verticalAlignment=Alignment.CenterVertically){
                Row(Modifier.weight(1f).heightIn(min=52.dp).clip(RoundedCornerShape(14.dp)).clickable(enabled=!busy){select(actions::account)}.padding(horizontal=4.dp),verticalAlignment=Alignment.CenterVertically){
                    val photo=profilePhoto
                    Box(Modifier.size(42.dp).clip(CircleShape).background(panel),contentAlignment=Alignment.Center){
                        if(photo!=null)Image(photo.asImageBitmap(),null,Modifier.fillMaxSize(),contentScale=ContentScale.Crop)
                        else Text(profileInitial,color=ink,fontSize=14.sp,fontWeight=FontWeight.SemiBold)
                    }
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)){
                        Text(profileName.ifBlank{"Account"},color=ink,fontSize=14.sp,fontWeight=FontWeight.Medium,maxLines=1,overflow=TextOverflow.Ellipsis)
                        Text("Settings & profile",color=muted,fontSize=11.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
                    }
                }
                IconButton(onClick={select(actions::theme)},enabled=!busy,modifier=Modifier.size(DragonSizes.touch).semantics{contentDescription="Switch appearance"}){NavigationGlyph(if(dark)"sun" else "moon",ink)}
            }
            Button(onClick={select(actions::newChat)},enabled=!busy,shape=RoundedCornerShape(28.dp),modifier=Modifier.fillMaxWidth().heightIn(min=48.dp).padding(bottom=8.dp),colors=ButtonDefaults.buttonColors(containerColor=accent,contentColor=tokens.onAccent)){
                NavigationGlyph("new",tokens.onAccent)
                Spacer(Modifier.width(8.dp));Text("New chat",fontWeight=FontWeight.SemiBold)
            }
        }
    }
    @Composable private fun DrawerSection(title:String){
        Text(title,color=muted,fontSize=11.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.padding(start=12.dp,top=8.dp,bottom=3.dp).semantics{heading()})
    }
    @Composable private fun DrawerRow(icon:String,label:String,selected:Boolean,click:()->Unit){
        DragonNavigationRow(label,icon,dark,selected=selected,enabled=!busy,onClick=click)
    }
    @Composable private fun Welcome() {
        Column(Modifier.fillMaxWidth().padding(horizontal=10.dp,vertical=10.dp),horizontalAlignment=Alignment.CenterHorizontally) {
            Image(painterResource(R.drawable.brand_icon),"DragonZpyder",Modifier.size(40.dp));Spacer(Modifier.height(12.dp))
            Text("What shall we work on?",color=ink,fontSize=26.sp,lineHeight=31.sp,fontWeight=FontWeight.Bold,letterSpacing=(-.5).sp,textAlign=TextAlign.Center)
            Spacer(Modifier.height(12.dp))
            Text(if(modeLabel=="Agent") "From a quick question to a big idea. Start anywhere. We’ll find the way forward." else modelLabel,color=muted,fontSize=14.sp,lineHeight=22.sp,textAlign=TextAlign.Center,modifier=Modifier.widthIn(max=470.dp))
            Spacer(Modifier.height(24.dp))
            val prompts=listOf("Explore an idea" to "Help me think through a new idea.","Plan a project" to "Help me plan a project from scratch.","Write something" to "Help me turn my notes into a clear draft.")
            for((label,prompt) in prompts) {
                OutlinedButton(onClick={ draft=prompt },enabled=!busy,shape=RoundedCornerShape(24.dp),border=BorderStroke(1.dp,line),modifier=Modifier.heightIn(min=DragonSizes.touch)) { Text(label,color=ink) }
                Spacer(Modifier.height(6.dp))
            }
        }
    }
    @Composable private fun MessageRow(message:Message,ongoing:Boolean=false) {
        val user=message.role=="user"
        if(message.role=="artifact"){
            val file=remember(message.content){runCatching{org.json.JSONObject(message.content)}.getOrNull()}
            if(file!=null)OutlinedCard(Modifier.fillMaxWidth()){
                Row(Modifier.fillMaxWidth().padding(horizontal=10.dp,vertical=3.dp),verticalAlignment=Alignment.CenterVertically){
                    val ext=file.optString("filename").substringAfterLast('.').uppercase().take(5)
                    Surface(color=tokens.chip,shape=RoundedCornerShape(7.dp)){Box(Modifier.size(38.dp),contentAlignment=Alignment.Center){Text(ext,fontSize=10.sp,fontWeight=FontWeight.Bold,color=accent)}};Spacer(Modifier.width(8.dp))
                    Column(Modifier.weight(1f)){
                        Text(file.optString("filename","Generated file"),fontWeight=FontWeight.Medium,fontSize=13.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
                        Text("${maxOf(1,(file.optInt("size")+1023)/1024)} KB · Generated file",fontSize=12.sp,color=muted)
                    }
                    IconButton(onClick={actions.saveArtifact(message.content)},enabled=!busy&&filesAvailable,modifier=Modifier.size(48.dp).semantics{contentDescription="Download "+file.optString("filename")}){NavigationGlyph("download",accent,22.dp)}
                }
            }
            return
        }
        if(message.role=="receipt"){
            var expanded by remember(message.content){mutableStateOf(false)}
            OutlinedCard(Modifier.fillMaxWidth()){
                Column(Modifier.padding(12.dp)){
                    TextButton(onClick={expanded=!expanded},modifier=Modifier.heightIn(min=DragonSizes.touch)){Text(if(expanded)"Hide execution receipt" else "View execution receipt")}
                    if(expanded)SelectionContainer{Text(message.content,color=ink,fontSize=13.sp,lineHeight=20.sp)}
                }
            }
            return
        }
        if(message.role=="system"){Text(message.content,color=muted,fontSize=12.sp,lineHeight=18.sp,modifier=Modifier.fillMaxWidth().padding(vertical=4.dp));return}
        Column(Modifier.fillMaxWidth(),horizontalAlignment=if(user) Alignment.End else Alignment.Start) {
            if(!user) Row(verticalAlignment=Alignment.CenterVertically,modifier=Modifier.padding(bottom=8.dp)){Image(painterResource(R.drawable.brand_icon),"DragonZpyder",Modifier.size(20.dp));Spacer(Modifier.width(7.dp));Text("DragonZpyder",fontSize=12.sp,fontWeight=FontWeight.Medium,color=muted)}
            if(user) {
                Surface(
                    color=userBubble,shape=RoundedCornerShape(18.dp),
                    modifier=Modifier.widthIn(max=620.dp)
                ) {
                    Box(Modifier.padding(horizontal=16.dp,vertical=13.dp)) {
                        SelectionContainer { Text(message.content,color=ink,fontSize=16.sp,lineHeight=24.sp,softWrap=true) }
                    }
                }
            } else {
                // Never clip assistant text against a rounded Surface edge.
                // Horizontal safe insets also preserve glyph overhang with scaled fonts.
                Box(Modifier.fillMaxWidth().padding(horizontal=12.dp,vertical=3.dp)) {
                    SelectionContainer { MarkdownBody(message.content,dark,actions::copy) }
                }
            }
            if(!user&&!ongoing) Row {
                IconButton(onClick={actions.copy(message.content)},modifier=Modifier.semantics{contentDescription="Copy"}){NavigationGlyph("copy",muted,22.dp)}
                IconButton(onClick={actions.speak(message.content)},modifier=Modifier.semantics{contentDescription="Read aloud"}){NavigationGlyph("speak",muted,22.dp)}
            }
        }
    }
    @Composable private fun AttachmentTray(){
        LazyRow(modifier=Modifier.fillMaxWidth().padding(vertical=4.dp).semantics{contentDescription="Selected attachments";testTag="attachment_tray"},horizontalArrangement=Arrangement.spacedBy(8.dp)){
            items(attachmentPreviews.size,key={attachmentPreviews[it].receipt.optString("id")}){index->
                val item=attachmentPreviews[index]
                val name=item.receipt.optString("filename","Attachment")
                Surface(color=tokens.chip,shape=RoundedCornerShape(12.dp),border=BorderStroke(1.dp,line),modifier=Modifier.width(104.dp).height(100.dp)){
                    Box(Modifier.fillMaxSize()){
                        if(item.thumbnail!=null)Image(item.thumbnail.asImageBitmap(),contentDescription=name,contentScale=ContentScale.Crop,modifier=Modifier.fillMaxSize())
                        else Column(Modifier.fillMaxSize().padding(start=10.dp,end=10.dp,top=22.dp,bottom=8.dp),verticalArrangement=Arrangement.Center){
                            NavigationGlyph("attach",muted,24.dp)
                            Spacer(Modifier.height(4.dp))
                            Text(name.substringAfterLast('.',"FILE").uppercase().take(6),fontSize=10.sp,color=accent,fontWeight=FontWeight.SemiBold)
                            Text(name,fontSize=11.sp,maxLines=1,overflow=TextOverflow.Ellipsis,color=ink)
                        }
                        Box(Modifier.align(Alignment.TopEnd).size(48.dp),contentAlignment=Alignment.Center){
                            IconButton(onClick={removePreview?.accept(index)},enabled=!busy,modifier=Modifier.fillMaxSize().semantics{contentDescription="Remove "+name}){
                                Surface(color=Color(0xE6333333),shape=CircleShape){Box(Modifier.size(27.dp),contentAlignment=Alignment.Center){NavigationGlyph("close",Color.White,17.dp)}}
                            }
                        }
                    }
                }
            }
        }
    }
    @Composable private fun Composer() {
        val keyboard=LocalSoftwareKeyboardController.current
        val focus=LocalFocusManager.current
        fun dismissKeyboard(){focus.clearFocus(force=true);keyboard?.hide()}
        Surface(modifier=Modifier.widthIn(max=DragonSizes.contentMax).fillMaxWidth(),shape=RoundedCornerShape(16.dp),color=panel,border=BorderStroke(1.dp,line),shadowElevation=0.dp) {
            Column(Modifier.padding(horizontal=9.dp,vertical=6.dp)) {
                if(attachmentPreviews.isNotEmpty())AttachmentTray()
                BasicTextField(value=draft,onValueChange={draft=it},modifier=Modifier.fillMaxWidth().padding(horizontal=8.dp,vertical=5.dp).semantics { contentDescription="Message input"; testTag="message_input" },minLines=1,maxLines=5,textStyle=TextStyle(color=ink,fontSize=16.sp,lineHeight=23.sp),cursorBrush=SolidColor(accent),decorationBox={inner->Box{if(draft.isEmpty())Text("Message DragonZpyder…",color=muted,fontSize=14.sp,lineHeight=23.sp);inner()}})
                if(draft.length>(if(modeLabel=="AI Mesh") 5000 else 12000)) Text("Message exceeds this mode’s input limit. Shorten it before sending.",color=MaterialTheme.colorScheme.error,fontSize=12.sp,modifier=Modifier.padding(horizontal=8.dp))
                if(attachmentPreviews.isEmpty()&&attachmentLabel.isNotBlank()) Surface(color=tokens.chip,shape=RoundedCornerShape(8.dp)){Row(Modifier.padding(start=8.dp),verticalAlignment=Alignment.CenterVertically){NavigationGlyph("attach",muted,18.dp);Text(attachmentLabel,fontSize=12.sp,maxLines=1,overflow=TextOverflow.Ellipsis,modifier=Modifier.weight(1f).padding(horizontal=6.dp));IconButton(onClick=actions::removeAttachment,enabled=!busy,modifier=Modifier.size(48.dp).semantics{contentDescription="Remove attachment"}){NavigationGlyph("close",muted,18.dp)}}}
                BoxWithConstraints(Modifier.fillMaxWidth()){
                val compact=maxWidth<300.dp||LocalDensity.current.fontScale>=1.5f
                Column {
                if(compact&&legacyActionsAvailable)TextButton(onClick=actions::mode,enabled=!busy,modifier=Modifier.heightIn(min=DragonSizes.touch)){Text(modeLabel,color=ink)}
                Row(verticalAlignment=Alignment.CenterVertically,modifier=Modifier.fillMaxWidth()) {
                    ToolButton("attach","Attach"){dismissKeyboard();actions.add()}
                    if(!compact&&legacyActionsAvailable)TextButton(onClick=actions::mode,enabled=!busy){Text(modeLabel,color=ink)}
                    if(!legacyActionsAvailable&&!compact)Text("Agent",color=muted,modifier=Modifier.padding(horizontal=8.dp))
                    Spacer(Modifier.weight(1f))
                    ToolButton("mic","Dictate"){dismissKeyboard();actions.dictate()}
                    ToolButton("voice","Live voice"){dismissKeyboard();actions.voice()}
                    if(streaming||draft.isNotBlank()||attachmentLabel.isNotBlank()||!voiceAvailable) Button(onClick={dismissKeyboard();if(streaming)actions.stop() else actions.send()},enabled=streaming||(!busy&&(draft.isNotBlank()||((modeLabel=="AI Mesh"||filesAvailable)&&attachmentLabel.isNotBlank()))&&draft.length<=(if(modeLabel=="AI Mesh") 5000 else 12000)),shape=RoundedCornerShape(50),contentPadding=PaddingValues(0.dp),modifier=Modifier.size(DragonSizes.touch).semantics{contentDescription=if(streaming)"Stop response" else "Send message"},colors=ButtonDefaults.buttonColors(containerColor=accent,contentColor=tokens.onAccent,disabledContainerColor=line.copy(alpha=.35f),disabledContentColor=muted)) { NavigationGlyph(if(streaming)"stop" else "send",if(streaming||draft.isNotBlank()||attachmentLabel.isNotBlank())tokens.onAccent else muted) }
                }
                }
                }
            }
        }
    }

    /** Shared native inventory presentation; reads only authenticated server records.
     * Host performs network actions and document picker, not Compose. */
    class WorkInventory(context:Context,private val dark:Boolean,records:org.json.JSONArray,private val workflows:Boolean,private val actions:Actions){
        fun interface Actions { fun select(value:String) }
        private var dismissAction:()->Unit={}
        fun setDismissAction(action:Runnable){dismissAction={action.run()}}
        private val entries=(0 until records.length()).mapNotNull{records.optJSONObject(it)}.filter{
            if(workflows)it.optString("goal_id").matches(Regex("[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")) else AgentFileRepository.validReceipt(it)
        }
        val view=ComposeView(context).apply{
            setViewCompositionStrategy(ViewCompositionStrategy.DisposeOnDetachedFromWindow)
            setContent { DragonTheme(dark){ Inventory() } }
        }
        companion object {
            @JvmStatic fun stateLabel(state:String)=when(state){
                "active"->"Scheduled / between phases"
                "inflight"->"In flight (last recorded)"
                "preparing"->"Preparing"
                "blocked"->"Blocked"
                "uncertain"->"Outcome unconfirmed"
                "completed"->"Completed"
                "cancelled"->"Cancelled"
                else->"Unknown state"
            }
        }
        @Composable private fun Inventory(){
            var query by remember{mutableStateOf("")}
            var filter by remember{mutableStateOf("all")}
            val colors=DragonDesignTokens.of(dark)
            val shown=entries.filter{item->
                val name=if(workflows)item.optString("objective","Workflow") else item.optString("filename")
                val kind=if(workflows)item.optString("state") else item.optString("direction")
                name.contains(query.trim(),ignoreCase=true)&&(filter=="all"||kind==filter)
            }
            Column(Modifier.fillMaxWidth().background(colors.background).padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
                OutlinedTextField(value=query,onValueChange={query=it},label={Text(if(workflows)"Search work" else "Search files")},singleLine=true,modifier=Modifier.fillMaxWidth())
                if(!workflows)Row(horizontalArrangement=Arrangement.spacedBy(4.dp)){
                    listOf("all" to "All","generated" to "Generated","upload" to "Uploaded").forEach{(value,label)->FilterChip(selected=filter==value,onClick={filter=value},label={Text(label)})}
                }
                if(workflows)Text("Last recorded status · refresh to update",fontSize=12.sp,color=colors.muted)
                if(shown.isEmpty())Text(if(entries.isEmpty())"Nothing here yet." else "No matching results.",color=colors.muted)
                LazyColumn(Modifier.heightIn(max=390.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
                    items(shown){item->
                        OutlinedCard(Modifier.fillMaxWidth()){
                            Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
                                Text(if(workflows)item.optString("objective","Workflow") else item.optString("filename"),fontWeight=FontWeight.Medium,color=colors.ink)
                                if(workflows){
                                    Text(if(item.optBoolean("cancel_requested")&&item.optString("state")!="cancelled")"Stop requested" else stateLabel(item.optString("state")),fontSize=13.sp,color=colors.muted)
                                    val done=item.optInt("completed_phases",-1);val total=item.optInt("total_phases",0)
                                    if(total>0&&done in 0..total){
                                        LinearProgressIndicator(progress={done.toFloat()/total},modifier=Modifier.fillMaxWidth())
                                        Text("$done of $total phases recorded",fontSize=12.sp,color=colors.muted)
                                    }
                                    if(!item.isNull("scheduled_wake_at"))Text("Recorded wake: "+item.optString("scheduled_wake_at"),fontSize=12.sp,color=colors.muted)
                                    Text(item.optString("updated_at"),fontSize=12.sp,color=colors.muted)
                                }else{
                                    val bytes=item.optLong("size",-1)
                                    Text((if(item.optString("direction")=="generated")"Generated" else "Uploaded")+(if(bytes>=0)" · $bytes bytes" else ""),fontSize=13.sp,color=colors.muted)
                                    if(!item.isNull("parent_artifact_id"))Text("Revision · original retained",fontSize=12.sp,color=colors.muted)
                                    if(item.optBoolean("editable_source"))Text("Structured source available",fontSize=12.sp,color=colors.muted)
                                    if(!item.isNull("created_at"))Text(item.optString("created_at"),fontSize=12.sp,color=colors.muted)
                                }
                                TextButton(onClick={dismissAction();actions.select(if(workflows)item.optString("goal_id") else item.toString())},modifier=Modifier.heightIn(min=DragonSizes.touch)){Text(if(workflows)"Details" else "Open file")}
                            }
                        }
                    }
                }
            }
        }
    }
}
