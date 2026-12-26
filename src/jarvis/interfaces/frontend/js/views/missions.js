import { api } from "../api.js";
import { button, byId, confirmAction, emptyNote, formatDate, listItem, make, plural, toast } from "../ui.js";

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
    for (const mission of missions) {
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
      for (const step of steps) {
        detail.append(listItem({
          title: step.objective || step.id || "Étape",
          badge: stepLabels[step.status] || step.status || "État inconnu",
          tone: tones[step.status],
          lines: [
            step.agent_id && "Agent : " + step.agent_id,
            step.depends_on?.length && "Après : " + step.depends_on.map((item) => objectives.get(item) || item).join(", "),
            step.error && "Erreur : " + step.error
          ]
        }));
      }

      detail.append(make("h3", "", "Chronologie"));
      const events = (eventData.events || []).filter((event) => event.event_type !== "mission.heartbeat");
      if (!events.length) detail.append(emptyNote("Aucun événement."));
      for (const event of events) {
        const type = event.event_type || event.type;
        const row = make("div", "event-row");
        const step = event.step_id ? " : " + (objectives.get(event.step_id) || event.step_id) : "";
        row.append(make("time", "", formatDate(event.created_at || event.timestamp)), make("span", "", (eventLabels[type] || type || "Événement") + step));
        detail.append(row);
      }
    } catch (error) {
      if (selectedId !== id) return;
      showEmpty("Mission indisponible", error.message);
    }
  }

  async function refresh() {
    try {
      const data = await api.missions();
      missions = Array.isArray(data.missions) ? data.missions : [];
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

  return {
    refresh,
    select(id) { selectedId = id; }
  };
}
