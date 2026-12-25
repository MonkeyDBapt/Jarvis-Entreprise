import { api } from "../api.js";
import { button, byId, confirmAction, emptyNote, formatDate, listItem, make, setStatus } from "../ui.js";

const subjectLabels = {
  principal: "Principal", agent: "Agent", team: "Équipe", tool: "Outil", service: "Service", user: "Utilisateur"
};
const ASSISTANT = "jarvis-assistant";
const hermesTools = [
  ["terminal", "Terminal", "Lancer des commandes sur ce PC. Celles que Hermes juge dangereuses restent bloquées."],
  ["file", "Fichiers", "Lire, créer et modifier tous les fichiers accessibles à votre compte."],
  ["browser", "Navigateur", "Ouvrir des pages web et agir dessus."],
  ["code_execution", "Exécution de code", "Lancer des programmes. Lève aussi le blocage des commandes dangereuses."]
];
const outcomeLabels = {
  executed: ["Exécuté", "good"],
  allowed: ["Autorisé", "good"], success: ["Réussi", "good"], completed: ["Terminé", "good"],
  approved: ["Approuvé", "good"], denied: ["Refusé", "bad"], failed: ["Échec", "bad"], failure: ["Échec", "bad"], error: ["Erreur", "bad"],
  requested: ["Reçue", ""], pending: ["En attente", "warn"], running: ["En cours", "active"], paused: ["En pause", "warn"], accepted: ["Accepté", "good"], revoked: ["Révoqué", ""]
};
const actionLabels = {
  "permission.grant": "Permission accordée", "permission.revoke": "Permission révoquée",
  "permission.check": "Contrôle de permission", "permission.approval_request": "Demande d’approbation",
  "hermes.tool": "Outil de l’assistant", orchestrate: "Demande à JARVIS", "permission.approval_decision": "Décision d’approbation"
};
const status = (message, isError) => setStatus("security-status", message, isError);
const subject = (item) => (subjectLabels[item.subject_type] || item.subject_type) + " " + item.subject_id;
const right = (item) => item.action + " sur " + item.resource + (item.scope && item.scope !== "global" ? ", portée " + item.scope : "");

