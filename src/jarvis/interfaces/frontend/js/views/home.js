import { gauge } from "../charts.js";
import { ASSISTANT, clock, describeApproval, gigabytes, isToday, missionStates, modelsInMemory, readHome, shorten } from "../overview.js";
import { planCard } from "../plans.js";
import { drawBrain, fitCanvas } from "../scene.js";
import { button, byId, emptyNote, formatDate, icon, make, plural } from "../ui.js";
import { categoryColor } from "./memory.js";

const NEARLY_FULL = .85;
const MAX_APPROVALS = 3;
const MAX_AGENTS = 8;
const MAX_MEMORIES = 3;
const MAX_NEWS = 3;
const MAX_TASKS = 5;
const MAX_UPCOMING = 5;
const taskStates = { active: ["Active", "good"], running: ["En cours", "active"], paused: ["En pause", ""], succeeded: ["Terminée", ""], failed: ["Échec", "bad"] };
const repeats = { hourly: "Toutes les heures", daily: "Tous les jours", weekly: "Toutes les semaines" };

function dayRow(time, title, detail, [label, tone], onClick) {
  const row = button("", "day-row " + tone, onClick);
  const text = make("span", "day-text");
  text.append(make("strong", "", title), make("span", "", detail));
  text.append(make("span", "day-state " + tone, label));
  row.append(make("time", "", clock(time)), text);
  return { time: Date.parse(time), row };
}

function stateRow(label, value, detail, tone = "") {
  const row = make("div", "state-row");
  row.append(make("span", "state-label", label), make("strong", tone, value), make("p", "", detail));
  return row;
}

