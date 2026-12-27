import { api } from "../api.js";
import { button, byId, confirmAction, emptyNote, formatDate, listItem, setStatus } from "../ui.js";

const repeatLabels = { hourly: "Toutes les heures", daily: "Tous les jours", weekly: "Toutes les semaines" };
const statusLabels = {
  active: ["Planifiée", "good"], running: ["En cours", "active"], paused: ["En pause", "warn"],
  succeeded: ["Terminée", ""], failed: ["Arrêtée après échec", "bad"]
};
// Ready-made requests that Valko carries out alone: label, request, repeat, hour.
const presets = [
  ["Point du matin", "Fais mon point du matin", "daily", 8],
  ["Résumé des e-mails", "Résume mes mails non lus", "daily", 18],
  ["Actualités", "Donne-moi l’actualité du jour", "daily", 8],
  ["Tri des téléchargements", "Trie mes téléchargements", "weekly", 12],
  ["Tri des e-mails", "Trie mes mails", "daily", 12]
];
const RUNNING_REFRESH = 5000;
const status = (message, isError) => setStatus("task-status", message, isError);

export function initTasksView({ openConversation }) {
  const form = byId("task-form");
  let timer = 0;

  function showForm(visible) {
    form.hidden = !visible;
    byId("task-new").disabled = visible;
  }

  function setStart(start) {
    // datetime-local expects the local time without a time zone.
    byId("task-start").value = new Date(start.getTime() - start.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }

  function usePreset([, message, repeat, hour]) {
    const start = new Date();
    start.setHours(hour, 0, 0, 0);
    if (start <= new Date()) start.setDate(start.getDate() + 1);
    byId("task-message").value = message;
    byId("task-repeat").value = repeat;
    byId("task-agent").value = "";
    setStart(start);
  }

  async function openForm() {
    const start = new Date(Date.now() + 3600000);
    start.setMinutes(0, 0, 0);
    setStart(start);
    byId("task-agent").replaceChildren(new Option("Automatique", ""));
    showForm(true);
    form.closest(".surface").scrollIntoView({ block: "nearest" });
    byId("task-message").focus();
    try {
      const data = await api.agents();
      for (const agent of data.agents || []) byId("task-agent").append(new Option(agent.name || agent.id, agent.id));
    } catch (error) {
      status("Liste des agents indisponible : " + error.message, true);
    }
  }

  async function create(event) {
    event.preventDefault();
    const start = new Date(byId("task-start").value);
    const repeat = byId("task-repeat").value;
    if (!await confirmAction({
      title: "Planifier cette tâche ?",
      text: "Valko enverra cette demande sans vous, " + (repeat ? repeatLabels[repeat].toLowerCase() + " à partir du " : "le ") +
        formatDate(start) + ". Un rangement attendra votre accord, sauf si vous l’avez autorisé à ranger seul dans Réglages.",
      action: "Planifier"
    })) return;
    try {
      await api.createTask({
        message: byId("task-message").value,
        first_run_at: start.toISOString(),
        repeat: repeat || null,
        agent_id: byId("task-agent").value || null
      });
      form.reset();
      showForm(false);
      status("Tâche planifiée. Valko doit être ouvert à l’heure prévue.");
      await refresh();
    } catch (error) {
      status(error.message, true);
    }
  }

  async function run(action, message) {
    try {
      await action();
      status(message);
    } catch (error) {
      status(error.message, true);
    }
    await refresh();
  }

  function render(tasks) {
    const list = byId("task-list");
    list.replaceChildren();
    if (!tasks.length) list.append(emptyNote("Aucune tâche. Valko peut envoyer une demande à votre place, une fois ou régulièrement."));
    for (const task of tasks) {
      const [label, tone] = statusLabels[task.status] || [task.status, ""];
      const actions = [];
      if (task.last_run_at) actions.push(button("Voir les réponses", "quiet-button", () => openConversation(task.session_id)));
      if (task.status === "active") {
        actions.push(button("Mettre en pause", "secondary-button", () => run(() => api.changeTask(task.id, "pause"), "Tâche en pause.")));
      } else if (task.status === "running") {
        actions.push(button("Arrêter", "danger-button", () => run(() => api.changeTask(task.id, "pause"), "Tâche arrêtée et mise en pause.")));
      } else if (task.repeat || task.status === "paused") {
        actions.push(button("Reprendre", "secondary-button", () => run(() => api.changeTask(task.id, "resume"), "Tâche reprise.")));
      }
      actions.push(button("Supprimer", "danger-button", async () => {
        if (!await confirmAction({
          title: "Supprimer cette tâche ?", text: "Ses réponses restent dans l’historique.", action: "Supprimer", danger: true
        })) return;
        await run(() => api.deleteTask(task.id), "Tâche supprimée.");
      }));
      list.append(listItem({
        title: task.message.length > 120 ? task.message.slice(0, 119) + "…" : task.message,
        badge: label,
        tone,
        lines: [
          (repeatLabels[task.repeat] || "Une seule fois") + (task.next_run_at && task.status === "active" ? ", prochaine le " + formatDate(task.next_run_at) : ""),
          task.last_run_at && "Dernière exécution le " + formatDate(task.last_run_at),
          task.last_error && "Erreur : " + task.last_error
        ],
        actions
      }));
    }
  }

  async function refresh() {
    window.clearTimeout(timer);
    try {
      const data = await api.tasks();
      const tasks = data.tasks || [];
      render(tasks);
      if (tasks.some((task) => task.status === "running") && !byId("panel-missions").hidden) {
        timer = window.setTimeout(refresh, RUNNING_REFRESH);
      }
    } catch (error) {
      byId("task-list").replaceChildren(emptyNote("Tâches indisponibles : " + error.message));
    }
  }

  byId("task-presets").replaceChildren(...presets.map((preset) => button(preset[0], "secondary-button", () => usePreset(preset))));
  byId("task-new").addEventListener("click", openForm);
  byId("task-cancel").addEventListener("click", () => showForm(false));
  form.addEventListener("submit", create);
  return { refresh, create: openForm };
}
