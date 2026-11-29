import { renderMarkdown } from "./frontend/src/markdown.js";
const state = {
  session: null,
  firstParty: false,
  routingResolved: false,
  selectedMcpConnections: [],
  nativeCapabilities: {},
  agentFiles: [],
  conversationId: null,
  archiveSelected: false,
  selectionVersion: 0,
  conversations: [],
  historyState: "loading",
  approvals: [],
  sending: false,
  lastRequestId: null,
};

class ApiError extends Error {
  constructor(message, { status = 0, code = "REQUEST_FAILED", retryable = false, details = {} } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryable = retryable;
    this.details = details || {};
  }
}

const $ = (id) => document.getElementById(id);
const authModal = $("auth-modal");
const loginError = $("login-error");
const conversationList = $("conversation-list");
const emptyState = $("empty-state");
const messages = $("messages");
const chatMain = $("chat-main");
const composer = $("composer");
const composerWrap = document.querySelector(".composer-wrap");
const messageInput = $("message-input");
const sendButton = $("send-button");
const computerConsent = $("native-computer-consent");
const mediaConsent=$("native-media-consent"),durableConsent=$("native-durable-consent");
function syncToolMenu(){
  const menu=$("dz-tools-menu");if(!menu)return;
  const items=[computerConsent,mediaConsent,durableConsent].filter(x=>x&&!x.closest("label").hidden);
  menu.hidden=!state.firstParty||!state.session||state.archiveSelected||!items.length;
  const n=items.filter(x=>x.checked).length;
  $("dz-tools-label").textContent=n?"Tools · "+n:"Tools";
  if(menu.hidden)menu.open=false;
}
function clearCapabilityConsent(){for(const item of [computerConsent,mediaConsent,durableConsent])if(item)item.checked=false;const menu=$("dz-tools-menu");if(menu)menu.open=false;syncToolMenu();}
const statusDot = $("status-dot");
const statusText = $("status-text");
const approvalCount = $("approval-count");
const approvalsDrawer = $("approvals-drawer");
const approvalList = $("approval-list");
const profileMenu = $("profile-menu");
const sessionLabel = $("session-label");
const profileInitial = $("profile-initial");
const profileAvatar = $("profile-avatar");
const sidebar = $("sidebar");
const toast = $("toast");

const workspaceThemeToggle = $("workspace-theme-toggle");
function applyWorkspaceTheme(theme, { persist = true } = {}) {
  const mode = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.workspaceTheme = mode;
  workspaceThemeToggle.setAttribute("aria-label", mode === "light" ? "Switch to dark appearance" : "Switch to light appearance");
  workspaceThemeToggle.setAttribute("aria-pressed", String(mode === "dark"));
  workspaceThemeToggle.title = mode === "light" ? "Dark mode" : "Light mode";
  // Vector glyphs follow the root theme attribute.
  if (persist) {
    try { localStorage.setItem("dragonzpyder:workspace-theme", mode); } catch {}
  }
}
try {
  applyWorkspaceTheme(localStorage.getItem("dragonzpyder:workspace-theme") || "light", { persist: false });
} catch { applyWorkspaceTheme("light", { persist: false }); }
workspaceThemeToggle.addEventListener("click", () => {
  applyWorkspaceTheme(document.documentElement.dataset.workspaceTheme === "light" ? "dark" : "light");
});


function getCookie(name) {
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const value = part.trim();
    if (value.startsWith(prefix)) return decodeURIComponent(value.slice(prefix.length));
  }
  return null;
}

function sessionCsrf() {
  return state.firstParty
    ? getCookie("__Host-dz_csrf")
    : (getCookie("__Host-operly_csrf") || getCookie("operly_csrf") || null);
}

function errorDetail(payload, status) {
  const detail = payload && typeof payload === "object" ? payload.detail : null;
  if (detail && typeof detail === "object") {
    return new ApiError(String(detail.message || detail.code || `Request failed (${status})`), {
      status,
      code: String(detail.code || `HTTP_${status}`),
      retryable: Boolean(detail.retryable),
      details: detail.details && typeof detail.details === "object" ? detail.details : {},
    });
  }
  return new ApiError(
    typeof detail === "string" ? detail : `Request failed (${status})`,
    { status, code: `HTTP_${status}`, retryable: status >= 500 },
  );
}

async function api(path, { method = "GET", body = undefined, csrf = true, csrfToken = null } = {}) {
  const upper = method.toUpperCase();
  const headers = { Accept: "application/json" };
  let requestBody;
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    requestBody = JSON.stringify(body);
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(upper) && csrf) {
    const token = csrfToken || sessionCsrf();
    if (!token) throw new ApiError("Secure session token is missing. Sign in again.", { code: "CSRF_TOKEN_MISSING", status: 401 });
    // The native identity issuer uses its own anti-CSRF header. Never mix
    // the legacy Operly CSRF header with first-party DragonZpyder sessions.
    headers[state.firstParty && path.startsWith("/dz/")
      ? "X-DZ-CSRF" : "X-CSRF-Token"] = token;
  }

  let response;
  try {
    response = await fetch(path, {
      method: upper,
      headers,
      body: requestBody,
      credentials: "same-origin",
      redirect: "error",
    });
  } catch (error) {
    throw new ApiError(`Could not reach DragonZpyder: ${error.message}`, { code: "NETWORK_ERROR", retryable: true });
  }

  const text = await response.text();
  let payload = {};
  if (text) {
    try { payload = JSON.parse(text); }
    catch { payload = { detail: text }; }
  }
  if (!response.ok) throw errorDetail(payload, response.status);
  return payload;
}

function setRuntimeStatus(mode, text) {
  statusDot.classList.remove("online", "error");
  if (mode) statusDot.classList.add(mode);
  statusText.textContent = text;
}

function showToast(message, timeout = 4200) {
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => { toast.hidden = true; }, timeout);
}

// Credentials belong to the account page. Failed probes do not justify legacy fallback.
function showAuth(error = "") {
  profileMenu.hidden = true;
  if (!error && state.routingResolved) {
    window.location.replace("/login");
    return;
  }
  authModal.hidden = false;
  loginError.textContent = error || "Unable to check your session. Please retry.";
  loginError.hidden = false;
  $("dragonzpyder-central-signin-modal").href = "/login";
  $("retry-session").focus();
}
function hideAuth() {
  authModal.hidden = true;
  loginError.hidden = true;
}
function initials(value) {
  const parts = String(value || "").trim().split(/\s+/).filter(Boolean);
  return parts.length ? parts.slice(0, 2).map(part => Array.from(part)[0]).join("").toUpperCase() : "?";
}

function setSession(session) {
  state.session = session;
  // Clear any previous account image before requesting the current owner\x27s.
  profileAvatar.onload = null; profileAvatar.onerror = null;
  profileAvatar.hidden = true; profileAvatar.removeAttribute("src");
  profileInitial.hidden = false;
  if (session?.avatarAvailable === true) {
    profileAvatar.onload = () => { if (state.session === session) { profileAvatar.hidden=false; profileInitial.hidden=true; } };
    profileAvatar.onerror = () => { if (state.session === session) { profileAvatar.hidden=true; profileInitial.hidden=false; } };
    profileAvatar.src = "/dz/identity/v1/avatar";
  }
  if (!session) {
    state.agentFiles=[]; renderAgentFiles();
    clearCapabilityConsent();
    clearTrackedExecution();
    sessionLabel.textContent = "Personal session";
    profileInitial.textContent = "?";
    $("dz-runtime-notice").hidden = true;
    setArchiveMode(state.archiveSelected);
    return;
  }
  sessionLabel.textContent = session.displayName || "Personal account";
  profileInitial.textContent = initials(session.displayName);
  $("dz-runtime-notice").hidden = session.nativeChatEnabled !== false;
  setArchiveMode(state.archiveSelected);
}

async function ensurePersonalSession() {
  if (state.firstParty) {
    const result = await api("/dz/v2/personal/session", { csrf: false });
    const session = { device: "DragonZpyder", scope: "personal", nativeChatEnabled: result.native_chat_enabled !== false, voiceEnabled: result.voice_enabled === true || result.voice_agent_enabled === true, voiceAgentEnabled: result.voice_agent_enabled === true };
    setSession(session);
    // Optional identity presentation data; never use it to grant authority.
    void api("/dz/identity/v1/me", { csrf: false }).then(profile => {
      if (state.session !== session) return;
      session.displayName = typeof profile.display_name === "string" ? profile.display_name : "";
      session.avatarAvailable = profile.avatar_available === true;
      setSession(session);
    }).catch(() => {});
    return session;
  }
  const rows = await api("/api/auth/sessions", { csrf: false });
  if (!Array.isArray(rows)) throw new ApiError("Operly returned an invalid session response.", { code: "INVALID_SESSION_RESPONSE" });
  let current = rows.find((row) => row && row.current);
  if (!current) throw new ApiError("No active session.", { code: "SESSION_INVALID", status: 401 });

  if (current.scope !== "personal") {
    await api("/api/auth/personal-scope", { method: "POST", body: {} });
    const refreshed = await api("/api/auth/sessions", { csrf: false });
    current = Array.isArray(refreshed) ? refreshed.find((row) => row && row.current) : null;
  }
  if (!current || current.scope !== "personal") {
    throw new ApiError("DragonZpyder could not establish Personal-only authority.", { code: "PERSONAL_SCOPE_REQUIRED" });
  }
  setSession(current);
  return current;
}

