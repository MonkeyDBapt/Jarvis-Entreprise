import { api } from "../api.js";

const byId = (id) => document.getElementById(id);
const make = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
};

export function initOrganizationView() {
  const list = byId("agent-profile-list");
  let profiles = [];
  let editingId = null;

  function clearForm() {
    editingId = null;
    byId("agent-id").value = "";
    byId("agent-id").disabled = false;
    byId("agent-name").value = "";
    byId("agent-role").value = "general assistant";
    byId("agent-model").value = "";
    byId("agent-description").value = "";
    byId("agent-capabilities").value = "";
    byId("agent-enabled").checked = true;
    byId("agent-delete").disabled = true;
  }

  function selectProfile(id) {
    const profile = profiles.find((item) => item.id === id);
    if (!profile) return clearForm();
    editingId = profile.id;
    byId("agent-id").value = profile.id;
    byId("agent-id").disabled = true;
    byId("agent-name").value = profile.name || "";
    byId("agent-role").value = profile.role || "general assistant";
    byId("agent-model").value = profile.model || "";
    byId("agent-description").value = profile.description || "";
    byId("agent-capabilities").value = Array.isArray(profile.capabilities) ? profile.capabilities.join(", ") : "";
    byId("agent-enabled").checked = profile.enabled !== false;
    byId("agent-delete").disabled = false;
  }

  function renderProfiles() {
    list.replaceChildren();
    if (!profiles.length) {
      list.append(make("p", "muted small", "Aucun agent personnalisé enregistré."));
      return;
    }
    for (const profile of profiles) {
      const row = make("div", "stack-item");
      const title = make("strong", "", profile.name + (profile.enabled === false ? " · désactivé" : ""));
      const meta = make("p", "", profile.id + " · " + (profile.role || "rôle non défini"));
      const edit = make("button", "secondary-button", "Modifier");
      edit.type = "button";
      edit.addEventListener("click", () => selectProfile(profile.id));
      row.append(title, meta, edit);
      list.append(row);
    }
  }

  async function refresh() {
    byId("organization-status").textContent = "Chargement…";
    try {
      const [organization, agentData] = await Promise.all([api.organization(), api.agentProfiles()]);
      byId("organization-json").value = JSON.stringify({ poles: organization.poles || [] }, null, 2);
      profiles = Array.isArray(agentData.agents) ? agentData.agents : [];
      renderProfiles();
      clearForm();
      byId("organization-status").textContent = "Structure chargée : " + (organization.poles || []).length + " pôle(s).";
      byId("agent-status").textContent = profiles.length + " profil(s). Les capacités déclarées ne confèrent aucun droit.";
    } catch (error) {
      byId("organization-status").textContent = "Gestion locale indisponible : " + error.message;
      byId("agent-status").textContent = "Vérifiez que JARVIS est démarré sur une adresse loopback.";
    }
  }

  async function saveOrganization() {
    let document;
    try {
      document = JSON.parse(byId("organization-json").value);
    } catch {
      byId("organization-status").textContent = "JSON invalide : corrigez la syntaxe.";
      return;
    }
    if (!document || typeof document !== "object" || Array.isArray(document) || !Array.isArray(document.poles)) {
      byId("organization-status").textContent = "Le manifeste doit contenir une liste poles.";
      return;
    }
    const button = byId("organization-save");
    button.disabled = true;
    try {
      const saved = await api.saveOrganization(document.poles);
      byId("organization-json").value = JSON.stringify({ poles: saved.poles || [] }, null, 2);
      byId("organization-status").textContent = "Structure enregistrée. Les changements sont pris en compte par les prochaines requêtes.";
    } catch (error) {
      byId("organization-status").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }

  async function saveProfile() {
    const id = byId("agent-id").value.trim();
    const name = byId("agent-name").value.trim();
    if (!id || !name) {
      byId("agent-status").textContent = "L’identifiant et le nom sont obligatoires.";
      return;
    }
    const profile = {
      id, name,
      role: byId("agent-role").value.trim() || "general assistant",
      model: byId("agent-model").value.trim(),
      description: byId("agent-description").value.trim(),
      capabilities: byId("agent-capabilities").value.split(",").map((item) => item.trim()).filter(Boolean),
      enabled: byId("agent-enabled").checked
    };
    const next = profiles.slice();
    if (editingId) {
      const index = next.findIndex((item) => item.id === editingId);
      if (index < 0) {
        byId("agent-status").textContent = "Ce profil n’existe plus. Actualisez la liste.";
        return;
      }
      next[index] = profile;
    } else {
      if (next.some((item) => item.id === id)) {
        byId("agent-status").textContent = "Cet identifiant existe déjà.";
        return;
      }
      next.push(profile);
    }
    byId("agent-save").disabled = true;
    try {
      const result = await api.saveAgentProfiles(next);
      profiles = Array.isArray(result.agents) ? result.agents : next;
      renderProfiles();
      clearForm();
      byId("agent-status").textContent = "Profil enregistré. Les capacités déclarées ne sont pas des permissions.";
    } catch (error) {
      byId("agent-status").textContent = error.message;
    } finally {
      byId("agent-save").disabled = false;
    }
  }

  async function deleteProfile() {
    if (!editingId) return;
    const profile = profiles.find((item) => item.id === editingId);
    if (!profile || !window.confirm("Supprimer le profil " + profile.name + " ? Les sessions et souvenirs restent conservés.")) return;
    const next = profiles.filter((item) => item.id !== editingId);
    byId("agent-delete").disabled = true;
    try {
      const result = await api.saveAgentProfiles(next);
      profiles = Array.isArray(result.agents) ? result.agents : next;
      renderProfiles();
      clearForm();
      byId("agent-status").textContent = "Profil supprimé.";
    } catch (error) {
      byId("agent-status").textContent = error.message;
      byId("agent-delete").disabled = false;
    }
  }

  byId("organization-refresh").addEventListener("click", refresh);
  byId("organization-save").addEventListener("click", saveOrganization);
  byId("agent-new").addEventListener("click", clearForm);
  byId("agent-save").addEventListener("click", saveProfile);
  byId("agent-delete").addEventListener("click", deleteProfile);
  return { refresh };
}
