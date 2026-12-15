import React from "react";
import {UiIcon} from "./UiIcon.jsx";

// The production shell owns layout and navigation only. All authorization,
// conversation state and effects remain in the existing workspace adapter.
const translations={"es":{"Chat":"Chat","Tasks":"Tareas","Computer":"Computadora","Files":"Archivos","Apps":"Aplicaciones","Memory":"Memoria","Projects":"Proyectos","Activity":"Actividad","Approvals":"Aprobaciones","Customize":"Personalizar","Settings":"Configuración","Search":"Buscar","Main navigation":"Navegación principal","Your AI assistant":"Tu asistente de IA","What can I help you with?":"¿En qué puedo ayudarte?","Ask a question":"Haz una pregunta",", create a file":", crea un archivo",", or set a task to run later":", o programa una tarea","Personal memory":"Memoria personal"},"ar":{"Chat":"محادثة","Tasks":"المهام","Computer":"الحاسوب","Files":"الملفات","Apps":"التطبيقات","Memory":"الذاكرة","Projects":"المشاريع","Activity":"النشاط","Approvals":"الموافقات","Customize":"تخصيص","Settings":"الإعدادات","Search":"بحث","Main navigation":"التنقل الرئيسي","Your AI assistant":"مساعدك الذكي","What can I help you with?":"كيف يمكنني مساعدتك؟","Ask a question":"اطرح سؤالاً",", create a file":"، أنشئ ملفاً",", or set a task to run later":"، أو جدول مهمة","Personal memory":"الذاكرة الشخصية"},"ne":{"Chat":"च्याट","Tasks":"कार्यहरू","Computer":"कम्प्युटर","Files":"फाइलहरू","Apps":"एपहरू","Memory":"स्मृति","Projects":"परियोजनाहरू","Activity":"गतिविधि","Approvals":"स्वीकृतिहरू","Customize":"अनुकूलन","Settings":"सेटिङहरू","Search":"खोज्नुहोस्","Main navigation":"मुख्य नेभिगेसन","Your AI assistant":"तपाईंको एआई सहायक","What can I help you with?":"म तपाईंलाई कसरी मद्दत गर्न सक्छु?","Ask a question":"प्रश्न सोध्नुहोस्",", create a file":", फाइल बनाउनुहोस्",", or set a task to run later":", वा कार्य तय गर्नुहोस्","Personal memory":"व्यक्तिगत स्मृति"},"hi":{"Chat":"चैट","Tasks":"कार्य","Computer":"कंप्यूटर","Files":"फ़ाइलें","Apps":"ऐप्स","Memory":"स्मृति","Projects":"परियोजनाएँ","Activity":"गतिविधि","Approvals":"स्वीकृतियाँ","Customize":"अनुकूलित करें","Settings":"सेटिंग्स","Search":"खोजें","Main navigation":"मुख्य नेविगेशन","Your AI assistant":"आपका एआई सहायक","What can I help you with?":"मैं आपकी कैसे मदद कर सकता हूँ?","Ask a question":"प्रश्न पूछें",", create a file":", फ़ाइल बनाएँ",", or set a task to run later":", या कार्य निर्धारित करें","Personal memory":"व्यक्तिगत स्मृति"}};
const contextualTranslations={"es":{"Research anything":"Investiga cualquier tema","Explore a topic or compare sources.":"Explora un tema o compara fuentes.","Research a topic with me.":"Investiga un tema conmigo.","Plan a task":"Planifica una tarea","Organize work or schedule a follow-up.":"Organiza el trabajo o programa un seguimiento.","Help me plan a task or schedule a follow-up.":"Ayúdame a planificar una tarea o programar un seguimiento.","Use the computer":"Usa la computadora","Analyze data or work with code.":"Analiza datos o trabaja con código.","Help me analyze data using the computer.":"Ayúdame a analizar datos con la computadora.","Create something":"Crea algo","Draft a document or make a file.":"Redacta un documento o crea un archivo.","Help me create a document or file.":"Ayúdame a crear un documento o archivo.","Compare information":"Compara información","Use an editable comparison and recorded sources.":"Usa una comparación editable y fuentes registradas.","Compare my options using a working table and sources.":"Compara mis opciones con una tabla de trabajo y fuentes.","Assistant panel":"Panel del asistente","Panel view":"Vista del panel","Assistant":"Asistente","Context":"Contexto","Execution":"Ejecución","Close assistant panel":"Cerrar panel del asistente","Tools and workspaces":"Herramientas y espacios de trabajo","Available":"Disponible","Computer tools are available for authorized tasks in chat.":"Las herramientas informáticas están disponibles para tareas autorizadas en el chat.","Computer availability has not been confirmed for this session.":"No se ha confirmado la disponibilidad de la computadora para esta sesión.","Work with files":"Trabaja con archivos","Use apps":"Usa aplicaciones","View tasks and activity":"Ver tareas y actividad","Current conversation":"Conversación actual","Files attached to draft":"Archivos adjuntos al borrador","Return to chat":"Volver al chat","Memory and approvals":"Memoria y aprobaciones","Review approvals":"Revisar aprobaciones","Recent activity":"Actividad reciente","Active requests":"Solicitudes activas","View activity":"Ver actividad","last read":"última lectura"},"ar":{"Research anything":"ابحث في أي موضوع","Explore a topic or compare sources.":"استكشف موضوعًا أو قارن المصادر.","Research a topic with me.":"ابحث معي في موضوع.","Plan a task":"خطط لمهمة","Organize work or schedule a follow-up.":"نظم العمل أو حدد موعد متابعة.","Help me plan a task or schedule a follow-up.":"ساعدني في تخطيط مهمة أو تحديد موعد متابعة.","Use the computer":"استخدم الحاسوب","Analyze data or work with code.":"حلل البيانات أو اعمل على الشفرة.","Help me analyze data using the computer.":"ساعدني في تحليل البيانات باستخدام الحاسوب.","Create something":"أنشئ شيئًا","Draft a document or make a file.":"اكتب مسودة مستند أو أنشئ ملفًا.","Help me create a document or file.":"ساعدني في إنشاء مستند أو ملف.","Compare information":"قارن المعلومات","Use an editable comparison and recorded sources.":"استخدم مقارنة قابلة للتحرير ومصادر مسجلة.","Compare my options using a working table and sources.":"قارن خياراتي باستخدام جدول عمل ومصادر.","Assistant panel":"لوحة المساعد","Panel view":"عرض اللوحة","Assistant":"المساعد","Context":"السياق","Execution":"التنفيذ","Close assistant panel":"إغلاق لوحة المساعد","Tools and workspaces":"الأدوات ومساحات العمل","Available":"متاح","Computer tools are available for authorized tasks in chat.":"أدوات الحاسوب متاحة للمهام المصرح بها في المحادثة.","Computer availability has not been confirmed for this session.":"لم يتم تأكيد توفر الحاسوب لهذه الجلسة.","Work with files":"اعمل مع الملفات","Use apps":"استخدم التطبيقات","View tasks and activity":"عرض المهام والنشاط","Current conversation":"المحادثة الحالية","Files attached to draft":"الملفات المرفقة بالمسودة","Return to chat":"العودة إلى المحادثة","Memory and approvals":"الذاكرة والموافقات","Review approvals":"مراجعة الموافقات","Recent activity":"النشاط الأخير","Active requests":"الطلبات النشطة","View activity":"عرض النشاط","last read":"آخر قراءة"},"ne":{"Research anything":"कुनै पनि विषयमा अनुसन्धान गर्नुहोस्","Explore a topic or compare sources.":"विषय खोज्नुहोस् वा स्रोतहरू तुलना गर्नुहोस्।","Research a topic with me.":"मसँग एउटा विषयमा अनुसन्धान गर्नुहोस्।","Plan a task":"कार्यको योजना बनाउनुहोस्","Organize work or schedule a follow-up.":"काम व्यवस्थित गर्नुहोस् वा फलोअप तय गर्नुहोस्।","Help me plan a task or schedule a follow-up.":"कार्यको योजना बनाउन वा फलोअप तय गर्न मलाई मद्दत गर्नुहोस्।","Use the computer":"कम्प्युटर प्रयोग गर्नुहोस्","Analyze data or work with code.":"डेटा विश्लेषण गर्नुहोस् वा कोडमा काम गर्नुहोस्।","Help me analyze data using the computer.":"कम्प्युटरबाट डेटा विश्लेषण गर्न मलाई मद्दत गर्नुहोस्।","Create something":"केही सिर्जना गर्नुहोस्","Draft a document or make a file.":"कागजातको मस्यौदा वा फाइल बनाउनुहोस्।","Help me create a document or file.":"कागजात वा फाइल बनाउन मलाई मद्दत गर्नुहोस्।","Compare information":"जानकारी तुलना गर्नुहोस्","Use an editable comparison and recorded sources.":"सम्पादन गर्न मिल्ने तुलना र रेकर्ड गरिएका स्रोतहरू प्रयोग गर्नुहोस्।","Compare my options using a working table and sources.":"कार्य तालिका र स्रोतहरू प्रयोग गरी मेरा विकल्पहरू तुलना गर्नुहोस्।","Assistant panel":"सहायक प्यानल","Panel view":"प्यानल दृश्य","Assistant":"सहायक","Context":"सन्दर्भ","Execution":"कार्यान्वयन","Close assistant panel":"सहायक प्यानल बन्द गर्नुहोस्","Tools and workspaces":"उपकरण र कार्यक्षेत्र","Available":"उपलब्ध","Computer tools are available for authorized tasks in chat.":"च्याटमा अधिकृत कार्यका लागि कम्प्युटर उपकरण उपलब्ध छन्।","Computer availability has not been confirmed for this session.":"यो सत्रमा कम्प्युटर उपलब्धता पुष्टि भएको छैन।","Work with files":"फाइलहरूसँग काम गर्नुहोस्","Use apps":"एपहरू प्रयोग गर्नुहोस्","View tasks and activity":"कार्य र गतिविधि हेर्नुहोस्","Current conversation":"हालको संवाद","Files attached to draft":"मस्यौदामा संलग्न फाइलहरू","Return to chat":"च्याटमा फर्कनुहोस्","Memory and approvals":"स्मृति र स्वीकृतिहरू","Review approvals":"स्वीकृतिहरू समीक्षा गर्नुहोस्","Recent activity":"हालको गतिविधि","Active requests":"सक्रिय अनुरोधहरू","View activity":"गतिविधि हेर्नुहोस्","last read":"अन्तिम पढाइ"},"hi":{"Research anything":"किसी भी विषय पर शोध करें","Explore a topic or compare sources.":"किसी विषय को समझें या स्रोतों की तुलना करें।","Research a topic with me.":"मेरे साथ किसी विषय पर शोध करें।","Plan a task":"कार्य की योजना बनाएँ","Organize work or schedule a follow-up.":"काम व्यवस्थित करें या फ़ॉलो-अप तय करें।","Help me plan a task or schedule a follow-up.":"कार्य की योजना बनाने या फ़ॉलो-अप तय करने में मेरी मदद करें।","Use the computer":"कंप्यूटर का उपयोग करें","Analyze data or work with code.":"डेटा का विश्लेषण करें या कोड पर काम करें।","Help me analyze data using the computer.":"कंप्यूटर से डेटा का विश्लेषण करने में मेरी मदद करें।","Create something":"कुछ बनाएँ","Draft a document or make a file.":"दस्तावेज़ का मसौदा या फ़ाइल बनाएँ।","Help me create a document or file.":"दस्तावेज़ या फ़ाइल बनाने में मेरी मदद करें।","Compare information":"जानकारी की तुलना करें","Use an editable comparison and recorded sources.":"संपादन योग्य तुलना और दर्ज स्रोतों का उपयोग करें।","Compare my options using a working table and sources.":"कार्य तालिका और स्रोतों से मेरे विकल्पों की तुलना करें।","Assistant panel":"सहायक पैनल","Panel view":"पैनल दृश्य","Assistant":"सहायक","Context":"संदर्भ","Execution":"निष्पादन","Close assistant panel":"सहायक पैनल बंद करें","Tools and workspaces":"उपकरण और कार्यक्षेत्र","Available":"उपलब्ध","Computer tools are available for authorized tasks in chat.":"चैट में अधिकृत कार्यों के लिए कंप्यूटर उपकरण उपलब्ध हैं।","Computer availability has not been confirmed for this session.":"इस सत्र के लिए कंप्यूटर की उपलब्धता की पुष्टि नहीं हुई है।","Work with files":"फ़ाइलों के साथ काम करें","Use apps":"ऐप्स का उपयोग करें","View tasks and activity":"कार्य और गतिविधि देखें","Current conversation":"वर्तमान बातचीत","Files attached to draft":"मसौदे से जुड़ी फ़ाइलें","Return to chat":"चैट में लौटें","Memory and approvals":"स्मृति और अनुमोदन","Review approvals":"अनुमोदनों की समीक्षा करें","Recent activity":"हाल की गतिविधि","Active requests":"सक्रिय अनुरोध","View activity":"गतिविधि देखें","last read":"अंतिम पठन"}};
export const shellText=(locale,key)=>translations[locale]?.[key]||contextualTranslations[locale]?.[key]||key;
const primary = [
  ["chat","Chat","chat"],["tasks","Tasks","tasks"],["computer","Computer","computer"],
  ["library","Files","folder"],["connections","Apps","tools"],["memory","Memory","idea"],
  ["projects","Projects","folder"],["activity","Activity","activity"]
];
const secondary = [["approvals","Approvals","shield"],["customize","Customize","sun"]];
export function LuminousShell({enabled,surface,onNavigate,onSearch,approvalCount=0,children,locale="en"}) {
  function entry([page,label,icon]) {
    return <button key={page} type="button" id={page==="memory"?"personal-memory-open":undefined}
      aria-label={shellText(locale,page==="memory"?"Personal memory":label)} aria-current={surface===page?"page":undefined}
      className={surface===page?"v4-current":undefined} onClick={()=>onNavigate(page)}>
      <UiIcon name={icon}/><span>{shellText(locale,label)}{page==="approvals"&&approvalCount?" ("+approvalCount+")":""}</span>
    </button>;
  }
  // Stable host element preserves mounted controller DOM across hydration/rollback.
  return <div id="app-shell" className={"app-shell"+(enabled?" dz-luminous-v4":"")+(enabled&&surface!=="chat"?" v4-secondary-active":"")}>
    {enabled&&<>
      <header className="v4-top">
        <a href="/" className="v4-brand"><img src="/brand-icon.png" alt=""/><strong>DragonZpyder</strong></a>
        <button type="button" className="v4-global-search" onClick={onSearch}><UiIcon name="search" size={17}/><span>{shellText(locale,"Search")}</span><kbd>Ctrl/⌘ K</kbd></button>
      </header>
      <nav className="v4-rail" lang={locale} dir={locale==="ar"?"rtl":"ltr"} aria-label={shellText(locale,"Main navigation")}>
        {primary.map(entry)}<div className="v4-spacer"/>{secondary.map(entry)}
        <a href="/account" aria-label={shellText(locale,"Settings")}><UiIcon name="settings"/><span>{shellText(locale,"Settings")}</span></a>
      </nav>
    </>}
    {children}
  </div>;
}

