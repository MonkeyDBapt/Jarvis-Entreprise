import { api } from "./api.js";
import { pulseAura, setAura, setListening } from "./aura.js";
import { curve, gauge } from "./charts.js";
import { inApp, openWindowsDictation, shareChoices } from "./desktop.js";
import { clock, gigabytes, isToday, shorten } from "./overview.js";
import { stopSpeech } from "./speech.js";
import { renderMarkdown } from "./markdown.js";
import { planCard } from "./plans.js";
import { byId, make, button, plural, toast } from "./ui.js";
import { initNotifications } from "./notifications.js";
import { initBodyView } from "./views/body.js";
import { initHomeView } from "./views/home.js";
import { getMemoryScope, initMemoryView } from "./views/memory.js";
import { initMissionsView } from "./views/missions.js";
import { initOrganizationView } from "./views/organization.js";
import { initResourcesView } from "./views/resources.js";
import { initSecurityView } from "./views/security.js";
import { initSettingsView } from "./views/settings.js";
import { initSkillsView } from "./views/skills.js";
import { initTasksView } from "./views/tasks.js";

const viewInfo = {
  home: ["Accueil", ""],
  chat: ["Conversation", ""],
  body: ["Corps", "Tout ce qui compose Valko, son état réel et ses connexions. Cliquez sur un élément."],
  missions: ["Missions", "Le planning des demandes découpées en étapes et des tâches à heure fixe."],
  organization: ["Agents et équipes", "Les pôles, les équipes et vos agents. Appartenir à une équipe ne donne aucune permission."],
  memory: ["Mémoire", "Ce que vous avez demandé à Valko de retenir. Chaque globe est un souvenir."],
  resources: ["Configuration", "Ce que Valko connaît. Figurer au catalogue n’autorise pas l’exécution."],
  security: ["Configuration", "Tout est refusé par défaut. Vous seul accordez les droits."],
  settings: ["Configuration", "Modèles, e-mails, dossiers et permissions de cet ordinateur."]
};
const DEFAULT_STATUS = "Entrée pour envoyer, Maj+Entrée pour une nouvelle ligne.";
const sessionStorageKey = "jarvis-session-id";
const configViews = ["settings", "security", "resources"];
const timesKey = "valko-answer-times";
let currentView = "home";
let sessionId = localStorage.getItem(sessionStorageKey) || newId();
let sessions = [];
let models = [];
let agents = [];
let busy = false;
let pending = null;
let restoreTicket = 0;

function newId() {
  return globalThis.crypto?.randomUUID
    ? globalThis.crypto.randomUUID()
    : Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}
localStorage.setItem(sessionStorageKey, sessionId);

function setChatStatus(message) {
  byId("chat-status").textContent = message;
}

function modelNote(model) {
  if (!model?.name) return "";
  const place = model.name + (model.online ? ", en ligne" : ", en local");
  return model.replaces ? place + ". " + model.replaces + " n’a pas répondu." : place;
}

function addMessage(role, content, note) {
  const text = String(content || "");
  if (!text) return;
  byId("chat-empty").hidden = true;
  const message = make("article", "message " + role);
  message.append(make("div", "message-role", role === "user" ? "Vous" : role === "error" ? "Erreur" : "Valko"));
  const body = make("div", "message-content");
  if (role === "assistant") {
    body.classList.add("markdown");
    body.append(renderMarkdown(text));
    message.append(body, copyButton(text));
    if (note) message.append(make("span", "message-model", note));
  } else {
    body.textContent = text;
    message.append(body);
  }
  const conversation = byId("conversation");
  conversation.insertBefore(message, byId("pending-message"));
  conversation.scrollTop = conversation.scrollHeight;
}

// A proposed tidy is decided right under the answer that describes it.
async function showPlan(id, session) {
  try {
    const plan = (await api.skills()).plans.find((item) => item.id === id);
    if (!plan || sessionId !== session) return;
    const messages = byId("conversation").querySelectorAll(".message.assistant");
    messages[messages.length - 1]?.append(planCard(plan, { compact: true, onChange: () => notifications.refresh() }));
    byId("conversation").scrollTop = byId("conversation").scrollHeight;
  } catch (error) {
    toast("Rangement indisponible ici : " + error.message + " Retrouvez-le sur l’accueil.", true);
  }
}

