import { api } from "./api.js";
import { initMissionsView } from "./views/missions.js";
import { initOrganizationView } from "./views/organization.js";
import { initResourcesView } from "./views/resources.js";
import { initSecurityView } from "./views/security.js";
import { initSettingsView } from "./views/settings.js";

const byId = (id) => document.getElementById(id);
const viewInfo = {
  chat: ["Conversation", "Espace de travail principal"],
  missions: ["Missions", "Suivi des tâches planifiées et de leur exécution"],
  organization: ["Organisation", "Pôles, équipes et profils d’agents"],
  resources: ["Ressources", "Modèles, capacités, outils et services déclarés"],
  security: ["Sécurité", "Permissions, approbations et audit"],
  settings: ["Paramètres", "Préférences et fonctions locales"]
};
const sessionStorageKey = "jarvis-session-id";
let currentView = "chat";
let sessionId = localStorage.getItem(sessionStorageKey) || newId();
let sessions = [];
let models = [];
let agents = [];
let busy = false;

function newId() {
  return globalThis.crypto?.randomUUID
    ? globalThis.crypto.randomUUID()
    : Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}
localStorage.setItem(sessionStorageKey, sessionId);

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function toast(message, isError = false) {
  const region = byId("toast-region");
  const item = element("div", "toast" + (isError ? " error" : ""), message);
  region.append(item);
  window.setTimeout(() => item.remove(), 5000);
}

function setChatStatus(message) {
  byId("chat-status").textContent = message;
}

function addMessage(role, content) {
  const text = String(content || "");
  if (!text) return;
  byId("chat-empty").hidden = true;
  const message = element("article", "message " + role);
  message.append(element("div", "message-role", role === "user" ? "Vous" : role === "error" ? "Erreur" : "JARVIS"));
  message.append(element("div", "message-content", text));
  byId("conversation").append(message);
  message.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function clearConversation() {
  byId("conversation").querySelectorAll(".message").forEach((node) => node.remove());
  byId("chat-empty").hidden = false;
}

function renderSessions() {
  const list = byId("session-list");
  list.replaceChildren();
  if (!sessions.length) {
    list.append(element("p", "muted small", "Aucune conversation enregistrée."));
    return;
  }
  for (const item of sessions) {
    const id = item.session_id || item.id;
    if (!id) continue;
    const button = element("button", "session-row" + (id === sessionId ? " active" : ""), item.title || item.name || "Conversation");
    button.type = "button";
    button.title = item.title || id;
    button.addEventListener("click", async () => {
      sessionId = id;
      localStorage.setItem(sessionStorageKey, sessionId);
      clearConversation();
      renderSessions();
      await restoreSession();
    });
    list.append(button);
  }
}

async function refreshSessions() {
  try {
    const data = await api.sessions();
    sessions = Array.isArray(data.sessions) ? data.sessions : [];
    renderSessions();
  } catch (error) {
    byId("session-list").replaceChildren(element("p", "muted small", "Historique indisponible : " + error.message));
  }
}

async function restoreSession() {
  try {
    const data = await api.sessionMessages(sessionId);
    clearConversation();
    for (const item of (data.messages || [])) {
      if (typeof item.user === "string") {
        addMessage("user", item.user);
        if (item.assistant) addMessage("assistant", item.assistant);
        continue;
      }
      const content = String(item.content || "");
      const parts = content.split("\nJARVIS: ");
      if (parts.length >= 2) {
        addMessage("user", parts[0].replace(/^Utilisateur: /, ""));
        addMessage("assistant", parts.slice(1).join("\nJARVIS: "));
      } else if (content) {
        addMessage(item.role === "user" ? "user" : "assistant", content);
      }
    }
    setChatStatus((data.messages || []).length ? "Conversation restaurée." : "Nouvelle conversation.");
  } catch (error) {
    setChatStatus("Historique indisponible : " + error.message);
  }
}

async function loadModelsAndAgents() {
  const modelSelect = byId("model-select");
  const agentSelect = byId("agent-select");
  try {
    const data = await api.models();
    models = Array.isArray(data.models) ? data.models : [];
    modelSelect.replaceChildren(new Option("Automatique — JARVIS", ""));
    const groups = new Map();
    for (const model of models) {
      const provider = model.provider || "Autre";
      if (!groups.has(provider)) {
        const group = document.createElement("optgroup");
        group.label = provider;
        groups.set(provider, group);
        modelSelect.append(group);
      }
      const option = new Option((model.name || model.id) + " · " + provider, model.id);
      groups.get(provider).append(option);
    }
    byId("model-note").textContent = models.length + " modèle(s) déclarés dans le registre.";
    const saved = localStorage.getItem("jarvis-selected-model") || "";
    modelSelect.value = models.some((item) => item.id === saved) ? saved : "";
  } catch (error) {
    byId("model-note").textContent = "Registre de modèles indisponible : " + error.message;
  }

  try {
    const data = await api.agents();
    agents = Array.isArray(data.agents) ? data.agents : [];
    agentSelect.replaceChildren(new Option("Automatique — JARVIS Assistant", ""));
    for (const agent of agents) {
      if (!agent || typeof agent.id !== "string") continue;
      agentSelect.append(new Option((agent.name || agent.id) + (agent.role ? " · " + agent.role : ""), agent.id));
    }
    const saved = localStorage.getItem("jarvis-selected-agent") || "";
    agentSelect.value = agents.some((item) => item.id === saved) ? saved : "";
  } catch (error) {
    toast("Liste des agents indisponible : " + error.message, true);
  }
}

async function sendMessage(event) {
  event.preventDefault();
  if (busy) return;
  const input = byId("message-input");
  const text = input.value.trim();
  if (!text) return;
  const settings = settingsView.getMemoryScope();
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(settings.user_id) ||
      (settings.project_id && !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(settings.project_id))) {
    toast("Les identifiants de portée mémoire sont invalides. Vérifiez les paramètres.", true);
    return;
  }

  addMessage("user", text);
  input.value = "";
  busy = true;
  byId("send-button").disabled = true;
  setChatStatus("JARVIS traite la demande…");
  try {
    const result = await api.sendRequest({
      message: text,
      session_id: sessionId,
      preferences: settingsView.getPreferences(),
      model_selection_id: byId("model-select").value || null,
      agent_id: byId("agent-select").value || null,
      user_id: settings.user_id || null,
      project_id: settings.project_id || null
    });
    if (!result.success) throw new Error(result.error || "La requête n’a pas abouti.");
    const answer = result.payload?.response ?? result.payload?.text ?? "";
    addMessage("assistant", answer || "JARVIS a terminé la requête sans texte de réponse.");
    settingsView.speak(answer);
    setChatStatus("Réponse reçue.");
    await refreshSessions();
  } catch (error) {
    addMessage("error", error.message);
    setChatStatus("Erreur pendant le traitement.");
  } finally {
    busy = false;
    byId("send-button").disabled = false;
    input.focus();
  }
}