async function bootstrapAuth() {
  setRuntimeStatus(null, "Checking personal runtime…");
  try {
    // This flag comes from our own Web service. If native cutover is on,
    // never fall back to Operly when the DragonZpyder API is unavailable.
    const routing = await api("/dz/status", { csrf: false });
    state.firstParty = routing.web_cutover_enabled === true || routing.native_session_present === true;
    state.routingResolved = true;
    // Optional capabilities must never prevent the existing native text login.
    // A failed capability lookup leaves every new capability disabled.
    state.nativeCapabilities = {};
    if(state.firstParty){
      try{state.nativeCapabilities=await api("/dz/v2/personal/status",{csrf:false});}catch{}
    }
    renderHarnessTests();
    window.dragonzpyderNativeMode = state.firstParty;
    window.dispatchEvent(new CustomEvent("dragonzpyder:runtime-mode", { detail: { firstParty: state.firstParty } }));
    if (state.firstParty) {
      // Mesh remains legacy-only; voice is independently capability-gated
      // by the authenticated first-party session below.
      const mesh = $("mesh-switch");
      if (mesh) mesh.hidden = true;
      const voice = $("companion-open");
      if (voice) voice.hidden = state.nativeCapabilities.voice_agent_enabled!==true && state.nativeCapabilities.modular_voice_enabled!==true && state.nativeCapabilities.openrouter_voice_enabled!==true;
    }
    await ensurePersonalSession();
    renderHarnessTests();
    hideAuth();
    if (state.firstParty && state.session.nativeChatEnabled === false) {
      setRuntimeStatus("error", "Signed in · Agent runtime not enabled");
      state.historyState = "unavailable";
      renderConversations();
      return;
    }
    setRuntimeStatus("online", "Personal runtime connected");
    await Promise.all([loadConversations({ restoreLatest: true }), refreshApprovals()]);
    if(state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true)void restoreTrackedExecution();
    if(state.firstParty&&(state.nativeCapabilities.goal_management_enabled===true||state.nativeCapabilities.durable_workflows_enabled===true))startWorkflowWatch();
  } catch (error) {
    setSession(null);
    if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
      setRuntimeStatus(null, "Sign in required");
      showAuth();
      return;
    }
    setRuntimeStatus("error", "Runtime unavailable");
    showAuth(error.message || "DragonZpyder runtime is unavailable.");
  }
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function showMessages() {
  emptyState.hidden = true;
  emptyState.style.setProperty("display", "none", "important");
  messages.classList.add("active");
}

function showEmptyState() {
  followingLatest = true;
  if (jumpLatest) jumpLatest.hidden = true;
  emptyState.hidden = false;
  emptyState.style.removeProperty("display");
  messages.classList.remove("active");
  messages.replaceChildren();
}

function renderMessageContent(element, content, role = "assistant") {
  const source = String(content || "").replace(/\r\n?/g, "\n")
    .replace(/^\s*(?:\*\*Operly:\*\*|\*\*Operly\*\*:|Operly:)\s*/i, "");
  if (role === "user") {
    element.textContent = source;
    return;
  }
  renderMarkdown(element, source);
}

function messageNode(role, content, { pending = false, error = false, meta = "", approvalId = null } = {}) {
  const wrap = document.createElement("article");
  wrap.className = `message ${role === "user" ? "user" : "assistant"}`;
  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.textContent = role === "user" ? "You" : "✳";
  const body = document.createElement("div");
  body.className = "message-body";
  const label = document.createElement("div");
  label.className = "message-role";
  label.textContent = role === "user" ? "You" : "DragonZpyder";
  const value = document.createElement("div");
  value.className = `message-content${error ? " error" : ""}`;
  if (pending) {
    value.innerHTML = '<span class="thinking"><i></i><i></i><i></i></span>';
  }
  // Markdown rendering requires an element attached to the live document.
  // The caller renders saved messages after appending their DOM nodes.
  body.append(label, value);
  if (role !== "user" && !pending) {
    // The message content, not an assistant's claims, is what gets copied.
    // Keep this action independent of any agent execution or retry semantics.
    const actions = document.createElement("div");
    actions.className = "dz-message-actions";
    const copy = document.createElement("button");
    copy.type = "button";
    copy.className = "dz-message-copy";
    copy.setAttribute("aria-label", "Copy assistant response");
    copy.title = "Copy response";
    copy.textContent = "Copy";
    copy.addEventListener("click", async () => {
      const content = value.innerText || value.textContent || "";
      try {
        await navigator.clipboard.writeText(content);
        copy.textContent = "Copied";
        setTimeout(() => { if (copy.isConnected) copy.textContent = "Copy"; }, 1800);
      } catch {
        copy.textContent = "Copy unavailable";
        setTimeout(() => { if (copy.isConnected) copy.textContent = "Copy"; }, 1800);
      }
    });
    actions.appendChild(copy);
    body.appendChild(actions);
  }
  if (meta) {
    const m = document.createElement("div");
    m.className = "message-meta";
    m.textContent = meta;
    body.appendChild(m);
  }
  if (approvalId) {
    const box = document.createElement("div");
    box.className = "approval-inline";
    box.innerHTML = `<b>Approval required</b><p>Review the exact action before DragonZpyder executes it.</p>`;
    const button = document.createElement("button");
    button.className = "approve-btn";
    button.type = "button";
    button.textContent = "Review approval";
    button.addEventListener("click", openApprovals);
    box.appendChild(button);
    body.appendChild(box);
  }
  wrap.append(avatar, body);
  return { wrap, value, body };
}

function appendMessage(role, content, options = {}) {
  showMessages();
  const node = messageNode(role, content, options);
  messages.appendChild(node.wrap);
  if (!options.pending) renderMessageContent(node.value, content, role);
  if (role !== "user" && options.pending) node.wrap.classList.add("dz-running");
  scrollToBottom(role === "user" && !options.restoring);
  return node;
}

// Stay attached to the latest turn only while the reader is near the bottom.
// Reading earlier responses must not be interrupted by asynchronous updates.
let followingLatest = true;
let lastProgrammaticScroll = false;
const jumpLatest = $("dz-jump-latest");
const atLatest = () => chatMain.scrollHeight - chatMain.scrollTop - chatMain.clientHeight < 120;
const updateLatestControl = () => {
  if (!jumpLatest) return;
  jumpLatest.hidden = followingLatest || !messages.classList.contains("active");
};
chatMain.addEventListener("scroll", () => {
  if (lastProgrammaticScroll) return;
  followingLatest = atLatest();
  updateLatestControl();
}, { passive: true });
jumpLatest?.addEventListener("click", () => scrollToBottom(true));
function scrollToBottom(force = false) {
  if (!force && !followingLatest) { updateLatestControl(); return; }
  requestAnimationFrame(() => {
    lastProgrammaticScroll = true;
    chatMain.scrollTop = chatMain.scrollHeight;
    followingLatest = true;
    updateLatestControl();
    requestAnimationFrame(() => { lastProgrammaticScroll = false; });
  });
}

// Keep the final message above the floating composer, even when a long draft,
// attachments, or mobile viewport changes alter its height.
function syncComposerClearance() {
  if (!composerWrap) return;
  const height = Math.ceil(composerWrap.getBoundingClientRect().height);
  if (!height) return;
  document.documentElement.style.setProperty("--dz-composer-height", `${height}px`);
  if (followingLatest) scrollToBottom();
}
if (composerWrap && typeof ResizeObserver !== "undefined") {
  new ResizeObserver(syncComposerClearance).observe(composerWrap);
}
window.addEventListener("resize", syncComposerClearance);
requestAnimationFrame(syncComposerClearance);

function clearConversationSelection() {
  if(state.sending)return;
  state.agentFiles=[]; renderAgentFiles();
  clearCapabilityConsent();
  state.selectionVersion++;
  state.conversationId = null;
  setArchiveMode(false);
  for (const button of conversationList.querySelectorAll(".conversation-button")) button.classList.remove("active");
  showEmptyState();
  if(window.dragonzpyderMesh?.isActive())window.dragonzpyderMesh.clear();
  messageInput.focus();
  sidebar.classList.remove("open");
}

function setArchiveMode(active) {
  state.archiveSelected = active;
  messageInput.disabled = active || state.sending;
  const unavailable = state.firstParty && state.session?.nativeChatEnabled === false;
  sendButton.disabled = active || state.sending || unavailable;
  for (const chip of document.querySelectorAll(".prompt-chip")) chip.disabled = unavailable;
  messageInput.placeholder = active ? "Archived history · start a new chat to continue" : (messageInput.dataset.originalPlaceholder || "Message DragonZpyder");
  syncComposerAction();
}
messageInput.dataset.originalPlaceholder = messageInput.placeholder;