function copyButton(text) {
  const node = button("Copier", "quiet-button copy-button", async () => {
    try {
      await navigator.clipboard.writeText(text);
      node.textContent = "Copié";
    } catch {
      node.textContent = "Copie impossible";
    }
    window.setTimeout(() => { node.textContent = "Copier"; }, 1500);
  });
  return node;
}

function updateSendButton() {
  const node = byId("send-button");
  const label = busy ? "Arrêter" : "Envoyer";
  node.classList.toggle("stop", busy);
  node.disabled = busy && pending?.stopping === true;
  node.setAttribute("aria-label", label);
  node.title = label;
  node.querySelector("use").setAttribute("href", busy ? "#i-stop" : "#i-send");
}

async function stopRequest() {
  const request = pending;
  if (!request || request.stopping) return;
  request.stopping = true;
  updateSendButton();
  setChatStatus("Arrêt en cours…");
  try {
    await api.cancelRequest(request.id);
  } catch (error) {
    // The answer may have arrived meanwhile: there is nothing left to stop.
    if (pending !== request) return;
    request.stopping = false;
    updateSendButton();
    setChatStatus("Arrêt impossible : " + error.message);
  }
}

function receiveDelta(request, text) {
  request.partial = text === null ? "" : request.partial + text;
  if (request.partial) {
    setAura("answering");
    pulseAura(.3 + Math.min(text.length, 12) / 20);
  }
  if (request.drawing) return;
  request.drawing = true;
  window.setTimeout(() => {
    request.drawing = false;
    if (pending === request) updatePending();
  }, 80);
}

function hidePending() {
  byId("pending-message")?.remove();
}

function showPending() {
  hidePending();
  if (!pending || pending.sessionId !== sessionId) return;
  byId("chat-empty").hidden = true;
  const message = make("article", "message assistant pending");
  message.id = "pending-message";
  message.append(make("div", "message-role", "Valko"), make("div", "message-content", "Traitement en cours…"));
  const conversation = byId("conversation");
  conversation.append(message);
  conversation.scrollTop = conversation.scrollHeight;
  updatePending();
}

function updatePending() {
  const node = byId("pending-message");
  if (!node || !pending) return;
  const content = node.querySelector(".message-content");
  content.classList.toggle("markdown", Boolean(pending.partial));
  if (pending.partial) {
    if (pending.drawn === pending.partial && content.childElementCount) return;
    pending.drawn = pending.partial;
    const conversation = byId("conversation");
    const following = conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight < 60;
    content.replaceChildren(renderMarkdown(pending.partial));
    if (following) conversation.scrollTop = conversation.scrollHeight;
    return;
  }
  const seconds = Math.floor((Date.now() - pending.startedAt) / 1000);
  const hint = seconds < 30 ? "" : ". Un modèle local sans carte graphique peut demander plusieurs minutes.";
  content.textContent = "Traitement en cours… " + seconds + " s" + hint;
}

function clearConversation() {
  // The ticket invalidates any history request still in flight for another session.
  restoreTicket += 1;
  byId("conversation").querySelectorAll(".message").forEach((node) => node.remove());
  byId("chat-empty").hidden = false;
  byId("chat-steps").replaceChildren();
}

function openSession(id) {
  sessionId = id;
  localStorage.setItem(sessionStorageKey, sessionId);
  clearConversation();
  renderSessions();
  if (currentView !== "chat") switchView("chat");
  document.querySelector(".chat-list").classList.remove("open");
  byId("chat-list-toggle").setAttribute("aria-expanded", "false");
}

