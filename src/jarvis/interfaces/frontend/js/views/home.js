import { ASSISTANT, clock, describeApproval, gigabytes, isToday, missionStates, modelsInMemory, readHome, shorten } from "../overview.js";
import { createScene } from "../scene.js";
import { button, byId, emptyNote, icon, make, plural } from "../ui.js";
import { categoryColor } from "./memory.js";

const NEARLY_FULL = .85;
const MAX_APPROVALS = 3;
const MAX_AGENTS = 8;
const MAX_MEMORIES = 3;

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

// Three quarters of a circle, filled like the memory of the PC.
function gauge(share, full) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 120 120");
  svg.setAttribute("class", "gauge" + (full ? " full" : ""));
  svg.setAttribute("aria-hidden", "true");
  for (const [name, length] of [["track", 75], ["fill", 75 * share]]) {
    const arc = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    for (const [key, value] of Object.entries({ cx: 60, cy: 60, r: 50, pathLength: 100, transform: "rotate(135 60 60)", class: name, "stroke-dasharray": length + " 100" })) arc.setAttribute(key, value);
    svg.append(arc);
  }
  const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
  text.setAttribute("x", 60);
  text.setAttribute("y", 68);
  text.textContent = Math.round(share * 100) + " %";
  svg.append(text);
  return svg;
}

export function initHomeView({ open, ask, decide, scope, isActive, isBusy }) {
  createScene(byId("home-scene"), { isBusy });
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
    const card = make("section", "surface request-card");
    const actions = make("div", "form-actions");
    const answer = async (approve) => {
      if (await decide(item, approve)) refresh();
    };
    actions.append(
      button("Autoriser une fois", "primary-button", () => answer(true)),
      button("Refuser", "secondary-button", () => answer(false)),
      button("Autres choix", "quiet-button", () => open("security"))
    );
    card.append(make("h2", "", who + " attend votre accord"), make("p", "", wish + " Rien n’est fait avant votre réponse."), actions);
    return card;
  }

  function renderWaiting(data) {
    const cards = (data.approvals || []).slice(0, MAX_APPROVALS).map((item) => approvalCard(item, data));
    const hidden = (data.approvals || []).length - cards.length;
    if (hidden > 0) cards.push(button("Voir " + plural(hidden, "autre demande", "autres demandes"), "secondary-button", () => open("security")));
    byId("home-waiting").replaceChildren(...cards);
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

  function renderCore(data) {
    const model = modelsInMemory(data.system)[0];
    byId("home-core-title").textContent = !data.system ? "Valko ne répond plus" : !data.system.engine.ready ? "Moteur manquant" : isBusy() ? "Valko travaille" : "Valko est prêt";
    byId("home-core-note").textContent = model ? model.name + " en mémoire, sur ce PC" : "Aucun modèle en mémoire pour l’instant";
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
    draw("waiting", renderWaiting, data, data.approvals, data.agents);
    draw("day", renderDay, data, new Date().toDateString(), data.missions, data.tasks);
    draw("state", renderState, data, data.system, data.voice);
    draw("agents", renderAgents, data, data.agents, data.approvals);
    draw("memories", renderMemories, data, data.memories);
    renderCore(data);
  }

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