function renderConversations() {
  conversationList.replaceChildren();
  if (!state.conversations.length) {
    const empty = document.createElement("div");
    empty.className = "conversation-empty";
    empty.textContent = state.historyState === "unavailable" ? "Conversation history is unavailable while the runtime is offline." : state.historyState === "error" ? "Could not load conversations. Try refreshing." : state.historyState === "loading" ? "Loading conversations…" : "No conversations yet";
    empty.style.cursor = "default";
    conversationList.appendChild(empty);
    return;
  }
  const search = ($("conversation-search")?.value || "").trim().toLocaleLowerCase();
  const filtered = state.conversations.filter(item =>
    (item.title || "Conversation").toLocaleLowerCase().includes(search));
  if (!filtered.length) {
    const empty = document.createElement("p");
    empty.className = "conversation-empty";
    empty.textContent = "No matching conversations";
    conversationList.append(empty);
    return;
  }
  const now = new Date();
  const dayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  let previousGroup = "";
  for (const item of filtered) {
    // Date grouping uses server timestamps when present. No inferred activity.
    const stamp = item.updated_at || item.created_at || null;
    const epoch = typeof stamp === "string" || typeof stamp === "number" ? new Date(stamp).getTime() : NaN;
    const daysAgo = Number.isFinite(epoch) ? Math.floor((dayStart - epoch) / 86400000) : null;
    const group = daysAgo === null ? "Conversations"
      : daysAgo <= 0 ? "Today"
      : daysAgo === 1 ? "Yesterday"
      : daysAgo < 7 ? "Previous 7 days" : "Earlier";
    if (group !== previousGroup) {
      const heading = document.createElement("div");
      heading.className = "dz-conversation-group";
      heading.textContent = group;
      conversationList.appendChild(heading);
      previousGroup = group;
    }
    const button = document.createElement("button");
    button.type = "button";
    button.className = `conversation-button${item.id === state.conversationId && Boolean(item.archived) === state.archiveSelected ? " active" : ""}`;
    button.textContent = (item.archived ? "Archive · " : "") + (item.title || "Conversation");
    button.title = button.textContent;
    button.addEventListener("click", () => openConversation(item.id, { archived: Boolean(item.archived) }));
    conversationList.appendChild(button);
  }
}

async function loadConversations({ restoreLatest = false } = {}) {
  const session = state.session;
  state.historyState = "loading";
  renderConversations();
  try {
    const rows = await api(state.firstParty
      ? "/dz/v2/personal/conversations" : "/api/personal-agent/conversations", { csrf: false });
    if (!session || state.session !== session) return;
    state.conversations = state.firstParty
      ? (Array.isArray(rows.conversations) ? rows.conversations : [])
      : (Array.isArray(rows) ? rows : []);
    if (state.firstParty) {
      const live = state.conversations;
      try {
        const archived = [];
        let offset = 0;
        // Bound the work and reject non-advancing pagination.
        for (let page = 0; page < 101; page++) {
          const result = await api("/dz/v2/personal/archive/conversations?offset=" + offset, { csrf: false });
          if (!Array.isArray(result.conversations)) throw Error("Invalid archive response");
          archived.push(...result.conversations.map(item => ({ ...item, archived: true })));
          if (result.next_offset == null) break;
          if (result.next_offset !== offset + 100 || page === 100) throw Error("Archive page limit reached");
          offset = result.next_offset;
        }
        if (state.session !== session) return;
        state.conversations = [...live, ...archived];
      } catch (error) {
        if (state.session !== session) return;
        if (error.status === 401) return showAuth();
        if (error.status !== 404) showToast("Archived history unavailable. Live chats are unaffected.", 5000);
      }
    }
    if (state.session !== session) return;
    state.historyState = "ready";
    renderConversations();
    // Initial authentication populates the sidebar but otherwise leaves a
    // blank message pane. Restore the newest authorized Personal conversation.
    // Ordinary post-send refreshes must not change the current selection.
    if (restoreLatest && !state.conversationId && state.conversations.length) {
      await openConversation(state.conversations[0].id, { archived: Boolean(state.conversations[0].archived) });
    }
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return showAuth();
    if (state.session !== session) return;
    state.historyState = "error";
    renderConversations();
    console.warn("Could not load conversations", error);
  }
}

async function openConversation(id, { archived = false } = {}) {
  if (!id || state.sending || (archived && !state.firstParty)) return;
  state.agentFiles=[]; renderAgentFiles();
  clearCapabilityConsent();
  const version = ++state.selectionVersion;
  setArchiveMode(archived);
  if(window.dragonzpyderMesh?.isActive())window.dragonzpyderMesh.disable();
  state.conversationId = id;
  renderConversations();
  sidebar.classList.remove("open");
  showMessages();
  messages.replaceChildren();
  const pending = appendMessage("assistant", "", { pending: true });
  try {
    if (archived) {
      const notice = document.createElement("p");
      notice.className = "message-meta";
      notice.textContent = "Read-only Operly archive. Start a new chat to use DragonZpyder.";
      messages.replaceChildren(notice);
      let offset = 0;
      for (let page = 0; page < 1000; page++) {
        const rows = await api(`/dz/v2/personal/archive/conversations/${encodeURIComponent(id)}/messages?offset=${offset}`, { csrf: false });
        if (version !== state.selectionVersion || !state.session) return;
        if (!Array.isArray(rows.messages) || rows.archived !== true) throw Error("Invalid archive response");
        for (const row of rows.messages) {
          if (!["user", "assistant"].includes(row.role)) continue;
          // Archived content is text only, not executable or interpreted markup.
          const node = messageNode(row.role, "", { restoring: true });
          node.value.textContent = row.content || "";
          node.value.style.whiteSpace = "pre-wrap";
          messages.appendChild(node.wrap);
        }
        if (rows.next_offset == null) { scrollToBottom(true); return; }
        if (rows.next_offset !== offset + 10) throw Error("Invalid archive pagination");
        offset = rows.next_offset;
      }
      throw Error("Archive display limit reached");
    }
    const rows = await api(state.firstParty
      ? `/dz/v2/personal/conversations/${encodeURIComponent(id)}/messages`
      : `/api/personal-agent/conversations/${encodeURIComponent(id)}/messages`, { csrf: false });
    if (version !== state.selectionVersion || !state.session) return;
    messages.replaceChildren();
    const history = state.firstParty ? rows.messages : rows;
    for (const row of Array.isArray(history) ? history : []) {
      if (row.role !== "user" && row.role !== "assistant") continue;
      if(typeof row.content!=="string"||!row.content.trim())continue;
      appendMessage(row.role === "user" ? "user" : "assistant", row.content, { restoring: true });
    }
    if(state.firstParty&&Array.isArray(rows.artifacts)&&rows.artifacts.length){
      const outputs=document.createElement("section");outputs.className="dz-conversation-outputs";
      const heading=document.createElement("h3");heading.textContent="Files from this conversation";
      outputs.append(heading);appendGeneratedFiles(outputs,rows.artifacts);messages.append(outputs);
    }
    renderConversations();
    scrollToBottom(true);
  } catch (error) {
    if (version !== state.selectionVersion || !state.session) return;
    if (archived) {
      const warning = document.createElement("p");
      warning.textContent = "Archive could not be fully loaded.";
      messages.appendChild(warning);
    } else {
      pending.value.textContent = error.message;
      pending.value.classList.add("error");
    }
  }
}

function runtimeMessage(result) {
  if (!result || typeof result !== "object") return "No valid result was returned; outcome unconfirmed.";
  return String(result.message || result.result?.message || result.output || "No final answer was returned; outcome unconfirmed.");
}

function renderAgentFiles(){
  if(!state.firstParty)return;
  const preview=$("mesh-attachments");
  if(!preview)return;
  preview.replaceChildren();
  preview.hidden=!state.agentFiles.length;
  for(const file of state.agentFiles){
    const chip=document.createElement("span");
    chip.className="mesh-file-chip";
    const name=document.createElement("span");
    name.textContent=file.name;
    const remove=document.createElement("button");
    remove.type="button";remove.textContent="×";remove.disabled=state.sending;
    remove.setAttribute("aria-label","Remove "+file.name);
    remove.addEventListener("click",()=>{
      state.agentFiles=state.agentFiles.filter(x=>x!==file);renderAgentFiles();
    });
    chip.append(name,remove);preview.append(chip);
  }
  syncComposerAction();
}
window.dragonzpyderQueueAgentFiles=(files)=>{
  if(!state.firstParty)return false;
  if(state.sending||state.archiveSelected||!state.session||!state.nativeCapabilities.artifacts_enabled){
    showToast("Native file attachments are unavailable for this request.");return true;
  }
  for(const file of Array.from(files||[])){
    if(state.agentFiles.length>=5){showToast("Attach at most five files.");break;}
    if(!(file instanceof File)||!file.size||file.size>10*1024*1024){
      showToast("Each attachment must be between 1 byte and 10 MiB.");continue;
    }
    state.agentFiles.push(file);
  }
  renderAgentFiles();return true;
};

async function uploadAgentFiles(files){
  const ids=[];
  for(const file of files){
    const csrf=sessionCsrf();
    if(!csrf)throw new ApiError("Sign in again before uploading files.",{status:401});
    const response=await fetch("/dz/v2/personal/files?filename="+encodeURIComponent(file.name),{
      method:"POST",credentials:"same-origin",redirect:"error",
      headers:{"Content-Type":file.type||"application/octet-stream","X-DZ-CSRF":csrf},body:file
    });
    const info=await response.json();
    if(!response.ok)throw errorDetail(info,response.status);
    if(typeof info.id!=="string"||!/^[a-f0-9-]{36}$/.test(info.id))throw Error("Invalid attachment receipt.");
    ids.push(info.id);
  }
  return ids;
}