function renderSessions() {
  const list = byId("session-list");
  const query = byId("session-search").value.trim().toLowerCase();
  const shown = sessions.filter((item) => item.session_id && String(item.title || "").toLowerCase().includes(query));
  list.replaceChildren(...shown.map((item) => {
    const title = item.title || "Conversation";
    const active = item.session_id === sessionId;
    const row = button("", "session-row" + (active ? " active" : ""), async () => {
      openSession(item.session_id);
      await restoreSession();
    });
    const when = new Date(item.updated_at);
    const date = Number.isNaN(when.getTime()) ? "" : isToday(when) ? clock(when) : when.toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
    row.append(make("i", "", title.trim().charAt(0).toUpperCase()), make("strong", "", title),
      make("span", "", [date, item.message_count && plural(item.message_count, "échange")].filter(Boolean).join(", ")));
    row.title = title;
    if (active) row.setAttribute("aria-current", "true");
    return row;
  }));
  if (!shown.length) list.append(make("p", "muted small", sessions.length ? "Aucune conversation ne contient ces mots." : "Vos conversations apparaîtront ici."));
  byId("chat-title").textContent = sessions.find((item) => item.session_id === sessionId)?.title || (pending?.sessionId === sessionId ? shorten(pending.text) : "Nouvelle conversation");
}

// How long each answer took on this PC. Kept in this browser only.
function readTimes() {
  try {
    const times = JSON.parse(localStorage.getItem(timesKey) || "[]");
    return Array.isArray(times) ? times.filter((time) => Number.isFinite(time) && time >= 0) : [];
  } catch {
    return [];
  }
}

function renderTimes() {
  const times = readTimes();
  const last = times[times.length - 1];
  byId("chat-times-note").textContent = times.length ? "La dernière : " + last.toLocaleString("fr-FR") + " s" : "";
  byId("chat-times").replaceChildren(times.length > 1
    ? curve(times, ["#b14be8", "#3fc4f5"], "Durée des " + times.length + " dernières réponses, en secondes : " + times.join(", "))
    : make("p", "muted small", "La courbe apparaîtra après deux réponses."));
}

async function renderPcMemory() {
  let memory = null;
  try { memory = (await api.system()).memory; } catch {}
  const holder = byId("chat-memory");
  if (memory) holder.replaceChildren(gauge(memory.used / memory.total, memory.used / memory.total >= .85), make("p", "", gigabytes(memory.used) + " sur " + gigabytes(memory.total)));
  else holder.replaceChildren(make("p", "", "Indisponible"));
}

async function refreshSessions() {
  try {
    const data = await api.sessions();
    sessions = Array.isArray(data.sessions) ? data.sessions : [];
    renderSessions();
  } catch (error) {
    byId("session-list").replaceChildren(make("p", "muted small", "Historique indisponible : " + error.message));
  }
}

async function restoreSession() {
  const ticket = ++restoreTicket;
  try {
    const data = await api.sessionMessages(sessionId);
    if (ticket !== restoreTicket) return;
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
    if (pending && pending.sessionId === sessionId) {
      // This exchange is persisted only once answered, so redraw it from memory.
      addMessage("user", pending.text);
      showPending();
      setChatStatus("Valko traite la demande…");
      return;
    }
    setChatStatus(DEFAULT_STATUS);
  } catch (error) {
    if (ticket !== restoreTicket) return;
    setChatStatus("Historique indisponible : " + error.message);
  }
}

async function loadModelsAndAgents() {
  const modelSelect = byId("model-select");
  const agentSelect = byId("agent-select");
  try {
    const data = await api.models();
    models = Array.isArray(data.models) ? data.models : [];
    modelSelect.replaceChildren(new Option("Modèle : auto", ""));
    const groups = new Map();
    for (const model of models) {
      const provider = model.provider || "Autre";
      if (!groups.has(provider)) {
        const group = document.createElement("optgroup");
        group.label = provider;
        groups.set(provider, group);
        modelSelect.append(group);
      }
      const option = new Option((model.name || model.id) + (model.online ? " (en ligne)" : ""), model.id);
      groups.get(provider).append(option);
    }
    byId("model-note").hidden = true;
    modelSelect.title = models.length ? plural(models.length, "modèle déclaré", "modèles déclarés") : "Aucun modèle déclaré : Valko utilise celui de Hermes.";
    const saved = localStorage.getItem("jarvis-selected-model") || "";
    modelSelect.value = models.some((item) => item.id === saved) ? saved : "";
  } catch (error) {
    byId("model-note").textContent = error.message.replace(/^Valko model registry error:\s*/, "Modèles non configurés. ");
    byId("model-note").hidden = false;
  }

  try {
    const data = await api.agents();
    agents = Array.isArray(data.agents) ? data.agents : [];
    agentSelect.replaceChildren(new Option("Agent : auto", ""));
    for (const agent of agents) {
      if (!agent || typeof agent.id !== "string") continue;
      agentSelect.append(new Option(agent.name || agent.id, agent.id));
    }
    const saved = localStorage.getItem("jarvis-selected-agent") || "";
    agentSelect.value = agents.some((item) => item.id === saved) ? saved : "";
  } catch (error) {
    toast("Liste des agents indisponible : " + error.message, true);
  }
}