const quickActions=[
  ["idea","Research anything","Explore a topic or compare sources.","Research a topic with me."],
  ["tasks","Plan a task","Organize work or schedule a follow-up.","Help me plan a task or schedule a follow-up."],
  ["computer","Use the computer","Analyze data or work with code.","Help me analyze data using the computer."],
  ["file","Create something","Draft a document or make a file.","Help me create a document or file."]
];
// These actions only populate the existing governed chat prompt pathway.
// They do not claim availability or dispatch tools directly.
export function LuminousWelcome({disabled,onPrompt,capabilities={},locale="en"}) {
  const actions=quickActions.filter(([icon])=>icon==="computer"?capabilities.computer_enabled===true:icon==="tasks"?capabilities.durable_workflows_enabled===true:icon==="file"?capabilities.artifacts_enabled===true:true);
  if(capabilities.agent_stream_enabled===true&&capabilities.request_ledger_enabled===true)actions.push(["idea","Compare information","Use an editable comparison and recorded sources.","Compare my options using a working table and sources."]);
  return <div className="v4-welcome-content" lang={locale} dir={locale==="ar"?"rtl":"ltr"}>
    <div className="v4-welcome-eyebrow"><i aria-hidden="true"/> {shellText(locale,"Your AI assistant")}</div>
    <h1>{shellText(locale,"What can I help you with?")}</h1>
    <p>{shellText(locale,"Ask a question")}{capabilities.artifacts_enabled===true?shellText(locale,", create a file"):""}{capabilities.durable_workflows_enabled===true?shellText(locale,", or set a task to run later"):""}.</p>
    <div className="v4-quick-grid">
      {actions.map(([icon,title,description,prompt])=><button key={title} type="button" className="v4-quick-card" disabled={disabled} onClick={()=>onPrompt(shellText(locale,prompt))}>
        <span className="v4-quick-icon"><UiIcon name={icon}/></span>
        <span className="v4-quick-copy"><strong>{shellText(locale,title)}</strong><small>{shellText(locale,description)}</small></span><span aria-hidden="true" className="v4-quick-arrow">↗</span>
      </button>)}
    </div>
  </div>;
}