async function refreshRuntime() {
  try {
    const data = await api.ready();
    const ready = data.status === "ready";
    byId("runtime-dot").className = "status-dot " + (ready ? "ready" : "error");
    byId("runtime-label").textContent = ready ? "Runtime prêt" : "Runtime indisponible";
    byId("runtime-pill").className = "status-pill " + (ready ? "ready" : "error");
    byId("runtime-pill").textContent = ready ? "● Runtime prêt" : "○ Runtime indisponible";
  } catch {
    byId("runtime-dot").className = "status-dot error";
    byId("runtime-label").textContent = "API inaccessible";
    byId("runtime-pill").className = "status-pill error";
    byId("runtime-pill").textContent = "API inaccessible";
  }
}

const missionsView = initMissionsView();
const organizationView = initOrganizationView();
const resourcesView = initResourcesView();
const securityView = initSecurityView();
const settingsView = initSettingsView();

function switchView(view) {
  if (!viewInfo[view]) return;
  currentView = view;
  document.querySelectorAll("[data-panel]").forEach((panel) => {
    const active = panel.dataset.panel === view;
    panel.classList.toggle("active", active);
    panel.hidden = !active;
  });
  document.querySelectorAll("[data-view]").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });
  byId("view-title").textContent = viewInfo[view][0];
  byId("view-subtitle").textContent = viewInfo[view][1];
  refreshCurrentView();
}

function refreshCurrentView() {
  if (currentView === "chat") {
    refreshSessions();
    loadModelsAndAgents();
  } else if (currentView === "missions") {
    missionsView.refresh();
  } else if (currentView === "organization") {
    organizationView.refresh();
  } else if (currentView === "resources") {
    resourcesView.refresh();
  } else if (currentView === "security") {
    securityView.refresh();
  } else if (currentView === "settings") {
    settingsView.refresh();
  }
}

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => switchView(button.dataset.view));
});

byId("request-form").addEventListener("submit", sendMessage);
byId("message-input").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    byId("request-form").requestSubmit();
  }
});
byId("model-select").addEventListener("change", () => localStorage.setItem("jarvis-selected-model", byId("model-select").value));
byId("agent-select").addEventListener("change", () => localStorage.setItem("jarvis-selected-agent", byId("agent-select").value));
byId("new-session").addEventListener("click", () => {
  sessionId = newId();
  localStorage.setItem(sessionStorageKey, sessionId);
  clearConversation();
  setChatStatus("Nouvelle conversation.");
  renderSessions();
  byId("message-input").focus();
});
byId("refresh-sessions").addEventListener("click", refreshSessions);
byId("refresh-view").addEventListener("click", refreshCurrentView);
byId("sidebar-toggle").addEventListener("click", () => {
  document.querySelector(".app-shell").classList.toggle("sidebar-collapsed");
});

refreshRuntime();
refreshSessions();
loadModelsAndAgents();
restoreSession();
window.setInterval(refreshRuntime, 15000);