function appendGeneratedFiles(parent,files){
  if(!Array.isArray(files))return;
  for(const info of files.slice(0,100)){
    if(!info||typeof info.id!=="string"||!/^[a-f0-9-]{36}$/.test(info.id)||
       typeof info.filename!=="string")continue;
    const item=document.createElement("div");item.className="dz-artifact-card";
    const kind=document.createElement("span");kind.className="dz-artifact-kind";
    const ext=info.filename.split(".").pop().toLowerCase();
    kind.textContent=/^[a-z0-9]{1,5}$/.test(ext)?ext.toUpperCase():"FILE";
    const details=document.createElement("div");details.className="dz-artifact-details";
    const name=document.createElement("strong");name.textContent=info.filename;
    const size=document.createElement("small");
    const bytes=Number.isSafeInteger(info.size)&&info.size>=0?info.size:null;
    size.textContent=bytes===null?"Generated file":bytes<1024?bytes+" B":bytes<1048576?(bytes/1024).toFixed(1)+" KB":(bytes/1048576).toFixed(1)+" MB";
    details.append(name,size);
    const link=document.createElement("a");link.className="dz-artifact-download";
    link.href="/dz/v2/personal/files/"+encodeURIComponent(info.id);
    link.textContent="Download";link.setAttribute("aria-label","Download "+info.filename);link.download=info.filename;
    item.append(kind,details,link);parent.append(item);
  }
}

// Execution evidence comes from authenticated server events, never model prose.
function executionProgress(parent, prompt, requestId) {
  const root=document.createElement("section");root.className="dz-live-execution";
  root.setAttribute("aria-label","Execution progress");
  const heading=document.createElement("strong");heading.textContent="Working on your request";
  const status=document.createElement("p");status.className="dz-execution-status";status.setAttribute("role","status");
  const bar=document.createElement("progress");bar.setAttribute("aria-label","Detected requested file formats published");
  const outputs=document.createElement("div"),tools=document.createElement("ol"),plan=document.createElement("div");
  plan.className="dz-execution-plan";plan.hidden=true;
  tools.className="dz-execution-tools";tools.setAttribute("aria-label","Recorded tool activity");
  const requested=[
    ["PDF report",/\bpdf\b/i,["pdf"]],["Word document",/\b(docx|word document)\b/i,["docx"]],
    ["Excel workbook",/\b(xlsx|excel|spreadsheet)\b/i,["xlsx"]],["PowerPoint presentation",/\b(pptx|powerpoint)\b/i,["pptx"]],
    ["CSV dataset",/\bcsv\b/i,["csv"]],["JSON dataset",/\bjson\b/i,["json"]],
    ["Visualization",/\b(visualization|visualisation|png|chart image)\b/i,["png","jpg","jpeg","webp"]],
    ["Python script",/\b(python script|\.py file)\b/i,["py"]]
  ].filter(([,pattern])=>pattern.test(prompt));
  const files=new Map(),steps=new Map(),start=performance.now();
  let phase="Waiting for execution",finished=false,planItems=[],lastSequence=0;
  const elapsed=()=>Math.floor((performance.now()-start)/1000);
  const formatTime=s=>Math.floor(s/60)+"m "+String(s%60).padStart(2,"0")+"s";
  const updateClock=()=>{status.textContent=phase+" · "+formatTime(elapsed())+" elapsed";};
  const validFile=f=>f&&typeof f.id==="string"&&/^[a-f0-9-]{36}$/i.test(f.id)&&typeof f.filename==="string";
  const ext=f=>f.filename.split(".").pop().toLowerCase();
  function render(){
    outputs.replaceChildren();
    let count=0;
    for(const [name,,extensions] of requested){
      const matching=[...files.values()].filter(f=>extensions.includes(ext(f.info)));
      const verified=matching.find(f=>f.verified),published=verified||matching[0];
      if(published)count++;
      const row=document.createElement("div");row.className="dz-execution-row";
      const label=document.createElement("span");label.textContent=name;
      const state=document.createElement("small");state.textContent=published?(verified?"Integrity verified":"Published; integrity not confirmed"):(finished?"Not confirmed":"Awaiting evidence");
      row.append(label,state);outputs.append(row);
    }
    bar.hidden=!requested.length;
    if(requested.length){bar.max=requested.length;bar.value=count;}
    tools.replaceChildren();
    for(const item of steps.values()){
      const li=document.createElement("li");const name=document.createElement("span");name.textContent=item.name;
      const state=document.createElement("small");state.textContent=({dispatched:"Dispatched",returned:"Returned",failed:"Failed",unconfirmed:"Unconfirmed"})[item.status]+(Number.isFinite(item.elapsed_ms)?" · "+(item.elapsed_ms/1000).toFixed(1)+"s":"");
      li.append(name,state);tools.append(li);
    }
    tools.hidden=!steps.size;
    plan.replaceChildren();plan.hidden=!planItems.length;
    if(planItems.length){const title=document.createElement("strong");title.textContent="Agent task plan (reported, not independently verified)";plan.append(title);for(const item of planItems){const row=document.createElement("div");row.className="dz-execution-row";const name=document.createElement("span");name.textContent=item.title;const state=document.createElement("small");state.textContent=({pending:"Pending",in_progress:"In progress",completed:"Reported complete"})[item.status];row.append(name,state);plan.append(row);}}
  }
  const model=document.createElement("small");model.hidden=true;
  const explanation=document.createElement("small");explanation.textContent="Detected file formats from your request. File integrity is not content or objective verification.";explanation.hidden=!requested.length;
  root.append(heading,status,model,explanation,bar,outputs,plan,tools);parent.prepend(root);updateClock();render();
  const timer=setInterval(updateClock,1000);
  const addFile=(info,verified=false)=>{
    if(!validFile(info))return;
    const existing=files.get(info.id);
    files.set(info.id,{info,verified:verified||existing?.verified===true});
    if(!existing)appendGeneratedFiles(root,[info]);
  };
  return {
    event(event){
      if(finished)return;
      if(Number.isInteger(event.sequence)){if(event.sequence<=lastSequence)return;lastSequence=event.sequence;}
      if(event.type==="plan_status"&&Array.isArray(event.items))planItems=event.items.filter(item=>item&&typeof item.title==="string"&&["pending","in_progress","completed"].includes(item.status)).slice(0,40);
      if(event.type==="phase"&&typeof event.message==="string")phase=event.message.slice(0,180);
      if(event.type==="tool_status"&&typeof event.id==="string"&&typeof event.name==="string"&&["dispatched","returned","failed"].includes(event.status)&&steps.size<201)steps.set(event.id,event);
      if(event.type==="artifact_status"&&event.status==="integrity_verified")addFile(event.artifact,true);
      if(event.type==="artifact_status"&&event.status==="readback_unconfirmed")phase="File readback not confirmed";
      updateClock();render();
    },
    finish(result,error){
      if(finished)return;finished=true;clearInterval(timer);
      for(const info of Array.isArray(result?.artifacts)?result.artifacts:[])addFile(info,info.integrity_verified===true);
      if(typeof result?.model_route==="string"){model.textContent="Reported routing tier: "+result.model_route.slice(0,100);model.hidden=false;}
      for(const [id,step] of steps)if(step.status==="dispatched")steps.set(id,{...step,status:"unconfirmed"});
      phase=error?"Execution outcome not confirmed":result?.status==="completed"?"Execution returned":result?.status==="incomplete"?"Execution incomplete":"Execution ended";
      updateClock();render();
    }
  };
}