/** Prototype-inspired right pane. Only live controller facts and existing
 * navigation callbacks enter this component; no demo memory or task records. */
export function LuminousContextPanel({runtime,computerAvailable,authenticated,chatTitle,draftFiles,activeRuns,approvalCount,execution,onNavigate,onClose,onFocusChat,locale="en"}) {
  const [tab,setTab]=React.useState("assistant");
  const t=key=>shellText(locale,key);
  function link(page,icon,label,detail){
    return <button key={page} type="button" className="v4-context-link" onClick={()=>onNavigate(page)}>
      <UiIcon name={icon} size={17}/><span>{t(label)}</span>{detail&&<small>{detail}</small>}<span aria-hidden="true">›</span>
    </button>;
  }
  return <aside id="v4-context" className="v4-context" lang={locale} dir={locale==="ar"?"rtl":"ltr"} aria-label={t("Assistant panel")}>
    <div className="v4-context-heading">
      <div className="v4-context-tabs" role="group" aria-label={t("Panel view")}>
        <button type="button" aria-pressed={tab==="assistant"} onClick={()=>setTab("assistant")}>{t("Assistant")}</button>
        <button type="button" aria-pressed={tab==="context"} onClick={()=>setTab("context")}>{t("Context")}</button>
        <button type="button" aria-pressed={tab==="execution"} onClick={()=>setTab("execution")}>{t("Execution")}</button>
      </div>
      <button type="button" aria-label={t("Close assistant panel")} onClick={onClose}><UiIcon name="close" size={17}/></button>
    </div>
    {tab==="assistant"?<>
      <div className="v4-context-intro"><img src="/brand-icon.png" alt=""/><div><strong>DragonZpyder</strong><small>{t("Your AI assistant")}</small><p lang="en" dir="auto" role="status">{runtime}</p></div></div>
      <section className="v4-context-section"><h3>{t("Tools and workspaces")}</h3>
        {link("computer","computer","Use the computer",computerAvailable?t("Available"):null)}
        <p>{t(computerAvailable?"Computer tools are available for authorized tasks in chat.":"Computer availability has not been confirmed for this session.")}</p>
        {link("library","file","Work with files")}
        {link("connections","tools","Use apps")}
        {link("tasks","tasks","View tasks and activity")}
      </section>
    </>:tab==="execution"?execution:<section className="v4-context-section">
      <h3>{t("Current conversation")}</h3><p className="v4-context-title" dir="auto">{chatTitle}</p>
      <div className="v4-context-fact"><span>{t("Files attached to draft")}</span><strong>{draftFiles}</strong></div>
      <button type="button" className="v4-context-link" onClick={onFocusChat}><UiIcon name="chat" size={17}/><span>{t("Return to chat")}</span><span aria-hidden="true">›</span></button>
    </section>}
    {authenticated&&<section className="v4-context-section"><h3>{t("Memory and approvals")}</h3>
      {link("memory","idea","Personal memory")}
      {link("approvals","shield","Review approvals",approvalCount==null?null:String(approvalCount)+" "+t("last read"))}
    </section>}
    <section className="v4-context-section"><h3>{t("Recent activity")}</h3>
      <div className="v4-context-fact"><span>{t("Active requests")}</span><strong>{activeRuns}</strong></div>
      {link("activity","activity","View activity")}
    </section>
  </aside>;
}