// A long request becomes a mission: its steps are shown beside the conversation.
async function showSteps(request) {
  if (sessionId !== request.sessionId) return;
  let missions = [];
  try { missions = (await api.missions(5)).missions || []; } catch { return; }
  const goal = request.text.slice(0, 4000).trim();
  const mission = missions.find((item) => item.goal === goal && Date.parse(item.updated_at) >= request.startedAt);
  if (!mission || sessionId !== request.sessionId) return;
  const marks = { completed: "good", running: "active", failed: "bad", cancelled: "idle", pending: "idle" };
  byId("chat-steps").replaceChildren(...(mission.steps || []).map((step) => {
    const row = make("li");
    row.title = step.objective || step.id;
    row.append(make("i", "mark " + (marks[step.status] ?? "warn")), make("span", "", step.objective || step.id));
    return row;
  }));
}

async function sendMessage(event) {
  event.preventDefault();
  if (busy) {
    // Enter submits without a submitter: only a click on the button stops the answer.
    if (event.submitter) await stopRequest();
    return;
  }
  const input = byId("message-input");
  const text = input.value;
  if (!text.trim()) return;
  const settings = getMemoryScope();
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(settings.user_id) ||
      (settings.project_id && !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(settings.project_id))) {
    toast("Les identifiants de portée mémoire sont invalides. Vérifiez l’écran Mémoire.", true);
    return;
  }

  addMessage("user", text);
  input.value = "";
  fitComposer();
  busy = true;
  // An older history response must not erase the message that was just sent.
  restoreTicket += 1;
  const request = { id: newId(), sessionId, text, partial: "", startedAt: Date.now(), ticket: restoreTicket };
  pending = request;
  showPending();
  byId("chat-steps").replaceChildren();
  renderSessions();
  const timer = window.setInterval(updatePending, 1000);
  const stepsTimer = window.setInterval(() => { if (!document.hidden) showSteps(request); }, 5000);
  updateSendButton();
  setChatStatus("Valko traite la demande…");
  stopSpeech();
  setAura("thinking");
  try {
    const result = await api.sendRequest({
      request_id: request.id,
      message: text,
      session_id: sessionId,
      preferences: settingsView.getPreferences(),
      model_selection_id: byId("model-select").value || null,
      agent_id: byId("agent-select").value || null,
      user_id: settings.user_id || null,
      project_id: settings.project_id || null
    }, (delta) => receiveDelta(request, delta));
    if (result.cancelled) {
      pending = null;
      if (sessionId === request.sessionId) {
        hidePending();
        if (request.partial) addMessage("assistant", request.partial);
        const restored = !input.value;
        if (restored) input.value = text;
        fitComposer();
        setChatStatus("Demande arrêtée." + (restored ? " Votre message est conservé dans la zone de saisie." : ""));
      }
      return;
    }
    if (!result.success) throw new Error(result.error || "La requête n’a pas abouti.");
    const answer = result.payload?.response ?? result.payload?.text ?? "";
    pending = null;
    localStorage.setItem(timesKey, JSON.stringify([...readTimes(), Math.round((Date.now() - request.startedAt) / 100) / 10].slice(-20)));
    renderTimes();
    renderPcMemory();
    setAura("");
    if (sessionId === request.sessionId) {
      hidePending();
      if (restoreTicket === request.ticket) {
        addMessage("assistant", answer || "Valko a terminé la requête sans texte de réponse.", modelNote(result.payload?.model));
      } else {
        // The user left and came back meanwhile: the saved history is the reference.
        await restoreSession();
      }
      if (result.payload?.plan_id) showPlan(result.payload.plan_id, request.sessionId);
      // The list of sources is made to be read, not heard.
      settingsView.speak(answer.split("\n\n**Source")[0]);
      setChatStatus(DEFAULT_STATUS);
    } else {
      toast("La réponse est arrivée dans la conversation précédente. Ouvrez-la depuis l’historique.");
    }
    await refreshSessions();
  } catch (error) {
    pending = null;
    if (sessionId === request.sessionId) {
      hidePending();
      addMessage("error", error.message);
      if (!input.value) input.value = text;
      fitComposer();
      setChatStatus("Erreur pendant le traitement. Votre message est conservé dans la zone de saisie.");
    } else {
      toast("La demande de la conversation précédente a échoué : " + error.message, true);
    }
  } finally {
    window.clearInterval(timer);
    window.clearInterval(stepsTimer);
    showSteps(request);
    if (byId("aura").dataset.state !== "speaking") setAura("");
    busy = false;
    updateSendButton();
    notifications.refresh();
    if (currentView === "chat") input.focus();
  }
}

