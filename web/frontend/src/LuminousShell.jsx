import React from "react";
import {UiIcon} from "./UiIcon.jsx";

// The production shell owns layout and navigation only. All authorization,
// conversation state and effects remain in the existing workspace adapter.
const primary = [
  ["chat","Chat","chat"],["tasks","Tasks","tasks"],["computer","Computer","computer"],
  ["library","Files","folder"],["connections","Apps","tools"],["memory","Memory","idea"],
  ["projects","Projects","folder"],["activity","Activity","activity"]
];
const secondary = [["approvals","Approvals","shield"],["customize","Customize","sun"]];
export function LuminousShell({enabled,surface,onNavigate,onSearch,approvalCount=0,children}) {
  function entry([page,label,icon]) {
    return <button key={page} type="button" id={page==="memory"?"personal-memory-open":undefined}
      aria-label={page==="memory"?"Personal memory":label} aria-current={surface===page?"page":undefined}
      className={surface===page?"v4-current":undefined} onClick={()=>onNavigate(page)}>
      <UiIcon name={icon}/><span>{label}{page==="approvals"&&approvalCount?" ("+approvalCount+")":""}</span>
    </button>;
  }
  // Stable host element preserves mounted controller DOM across hydration/rollback.
  return <div id="app-shell" className={"app-shell"+(enabled?" dz-luminous-v4":"")+(enabled&&surface!=="chat"?" v4-secondary-active":"")}>
    {enabled&&<>
      <header className="v4-top">
        <a href="/" className="v4-brand"><img src="/brand-icon.png" alt=""/><strong>DragonZpyder</strong></a>
        <button type="button" className="v4-global-search" onClick={onSearch}><UiIcon name="search" size={17}/><span>Search</span><kbd>Ctrl/⌘ K</kbd></button>
      </header>
      <nav className="v4-rail" aria-label="Main navigation">
        {primary.map(entry)}<div className="v4-spacer"/>{secondary.map(entry)}
        <a href="/account" aria-label="Settings"><UiIcon name="settings"/><span>Settings</span></a>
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
export function LuminousWelcome({disabled,onPrompt,capabilities={}}) {
  const actions=quickActions.filter(([icon])=>icon==="computer"?capabilities.computer_enabled===true:icon==="tasks"?capabilities.durable_workflows_enabled===true:icon==="file"?capabilities.artifacts_enabled===true:true);
  if(capabilities.agent_stream_enabled===true&&capabilities.request_ledger_enabled===true)actions.push(["idea","Compare information","Use an editable comparison and recorded sources.","Compare my options using a working table and sources."]);
  return <div className="v4-welcome-content">
    <div className="v4-welcome-eyebrow"><i aria-hidden="true"/> Your AI assistant</div>
    <h1>What can I help you with?</h1>
    <p>Ask a question{capabilities.artifacts_enabled===true?", create a file":""}{capabilities.durable_workflows_enabled===true?", or set a task to run later":""}.</p>
    <div className="v4-quick-grid">
      {actions.map(([icon,title,description,prompt])=><button key={title} type="button" className="v4-quick-card" disabled={disabled} onClick={()=>onPrompt(prompt)}>
        <span className="v4-quick-icon"><UiIcon name={icon}/></span>
        <span className="v4-quick-copy"><strong>{title}</strong><small>{description}</small></span><span aria-hidden="true" className="v4-quick-arrow">↗</span>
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