const trackedExecutionKey="dz-v3-active-request";
function trackExecution(id){try{sessionStorage.setItem(trackedExecutionKey,id);}catch{}}
function clearTrackedExecution(id){try{if(!id||sessionStorage.getItem(trackedExecutionKey)===id)sessionStorage.removeItem(trackedExecutionKey);}catch{}}
function trackedExecution(){try{return sessionStorage.getItem(trackedExecutionKey)||"";}catch{return "";}}
async function restoreTrackedExecution(){
  const id=trackedExecution(),session=state.session;
  if(!/^[a-f0-9-]{36}$/i.test(id)||!session||state.sending)return;
  try{
    const saved=await api("/dz/v2/personal/requests/"+encodeURIComponent(id),{csrf:false});
    if(state.session!==session||state.sending)return;
    if(saved.status==="completed"&&saved.response){
      clearTrackedExecution(id);showToast("Recovered completed request.");
      if(saved.conversation_id===state.conversationId||!state.conversationId)await openConversation(saved.conversation_id);
      return;
    }
    state.lastRequestId=id;
    syncHarnessRequestControls();
    showToast("A previous request is "+(saved.status==="accepted"?"still accepted":"unconfirmed")+". Check its status before resending.",6000);
    if(saved.conversation_id!==state.conversationId&&state.conversations.some(c=>c.id===saved.conversation_id&&!c.archived))await openConversation(saved.conversation_id);
    if(state.session!==session||state.sending)return;
    const host=appendMessage("assistant","Previous request recovered. Do not repeat an unconfirmed action.");
    const projection=executionProgress(host.body,"",id);
    for(const event of Array.isArray(saved.progress_events)?saved.progress_events:[])projection.event(event);
    projection.finish(null,true);
    addRequestRecovery(host.body,id);
  }catch(error){if(error.status===404||error.status===401)clearTrackedExecution(id);}
}
function addRequestRecovery(parent,id){
  const row=document.createElement("div");row.className="dz-message-actions";
  const check=document.createElement("button"),dismiss=document.createElement("button"),note=document.createElement("small");
  check.type=dismiss.type="button";check.textContent="Check request status";dismiss.textContent="Dismiss notice";
  check.addEventListener("click",async()=>{
    const session=state.session;check.disabled=true;
    try{
      const saved=await api("/dz/v2/personal/requests/"+encodeURIComponent(id),{csrf:false});
      if(state.session!==session)return;
      note.textContent="Recorded state: "+String(saved.status||"unknown");
      if(saved.status==="completed"&&saved.response){clearTrackedExecution(id);if(!state.sending)await openConversation(saved.conversation_id);}
    }catch(error){note.textContent=error.status===404?"Request not found; no outcome confirmed.":"Status unavailable. Do not automatically resend.";}
    finally{check.disabled=false;}
  });
  dismiss.addEventListener("click",()=>row.remove());
  row.append(check,dismiss,note);parent.append(row);
}
let workflowWatchTimer=null;
function startWorkflowWatch(){
  if(workflowWatchTimer)clearInterval(workflowWatchTimer);
  const session=state.session;
  let baseline=null,busy=false,timer=null;
  const poll=async()=>{
    if(state.session!==session||!session||!state.firstParty){if(timer)clearInterval(timer);if(workflowWatchTimer===timer)workflowWatchTimer=null;return;}
    if(busy||document.visibilityState!=="visible")return;
    busy=true;
    try{
      const [workflows,goals]=await Promise.allSettled([api("/dz/v2/personal/workflows",{csrf:false}),api("/dz/v2/personal/goals",{csrf:false})]);
      if(state.session!==session)return;
      const items=[...(Array.isArray(workflows.value?.workflows)?workflows.value.workflows:[]),...(Array.isArray(goals.value?.goals)?goals.value.goals:[])];
      const next=new Map(baseline||[]);for(const item of items)if(typeof item.goal_id==="string")next.set(item.goal_id,item.state);
      if(baseline)for(const item of items){
        const previous=baseline.get(item.goal_id);
        if(previous&&previous!==item.state&&["completed","blocked","uncertain","cancelled"].includes(item.state)){
          showToast("Workflow "+String(item.state)+": "+String(item.objective||item.conversation_title||"Scheduled work").slice(0,100),6000);
          window.dispatchEvent(new CustomEvent("dragonzpyder:workflow-change",{detail:{goalId:item.goal_id,state:item.state}}));
        }
      }
      baseline=next;
    }catch{}finally{busy=false;}
  };
  timer=setInterval(poll,15000);workflowWatchTimer=timer;void poll();
}
async function recoverNativeRequest(requestId,onEvent){
  const session=state.session,deadline=Date.now()+30000;
  do {
    try{
      if(!session||state.session!==session)break;
      const saved=await api("/dz/v2/personal/requests/"+encodeURIComponent(requestId),{csrf:false});
      for(const event of Array.isArray(saved.progress_events)?saved.progress_events:[])onEvent?.(event);
      if(saved.status==="completed"&&saved.response){for(const event of Array.isArray(saved.response.progress_events)?saved.response.progress_events:[])onEvent?.(event);return saved.response;}
      if(saved.status!=="accepted")break;
      onEvent?.({type:"phase",message:saved.cancel_requested?"Stop requested; awaiting settlement":"Reconnecting to accepted request"});
    }catch{break;}
    await new Promise(resolve=>setTimeout(resolve,1500));
  }while(Date.now()<deadline);
  throw new ApiError("Execution outcome unconfirmed. Check request status before resending.",{
    code:"execution_outcome_uncertain",retryable:false});
}

async function streamNativeRequest(body,requestId,onEvent){
  try{
    const csrf=sessionCsrf();
    if(!csrf)throw new ApiError("Sign in again.",{status:401});
    const response=await fetch("/dz/v2/personal/chat/stream",{
      method:"POST",credentials:"same-origin",redirect:"error",
      headers:{"Content-Type":"application/json","Accept":"text/event-stream","X-DZ-CSRF":csrf},
      body:JSON.stringify(body)
    });
    if(!response.ok){
      const payload=await response.json();
      if([400,401,403,404,422,429].includes(response.status))throw errorDetail(payload,response.status);
      return await recoverNativeRequest(requestId,onEvent);
    }
    if(!response.body||!response.headers.get("content-type")?.includes("text/event-stream"))
      return await recoverNativeRequest(requestId,onEvent);
    const reader=response.body.getReader(),decoder=new TextDecoder();
    let buffer="";
    try{
      for(;;){
        const {done,value}=await reader.read();
        if(done)break;
        buffer+=decoder.decode(value,{stream:true});
        if(buffer.length>1_000_000)throw Error("Invalid agent event size");
        let index;
        while((index=buffer.indexOf("\n\n"))>=0){
          const frame=buffer.slice(0,index);buffer=buffer.slice(index+2);
          const line=frame.split("\n").find(x=>x.startsWith("data: "));
          if(!line)continue;
          const event=JSON.parse(line.slice(6));
          if(event.type==="done"&&event.response)return event.response;
          if(event.type==="error")return await recoverNativeRequest(requestId,onEvent);
          onEvent?.(event);
        }
      }
    }finally{try{await reader.cancel();}catch{}}
  }catch(error){
    if(error instanceof ApiError&&[400,401,403,404,422,429].includes(error.status))throw error;
    if(error instanceof ApiError&&error.code==="execution_outcome_uncertain")throw error;
  }
  return await recoverNativeRequest(requestId,onEvent);
}

async function submitViaClientAdapter(message,requestId,{files=[],allowComputer=false,allowMedia=false,allowDurable=false,onEvent}={}){
  const body={message};
  if(state.conversationId)body.conversation_id=state.conversationId;
  if(state.firstParty){
    if(state.selectedMcpConnections.length)body.mcp_connection_ids=[...state.selectedMcpConnections];
    if(state.nativeCapabilities.request_ledger_enabled)body.request_id=requestId;
    if(files.length)body.attachment_ids=await uploadAgentFiles(files);
    if(allowComputer){
      if(!state.nativeCapabilities.computer_enabled||!body.request_id||!state.nativeCapabilities.agent_stream_enabled)
        throw new ApiError("Isolated computer execution unavailable.",{status:503});
      body.allow_computer=true;
    }
    if(allowMedia){if(!body.request_id||!state.nativeCapabilities.media_enabled)throw new ApiError("Media execution unavailable",{status:503});body.allow_media=true;}
    if(allowDurable){if(!body.request_id||!state.nativeCapabilities.durable_workflows_enabled)throw new ApiError("Durable workflows unavailable",{status:503});body.allow_durable=true;}
    if(body.request_id&&state.nativeCapabilities.agent_stream_enabled)
      return await streamNativeRequest(body,requestId,onEvent);
    try{return await api("/dz/v2/personal/chat",{method:"POST",body});}
    catch(error){
      if(body.request_id&&(error.status===0||error.status===409||error.status>=500))
        return await recoverNativeRequest(requestId,onEvent);
      throw error;
    }
  }
  return await api("/api/personal-agent/chat",{method:"POST",body});
}