async function refreshRuntime() {
  try {
    let data;
    try {
      data = await api.ready();
    } catch (error) {
      // /ready answers 503 with a diagnostic when only the Hermes engine is missing.
      if (error.payload?.status !== "not_ready") throw error;
      data = error.payload;
    }
    const ready = data.status === "ready";
    byId("runtime-label").title = ready ? "" : (data.runtime?.reason || "");
    byId("runtime-dot").className = "status-dot " + (ready ? "ready" : "error");
    byId("runtime-label").textContent = ready ? "Moteur prêt" : "Moteur Hermes non installé";
  } catch {
    byId("runtime-dot").className = "status-dot error";
    byId("runtime-label").textContent = "Valko ne répond plus";
  }
}

byId("boot-error").remove();

const missionsView = initMissionsView();
async function openConversation(id) {
  openSession(id);
  await restoreSession();
}
const tasksView = initTasksView({ openConversation });
const organizationView = initOrganizationView();
const resourcesView = initResourcesView();
const securityView = initSecurityView();
const skillsView = initSkillsView();
const memoryView = initMemoryView({ openConversation });
const settingsView = initSettingsView({
  security: securityView, skills: skillsView, reloadModels: loadModelsAndAgents, stopAnswer: stopRequest, isBusy: () => busy
});
const homeView = initHomeView({
  open: openView, decide: decideOnce, scope: getMemoryScope, isActive: () => currentView === "home", isBusy: () => busy,
  ask(text) {
    // A request already running keeps its conversation: the new text waits in the message box.
    if (!busy) openSession(newId());
    else switchView("chat");
    const input = byId("message-input");
    if (busy) input.value = input.value.trim() ? input.value + "\n" + text : text;
    else input.value = text;
    fitComposer();
    input.focus();
    if (busy) toast("Valko termine d’abord la demande en cours. Votre texte vous attend ici.");
    else byId("request-form").requestSubmit();
  }
});
const bodyView = initBodyView({
  open: openView, decide: decideOnce, scope: getMemoryScope,
  isActive: () => currentView === "body", isBusy: () => busy,
  async chooseModel(id) {
    await loadModelsAndAgents();
    byId("model-select").value = id;
    localStorage.setItem("jarvis-selected-model", byId("model-select").value);
    openView("chat");
    byId("message-input").focus();
  }
});
const notifications = initNotifications({ open: openView, onApprovals: securityView.showPendingCount });

async function decideOnce(item, approve) {
  const decided = await securityView.decide(item, approve, "once", 900);
  if (decided) notifications.refresh();
  return decided;
}

// Opens a view on one of its elements: a mission, an agent to edit, or a part of the page.
async function openView(view, target) {
  if (view === "missions" && typeof target === "string") missionsView.select(target);
  switchView(view);
  if (view === "missions" && target?.newTask) tasksView.create();
  if (view === "organization" && target !== undefined) organizationView.edit(target);
  if (view === "memory" && target) memoryView.select(target);
  if ((view === "settings" || view === "security") && target) {
    // The lists above push the target down once they are filled.
    if (view === "security") await securityView.refresh();
    else await settingsView.refresh();
    if (currentView === view) byId(target).closest(".surface").scrollIntoView({ block: "start" });
  }
}