export function initHomeView({ open, ask, decide, scope, isActive }) {
  let ticket = 0;
  const drawn = {};

  // Drawing again only what changed keeps the focus, and spares the processor.
  function draw(part, render, data, ...sources) {
    const signature = JSON.stringify(sources);
    if (drawn[part] === signature) return;
    drawn[part] = signature;
    render(data);
  }

  function approvalCard(item, data) {
    const { who, wish } = describeApproval(item, data.agents);
    const card = make("section", "home-line request-card");
    const actions = make("div", "form-actions");
    const answer = async (approve) => {
      if (await decide(item, approve)) refresh();
    };
    actions.append(
      button("Autoriser une fois", "primary-button", () => answer(true)),
      button("Refuser", "secondary-button", () => answer(false)),
      button("Autres choix", "quiet-button", () => open("security"))
    );
    card.append(make("strong", "", who + " attend votre accord"), make("p", "", wish + " Rien n’est fait avant votre réponse."), actions);
    return card;
  }

  function line(title, detail, tone, onClick) {
    const row = button("", "home-line", onClick);
    const text = make("span");
    text.append(make("strong", "", title), make("small", "", detail));
    row.append(make("i", "mark " + tone), text);
    return row;
  }

  // What needs an answer first, then what ended lately.
  function renderWaiting(data) {
    const cards = (data.approvals || []).slice(0, MAX_APPROVALS).map((item) => approvalCard(item, data));
    const hidden = (data.approvals || []).length - cards.length;
    const plans = (data.plans || []).filter((plan) => plan.status === "pending").slice(0, MAX_APPROVALS);
    cards.unshift(...plans.map((plan) => planCard(plan)));
    if (hidden > 0) cards.push(button("Voir " + plural(hidden, "autre demande", "autres demandes"), "secondary-button", () => open("security")));
    const titles = { completed: ["Mission terminée", "good"], failed: ["Mission en échec", "bad"], timed_out: ["Mission hors délai", "bad"], waiting_approval: ["Mission en attente d’un accord", "warn"], waiting_reconciliation: ["Mission à vérifier", "warn"], running: ["Mission en cours", ""] };
    for (const mission of (data.missions || []).filter((item) => titles[item.status]).slice(0, MAX_NEWS)) {
      const [title, tone] = titles[mission.status];
      cards.push(line(title, shorten(mission.goal), tone, () => open("missions", mission.id)));
    }
    byId("home-waiting").replaceChildren(...cards);
    if (!cards.length) byId("home-waiting").append(emptyNote(data.missions ? "Rien à voir. Les accords à donner et les missions apparaîtront ici." : "Activité indisponible."));
  }

  function renderTasks({ tasks }) {
    const holder = byId("home-tasks");
    holder.replaceChildren(...(tasks || []).slice(0, MAX_TASKS).map((task) => {
      const row = make("div", "home-row");
      const [picture, text] = [make("i"), make("span")];
      const [label, tone] = taskStates[task.status] || [task.status, ""];
      picture.append(icon(task.repeat ? "clock" : "doc"));
      text.append(make("strong", "", shorten(task.message)), make("small", "", (repeats[task.repeat] || "Une seule fois") +
        (task.status === "active" && task.next_run_at ? ", prochaine le " + formatDate(task.next_run_at) : "")));
      row.append(picture, text, make("span", "badge " + tone, label));
      return row;
    }));
    if (!tasks?.length) holder.append(emptyNote(tasks ? "Aucune automatisation. Valko peut envoyer une demande à votre place, une fois ou régulièrement." : "Tâches indisponibles."));
  }

  function renderUpcoming({ tasks }) {
    const holder = byId("home-upcoming");
    const next = (tasks || []).filter((task) => task.status === "active" && task.next_run_at)
      .sort((a, b) => Date.parse(a.next_run_at) - Date.parse(b.next_run_at)).slice(0, MAX_UPCOMING);
    holder.replaceChildren(...next.map((task) => line(shorten(task.message, 70), isToday(task.next_run_at)
      ? "Aujourd’hui à " + clock(task.next_run_at)
      : new Date(task.next_run_at).toLocaleString("fr-FR", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }), "", () => open("missions"))));
    if (!next.length) holder.append(emptyNote(tasks ? "Rien de prévu pour les prochains jours." : "Rappels indisponibles."));
  }

  function paintPicture() {
    const canvas = byId("home-picture");
    const [width, height] = [canvas.clientWidth, canvas.clientHeight];
    if (width) drawBrain(fitCanvas(canvas, width, height), width / 2, height / 2 + 5, height * .52);
  }

  function renderDay(data) {
    const day = byId("home-day");
    if (!data.missions && !data.tasks) {
      day.replaceChildren(emptyNote("Activité indisponible."));
      return;
    }
    const rows = [];
    for (const mission of data.missions || []) {
      if (!isToday(mission.updated_at)) continue;
      const done = mission.steps.filter((step) => step.status === "completed").length;
      rows.push(dayRow(mission.updated_at, shorten(mission.goal), "Mission, " + done + " sur " + plural(mission.steps.length, "étape"),
        missionStates[mission.status] || [mission.status, ""], () => open("missions", mission.id)));
    }
    for (const task of data.tasks || []) {
      const openTask = () => open("missions");
      if (task.status === "running") {
        rows.push(dayRow(new Date(), shorten(task.message), "Tâche planifiée", ["En cours", "active"], openTask));
      } else if (isToday(task.last_run_at)) {
        rows.push(dayRow(task.last_run_at, shorten(task.message), shorten(task.last_error || "Tâche planifiée", 140),
          task.last_error ? ["Échec", "bad"] : ["Terminée", "good"], openTask));
      }
      if (task.status === "active" && isToday(task.next_run_at)) {
        rows.push(dayRow(task.next_run_at, shorten(task.message), "Tâche planifiée", ["Prévue", ""], openTask));
      }
    }
    rows.sort((a, b) => a.time - b.time);
    day.replaceChildren(...rows.map((item) => item.row));
    if (!rows.length) day.append(emptyNote("Rien aujourd’hui. Les missions et les tâches planifiées apparaîtront ici."));
  }

  function renderState({ system, voice }) {
    const node = byId("home-state");
    if (!system) {
      node.replaceChildren(emptyNote("État indisponible."));
      return;
    }
    const rows = [stateRow("Moteur Hermes", system.engine.ready ? "Prêt" : "Non installé",
      system.engine.ready ? (system.engine.version ? "Version " + system.engine.version : "Installé") : "Relancez la commande d’installation.",
      system.engine.ready ? "" : "bad")];

    const loaded = modelsInMemory(system);
    const installed = system.ollama.models.length;
    if (!system.ollama.reachable) rows.push(stateRow("Ollama", "Ne répond pas", "Ouvrez Ollama pour utiliser un modèle local.", "warn"));
    else if (loaded.length) rows.push(stateRow("Modèle", loaded.map((model) => model.name).join(", "), "En mémoire, en local"));
    else rows.push(stateRow("Modèle", installed ? "Au repos" : "Aucun", installed
      ? plural(installed, "modèle installé", "modèles installés") + ". Le premier message sera plus lent."
      : "Aucun modèle n’est installé dans Ollama.", installed ? "" : "warn"));

    if (system.memory) {
      const { used, total } = system.memory;
      const full = used / total >= NEARLY_FULL;
      const text = make("div");
      text.append(make("span", "state-label", "Mémoire du PC"), make("strong", "", gigabytes(used)), make("span", "", "utilisés sur " + gigabytes(total)),
        make("p", full ? "warn" : "", full ? "Presque pleine. Fermez des onglets si Valko ralentit." : gigabytes(total - used) + " libres"));
      const row = make("div", "gauge-row");
      row.append(gauge(used / total, full), text);
      rows.unshift(row);
    }
    if (voice) rows.push(stateRow("Voix", voice.synthesis_available ? "Prête" : "Navigateur",
      voice.synthesis_available ? "Voix naturelle, en local" : "La voix naturelle n’est pas installée."));
    rows.push(stateRow("Version", system.version, "Mises à jour vérifiées quand vous cliquez"));
    node.replaceChildren(...rows);
  }

  function renderAgents({ agents, approvals }) {
    const holder = byId("home-agents");
    if (!agents) {
      holder.replaceChildren(emptyNote("Agents indisponibles."));
      return;
    }
    const card = (agent, onClick) => {
      const waiting = (approvals || []).some((item) => item.subject_id === agent.id);
      const [state, tone] = agent.enabled === false ? ["Désactivé", ""] : waiting ? ["Attend un accord", "warn"] : ["Actif", "good"];
      const node = button("", "agent-card", onClick);
      node.append(icon("agent"), make("strong", "", agent.name), make("span", tone, state));
      return node;
    };
    const cards = [card({ id: ASSISTANT, name: "Valko Assistant" }, () => open("chat"))];
    const room = agents.length > MAX_AGENTS - 1 ? MAX_AGENTS - 2 : agents.length;
    cards.push(...agents.slice(0, room).map((agent) => card(agent, () => open("organization", agent.id))));
    if (room < agents.length) {
      const more = button("", "agent-card", () => open("organization"));
      more.append(icon("organization"), make("strong", "", "+ " + (agents.length - room)), make("span", "", "Tout afficher"));
      cards.push(more);
    }
    holder.replaceChildren(...cards);
  }

  function renderMemories({ memories }) {
    const holder = byId("home-memories");
    holder.replaceChildren(...(memories || []).slice(0, MAX_MEMORIES).map((item) => {
      const row = button("", "memory-line", () => open("memory", item.id));
      const mark = make("i", "mark");
      mark.style.background = categoryColor(item.category);
      row.append(mark, make("span", "", shorten(item.content, 110)));
      return row;
    }));
    if (!memories?.length) holder.append(emptyNote(memories ? "Rien à retenir pour l’instant. Ajoutez ce que Valko doit savoir de vous." : "Mémoire indisponible."));
  }

  function summary({ system, approvals }) {
    if (!system) return "Valko ne répond plus. Relancez-le, puis rechargez cette page.";
    const waiting = approvals?.length
      ? " " + plural(approvals.length, "demande attend", "demandes attendent") + " votre accord."
      : "";
    return (system.engine.ready ? "Valko est prêt." : "Le moteur Hermes n’est pas installé.") + waiting;
  }

  async function refresh() {
    const current = ++ticket;
    const data = await readHome(scope());
    if (current !== ticket || !isActive()) return;
    byId("view-title").textContent = new Date().getHours() >= 18 ? "Bonsoir" : "Bonjour";
    byId("view-subtitle").textContent = summary(data);
    draw("waiting", renderWaiting, data, data.approvals, data.agents, data.missions, data.plans);
    draw("day", renderDay, data, new Date().toDateString(), data.missions, data.tasks);
    draw("tasks", renderTasks, data, data.tasks);
    draw("upcoming", renderUpcoming, data, new Date().toDateString(), data.tasks);
    draw("state", renderState, data, data.system, data.voice);
    draw("agents", renderAgents, data, data.agents, data.approvals);
    draw("memories", renderMemories, data, data.memories);
  }

  byId("home-task-new").addEventListener("click", () => open("missions", { newTask: true }));
  new ResizeObserver(paintPicture).observe(byId("home-picture"));
  byId("home-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = byId("home-input");
    const text = input.value;
    if (!text.trim()) return;
    input.value = "";
    ask(text);
  });
  return { refresh };
}
