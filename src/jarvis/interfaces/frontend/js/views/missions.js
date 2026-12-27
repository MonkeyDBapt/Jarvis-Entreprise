import { api } from "../api.js";
import { renderMarkdown } from "../markdown.js";
import { agentName, clock, shorten } from "../overview.js";
import { button, byId, confirmAction, emptyNote, formatDate, icon, make, plural, toast } from "../ui.js";

const HOUR = 150;
const CARD = 212;
const LANE = 110;
const DAY = 86400000;
const filters = [
  { id: "all", label: "Toutes", icon: "list", keep: () => true },
  { id: "running", label: "En cours", icon: "pulse", keep: (state) => ["running", "waiting_approval", "waiting_reconciliation"].includes(state) },
  { id: "planned", label: "Prévues", icon: "clock", keep: (state) => ["pending", "planned"].includes(state) },
  { id: "done", label: "Terminées", icon: "target", keep: (state) => ["completed", "cancelled"].includes(state) },
  { id: "failed", label: "Échecs", icon: "bolt", keep: (state) => ["failed", "timed_out"].includes(state) }
];
const cardColors = { running: "#4b7bff", completed: "#4cc46a", failed: "#ff5c7a", timed_out: "#ff5c7a", waiting_approval: "#f39a3c", waiting_reconciliation: "#f39a3c", planned: "#b04be8", cancelled: "#8a8fa3", pending: "#8a8fa3" };