function switchView(view) {
  if (!viewInfo[view]) return;
  currentView = view;
  document.querySelectorAll("[data-panel]").forEach((panel) => {
    const active = panel.dataset.panel === view;
    panel.classList.toggle("active", active);
    panel.hidden = !active;
  });
  document.documentElement.dataset.screen = configViews.includes(view) ? "settings" : view;
  document.querySelectorAll("[data-view]").forEach((button) => {
    // The three configuration screens share one entry in the navigation.
    const active = button.dataset.view === view || (button.dataset.view === "settings" && button.classList.contains("nav-item") && configViews.includes(view));
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  byId("main").scrollTop = 0;
  document.title = view === "home" ? "Valko" : viewInfo[view][0] + " · Valko";
  // The home view writes its own greeting.
  if (view !== "home") {
    byId("view-title").textContent = viewInfo[view][0];
    byId("view-subtitle").textContent = viewInfo[view][1];
  }
  refreshCurrentView();
}

function refreshCurrentView() {
  if (currentView === "home") {
    homeView.refresh();
  } else if (currentView === "body") {
    bodyView.refresh();
  } else if (currentView === "chat") {
    refreshSessions();
    loadModelsAndAgents();
    renderTimes();
    renderPcMemory();
  } else if (currentView === "missions") {
    missionsView.refresh();
    tasksView.refresh();
  } else if (currentView === "organization") {
    organizationView.refresh();
  } else if (currentView === "memory") {
    memoryView.refresh();
  } else if (currentView === "resources") {
    resourcesView.refresh();
  } else if (currentView === "security") {
    securityView.refresh();
  } else if (currentView === "settings") {
    settingsView.refresh();
    skillsView.refresh();
  }
}

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => {
    switchView(button.dataset.view);
  });
});

document.querySelectorAll("[data-open]").forEach((button) => {
  button.addEventListener("click", () => openView(button.dataset.open));
});
byId("home-dictate").addEventListener("click", () => {
  openView("chat");
  byId(localDictationAvailable ? "local-dictation-toggle" : "dictation-toggle").click();
});

byId("request-form").addEventListener("submit", sendMessage);
byId("message-input").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    byId("request-form").requestSubmit();
  }
});
byId("model-select").addEventListener("change", () => localStorage.setItem("jarvis-selected-model", byId("model-select").value));
byId("agent-select").addEventListener("change", () => localStorage.setItem("jarvis-selected-agent", byId("agent-select").value));
byId("new-session").addEventListener("click", () => {
  openSession(newId());
  setChatStatus(DEFAULT_STATUS);
  byId("message-input").focus();
});
byId("refresh-view").addEventListener("click", refreshCurrentView);

byId("chat-list-toggle").addEventListener("click", () => {
  const visible = document.querySelector(".chat-list").classList.toggle("open");
  byId("chat-list-toggle").setAttribute("aria-expanded", String(visible));
});
byId("session-search").addEventListener("input", renderSessions);

// The message box grows with its content, up to the height set in the stylesheet.
function fitComposer() {
  const input = byId("message-input");
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
}
byId("message-input").addEventListener("input", fitComposer);

document.querySelectorAll("[data-prompt]").forEach((suggestion) => {
  suggestion.addEventListener("click", () => {
    const input = byId("message-input");
    input.value = suggestion.dataset.prompt;
    fitComposer();
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  });
});

let browserRecognition = null;
let browserListening = false;
let hearingTimer = null;
let localRecording = null;
let localDictationAvailable = false;

function appendTranscript(transcript) {
  const input = byId("message-input");
  const prefix = input.value.trim();
  input.value = prefix ? prefix + " " + transcript : transcript;
  fitComposer();
  input.focus();
  setChatStatus("Dictée ajoutée. Vérifiez le texte avant de l’envoyer.");
}

