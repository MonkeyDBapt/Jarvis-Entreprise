import { clock, describeApproval, gigabytes, isToday, missionStates, modelsInMemory, readHome, shorten } from "../overview.js";
import { button, byId, emptyNote, make, plural } from "../ui.js";

const NEARLY_FULL = .85;
const MAX_APPROVALS = 3;

function dayRow(time, title, detail, [label, tone], onClick) {
  const row = button("", "day-row", onClick);
  const text = make("span", "day-text");
  text.append(make("strong", "", title), make("span", "", detail));
  row.append(make("time", "", clock(time)), text, make("span", "day-state " + tone, label));
  return { time: Date.parse(time), row };
}

function stateRow(label, value, detail, tone = "") {
  const row = make("div", "state-row");
  row.append(make("span", "state-label", label), make("strong", tone, value), make("p", "", detail));
  return row;
}

export function initHomeView({ open, ask, decide, isActive }) {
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

  function renderState({ system, voice, agents }) {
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
      const row = stateRow("Mémoire du PC", gigabytes(used) + " sur " + gigabytes(total),
        full ? "Presque pleine. Fermez des onglets si Valko ralentit." : gigabytes(total - used) + " libres");
      const meter = make("div", "meter" + (full ? " full" : ""));
      const fill = make("span");
      fill.style.width = Math.round(used / total * 100) + "%";
      meter.append(fill);
      row.insertBefore(meter, row.lastChild);
      rows.push(row);
    }
    if (voice) rows.push(stateRow("Voix", voice.synthesis_available ? "Prête" : "Navigateur",
      voice.synthesis_available ? "Voix naturelle, en local" : "La voix naturelle n’est pas installée."));
    if (agents) {
      const active = agents.filter((agent) => agent.enabled !== false).length;
      const off = agents.length - active;
      rows.push(stateRow("Agents", plural(active + 1, "actif"), off ? plural(off, "désactivé") : active ? "Valko Assistant et les vôtres" : "Valko Assistant"));
    }
    rows.push(stateRow("Version", system.version, "Mises à jour vérifiées quand vous cliquez"));
    node.replaceChildren(...rows);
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
    const data = await readHome();
    if (current !== ticket || !isActive()) return;
    byId("view-title").textContent = new Date().getHours() >= 18 ? "Bonsoir" : "Bonjour";
    byId("view-subtitle").textContent = summary(data);
    draw("waiting", renderWaiting, data, data.approvals, data.agents);
    draw("day", renderDay, data, new Date().toDateString(), data.missions, data.tasks);
    draw("state", renderState, data, data.system, data.voice, data.agents);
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