export function initSecurityView() {
  let approvals = [];
  let grants = [];

  function showPendingCount(count) {
    byId("approval-count").textContent = String(count);
    byId("approval-count").hidden = count === 0;
  }

  async function refreshPendingCount() {
    // Keep the navigation badge visible without opening the security view.
    try {
      const data = await api.approvals();
      showPendingCount(Array.isArray(data.approvals) ? data.approvals.length : 0);
    } catch {
      showPendingCount(0);
    }
  }

  function renderApprovals() {
    const list = byId("approval-list");
    list.replaceChildren();
    byId("pending-count").textContent = String(approvals.length);
    byId("pending-count").hidden = !approvals.length;
    showPendingCount(approvals.length);
    if (!approvals.length) list.append(emptyNote("Aucune demande. JARVIS vous sollicitera ici quand une action demande votre accord."));
    for (const item of approvals) {
      const actions = [button("Refuser", "danger-button", () => decide(item, false, "once", 900))];
      if (item.kind !== "action") {
        actions.push(
          button("Toujours", "secondary-button", () => decide(item, true, "permanent", 3600)),
          button("Pendant 1 h", "secondary-button", () => decide(item, true, "temporary", 3600))
        );
      }
      actions.push(button("Autoriser une fois", "primary-button", () => decide(item, true, "once", 900)));
      const row = listItem({
        title: right(item),
        lines: [
          subject(item) + (item.requested_by && item.requested_by !== item.subject_id ? ", demandé par " + item.requested_by : ""),
          item.reason && "Motif : " + item.reason,
          "Expire le " + formatDate(item.expires_at)
        ],
        actions
      });
      row.classList.add("approval");
      list.append(row);
    }
  }

  async function decide(item, approve, mode, duration) {
    const extent = { permanent: "sans limite de durée", temporary: "pendant une heure", once: "une seule fois" }[mode];
    if (!await confirmAction({
      title: approve ? "Autoriser " + extent + " ?" : "Refuser cette demande ?",
      text: subject(item) + " : " + right(item) + "." + (approve ? " L’action ne démarre pas toute seule, il faudra renvoyer la demande." : ""),
      action: approve ? "Autoriser" : "Refuser",
      danger: !approve
    })) return;
    try {
      await api.decideApproval(item.request_id, {
        approve, grant_mode: mode, duration_seconds: duration,
        reason: "Décision explicite depuis l’interface locale."
      });
      await refresh();
      status(approve ? "Autorisation enregistrée. Renvoyez la demande pour lancer l’action." : "Demande refusée.");
    } catch (error) {
      status(error.message, true);
    }
  }

  async function changeTool(grant, label, detail, open, seconds) {
    if (!await confirmAction({
      title: open ? "Ouvrir « " + label + " » à l’assistant ?" : "Fermer « " + label + " » ?",
      text: open ? detail + (seconds ? " Autorisation valable 1 heure." : " Autorisation sans limite de durée.") : "",
      action: open ? "Ouvrir" : "Fermer",
      danger: open
    })) return;
    try {
      if (open) await api.createGrant({ ...grant, expires_in_seconds: seconds });
      else await api.revokeGrant(grant);
      await refresh();
      status(open ? "Outil ouvert : " + label + "." : "Outil fermé : " + label + ".");
    } catch (error) {
      status(error.message, true);
    }
  }

  function renderHermesTools() {
    const list = byId("hermes-tool-list");
    list.replaceChildren();
    for (const [group, label, detail] of hermesTools) {
      const grant = { subject_type: "principal", subject_id: ASSISTANT, action: "execute", resource: "hermes:" + group, scope: "global" };
      const active = grants.filter((item) => Object.keys(grant).every((key) => item[key] === grant[key]));
      const permanent = active.some((item) => !item.expires_at);
      const until = active.map((item) => item.expires_at).filter(Boolean).sort().pop();
      list.append(listItem({
        title: label,
        badge: active.length ? "Ouvert" : "Fermé",
        tone: active.length ? "warn" : "",
        lines: [detail, active.length && !permanent && "Jusqu’au " + formatDate(until)],
        actions: active.length
          ? [button("Fermer", "danger-button", () => changeTool(grant, label, detail, false))]
          : [
              button("Toujours", "secondary-button", () => changeTool(grant, label, detail, true, null)),
              button("Ouvrir 1 h", "secondary-button", () => changeTool(grant, label, detail, true, 3600))
            ]
      }));
    }
  }

  function renderGrants() {
    const list = byId("grant-list");
    list.replaceChildren();
    if (!grants.length) list.append(emptyNote("Aucune permission accordée."));
    for (const grant of grants) {
      const revoke = button("Révoquer", "danger-button", async () => {
        if (!await confirmAction({
          title: "Révoquer cette permission ?", text: subject(grant) + " : " + right(grant) + ".", action: "Révoquer", danger: true
        })) return;
        try {
          await api.revokeGrant(grant);
          await refresh();
          status("Permission révoquée.");
        } catch (error) {
          status(error.message, true);
        }
      });
      list.append(listItem({
        title: right(grant),
        lines: [
          subject(grant),
          (grant.expires_at ? "Jusqu’au " + formatDate(grant.expires_at) : "Sans limite de durée") +
            (grant.remaining_uses == null ? "" : ", utilisations restantes : " + grant.remaining_uses)
        ],
        actions: [revoke]
      }));
    }
  }

  function renderAudit(events) {
    const list = byId("audit-list");
    list.replaceChildren();
    if (!events.length) list.append(emptyNote("Aucun événement."));
    for (const event of events.slice().reverse()) {
      const outcome = event.outcome || event.event_type;
      const [label, tone] = outcomeLabels[outcome] || [outcome, ""];
      const row = make("div", "audit-row");
      const resource = event.metadata?.resource ? " : " + event.metadata.resource : "";
      row.append(
        make("time", "", formatDate(event.timestamp)),
        make("span", "", (actionLabels[event.action] || event.action) + resource),
        make("span", "badge " + tone, label)
      );
      list.append(row);
    }
  }

  async function refresh() {
    try {
      const [approvalData, grantData, auditData] = await Promise.all([api.approvals(), api.grants(), api.audit(100)]);
      approvals = Array.isArray(approvalData.approvals) ? approvalData.approvals : [];
      grants = Array.isArray(grantData.grants) ? grantData.grants : [];
      renderApprovals();
      renderHermesTools();
      renderGrants();
      renderAudit(Array.isArray(auditData.events) ? auditData.events : []);
      status("");
    } catch (error) {
      for (const id of ["approval-list", "hermes-tool-list", "grant-list", "audit-list"]) byId(id).replaceChildren(emptyNote("Indisponible."));
      status("Sécurité indisponible : " + error.message, true);
    }
  }

  async function createGrant() {
    const subject_id = byId("grant-subject-id").value.trim();
    const action = byId("grant-action").value.trim();
    const resource = byId("grant-resource").value.trim();
    const scope = byId("grant-scope").value.trim() || "global";
    if (!subject_id || !action || !resource) {
      status("Identifiant, action et ressource sont obligatoires.", true);
      return;
    }
    const rawExpiry = byId("grant-expiry").value;
    const subject_type = byId("grant-subject-type").value;
    if (!await confirmAction({
      title: "Créer cette permission ?",
      text: subject({ subject_type, subject_id }) + " : " + right({ action, resource, scope }) + ", " +
        (rawExpiry ? "pendant " + byId("grant-expiry").selectedOptions[0].text : "sans limite de durée") + ".",
      action: "Créer la permission"
    })) return;
    try {
      await api.createGrant({
        subject_type, subject_id, action, resource, scope,
        expires_in_seconds: rawExpiry ? Number(rawExpiry) : null
      });
      for (const id of ["grant-subject-id", "grant-action", "grant-resource"]) byId(id).value = "";
      await refresh();
      status("Permission créée.");
    } catch (error) {
      status(error.message, true);
    }
  }

  byId("grant-create").addEventListener("click", createGrant);
  return { refresh, refreshPendingCount };
}