function initBrowserDictation() {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const button = byId("dictation-toggle");
  if (inApp) {
    // The recognition of the browser does not exist in Valko.exe.
    button.title = "Ouvre la dictée de Windows (touches Windows + H), qui peut utiliser un service en ligne de Microsoft.";
    button.addEventListener("click", () => {
      stopSpeech();
      byId("message-input").focus();
      openWindowsDictation();
      setChatStatus("Dictée de Windows ouverte. Parlez, puis vérifiez le texte avant de l’envoyer.");
    });
    return;
  }
  if (!Recognition) {
    button.hidden = true;
    return;
  }
  try { browserRecognition = new Recognition(); } catch { browserRecognition = null; }
  if (!browserRecognition) {
    button.disabled = true;
    return;
  }
  browserRecognition.continuous = false;
  browserRecognition.interimResults = false;
  browserRecognition.maxAlternatives = 1;
  // The browser does not give the volume, only whether it hears someone.
  const hearing = (active) => {
    window.clearInterval(hearingTimer);
    hearingTimer = active ? window.setInterval(() => pulseAura(.3 + Math.random() * .7), 130) : null;
  };
  browserRecognition.onspeechstart = () => hearing(true);
  browserRecognition.onspeechend = () => hearing(false);
  browserRecognition.onstart = () => {
    browserListening = true;
    setListening(true);
    button.textContent = "Arrêter";
    button.setAttribute("aria-pressed", "true");
    setChatStatus("Dictée navigateur active. Le navigateur peut utiliser un service vocal externe.");
  };
  browserRecognition.onresult = (event) => {
    const transcript = event.results?.[0]?.[0]?.transcript;
    if (typeof transcript === "string" && transcript.trim()) appendTranscript(transcript.trim());
  };
  browserRecognition.onerror = (event) => {
    setChatStatus("Dictée indisponible (" + (event.error || "erreur") + ").");
  };
  browserRecognition.onend = () => {
    browserListening = false;
    hearing(false);
    // The local dictation may just have taken over.
    setListening(Boolean(localRecording));
    button.textContent = "Dicter";
    button.setAttribute("aria-pressed", "false");
  };
  button.addEventListener("click", () => {
    if (browserListening) {
      browserRecognition.stop();
      return;
    }
    // The microphone would otherwise hear Valko reading its answer.
    stopSpeech();
    browserRecognition.lang = settingsView.getPreferences().language === "en" ? "en-US" : "fr-FR";
    try { browserRecognition.start(); } catch { setChatStatus("Impossible de démarrer la dictée navigateur."); }
  });
}

function resampleAudio(samples, sourceRate, targetRate) {
  if (sourceRate === targetRate) return samples;
  const outputLength = Math.max(1, Math.round(samples.length * targetRate / sourceRate));
  const output = new Float32Array(outputLength);
  const ratio = sourceRate / targetRate;
  for (let index = 0; index < outputLength; index += 1) {
    const position = index * ratio;
    const left = Math.min(Math.floor(position), samples.length - 1);
    const right = Math.min(left + 1, samples.length - 1);
    const fraction = position - left;
    output[index] = samples[left] * (1 - fraction) + samples[right] * fraction;
  }
  return output;
}

function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const writeText = (offset, value) => {
    for (let index = 0; index < value.length; index += 1) view.setUint8(offset + index, value.charCodeAt(index));
  };
  writeText(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeText(8, "WAVE");
  writeText(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeText(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let index = 0; index < samples.length; index += 1) {
    const value = Math.max(-1, Math.min(1, samples[index]));
    view.setInt16(44 + index * 2, value < 0 ? value * 0x8000 : value * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

async function startLocalDictation() {
  if (!localDictationAvailable) {
    setChatStatus("Dictée locale non configurée. Installez et configurez Whisper.cpp et son modèle.");
    return;
  }
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!navigator.mediaDevices?.getUserMedia || !AudioContextClass) {
    setChatStatus("Ce navigateur ne permet pas la capture audio locale.");
    return;
  }
  let stream = null;
  let context = null;
  try {
    if (browserListening && browserRecognition) browserRecognition.stop();
    stopSpeech();
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true }
    });
    context = new AudioContextClass();
    const source = context.createMediaStreamSource(stream);
    const processor = context.createScriptProcessor(4096, 1, 1);
    const silentGain = context.createGain();
    silentGain.gain.value = 0;
    const chunks = [];
    processor.onaudioprocess = (event) => {
      const samples = new Float32Array(event.inputBuffer.getChannelData(0));
      chunks.push(samples);
      let energy = 0;
      for (const sample of samples) energy += sample * sample;
      // A normal voice has a mean level of about 0.1; background noise stays under 0.01.
      const volume = Math.sqrt(energy / samples.length);
      pulseAura(volume < .01 ? 0 : Math.sqrt(volume * 5));
    };
    source.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(context.destination);
    localRecording = { stream, context, source, processor, silentGain, chunks, sampleRate: context.sampleRate, timer: null };
    localRecording.timer = window.setTimeout(() => {
      if (localRecording) {
        setChatStatus("Limite de 60 secondes atteinte. Transcription locale en cours…");
        stopLocalDictation();
      }
    }, 60000);
    byId("local-dictation-toggle").textContent = "Arrêter dictée locale";
    byId("local-dictation-toggle").setAttribute("aria-pressed", "true");
    setListening(true);
    setChatStatus("Microphone actif. L’audio sera transmis uniquement à l’API locale.");
  } catch (error) {
    if (stream) stream.getTracks().forEach((track) => track.stop());
    if (context && context.state !== "closed") {
      try { await context.close(); } catch {}
    }
    setChatStatus("Accès microphone refusé ou indisponible : " + error.message);
  }
}

