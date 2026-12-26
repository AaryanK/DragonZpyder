import React, { useEffect, useMemo, useState } from "react";
import { HomeTemplate } from "./HomeTemplate.jsx";
import { PersonalTemplate } from "./PersonalTemplate.jsx";
import { AccountTemplate } from "./AccountTemplate.jsx";
import { RuntimeContext, patchWorkspace } from "./runtime.jsx";
import {applyUiPreferences,readUiPreferences} from "./ui-preferences.js";
import "./design-tokens.css";

// Each page's markup is real React JSX. The old standalone HTML templates
// are no longer imported, parsed, or used by the browser.
function HomePage() {
  const [status, setStatus] = useState("checking");
  const [year, setYear] = useState(2026);
  useEffect(() => {
    setYear(new Date().getFullYear());
    const onScroll = () =>
      document.getElementById("topbar")?.classList.toggle("scrolled", window.scrollY > 12);
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    const controller = new AbortController();
    fetch("/api/health", {
      headers: { accept: "application/json" }, credentials: "same-origin",
      cache: "no-store", signal: controller.signal,
    })
      .then(response => {
        if (!response.ok) throw new Error("Runtime unavailable");
        setStatus("online");
      })
      .catch(error => {
        if (error.name !== "AbortError") setStatus("error");
      });
    return () => { controller.abort(); window.removeEventListener("scroll", onScroll); };
  }, []);
  const context = useMemo(() => ({ status, year }), [status, year]);
  return <RuntimeContext.Provider value={context}><HomeTemplate /></RuntimeContext.Provider>;
}

function CompatibilityAdapters({ page }) {
  useEffect(() => {
    applyUiPreferences(readUiPreferences());
    // Start the request service only for the mounted React workspace. Voice
    // and direct-model compatibility adapters retain their existing contracts.
    let disposed=false,stop=null;
    const initialise = async () => {
      if (page === "app") {
        const {startWorkspaceController}=await import("./workspace-controller.js");
        if(disposed)return;
        stop=startWorkspaceController();
        // Optional media adapters must not prevent the native chat controller
        // or each other from starting. Keep the Mesh picker dependent on Mesh.
        const optional=async (load,label)=>{try{if(!disposed)await load();return true;}catch{if(!disposed)console.warn("Optional adapter unavailable:",label);return false;}};
        await optional(()=>import("../../companion.js"),"voice");
        await optional(()=>import("../../dictation.js"),"dictation");
        if(await optional(()=>import("../../mesh.js"),"direct models"))await optional(()=>import("../../mesh-picker.js"),"model picker");
      }
    };
    initialise().catch(() => {if(!disposed)patchWorkspace({authError:"The workspace could not start. Try again.",runtime:{mode:"error",text:"Workspace unavailable"},bootstrapComplete:true});});
    return()=>{disposed=true;stop?.();};
  }, [page]);
  return null;
}

export function Frontend({ page }) {
  if (page === "home") return <HomePage />;
  if (page === "app") return <><PersonalTemplate /><CompatibilityAdapters page="app" /></>;
  if (page === "account") return <><AccountTemplate /><CompatibilityAdapters page="account" /></>;
  throw new Error("Unknown frontend page");
}
