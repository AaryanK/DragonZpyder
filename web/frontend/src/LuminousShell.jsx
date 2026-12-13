import React from "react";
import {UiIcon} from "./UiIcon.jsx";

// The production shell owns layout and navigation only. All authorization,
// conversation state and effects remain in the existing workspace adapter.
const translations={"es":{"Chat":"Chat","Tasks":"Tareas","Computer":"Computadora","Files":"Archivos","Apps":"Aplicaciones","Memory":"Memoria","Projects":"Proyectos","Activity":"Actividad","Approvals":"Aprobaciones","Customize":"Personalizar","Settings":"Configuración","Search":"Buscar","Main navigation":"Navegación principal","Your AI assistant":"Tu asistente de IA","What can I help you with?":"¿En qué puedo ayudarte?","Ask a question":"Haz una pregunta",", create a file":", crea un archivo",", or set a task to run later":", o programa una tarea","Personal memory":"Memoria personal"},"ar":{"Chat":"محادثة","Tasks":"المهام","Computer":"الحاسوب","Files":"الملفات","Apps":"التطبيقات","Memory":"الذاكرة","Projects":"المشاريع","Activity":"النشاط","Approvals":"الموافقات","Customize":"تخصيص","Settings":"الإعدادات","Search":"بحث","Main navigation":"التنقل الرئيسي","Your AI assistant":"مساعدك الذكي","What can I help you with?":"كيف يمكنني مساعدتك؟","Ask a question":"اطرح سؤالاً",", create a file":"، أنشئ ملفاً",", or set a task to run later":"، أو جدول مهمة","Personal memory":"الذاكرة الشخصية"},"ne":{"Chat":"च्याट","Tasks":"कार्यहरू","Computer":"कम्प्युटर","Files":"फाइलहरू","Apps":"एपहरू","Memory":"स्मृति","Projects":"परियोजनाहरू","Activity":"गतिविधि","Approvals":"स्वीकृतिहरू","Customize":"अनुकूलन","Settings":"सेटिङहरू","Search":"खोज्नुहोस्","Main navigation":"मुख्य नेभिगेसन","Your AI assistant":"तपाईंको एआई सहायक","What can I help you with?":"म तपाईंलाई कसरी मद्दत गर्न सक्छु?","Ask a question":"प्रश्न सोध्नुहोस्",", create a file":", फाइल बनाउनुहोस्",", or set a task to run later":", वा कार्य तय गर्नुहोस्","Personal memory":"व्यक्तिगत स्मृति"},"hi":{"Chat":"चैट","Tasks":"कार्य","Computer":"कंप्यूटर","Files":"फ़ाइलें","Apps":"ऐप्स","Memory":"स्मृति","Projects":"परियोजनाएँ","Activity":"गतिविधि","Approvals":"स्वीकृतियाँ","Customize":"अनुकूलित करें","Settings":"सेटिंग्स","Search":"खोजें","Main navigation":"मुख्य नेविगेशन","Your AI assistant":"आपका एआई सहायक","What can I help you with?":"मैं आपकी कैसे मदद कर सकता हूँ?","Ask a question":"प्रश्न पूछें",", create a file":", फ़ाइल बनाएँ",", or set a task to run later":", या कार्य निर्धारित करें","Personal memory":"व्यक्तिगत स्मृति"}};
export const shellText=(locale,key)=>translations[locale]?.[key]||key;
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
      {actions.map(([icon,title,description,prompt])=><button key={title} type="button" className="v4-quick-card" disabled={disabled} onClick={()=>onPrompt(prompt)}>
        <span className="v4-quick-icon"><UiIcon name={icon}/></span>
        <span className="v4-quick-copy" lang="en" dir="ltr"><strong>{title}</strong><small>{description}</small></span><span aria-hidden="true" className="v4-quick-arrow">↗</span>
      </button>)}
    </div>
  </div>;
}


/** Prototype-inspired right pane. Only live controller facts and existing
 * navigation callbacks enter this component; no demo memory or task records. */
export function LuminousContextPanel({runtime,computerAvailable,authenticated,chatTitle,draftFiles,activeRuns,approvalCount,execution,onNavigate,onClose,onFocusChat}) {
  const [tab,setTab]=React.useState("assistant");
  function link(page,icon,label,detail){
    return <button key={page} type="button" className="v4-context-link" onClick={()=>onNavigate(page)}>
      <UiIcon name={icon} size={17}/><span>{label}</span>{detail&&<small>{detail}</small>}<span aria-hidden="true">›</span>
    </button>;
  }
  return <aside id="v4-context" className="v4-context" aria-label="Assistant panel">
    <div className="v4-context-heading">
      <div className="v4-context-tabs" role="group" aria-label="Panel view">
        <button type="button" aria-pressed={tab==="assistant"} onClick={()=>setTab("assistant")}>Assistant</button>
        <button type="button" aria-pressed={tab==="context"} onClick={()=>setTab("context")}>Context</button>
        <button type="button" aria-pressed={tab==="execution"} onClick={()=>setTab("execution")}>Execution</button>
      </div>
      <button type="button" aria-label="Close assistant panel" onClick={onClose}><UiIcon name="close" size={17}/></button>
    </div>
    {tab==="assistant"?<>
      <div className="v4-context-intro"><img src="/brand-icon.png" alt=""/><div><strong>DragonZpyder</strong><small>Your AI assistant</small><p role="status">{runtime}</p></div></div>
      <section className="v4-context-section"><h3>Tools and workspaces</h3>
        {link("computer","computer","Use the computer",computerAvailable?"Available":null)}
        <p>{computerAvailable?"Computer tools are available for authorized tasks in chat.":"Computer availability has not been confirmed for this session."}</p>
        {link("library","file","Work with files")}
        {link("connections","tools","Use apps")}
        {link("tasks","tasks","View tasks and activity")}
      </section>
    </>:tab==="execution"?execution:<section className="v4-context-section">
      <h3>Current conversation</h3><p className="v4-context-title">{chatTitle}</p>
      <div className="v4-context-fact"><span>Files attached to draft</span><strong>{draftFiles}</strong></div>
      <button type="button" className="v4-context-link" onClick={onFocusChat}><UiIcon name="chat" size={17}/><span>Return to chat</span><span aria-hidden="true">›</span></button>
    </section>}
    {authenticated&&<section className="v4-context-section"><h3>Memory and approvals</h3>
      {link("memory","idea","Personal memory")}
      {link("approvals","shield","Review approvals",approvalCount==null?null:String(approvalCount)+" last read")}
    </section>}
    <section className="v4-context-section"><h3>Recent activity</h3>
      <div className="v4-context-fact"><span>Active requests</span><strong>{activeRuns}</strong></div>
      {link("activity","activity","View activity")}
    </section>
  </aside>;
}