async function stopLocalDictation() {
  if (!localRecording) return;
  const recording = localRecording;
  localRecording = null;
  setListening(false);
  window.clearTimeout(recording.timer);
  recording.processor.onaudioprocess = null;
  try { recording.source.disconnect(); } catch {}
  try { recording.processor.disconnect(); } catch {}
  try { recording.silentGain.disconnect(); } catch {}
  recording.stream.getTracks().forEach((track) => track.stop());
  try { await recording.context.close(); } catch {}
  byId("local-dictation-toggle").textContent = "Dictée locale";
  byId("local-dictation-toggle").setAttribute("aria-pressed", "false");

  const totalLength = recording.chunks.reduce((total, chunk) => total + chunk.length, 0);
  if (!totalLength) {
    setChatStatus("Aucun son capturé.");
    return;
  }
  const combined = new Float32Array(totalLength);
  let offset = 0;
  for (const chunk of recording.chunks) {
    combined.set(chunk, offset);
    offset += chunk.length;
  }
  const wav = encodeWav(resampleAudio(combined, recording.sampleRate, 16000), 16000);
  if (wav.size > 12 * 1024 * 1024) {
    setChatStatus("Audio trop volumineux. Réduisez la durée de la dictée.");
    return;
  }
  setChatStatus("Transcription locale en cours…");
  try {
    const result = await api.transcribe(wav);
    const transcript = String(result.text || "").trim();
    if (!transcript) throw new Error("Aucun texte reconnu.");
    appendTranscript(transcript);
  } catch (error) {
    setChatStatus("Dictée locale impossible : " + error.message);
  }
}

async function initLocalDictation() {
  const button = byId("local-dictation-toggle");
  try {
    const status = await api.voiceStatus();
    localDictationAvailable = status.transcription_available === true;
  } catch {
    localDictationAvailable = false;
  }
  button.hidden = !localDictationAvailable;
  if (localDictationAvailable) byId("home-dictate").hidden = false;
  button.title = localDictationAvailable
    ? "Capture locale, transcription Whisper.cpp locale."
    : "Nécessite Whisper.cpp et son modèle local déjà installés et configurés.";
  button.addEventListener("click", () => {
    if (localRecording) stopLocalDictation();
    else startLocalDictation();
  });
}

byId("aura").addEventListener("click", () => {
  if (browserListening) browserRecognition.stop();
  if (localRecording) stopLocalDictation();
});

initBrowserDictation();
initLocalDictation();
byId("home-dictate").hidden = byId("dictation-toggle").hidden && byId("local-dictation-toggle").hidden;
refreshRuntime();
refreshSessions();
loadModelsAndAgents();
restoreSession();
homeView.refresh();
byId("home-input").focus();
// Valko works without it: only display choices would be missing.
shareChoices().catch(() => {});

function refreshInBackground() {
  // Nobody looks at a hidden tab: the processor is better left to the model.
  if (document.hidden) return;
  refreshRuntime();
  notifications.refresh();
  if (currentView === "home") homeView.refresh();
  if (currentView === "body") bodyView.refresh();
}
window.setInterval(refreshInBackground, 15000);
document.addEventListener("visibilitychange", refreshInBackground);
