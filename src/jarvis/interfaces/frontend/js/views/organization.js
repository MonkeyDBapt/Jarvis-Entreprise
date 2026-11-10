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
  let poles = [];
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

  function syncOrganizationJson() {
    byId("organization-json").value = JSON.stringify({ poles }, null, 2);
  }

  function renderOrganization() {
    const list = byId("pole-list");
    list.replaceChildren();
    if (!poles.length) list.append(make("p", "muted small", "Aucun pôle défini."));
    for (const pole of poles) {
      const card = make("div", "stack-item");
      const title = make("strong", "", pole.name + " · " + pole.id);
      const removePole = make("button", "danger-button", "Supprimer le pôle");
      removePole.type = "button";
      removePole.addEventListener("click", () => {
        if (!window.confirm("Supprimer le pôle " + pole.name + " et ses équipes ?")) return;
        poles = poles.filter((item) => item.id !== pole.id);
        renderOrganization();
      });
      card.append(title, removePole);
      const teams = Array.isArray(pole.teams) ? pole.teams : [];
      for (const team of teams) {
        const row = make("div", "stack-item");
        row.append(make("strong", "", "Équipe : " + team.name + " · " + team.id));
        row.append(make("p", "", "Agents : " + ((team.agent_ids || []).join(", ") || "aucun")));
        const removeTeam = make("button", "danger-button", "Retirer l’équipe");
        removeTeam.type = "button";
        removeTeam.addEventListener("click", () => {
          if (!window.confirm("Retirer l’équipe " + team.name + " ?")) return;
          pole.teams = (pole.teams || []).filter((item) => item.id !== team.id);
          renderOrganization();
        });
        row.append(removeTeam);
        card.append(row);
      }
      list.append(card);
    }

    const poleSelect = byId("team-pole");
    const previous = poleSelect.value;
    poleSelect.replaceChildren();
    for (const pole of poles) poleSelect.append(new Option(pole.name + " · " + pole.id, pole.id));
    if (poles.some((pole) => pole.id === previous)) poleSelect.value = previous;

    const agentSelect = byId("team-agent-ids");
    agentSelect.replaceChildren();
    agentSelect.append(new Option("JARVIS Assistant · jarvis-assistant", "jarvis-assistant"));
    for (const profile of profiles) {
      agentSelect.append(new Option(profile.name + " · " + profile.id, profile.id));
    }
    syncOrganizationJson();
  }

  function addPole() {
    const id = byId("pole-id").value.trim();
    const name = byId("pole-name").value.trim();
    if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(id) || !name) {
      byId("organization-status").textContent = "Identifiant de pôle valide et nom obligatoires.";
      return;
    }
    if (poles.some((pole) => pole.id === id)) {
      byId("organization-status").textContent = "Cet identifiant de pôle existe déjà.";
      return;
    }
    poles.push({ id, name, teams: [] });
    byId("pole-id").value = "";
    byId("pole-name").value = "";
    byId("organization-status").textContent = "Pôle ajouté. Enregistrez la structure pour appliquer le changement.";
    renderOrganization();
  }

  function addTeam() {
    const pole = poles.find((item) => item.id === byId("team-pole").value);
    const id = byId("team-id").value.trim();
    const name = byId("team-name").value.trim();
    const agentIds = Array.from(byId("team-agent-ids").selectedOptions).map((option) => option.value);
    if (!pole) {
      byId("organization-status").textContent = "Créez ou sélectionnez un pôle avant d’ajouter une équipe.";
      return;
    }
    if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(id) || !name) {
      byId("organization-status").textContent = "Identifiant d’équipe valide et nom obligatoires.";
      return;
    }
    pole.teams = Array.isArray(pole.teams) ? pole.teams : [];
    if (pole.teams.some((team) => team.id === id)) {
      byId("organization-status").textContent = "Cet identifiant d’équipe existe déjà dans ce pôle.";
      return;
    }
    pole.teams.push({ id, name, agent_ids: agentIds });
    byId("team-id").value = "";
    byId("team-name").value = "";
    byId("organization-status").textContent = "Équipe ajoutée. Enregistrez la structure pour appliquer le changement.";
    renderOrganization();
  }

  function applyOrganizationJson() {
    try {
      const document = JSON.parse(byId("organization-json").value);
      if (!document || typeof document !== "object" || Array.isArray(document) || !Array.isArray(document.poles)) {
        throw new Error("Le manifeste doit contenir une liste poles.");
      }
      poles = document.poles;
      renderOrganization();
      byId("organization-status").textContent = "JSON appliqué à l’éditeur visuel. Enregistrez pour persister.";
    } catch (error) {
      byId("organization-status").textContent = "JSON invalide : " + error.message;
    }
  }

  async function refresh() {
    byId("organization-status").textContent = "Chargement…";
    try {
      const [organization, agentData] = await Promise.all([api.organization(), api.agentProfiles()]);
      poles = Array.isArray(organization.poles) ? organization.poles : [];
      profiles = Array.isArray(agentData.agents) ? agentData.agents : [];
      renderProfiles();
      renderOrganization();
      clearForm();
      byId("organization-status").textContent = "Structure chargée : " + poles.length + " pôle(s).";
      byId("agent-status").textContent = profiles.length + " profil(s). Les capacités déclarées ne confèrent aucun droit.";
    } catch (error) {
      byId("organization-status").textContent = "Gestion locale indisponible : " + error.message;
      byId("agent-status").textContent = "Vérifiez que JARVIS est démarré sur une adresse loopback.";
    }
  }

  async function saveOrganization() {
    const button = byId("organization-save");
    button.disabled = true;
    try {
      const saved = await api.saveOrganization(poles);
      poles = Array.isArray(saved.poles) ? saved.poles : poles;
      renderOrganization();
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
      renderOrganization();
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
      renderOrganization();
      clearForm();
      byId("agent-status").textContent = "Profil supprimé.";
    } catch (error) {
      byId("agent-status").textContent = error.message;
      byId("agent-delete").disabled = false;
    }
  }

  byId("organization-refresh").addEventListener("click", refresh);
  byId("pole-add").addEventListener("click", addPole);
  byId("team-add").addEventListener("click", addTeam);
  byId("organization-json-apply").addEventListener("click", applyOrganizationJson);
  byId("organization-save").addEventListener("click", saveOrganization);
  byId("agent-new").addEventListener("click", clearForm);
  byId("agent-save").addEventListener("click", saveProfile);
  byId("agent-delete").addEventListener("click", deleteProfile);
  return { refresh };
}
