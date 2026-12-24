import { api } from "../api.js";

const byId = (id) => document.getElementById(id);
const make = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
};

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
  const shortDate = (value) => {
    const parsed = new Date(value || "");
    return Number.isNaN(parsed.getTime()) ? String(value || "") : parsed.toLocaleString();
  };
  let selectedId = null;
  let missions = [];

  function showEmpty(message) {
    detail.replaceChildren();
    const empty = make("div", "empty-state");
    empty.append(make("h3", "", "Aucune mission sélectionnée"), make("p", "", message));
    detail.append(empty);
  }

  function renderList() {
    list.replaceChildren();
    if (!missions.length) {
      list.append(make("p", "muted small", "Aucune mission enregistrée."));
      return;
    }
    for (const mission of missions) {
      const button = make("button", "mission-row" + (mission.id === selectedId ? " selected" : ""));
      button.type = "button";
      const title = make("strong", "", mission.goal || "Mission sans titre");
      const meta = make("small", "", (statusLabels[mission.status] || mission.status || "État inconnu") + " · " + shortDate(mission.updated_at));
      button.append(title, meta);
      button.addEventListener("click", () => loadDetail(mission.id));
      list.append(button);
    }
  }

  async function loadDetail(id) {
    selectedId = id;
    renderList();
    detail.replaceChildren(make("p", "muted small", "Chargement des détails…"));
    try {
      const [raw, eventData] = await Promise.all([api.mission(id), api.missionEvents(id)]);
      if (selectedId !== id) return;
      const mission = raw.mission || raw;
      detail.replaceChildren();
      detail.append(make("h3", "detail-title", mission.goal || "Mission"));
      detail.append(make("p", "detail-meta", "ID : " + mission.id + " · Statut : " + (statusLabels[mission.status] || mission.status) + " · Mise à jour : " + (shortDate(mission.updated_at) || "inconnue")));
      if (mission.error) detail.append(make("p", "message error", mission.error));

      const stepsTitle = make("h4", "detail-subheading", "Étapes");
      detail.append(stepsTitle);
      const steps = make("div", "step-list");
      for (const step of (mission.steps || [])) {
        const row = make("div", "step-row");
        row.append(make("strong", "", step.objective || step.id || "Étape"));
        row.append(make("span", "badge", stepLabels[step.status] || step.status || "inconnu"));
        if (step.agent_id) row.append(make("p", "", "Agent : " + step.agent_id));
        if (step.error) row.append(make("p", "", "Erreur : " + step.error));
        if (step.depends_on?.length) row.append(make("p", "", "Dépendances : " + step.depends_on.join(", ")));
        steps.append(row);
      }
      if (!steps.childElementCount) steps.append(make("p", "muted small", "Aucune étape détaillée."));
      detail.append(steps);

      const eventsTitle = make("h4", "detail-subheading", "Chronologie des événements");
      detail.append(eventsTitle);
      const events = make("div", "event-list");
      for (const event of (eventData.events || [])) {
        const row = make("div", "event-row");
        row.append(make("strong", "", event.event_type || event.type || "Événement"));
        row.append(make("p", "", [shortDate(event.created_at || event.timestamp), event.step_id || "", event.from_status && event.to_status ? event.from_status + " → " + event.to_status : "", event.actor_id ? "Acteur : " + event.actor_id : ""].filter(Boolean).join(" · ")));
        events.append(row);
      }
      if (!events.childElementCount) events.append(make("p", "muted small", "Aucun événement disponible."));
      detail.append(events);

      const actions = make("div", "detail-actions");
      if (mission.status === "pending" && mission.can_resume === true) {
        const resume = make("button", "primary-button", "Reprendre la mission");
        resume.type = "button";
        resume.addEventListener("click", async () => {
          if (!window.confirm("Reprendre les étapes explicitement sûres de cette mission ? Un nouvel appel au modèle peut entraîner une consommation ou facturation.")) return;
          resume.disabled = true;
          try {
            await api.resumeMission(id);
            await refresh();
            await loadDetail(id);
          } catch (error) {
            window.alert(error.message);
            resume.disabled = false;
          }
        });
        actions.append(resume);
      }
      if (mission.status === "pending") {
        const cancel = make("button", "danger-button", "Annuler la mission");
        cancel.type = "button";
        cancel.addEventListener("click", async () => {
          if (!window.confirm("Annuler cette mission en attente ?")) return;
          cancel.disabled = true;
          try {
            await api.cancelMission(id);
            await refresh();
            await loadDetail(id);
          } catch (error) {
            window.alert(error.message);
            cancel.disabled = false;
          }
        });
        actions.append(cancel);
      }
      detail.append(actions);
    } catch (error) {
      if (selectedId !== id) return;
      showEmpty("Impossible de charger la mission : " + error.message);
    }
  }

  async function refresh() {
    list.replaceChildren(make("p", "muted small", "Chargement des missions…"));
    try {
      const data = await api.missions();
      missions = Array.isArray(data.missions) ? data.missions : [];
      renderList();
      if (selectedId && missions.some((item) => item.id === selectedId)) await loadDetail(selectedId);
      else if (missions.length) await loadDetail(missions[0].id);
      else showEmpty("Les missions créées par JARVIS apparaîtront ici.");
    } catch (error) {
      list.replaceChildren(make("p", "muted small", "Suivi des missions indisponible : " + error.message));
      showEmpty("L’API des missions n’est pas disponible.");
    }
  }

  byId("missions-refresh").addEventListener("click", refresh);
  return { refresh };
}