export function initMissionsView() {
  const list = byId("mission-list");
  const detail = byId("mission-detail");
  const statusLabels = {
    pending: "En attente", running: "En cours", waiting_approval: "Approbation requise",
    waiting_reconciliation: "Réconciliation requise", completed: "Terminée",
    failed: "Échec", cancelled: "Annulée", timed_out: "Délai dépassé"
  };
  const stepLabels = {
    pending: "En attente", running: "En cours", completed: "Terminée", failed: "Échec",
    cancelled: "Annulée", waiting_approval: "Approbation requise", needs_revision: "À réviser",
    needs_reconciliation: "Réconciliation requise"
  };
  const eventLabels = {
    "mission.created": "Mission créée", "mission.claimed": "Mission prise en charge",
    "mission.completed": "Mission terminée", "mission.failed": "Mission en échec",
    "mission.cancelled": "Mission annulée", "mission.plan_revised": "Plan révisé",
    "mission.ready_to_resume": "Prête à reprendre", "mission.recovered_pending": "Remise en attente après interruption",
    "mission.metadata_updated": "Informations mises à jour", "mission.resume_attempt_released": "Reprise abandonnée",
    "mission.waiting_reconciliation": "Vérification manuelle requise", "mission.reconciliation_pending": "Vérification manuelle requise",
    "mission.failed_requires_reconciliation": "Échec à vérifier", "mission.recovery_requires_reconciliation": "Interruption à vérifier",
    "step.started": "Étape démarrée", "step.completed": "Étape terminée", "step.failed": "Étape en échec",
    "step.needs_revision": "Étape à réviser", "step.outcome_unknown": "Résultat d’étape inconnu",
    "step.reconciled": "Étape vérifiée", "step.recovered_replay_safe": "Étape à relancer après interruption",
    "step.removed_by_revision": "Étape retirée du plan", "step.requeued_after_resume_error": "Étape remise en attente"
  };
  const tones = {
    running: "active", completed: "good", failed: "bad", timed_out: "bad",
    waiting_approval: "warn", waiting_reconciliation: "warn", needs_revision: "warn", needs_reconciliation: "warn"
  };
  let selectedId = null;
  let missions = [];
  let tasks = [];
  let agents = [];
  let filter = filters[0];
  const today = () => new Date(new Date().setHours(0, 0, 0, 0));
  let day = today();
  // The day that was scrolled into view: a refresh must not move the planning.
  let scrolled = "";

  function showEmpty(title, message) {
    const empty = make("div", "empty-state");
    empty.append(make("h2", "", title), make("p", "", message));
    detail.replaceChildren(empty);
  }

  function badge(labels, status) {
    return make("span", "badge " + (tones[status] || ""), labels[status] || status || "État inconnu");
  }

  function renderList() {
    list.replaceChildren();
    const shown = missions.filter((mission) => filter.keep(mission.status));
    if (!shown.length) list.append(emptyNote("Aucune mission ici."));
    for (const mission of shown) {
      const row = button("", "mission-row" + (mission.id === selectedId ? " selected" : ""), () => loadDetail(mission.id));
      if (mission.id === selectedId) row.setAttribute("aria-current", "true");
      const meta = make("small");
      meta.append(badge(statusLabels, mission.status), formatDate(mission.updated_at));
      row.append(make("strong", "", mission.goal || "Mission sans titre"), meta);
      const steps = mission.steps || [];
      if (steps.length) {
        const track = make("span", "step-track " + (tones[mission.status] || ""));
        track.title = steps.filter((step) => step.status === "completed").length + " sur " + plural(steps.length, "étape");
        track.append(...steps.map((step) => make("i", step.status === "completed" ? "done" : step.status === "running" ? "now" : "")));
        row.append(track);
      }
      list.append(row);
    }
  }

  function renderFilters() {
    const states = [...missions.map((mission) => mission.status), ...tasks.filter((task) => task.status === "active").map(() => "planned")];
    byId("mission-filters").replaceChildren(...filters.map((item) => {
      const node = button("", "", () => {
        filter = item;
        renderFilters();
        renderList();
        renderPlan();
        byId("mission-filters").querySelector("[aria-pressed=true]").focus();
      });
      node.setAttribute("aria-pressed", String(item === filter));
      node.append(icon(item.icon), make("span", "", item.label), make("b", "", states.filter(item.keep).length));
      return node;
    }));
  }

  // Missions at the time they started, scheduled tasks at the time they run.
  function readCards() {
    const end = new Date(day);
    end.setDate(end.getDate() + 1);
    const inDay = (value) => value && new Date(value) >= day && new Date(value) < end;
    const cards = missions.filter((mission) => inDay(mission.created_at)).map((mission) => {
      const ended = ["completed", "failed", "timed_out", "cancelled"].includes(mission.status);
      return {
        id: mission.id, start: new Date(mission.created_at), title: mission.goal || "Mission", state: mission.status, label: statusLabels[mission.status] || mission.status,
        time: clock(mission.created_at) + (ended ? " à " + clock(mission.updated_at) : ""), workers: [...new Set((mission.steps || []).map((step) => step.agent_id).filter(Boolean))]
      };
    });
    for (const task of tasks) {
      const workers = task.agent_id ? [task.agent_id] : [];
      if (inDay(task.last_run_at)) cards.push({ start: new Date(task.last_run_at), title: task.message, state: task.last_error ? "failed" : "completed", label: task.last_error ? "Tâche en échec" : "Tâche terminée", time: clock(task.last_run_at), workers });
      if (task.status !== "active" || !task.next_run_at) continue;
      // A repeated task is shown on its later days too, once per day.
      const next = new Date(task.next_run_at);
      if (["daily", "weekly"].includes(task.repeat)) {
        const step = task.repeat === "daily" ? 1 : 7;
        for (let turn = 0; next < day && turn < 400; turn += 1) next.setDate(next.getDate() + step);
      }
      if (inDay(next)) cards.push({ start: next, title: task.message, state: "planned", label: task.repeat === "hourly" ? "Chaque heure" : "Prévue", time: "Prévue à " + clock(next), workers });
    }
    return cards.filter((card) => filter.keep(card.state)).sort((a, b) => a.start - b.start);
  }

  function renderPlan() {
    const track = byId("plan-track");
    const now = new Date();
    const gap = Math.round((day - today()) / DAY);
    const name = { "-1": "Hier, ", 0: "Aujourd’hui, ", 1: "Demain, " }[gap] || "";
    byId("plan-date").textContent = name + day.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
    const left = (date) => 30 + (date.getHours() + date.getMinutes() / 60) * HOUR;
    const cards = readCards();
    // Each card takes the first line where it does not cover the previous one.
    const lanes = [];
    const nodes = cards.map((card) => {
      const x = left(card.start);
      let lane = lanes.findIndex((end) => end < x);
      if (lane < 0) lane = lanes.length;
      lanes[lane] = x + CARD + 12;
      const node = button("", "plan-card" + (card.id && card.id === selectedId ? " selected" : ""), () => (card.id ? loadDetail(card.id) : byId("task-list").scrollIntoView({ block: "center" })));
      node.style.left = x + "px";
      node.style.top = 40 + lane * LANE + "px";
      node.style.setProperty("--tone", cardColors[card.state] || "#8a8fa3");
      node.title = card.title;
      node.dataset.id = card.id || "";
      const [foot, faces] = [make("footer"), make("span", "faces")];
      faces.append(...card.workers.slice(0, 4).map((id) => {
        const face = make("i", "", agentName(id, agents).charAt(0).toUpperCase());
        face.title = agentName(id, agents);
        return face;
      }));
      foot.append(make("em", "", card.label), faces);
      node.append(make("strong", "", card.title), make("small", "", card.time), foot);
      return node;
    });
    const hours = Array.from({ length: 25 }, (_, hour) => {
      const node = make("div", "plan-hour");
      node.style.left = 30 + hour * HOUR + "px";
      node.append(make("span", "", String(hour % 24).padStart(2, "0") + ":00"));
      return node;
    });
    track.style.width = 60 + 24 * HOUR + CARD + "px";
    track.style.height = 50 + lanes.length * LANE + "px";
    track.replaceChildren(...hours);
    if (!gap) {
      const line = make("div", "plan-now");
      line.style.left = left(now) + "px";
      line.append(make("b", "", clock(now)));
      track.append(line);
    }
    track.append(...nodes);
    if (!cards.length) track.append(make("p", "plan-empty", filter === filters[0]
      ? "Rien ce jour-là. Une demande découpée en étapes apparaît ici, comme les tâches planifiées."
      : "Rien de ce type ce jour-là."));
    const plan = byId("plan");
    const key = day.toDateString();
    if (scrolled !== key && plan.clientWidth) {
      scrolled = key;
      const target = !gap ? left(now) - plan.clientWidth * .62 : cards.length ? left(cards[0].start) - 60 : 7 * HOUR;
      plan.scrollLeft = Math.max(0, target);
    }
  }

  function showDay(move) {
    if (move) day.setDate(day.getDate() + move);
    else day = today();
    scrolled = "";
    renderPlan();
  }

  async function runAction(control, action, id) {
    control.disabled = true;
    try {
      await action(id);
    } catch (error) {
      toast(error.message, true);
    }
    await refresh();
  }

  async function loadDetail(id) {
    selectedId = id;
    renderList();
    for (const card of byId("plan-track").querySelectorAll(".plan-card")) card.classList.toggle("selected", card.dataset.id === id);
    try {
      const [raw, eventData] = await Promise.all([api.mission(id), api.missionEvents(id)]);
      if (selectedId !== id) return;
      const mission = raw.mission || raw;
      const steps = mission.steps || [];
      const objectives = new Map(steps.map((step) => [step.id, step.objective || step.id]));
      const meta = make("div", "detail-meta");
      meta.append(badge(statusLabels, mission.status), "Mise à jour le " + formatDate(mission.updated_at));
      meta.title = "Identifiant : " + mission.id;
      detail.replaceChildren(make("h2", "", mission.goal || "Mission"), meta);
      if (mission.error) detail.append(make("p", "mission-error", mission.error));

      const actions = make("div", "form-actions");
      if (mission.status === "pending" && mission.can_resume === true) {
        const resume = button("Reprendre la mission", "primary-button", async () => {
          if (!await confirmAction({
            title: "Reprendre cette mission ?",
            text: "Seules les étapes déclarées sûres seront relancées. L’appel au modèle peut être facturé.",
            action: "Reprendre"
          })) return;
          resume.textContent = "Reprise en cours…";
          await runAction(resume, api.resumeMission, id);
        });
        actions.append(resume);
      }
      if (mission.status === "pending" || mission.status === "running") {
        const running = mission.status === "running";
        const label = running ? "Arrêter la mission" : "Annuler la mission";
        const cancel = button(label, "danger-button", async () => {
          if (!await confirmAction({
            title: running ? "Arrêter cette mission ?" : "Annuler cette mission ?",
            text: running ? "Les étapes restantes ne seront pas exécutées. Ce qui est déjà fait n’est pas annulé." : mission.goal,
            action: label, danger: true
          })) return;
          if (running) cancel.textContent = "Arrêt en cours…";
          await runAction(cancel, api.cancelMission, id);
        });
        actions.append(cancel);
      }
      if (actions.childElementCount) detail.append(actions);

      detail.append(make("h3", "", "Étapes"));
      if (!steps.length) detail.append(emptyNote("Aucune étape détaillée."));
      const cards = make("div", "step-cards");
      steps.forEach((step, index) => {
        const card = make("article", "step-card");
        const head = make("header");
        head.append(make("span", "", "Étape " + (index + 1)), badge(stepLabels, step.status));
        card.append(head, make("strong", "", step.objective || step.id || "Étape"));
        if (step.agent_id) card.append(make("p", "", "Agent : " + agentName(step.agent_id, agents)));
        if (step.depends_on?.length) card.append(make("p", "", "Après : " + step.depends_on.map((item) => objectives.get(item) || item).join(", ")));
        if (step.error) card.append(make("p", "", "Erreur : " + step.error));
        if (step.result) {
          const result = make("div", "step-result markdown");
          result.append(renderMarkdown(step.result + (step.result_truncated ? "\n\n(début du résultat)" : "")));
          card.append(result);
        }
        cards.append(card);
      });
      detail.append(cards);

      const story = make("details", "disclosure");
      story.append(make("summary", "", "Chronologie"));
      detail.append(story);
      const events = (eventData.events || []).filter((event) => event.event_type !== "mission.heartbeat");
      if (!events.length) story.append(emptyNote("Aucun événement."));
      for (const event of events) {
        const type = event.event_type || event.type;
        const row = make("div", "event-row");
        const step = event.step_id ? " : " + (objectives.get(event.step_id) || event.step_id) : "";
        row.append(make("time", "", formatDate(event.created_at || event.timestamp)), make("span", "", (eventLabels[type] || type || "Événement") + step));
        story.append(row);
      }
    } catch (error) {
      if (selectedId !== id) return;
      showEmpty("Mission indisponible", error.message);
    }
  }

  async function refresh() {
    try {
      const [data, taskData, agentData] = await Promise.all([api.missions(200), api.tasks().catch(() => ({})), api.agentProfiles().catch(() => ({}))]);
      missions = Array.isArray(data.missions) ? data.missions : [];
      tasks = Array.isArray(taskData.tasks) ? taskData.tasks : [];
      agents = Array.isArray(agentData.agents) ? agentData.agents : [];
      renderFilters();
      renderPlan();
      list.hidden = !missions.length;
      if (!missions.length) {
        selectedId = null;
        showEmpty("Aucune mission", "Quand une demande est découpée en étapes, elle apparaît ici.");
        return;
      }
      await loadDetail(missions.some((item) => item.id === selectedId) ? selectedId : missions[0].id);
    } catch (error) {
      list.hidden = true;
      showEmpty("Missions indisponibles", error.message);
    }
  }

  byId("plan-previous").addEventListener("click", () => showDay(-1));
  byId("plan-today").addEventListener("click", () => showDay(0));
  byId("plan-next").addEventListener("click", () => showDay(1));
  return {
    refresh,
    select(id) { selectedId = id; }
  };
}