async function sendMessage(message, { companion = false, fromComposer = false, voiceTurn=null } = {}) {
  if (state.archiveSelected) { showToast("Start a new chat to continue.", 4000); return; }
  const selectedFiles=state.firstParty&&fromComposer?[...state.agentFiles]:[];
  const allowComputer=Boolean(state.firstParty&&fromComposer&&computerConsent?.checked);
  const allowMedia=Boolean(state.firstParty&&fromComposer&&mediaConsent?.checked);
  const allowDurable=Boolean(state.firstParty&&fromComposer&&durableConsent?.checked);
  const clean = String(message || "").trim() || (selectedFiles.length?"Inspect the attached files.":"");
  if (!clean || state.sending) { if (companion) throw Error("Personal agent is busy"); return; }
  if (!state.session) { showAuth(); if (companion) throw Error("Sign in first"); return; }

  if (state.firstParty && state.session.nativeChatEnabled === false) {
    showToast("Signed in, but native chat is not enabled yet.", 5000);
    return;
  }
  state.sending = true;
  sendButton.disabled = true;
  // The accepted prompt now lives in the conversation, not in the editor.
  // Clear synchronously before awaiting the agent, and preserve unrelated drafts
  // when the request came from a suggestion or voice rather than the composer.
  if (fromComposer) {
    messageInput.value = "";
    autoSizeInput();
    if (window.matchMedia("(max-width: 820px)").matches) messageInput.blur();
  }
  messageInput.disabled = true;
  appendMessage("user", clean+(selectedFiles.length?"\nAttached: "+selectedFiles.map(x=>x.name).join(", "):""));
  const pending = appendMessage("assistant", "", { pending: true });
  const requestId = crypto.randomUUID();
  state.lastRequestId = requestId;
  if(state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true)trackExecution(requestId);
  const progress=executionProgress(pending.body,clean,requestId);
  syncHarnessRequestControls();
  syncComposerAction();

  try {
    let preview="";
    const result = voiceTurn ? await api("/dz/v2/personal/voice/"+encodeURIComponent(voiceTurn.sessionId)+"/turn",{method:"POST",body:{event_id:voiceTurn.eventId,transcript:clean}}) : await submitViaClientAdapter(clean, requestId,{files:selectedFiles,allowComputer,allowMedia,allowDurable,onEvent:event=>{
      progress.event(event);
      if(event.type==="reset"){preview="";pending.value.textContent="";}
      if(event.type==="delta"&&typeof event.text==="string"){preview=(preview+event.text).slice(0,16000);pending.value.textContent=preview;}
      if(event.type==="phase"&&!preview&&typeof event.message==="string")pending.value.textContent=event.message.slice(0,300);
    }});
    if(fromComposer){state.agentFiles=[];renderAgentFiles();clearCapabilityConsent();}
    if (result.conversation_id) state.conversationId = String(result.conversation_id);
    const blocker = result.error_code ? String(result.error_code) : "";
    const text = runtimeMessage(result);
    renderMessageContent(pending.value, text);
    progress.finish(result);
    clearTrackedExecution(requestId);
    pending.wrap.classList.remove("dz-running");
    // Add message actions only after the backend has actually returned.
    if (!pending.body.querySelector(".dz-message-actions")) {
      const actions = document.createElement("div");
      actions.className = "dz-message-actions";
      const copy = document.createElement("button");
      copy.className = "dz-message-copy";
      copy.type = "button";
      copy.setAttribute("aria-label", "Copy assistant response");
      copy.textContent = "Copy";
      copy.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(pending.value.innerText || pending.value.textContent || "");
          copy.textContent = "Copied";
          setTimeout(() => { if(copy.isConnected) copy.textContent = "Copy"; }, 1800);
        } catch { copy.textContent = "Copy unavailable"; }
      });
      actions.append(copy);
      pending.body.append(actions);
    }
    // The server chooses the trusted execution engine; the model cannot
    // declare itself a DragonZpyder harness run in the answer text.
    if (result.dispatch === "dragonzpyder_personal_mcp"
        || result.dispatch === "dragonzpyder_first_party") {
      const rawTools = result.dispatch === "dragonzpyder_first_party"
        ? result.execution_receipts?.tool_names : result.capability_calls;
      const tools = Array.isArray(rawTools)
        ? rawTools.filter(name => typeof name === "string"
            && /^[A-Za-z_][A-Za-z0-9_-]{0,79}$/.test(name)).slice(0, 20)
        : [];
      const meta = document.createElement("div");
      meta.className = "message-meta";
      meta.textContent = "DragonZpyder harness · " +
        (tools.length ? "Reported tools: " + tools.join(", ") : "No reported tool calls") +
        (result.run_id ? " · Run: " + String(result.run_id).slice(0, 90) : "");
      pending.body.appendChild(meta);
      // Only show backend-issued tool receipts; assistant prose is not proof
      // of an executed tool. Tools may complete without proving the goal.
      const evidence = result.execution_receipts;
      if (evidence && typeof evidence === "object") {
        const names = Array.isArray(evidence.tool_names)
          ? evidence.tool_names.filter(x => typeof x === "string" && /^[A-Za-z_][A-Za-z0-9_-]{0,79}$/.test(x)).slice(0, 40)
          : [];
        const failures = Number.isInteger(evidence.failed_tool_count)
          && evidence.failed_tool_count >= 0 && evidence.failed_tool_count <= 100
          ? evidence.failed_tool_count : 0;
        // Do not label a backend tool receipt as independently verified objective completion.
        const trace = document.createElement("details");
        trace.className = "dz-execution-evidence";
        const summary = document.createElement("summary");
        summary.textContent = failures ? "Tool execution · " + failures + " failed" : "Tool execution · View receipts";
        trace.appendChild(summary);
        const list = document.createElement("ul");
        for (const name of names) {
          const li = document.createElement("li");
          li.textContent = name;
          list.appendChild(li);
        }
        if (names.length) trace.appendChild(list);
        const note = document.createElement("p");
        note.textContent = "Backend-reported tool activity only. The overall objective has not been independently verified.";
        trace.appendChild(note);
        pending.body.appendChild(trace);
      }
    }
    if (blocker) {
      pending.value.classList.add("error");
      const meta = document.createElement("div");
      meta.className = "message-meta";
      meta.textContent = `Blocked: ${blocker}`;
      pending.body.appendChild(meta);
    }
    if (result.approval_id) {
      const inline = document.createElement("div");
      inline.className = "approval-inline";
      inline.innerHTML = "<b>Approval required</b><p>Review the exact action before allowing execution.</p>";
      const button = document.createElement("button");
      button.className = "approve-btn";
      button.type = "button";
      button.textContent = "Review approval";
      button.addEventListener("click", openApprovals);
      inline.appendChild(button);
      pending.body.appendChild(inline);
    }
    await Promise.all([loadConversations({ restoreLatest: true }), refreshApprovals()]);
    // MCP tools may request Kernel approval inside the model run. The agent's
    // visible prose is not a trustworthy approval ID; use only backend rows.
    if (state.approvals.some(row => row.approval_source === "kernel"
        && row.conversation_id === state.conversationId)) {
      const inline = document.createElement("div");
      inline.className = "approval-inline";
      inline.textContent = "An Operly action needs your exact approval. ";
      const review = document.createElement("button");
      review.type = "button"; review.className = "approve-btn";
      review.textContent = "Review";
      review.addEventListener("click", openApprovals);
      inline.appendChild(review);
      pending.body.appendChild(inline);
    }
    return { message: text, approval_required: Boolean(result.approval_id), blocked: Boolean(blocker), status:result.status||"unknown" };
  } catch (error) {
    progress.finish(null,error);
    pending.wrap.classList.remove("dz-running");
    pending.value.classList.add("error");
    // The draft is recoverable on an ordinary failure, but never restore an
    // uncertain-delivery request where pressing Send could duplicate an action.
    if (fromComposer && !(error instanceof ApiError && error.code === "execution_outcome_uncertain")) {
      messageInput.value = clean;
      autoSizeInput();
    }
    if (error instanceof ApiError && error.code === "execution_outcome_uncertain") {
      if(fromComposer){state.agentFiles=[];renderAgentFiles();clearCapabilityConsent();}
      const stable = error.details?.rfc822_message_id ? ` Stable message identity: ${error.details.rfc822_message_id}.` : "";
      pending.value.textContent = `Delivery may already have happened. Do not send again until it is reconciled.${stable}`;
      if(state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true)addRequestRecovery(pending.body,requestId);
    } else if (error instanceof ApiError && error.status === 401) {
      pending.value.textContent = "Your session expired. Sign in again to continue.";
      setSession(null);
      showAuth();
    } else {
      pending.value.textContent = error.message || "DragonZpyder could not complete the request.";
      const meta = document.createElement("div");
      meta.className = "message-meta";
      meta.textContent = error.retryable ? `Safe retry identity: ${requestId}` : `Request ID: ${requestId}`;
      pending.body.appendChild(meta);
    }
    if (companion) throw error;
  } finally {
    state.sending = false;
    syncHarnessRequestControls();
    sendButton.disabled = false;
    messageInput.disabled = false;
    autoSizeInput();
    // Focusing the textarea reopens the mobile keyboard over the response.
    if (!companion && !window.matchMedia("(max-width: 820px)").matches) messageInput.focus();
    scrollToBottom();
  }
}
window.dragonzpyderDelegatePersonalTask = (request) => sendMessage(request, { companion: true });
window.dragonzpyderNativeVoiceStart=async(sessionId,sdp)=>{
  if(!state.firstParty||!state.session||state.archiveSelected||state.sending||state.nativeCapabilities.voice_agent_enabled!==true)
    throw Error("Native voice agent unavailable.");
  return api("/dz/v2/personal/voice/start",{method:"POST",body:{
    session_id:sessionId,sdp,agent_mode:true,
    conversation_id:state.conversationId||null,mcp_connection_ids:[...state.selectedMcpConnections]
  }});
};
window.dragonzpyderModularVoiceResult=async(data,initialId)=>{
  const session=state.session;
  if(!state.firstParty||!session||!data.conversation_id)return;
  await loadConversations();
  if(state.session===session&&!state.sending&&!state.archiveSelected&&(state.conversationId===data.conversation_id||(!state.conversationId&&!initialId)))await openConversation(data.conversation_id);
};
window.dragonzpyderNativeVoiceTurn=(sessionId,eventId,transcript)=>
  sendMessage(transcript,{companion:true,voiceTurn:{sessionId,eventId}});
window.dragonzpyderNativeVoiceEnd=(sessionId)=>{
  const csrf=sessionCsrf();
  if(!csrf)return;
  return fetch("/dz/v2/personal/voice/"+encodeURIComponent(sessionId)+"/end",{
    method:"POST",credentials:"same-origin",keepalive:true,
    headers:{"X-DZ-CSRF":csrf,"Content-Type":"application/json"},body:"{}"
  }).catch(()=>{});
};

async function refreshApprovals() {
  if (state.firstParty) {
    // Never query Operly approval APIs with a first-party identity session.
    state.approvals = [];
    approvalCount.textContent = "0";
    return;
  }
  // Workspace provisioning uses Operly Kernel approvals, not the legacy
  // Personal-tools approvals table. Both are authenticated same-origin APIs.
  // No approval can be created or executed merely by rendering a card.
  const sources = [
    ["/api/personal-tools/approvals?status=pending", "legacy"],
    ["/api/kernel/personal/approvals?status=pending", "kernel"],
  ];
  const results = await Promise.allSettled(sources.map(async ([path, source]) => {
    const payload = await api(path, { csrf: false });
    return (Array.isArray(payload?.approvals) ? payload.approvals : []).map(row => ({
      ...row, approval_source: source,
    }));
  }));
  // Both legacy and Kernel endpoints may project the SAME KernelApproval.
  // Deduplicate by immutable approval ID, preferring the Kernel source so
  // the correct decision/continuation handlers are used for MCP actions.
  const unique = new Map();
  const rows = results.flatMap(result => result.status === "fulfilled" ? result.value : []);
  for (const approval of rows) {
    const id = typeof approval.id === "string" ? approval.id.trim() : "";
    if (!id) continue;
    if (!unique.has(id) || approval.approval_source === "kernel") unique.set(id, approval);
  }
  state.approvals = Array.from(unique.values());
  for (const result of results) {
    if (result.status === "rejected" && !(result.reason instanceof ApiError && result.reason.status === 401)) {
      console.warn("Could not load one approval source", result.reason);
    }
  }
  approvalCount.textContent = String(state.approvals.length);
  approvalCount.hidden = state.approvals.length === 0;
  renderApprovals();
}

