import { api } from "../api.js";

const byId = (id) => document.getElementById(id);
const make = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
};
const shortDate = (value) => {
  if (!value) return "Date inconnue";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString();
};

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
    showPendingCount(approvals.length);
    if (!approvals.length) {
      list.append(make("p", "muted small", "Aucune demande en attente."));
      return;
    }
    for (const item of approvals) {
      const row = make("div", "stack-item");
      row.append(make("strong", "", item.subject_type + ":" + item.subject_id));
      row.append(make("p", "", item.action + " → " + item.resource + " · portée " + item.scope));
      row.append(make("p", "", (item.kind || "permission") + " · demandée par " + (item.requested_by || "inconnu") + " · expire " + shortDate(item.expires_at)));
      if (item.reason) row.append(make("p", "", "Motif : " + item.reason));
      const actions = make("div", "row-actions");
      const once = make("button", "primary-button", item.kind === "action" ? "Approuver l’action (une fois)" : "Approuver une fois");
      once.type = "button";
      once.addEventListener("click", () => decide(item, true, "once", 900));
      actions.append(once);
      if (item.kind !== "action") {
        const temporary = make("button", "secondary-button", "Approuver 1 h");
        temporary.type = "button";
        temporary.addEventListener("click", () => decide(item, true, "temporary", 3600));
        const permanent = make("button", "secondary-button", "Approuver durablement");
        permanent.type = "button";
        permanent.addEventListener("click", () => decide(item, true, "permanent", 3600));
        actions.append(temporary, permanent);
      }
      const deny = make("button", "danger-button", "Refuser");
      deny.type = "button";
      deny.addEventListener("click", () => decide(item, false, "once", 900));
      actions.append(deny);
      row.append(actions);
      list.append(row);
    }
  }

  async function decide(item, approve, mode, duration) {
    const decision = approve ? "approuver" : "refuser";
    const grantDescription = mode === "permanent" ? "un droit permanent" : mode === "temporary" ? "un droit temporaire d’une heure" : "une autorisation ponctuelle";
    if (!window.confirm("Confirmer : " + decision + " " + item.action + " sur " + item.resource + (approve ? " avec " + grantDescription : "") + " ? L’action initiale ne sera pas exécutée automatiquement.")) return;
    byId("security-status").textContent = "Décision en cours…";
    try {
      await api.decideApproval(item.request_id, {
        approve, grant_mode: mode, duration_seconds: duration,
        reason: "Décision explicite depuis l’interface locale."
      });
      byId("security-status").textContent = "Décision enregistrée. L’action initiale devra être soumise à nouveau.";
      await refresh();
    } catch (error) {
      byId("security-status").textContent = error.message;
    }
  }

  function renderGrants() {
    const list = byId("grant-list");
    list.replaceChildren();
    if (!grants.length) {
      list.append(make("p", "muted small", "Aucune permission active."));
      return;
    }
    for (const grant of grants) {
      const row = make("div", "stack-item");
      row.append(make("strong", "", grant.subject_type + ":" + grant.subject_id));
      row.append(make("p", "", grant.action + " → " + grant.resource + " · portée " + grant.scope));
      row.append(make("p", "", "Expire : " + (grant.expires_at ? shortDate(grant.expires_at) : "jamais") + " · utilisations restantes : " + (grant.remaining_uses == null ? "illimitées" : grant.remaining_uses)));
      const revoke = make("button", "danger-button", "Révoquer");
      revoke.type = "button";
      revoke.addEventListener("click", async () => {
        if (!window.confirm("Révoquer exactement ce droit ?")) return;
        try {
          await api.revokeGrant(grant);
          byId("security-status").textContent = "Permission révoquée.";
          await refresh();
        } catch (error) {
          byId("security-status").textContent = error.message;
        }
      });
      row.append(revoke);
      list.append(row);
    }
  }

  function renderAudit(events) {
    const list = byId("audit-list");
    list.replaceChildren();
    if (!events.length) {
      list.append(make("p", "muted small", "Aucun événement d’audit disponible."));
      return;
    }
    for (const event of events.slice().reverse()) {
      const row = make("div", "audit-row");
      row.append(make("time", "", shortDate(event.timestamp)));
      row.append(make("span", "", event.action + " · " + (event.component || "système")));
      row.append(make("span", "", event.outcome || event.event_type));
      list.append(row);
    }
  }

  async function refresh() {
    byId("security-status").textContent = "Chargement des informations de sécurité…";
    try {
      const [approvalData, grantData, auditData] = await Promise.all([api.approvals(), api.grants(), api.audit(100)]);
      approvals = Array.isArray(approvalData.approvals) ? approvalData.approvals : [];
      grants = Array.isArray(grantData.grants) ? grantData.grants : [];
      renderApprovals();
      renderGrants();
      renderAudit(Array.isArray(auditData.events) ? auditData.events : []);
      byId("security-status").textContent = "Informations locales chargées. Les approbations n’exécutent jamais automatiquement l’action d’origine.";
    } catch (error) {
      approvals = [];
      grants = [];
      renderApprovals();
      renderGrants();
      byId("audit-list").replaceChildren(make("p", "muted small", "Journal indisponible."));
      byId("security-status").textContent = "Gestion de sécurité indisponible : " + error.message + ". Vérifiez que l’API locale est utilisée.";
    }
  }

  async function createGrant() {
    const subject_id = byId("grant-subject-id").value.trim();
    const action = byId("grant-action").value.trim();
    const resource = byId("grant-resource").value.trim();
    const scope = byId("grant-scope").value.trim() || "global";
    if (!subject_id || !action || !resource) {
      byId("security-status").textContent = "Identifiant, action et ressource sont obligatoires.";
      return;
    }
    if (!window.confirm("Créer explicitement ce droit ? L’autorisation sera vérifiée à chaque exécution.")) return;
    const rawExpiry = byId("grant-expiry").value;
    try {
      await api.createGrant({
        subject_type: byId("grant-subject-type").value,
        subject_id, action, resource, scope,
        expires_in_seconds: rawExpiry ? Number(rawExpiry) : null
      });
      byId("security-status").textContent = "Permission créée.";
      await refresh();
    } catch (error) {
      byId("security-status").textContent = error.message;
    }
  }

  byId("security-refresh").addEventListener("click", refresh);
  byId("grant-create").addEventListener("click", createGrant);
  return { refresh, refreshPendingCount };
}
