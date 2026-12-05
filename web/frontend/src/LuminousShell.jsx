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
export function LuminousWelcome({disabled,onPrompt}) {
  return <div className="v4-welcome-content">
    <div className="v4-welcome-eyebrow"><i aria-hidden="true"/> Your AI assistant</div>
    <h1>What can I help you with?</h1>
    <p>Ask a question, create something, or set a task to run later.</p>
    <div className="v4-quick-grid">
      {quickActions.map(([icon,title,description,prompt])=><button key={title} type="button" className="v4-quick-card" disabled={disabled} onClick={()=>onPrompt(prompt)}>
        <span className="v4-quick-icon"><UiIcon name={icon}/></span>
        <span className="v4-quick-copy"><strong>{title}</strong><small>{description}</small></span><span aria-hidden="true" className="v4-quick-arrow">↗</span>
      </button>)}
    </div>
  </div>;
}