function stringifyArgument(value) {
  if (typeof value === "string") return value;
  try { return JSON.stringify(value, null, 2); }
  catch { return String(value); }
}

function renderApprovals() {
  approvalList.replaceChildren();
  if (!state.approvals.length) {
    const empty = document.createElement("div");
    empty.className = "empty-approvals";
    empty.textContent = "No Personal actions are waiting for approval.";
    approvalList.appendChild(empty);
    return;
  }

  for (const approval of state.approvals) {
    const card = document.createElement("article");
    card.className = "approval-card";
    const top = document.createElement("div");
    top.className = "approval-top";
    top.innerHTML = `<div class="approval-capability">${escapeHtml(approval.capability_id || "Personal action")}</div><div class="approval-state">${escapeHtml(approval.status || "pending")}</div>`;
    card.appendChild(top);

    const args = approval.arguments && typeof approval.arguments === "object" ? approval.arguments : {};
    const argsList = document.createElement("div");
    argsList.className = "argument-list";
    for (const [key, value] of Object.entries(args)) {
      const row = document.createElement("div");
      row.className = "argument-row";
      const name = document.createElement("span");
      name.textContent = key;
      const code = document.createElement("code");
      code.textContent = stringifyArgument(value);
      row.append(name, code);
      argsList.appendChild(row);
    }
    if (!argsList.children.length) {
      const none = document.createElement("div");
      none.className = "message-meta";
      none.textContent = "No arguments were supplied.";
      argsList.appendChild(none);
    }
    card.appendChild(argsList);

    const meta = document.createElement("div");
    meta.className = "approval-meta";
    if (approval.arguments_hash) {
      const hash = document.createElement("span");
      hash.textContent = `Review hash: ${approval.arguments_hash}`;
      meta.appendChild(hash);
    }
    if (approval.expires_at) {
      const expiry = document.createElement("span");
      expiry.textContent = `Expires: ${new Date(approval.expires_at).toLocaleString()}`;
      meta.appendChild(expiry);
    }
    const id = document.createElement("span");
    id.textContent = `Approval: ${approval.id}`;
    meta.appendChild(id);
    card.appendChild(meta);

    const actions = document.createElement("div");
    actions.className = "approval-actions";
    const approve = document.createElement("button");
    approve.type = "button";
    approve.className = "approve-btn";
    approve.textContent = "Approve exact action";
    approve.addEventListener("click", () => approveAction(approval, approve));
    const reject = document.createElement("button");
    reject.type = "button";
    reject.className = "reject-btn";
    reject.textContent = "Reject";
    reject.addEventListener("click", () => rejectAction(approval, reject));
    actions.append(approve, reject);
    card.appendChild(actions);
    approvalList.appendChild(card);
  }
}

async function openApprovals() {
  await refreshApprovals();
  approvalsDrawer.hidden = false;
}

function closeApprovals() {
  approvalsDrawer.hidden = true;
}

async function rejectAction(approval, button) {
  button.disabled = true;
  try {
    const decisionPath = approval.approval_source === "kernel"
      ? `/api/kernel/personal/approvals/${encodeURIComponent(approval.id)}/decision`
      : `/api/personal-tools/approvals/${encodeURIComponent(approval.id)}/decision`;
    await api(decisionPath, { method: "POST", body: { approved: false } });
    showToast("Action rejected. Nothing was executed.");
    await refreshApprovals();
  } catch (error) {
    showToast(error.message || "Could not reject the action.");
  } finally {
    button.disabled = false;
  }
}

async function approveAction(approval, button) {
  button.disabled = true;
  try {
    if (approval.approval_source === "kernel") {
      // The backend re-opens the frozen, exact approved MCP request from the
      // Kernel approval row. Neither the model nor the UI may alter arguments.
      await api(`/api/kernel/personal/approvals/${encodeURIComponent(approval.id)}/decision`, {
        method: "POST", body: { approved: true },
      });
      const executed = await api(`/api/kernel/personal/approvals/${encodeURIComponent(approval.id)}/execute`, {
        method: "POST", body: {},
      });
      if (executed?.status !== "completed" || executed?.workspace_ownership_verified !== true) {
        throw new ApiError("Workspace creation could not be independently verified; do not repeat it.", {
          code: "WORKSPACE_VERIFICATION_FAILED",
        });
      }
      const created = executed.result || {};
      closeApprovals();
      appendMessage("assistant", `Operly confirmed workspace “${created.name}” was created under your account. Workspace ID: ${created.id}. Ownership verified. Adding workspace records requires separate workspace authorization.`, {
        meta: "Operly Kernel approval · database readback verified",
      });
      await refreshApprovals();
      return;
    }
    const decided = await api(`/api/personal-tools/approvals/${encodeURIComponent(approval.id)}/decision`, {
      method: "POST",
      body: { approved: true },
    });
    const contract = decided && typeof decided === "object" ? decided : approval;
    const capabilityId = String(contract.capability_id || approval.capability_id || "");
    const args = contract.arguments && typeof contract.arguments === "object" ? contract.arguments : approval.arguments || {};
    if (!capabilityId) throw new ApiError("Approved action is missing its capability contract.", { code: "APPROVAL_CONTRACT_INVALID" });

    const execution = await api(`/api/personal-tools/${encodeURIComponent(capabilityId)}/execute`, {
      method: "POST",
      body: {
        goal: "",
        arguments: args,
        request_id: contract.request_id || approval.request_id || crypto.randomUUID(),
        approval_id: contract.id || approval.id,
        ...(contract.conversation_id || approval.conversation_id ? { conversation_id: contract.conversation_id || approval.conversation_id } : {}),
      },
    });
    closeApprovals();
    appendMessage("assistant", "Approved action completed.", {
      meta: execution?.result?.verification_status ? `Verification: ${execution.result.verification_status}` : "Executed through Operly",
    });
    showToast("Approved action executed through Operly.");
    await refreshApprovals();
  } catch (error) {
    if (error instanceof ApiError && error.code === "execution_outcome_uncertain") {
      const stable = error.details?.rfc822_message_id ? ` Message identity: ${error.details.rfc822_message_id}.` : "";
      closeApprovals();
      appendMessage("assistant", `The provider outcome is uncertain.${stable} Do not repeat this action until it is reconciled.`, { error: true });
      showToast("Provider outcome uncertain — do not resend.", 7000);
    } else {
      showToast(error.message || "Could not execute the approved action.", 6000);
    }
    await refreshApprovals();
  } finally {
    button.disabled = false;
  }
}

async function logout() {
  try {
    await api(state.firstParty ? "/dz/identity/v1/logout" : "/api/auth/logout",
      { method: "POST", body: {} });
  } catch (error) {
    if (state.firstParty) {
      // Do not present a successful native sign-out if server revocation failed.
      showToast("Sign-out could not be confirmed. Try again.", 7000);
      return;
    }
    if (!(error instanceof ApiError && [401, 409].includes(error.status))) console.warn("Logout failed", error);
  }
  window.dispatchEvent(new Event("dragonzpyder:logout"));
  setSession(null);
  state.selectionVersion++;
  state.conversationId = null;
  setArchiveMode(false);
  state.conversations = [];
  state.historyState = "loading";
  state.approvals = [];
  renderConversations();
  showEmptyState();
  refreshApprovals();
  profileMenu.hidden = true;
  setRuntimeStatus(null, "Sign in required");
  if (state.firstParty) { window.location.replace("/login"); return; }
  showAuth();
}

// Test drafts exercise the ordinary user-owned chat path; never auto-dispatch or grant authority.
const harnessTests = [
  ["Reasoning / specialists", "native_chat_enabled", "Compare two algorithms and delegate independent analysis if useful; show the reasoning summary."],
  ["Virtual files", "native_chat_enabled", "Create /workspace/harness-test.txt in the virtual workspace with content DZ-TEST-42, read it back and report the exact content."],
  ["Web research", "web_search_enabled", "Use web search to find the official LangGraph documentation and cite the retrieved source."],
  ["Python / shell", "computer_enabled", "Run Python in the isolated computer to calculate sum(range(101)); independently verify the output.", "computer"],
  ["Artifact creation", "artifacts_enabled", "Create and publish a downloadable text artifact containing DZ-TEST-42. Read back its contents."],
  ["File inspection", "artifacts_enabled", "Inspect the attached file and report its contents. If no file is attached, ask for one."],
  ["Image inspection", "media_enabled", "Inspect the attached image and describe visible objects. If no image is attached, ask for one.", "media"],
  ["Image generation", "media_enabled", "Generate an image of a blue circle on a white background and publish the actual image artifact.", "media"],
  ["Audio transcription", "media_enabled", "Transcribe the attached audio and report the transcript. If no audio is attached, ask for one.", "media"],
  ["Speech synthesis", "media_enabled", "Generate playable speech saying DragonZpyder harness test and publish the audio artifact.", "media"],
  ["Durable workflow", "durable_workflows_enabled", "Prepare a bounded two-phase durable workflow with verifiable outputs; explain the plan before scheduling.", "durable"],
  ["MCP discovery", "native_chat_enabled", "Discover tools from my selected MCP connections and perform a permitted read-only query. If none are selected, say so."],
  ["Memory recall", "native_chat_enabled", "Recall a relevant fact from my explicitly saved Personal memories; say if none is available."]
];
function syncHarnessRequestControls() {
  const ledger = state.firstParty && Boolean(state.session) && state.nativeCapabilities.request_ledger_enabled === true && Boolean(state.lastRequestId);
  const check = $("native-harness-request-status"), cancel = $("native-harness-cancel");
  if(check) check.disabled = !ledger;
  if(cancel) cancel.disabled = !ledger || !state.sending;
  const stop=$("dz-stop-request");if(stop){stop.hidden=!ledger||!state.sending;stop.disabled=!ledger||!state.sending;}
}
function renderHarnessTests() {
  const panel = $("native-harness-tests"), list = $("native-harness-catalog");
  if (!panel || !list) return;
  panel.hidden = true; // Engineering presets belong in /tests.
  for (const [control,key] of [[computerConsent,"computer_enabled"],[mediaConsent,"media_enabled"],[durableConsent,"durable_workflows_enabled"]]) {
    if(control) { const available = state.nativeCapabilities[key] === true; control.closest("label").hidden = !available; if(!available) control.checked=false; }
  }
  syncToolMenu();
  list.replaceChildren();
  for (const [label,key,prompt,consent] of harnessTests) {
    const available = state.nativeCapabilities[key] === true;
    const row=document.createElement("div"), button=document.createElement("button");
    button.type="button"; button.textContent=label; button.disabled=!available;
    button.addEventListener("click",()=>{
      if(!state.session || state.sending || state.archiveSelected || state.nativeCapabilities[key]!==true) return;
      if(messageInput.value.trim() && !window.confirm("Replace your current draft with this test?")) return;
      messageInput.value=prompt; clearCapabilityConsent();
      // Consent is deliberately never checked automatically by a preset.
      if(consent) showToast("Review and explicitly select the "+consent+" permission before sending.");
      autoSizeInput(); messageInput.focus();
    });
    const status=document.createElement("span");
    status.textContent=available?" — advertised":" — unavailable / not advertised";
    row.append(button,status); list.append(row);
  }
  for(const [label,keys] of [["Live voice",["voice_agent_enabled","modular_voice_enabled","openrouter_voice_enabled"]],["Streaming",["agent_stream_enabled"]],["Goals",["goal_management_enabled"]]]) {
    const row=document.createElement("p");
    row.textContent=label+": "+(keys.some(key=>state.nativeCapabilities[key]===true)?"advertised":"unavailable / not advertised");
    list.append(row);
  }
  syncHarnessRequestControls();
}
$("native-harness-refresh")?.addEventListener("click",async()=>{
  if(!state.firstParty || !state.session)return;
  const out=$("native-harness-result");
  try {state.nativeCapabilities=await api("/dz/v2/personal/status",{csrf:false});out.textContent="Capability status refreshed.";}
  catch {state.nativeCapabilities={};out.textContent="Capability status unavailable.";}
  renderHarnessTests();
});
async function inspectHarnessRequest(cancel=false){
  if(!state.firstParty || !state.session || state.nativeCapabilities.request_ledger_enabled!==true || !state.lastRequestId)return;
  const id=state.lastRequestId, out=$("native-harness-result");
  try {
    const result=await api("/dz/v2/personal/requests/"+encodeURIComponent(id)+(cancel?"/cancel":""),cancel?{method:"POST"}:{csrf:false});
    if(state.lastRequestId!==id || !state.session)return;
    out.textContent="Request "+id+": "+String(result.status||"unknown")+(result.cancel_requested?" — cancellation requested":"");
    if(cancel)showToast(result.cancel_requested?"Stop requested. Waiting for execution to settle.":"Request is no longer cancellable.");
  }catch(error){if(state.lastRequestId===id&&state.session){out.textContent=error.message||"Request status unavailable";if(cancel)showToast("Stop could not be confirmed. Check request status.");}}
}
$("native-harness-request-status")?.addEventListener("click",()=>inspectHarnessRequest());
$("native-harness-cancel")?.addEventListener("click",()=>{if(state.sending)inspectHarnessRequest(true);});

function syncComposerAction() {
  // The single trailing action is Live voice while the composer is empty,
  // and Send when text or attachments are ready.
  const pending = Boolean(messageInput.value.trim()) ||
    Boolean(window.dragonzpyderMesh?.hasAttachments?.()) || state.agentFiles.length>0;
  const voice = $("companion-open");
  const available = Boolean(state.session) && (!state.firstParty || state.session.voiceEnabled === true);
  syncToolMenu();
  voice.hidden = !available || state.archiveSelected;
  voice.disabled = !available || state.archiveSelected || state.sending || Boolean(window.dragonzpyderMesh?.isBusy?.());
  sendButton.hidden = state.archiveSelected || !pending || (state.sending&&state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true);
  sendButton.disabled = state.archiveSelected || state.sending || (state.firstParty && state.session?.nativeChatEnabled === false);
}
$("dz-stop-request")?.addEventListener("click",()=>{if(state.sending)void inspectHarnessRequest(true);});
for(const item of [computerConsent,mediaConsent,durableConsent])item?.addEventListener("change",syncToolMenu);
window.dragonzpyderComposerSync = syncComposerAction;
// UI visibility is advisory; native API independently verifies owner, CSRF,
// provider allowance and feature gate. Keyboard shortcuts use the same check.
window.dragonzpyderVoiceContext = () => ({native:state.firstParty,openrouterVoice:state.nativeCapabilities.openrouter_voice_enabled===true,modularVoice:state.nativeCapabilities.modular_voice_enabled===true,agentMode:state.nativeCapabilities.voice_agent_enabled===true,conversationId:state.conversationId||null,mcpConnectionIds:[...state.selectedMcpConnections],available:Boolean(state.session)&&!state.archiveSelected&&(!state.firstParty||state.session.voiceEnabled===true)&&!state.sending&&!window.dragonzpyderMesh?.isBusy?.()});
window.addEventListener("dragonzpyder:mcp-selection", (event) => {
  const ids = event.detail?.ids;
  state.selectedMcpConnections = Array.isArray(ids)
    ? [...new Set(ids.filter(id => typeof id === "string" && /^c[a-f0-9]{30}$/.test(id)))].slice(0, 10)
    : [];
});

function autoSizeInput() {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 170)}px`;
  syncComposerAction();
}

$("retry-session").addEventListener("click", () => window.location.reload());

composer.addEventListener("submit", (event) => {
  event.preventDefault();
  if(window.dragonzpyderMesh?.isActive())window.dragonzpyderMesh.submit(messageInput.value);
  else sendMessage(messageInput.value, { fromComposer: true });
});
messageInput.addEventListener("input", autoSizeInput);
messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composer.requestSubmit();
  }
});

for (const chip of document.querySelectorAll(".prompt-chip")) {
  chip.addEventListener("click", () => {
    const prompt = chip.dataset.prompt || chip.textContent.trim();
    if (window.dragonzpyderMesh?.isActive()) {
      messageInput.value = prompt; autoSizeInput(); messageInput.focus();
    } else sendMessage(prompt);
  });
}
$("conversation-search")?.addEventListener("input", renderConversations);
// Ctrl/⌘ K is reserved for the React command palette; New Chat remains a separate action.

$("new-chat").addEventListener("click", clearConversationSelection);
$("approvals-button").addEventListener("click", openApprovals);
$("approvals-top").addEventListener("click", openApprovals);
$("close-approvals").addEventListener("click", closeApprovals);
approvalsDrawer.addEventListener("click", (event) => { if (event.target === approvalsDrawer) closeApprovals(); });
function setProfileMenu(open) {
  profileMenu.hidden = !open;
  $("profile-button").setAttribute("aria-expanded", String(open));
}
$("profile-button").addEventListener("click", () => setProfileMenu(profileMenu.hidden));
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !profileMenu.hidden) { setProfileMenu(false); $("profile-button").focus(); }
});
$("logout-button").addEventListener("click", logout);
$("open-sidebar").addEventListener("click", () => sidebar.classList.add("open"));
$("close-sidebar").addEventListener("click", () => sidebar.classList.remove("open"));

document.addEventListener("click", (event) => {
  if (!profileMenu.hidden && !profileMenu.contains(event.target) && !$("profile-button").contains(event.target)) setProfileMenu(false);
});

window.addEventListener("online", () => {
  const unavailable=state.session?.nativeChatEnabled === false;
  setRuntimeStatus(unavailable ? "error" : state.session ? "online" : null, unavailable ? "Signed in · Agent runtime not enabled" : state.session ? "Personal runtime connected" : "Sign in required");
});
window.addEventListener("offline", () => setRuntimeStatus("error", "Offline"));

autoSizeInput();
bootstrapAuth();

window.addEventListener("dragonzpyder:mesh-disabled",()=>{ if(state.conversationId)openConversation(state.conversationId, { archived: state.archiveSelected });else showEmptyState(); });
