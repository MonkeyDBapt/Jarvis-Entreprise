import { api } from "../api.js";
import { button, byId, confirmAction, emptyNote, listItem, make, plural, setStatus } from "../ui.js";

const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
const READ_TOOLS = [
  ["file_read", "Fichiers du dossier de travail"],
  ["http_get", "Pages des sites autorisés"],
  ["system_info", "Informations système du PC"]
];
const isTool = (capability) => READ_TOOLS.some(([id]) => id === capability);
const ASSISTANT = { id: "jarvis-assistant", name: "Valko Assistant" };

export function initOrganizationView() {
  const list = byId("agent-profile-list");
  let profiles = [];
  let poles = [];
  let editingId = null;
  // Structure edits stay in this page until saved, so a refresh must not drop them.
  let dirty = false;

  const structureStatus = (message, isError) => setStatus("organization-status", message, isError);
  const agentStatus = (message, isError) => setStatus("agent-status", message, isError);

  function setDirty(value) {
    dirty = value;
    byId("organization-save").disabled = !value;
  }

  const toolBoxes = READ_TOOLS.map(([id, label]) => {
    const line = make("label", "checkbox-line");
    const box = make("input");
    box.type = "checkbox";
    box.value = id;
    line.append(box, label);
    byId("agent-tools").append(line);
    return box;
  });

  function showCapabilities(capabilities) {
    for (const box of toolBoxes) box.checked = capabilities.includes(box.value);
    byId("agent-capabilities").value = capabilities.filter((item) => !isTool(item)).join(", ");
  }

  function showForm(visible) {
    byId("agent-form").hidden = !visible;
    byId("agent-new").disabled = visible && !editingId;
    if (visible) byId("agent-name").focus();
  }

  function clearForm() {
    editingId = null;
    byId("agent-id").value = "";
    byId("agent-id").disabled = false;
    byId("agent-name").value = "";
    byId("agent-role").value = "general assistant";
    byId("agent-model").value = "";
    byId("agent-description").value = "";
    showCapabilities([]);
    byId("agent-enabled").checked = true;
    byId("agent-delete").hidden = true;
    byId("agent-form-title").textContent = "Nouvel agent";
  }

  function selectProfile(id) {
    const profile = profiles.find((item) => item.id === id);
    if (!profile) return;
    editingId = profile.id;
    byId("agent-id").value = profile.id;
    byId("agent-id").disabled = true;
    byId("agent-name").value = profile.name || "";
    byId("agent-role").value = profile.role || "general assistant";
    byId("agent-model").value = profile.model || "";
    byId("agent-description").value = profile.description || "";
    showCapabilities(Array.isArray(profile.capabilities) ? profile.capabilities : []);
    byId("agent-enabled").checked = profile.enabled !== false;
    byId("agent-delete").hidden = false;
    byId("agent-delete").disabled = false;
    byId("agent-form-title").textContent = "Modifier " + profile.name;
    showForm(true);
  }

  function renderProfiles() {
    list.replaceChildren();
    if (!profiles.length) list.append(emptyNote("Aucun agent pour l’instant. Valko Assistant répond par défaut."));
    for (const profile of profiles) {
      list.append(listItem({
        title: profile.name,
        badge: profile.enabled === false ? "Désactivé" : "",
        lines: [profile.description, (profile.role || "rôle non défini") + " · " + profile.id],
        actions: [button("Modifier", "secondary-button", () => selectProfile(profile.id))]
      }));
    }
  }

  function syncOrganizationJson() {
    byId("organization-json").value = JSON.stringify({ poles }, null, 2);
  }

  function agentName(id) {
    return [ASSISTANT, ...profiles].find((item) => item.id === id)?.name || id;
  }

  // The whole organization at a glance: poles, teams, then agents.
  function renderTree() {
    const branch = (label, detail, className, children = [], onClick = null) => {
      const item = make("li");
      const node = onClick ? button("", "tree-node " + className, onClick) : make("div", "tree-node " + className);
      node.append(make("strong", "", label), make("span", "", detail));
      item.append(node);
      if (children.length) {
        const list = make("ul");
        list.append(...children);
        item.append(list);
      }
      return item;
    };
    const agent = (id) => {
      const profile = profiles.find((item) => item.id === id);
      const known = profile || id === ASSISTANT.id;
      const off = !known || profile?.enabled === false;
      return branch(agentName(id), !known ? "Introuvable" : off ? "Désactivé" : "Actif", "agent" + (off ? " off" : ""), [], profile ? () => edit(id) : null);
    };
    const placed = new Set(poles.flatMap((pole) => (pole.teams || []).flatMap((team) => team.agent_ids || [])));
    const alone = profiles.filter((profile) => !placed.has(profile.id));
    const branches = poles.map((pole) => branch(pole.name, "Pôle", "pole",
      (pole.teams || []).map((team) => branch(team.name, "Équipe", "team", (team.agent_ids || []).map(agent)))));
    if (alone.length) branches.push(branch("Sans équipe", plural(alone.length, "agent"), "team", alone.map((profile) => agent(profile.id))));
    byId("organization-tree").replaceChildren(branch("Valko", "Orchestrateur", "root", branches));
  }

  function renderOrganization() {
    renderTree();
    const container = byId("pole-list");
    container.replaceChildren();
    if (!poles.length) container.append(emptyNote("Aucun pôle. Créez-en un pour regrouper vos agents en équipes."));
    for (const pole of poles) {
      const teams = Array.isArray(pole.teams) ? pole.teams : [];
      container.append(listItem({
        title: pole.name,
        lines: [pole.description, teams.length ? plural(teams.length, "équipe") : "Aucune équipe"],
        actions: [button("Supprimer", "danger-button", async () => {
          if (teams.length && !await confirmAction({
            title: "Supprimer le pôle " + pole.name + " ?", text: "Ses équipes seront supprimées aussi. Les agents sont conservés.",
            action: "Supprimer", danger: true
          })) return;
          poles = poles.filter((item) => item !== pole);
          structureChanged("Pôle retiré.");
        })]
      }));
      for (const team of teams) {
        const row = listItem({
          title: team.name,
          lines: [(team.agent_ids || []).map(agentName).join(", ") || "Aucun agent"],
          actions: [button("Retirer", "danger-button", () => {
            pole.teams = teams.filter((item) => item !== team);
            structureChanged("Équipe retirée.");
          })]
        });
        row.classList.add("nested");
        container.append(row);
      }
    }

    const poleSelect = byId("team-pole");
    const previous = poleSelect.value;
    poleSelect.replaceChildren(...poles.map((pole) => new Option(pole.name, pole.id)));
    if (poles.some((pole) => pole.id === previous)) poleSelect.value = previous;
    byId("team-add").disabled = !poles.length;

    byId("team-agent-ids").replaceChildren(...[ASSISTANT, ...profiles].map((agent) => {
      const label = make("label", "checkbox-line");
      const box = make("input");
      box.type = "checkbox";
      box.value = agent.id;
      label.append(box, agent.name);
      return label;
    }));
    syncOrganizationJson();
  }

  function structureChanged(message) {
    setDirty(true);
    renderOrganization();
    structureStatus(message + " Modification non enregistrée.");
  }

  function addPole() {
    const id = byId("pole-id").value.trim();
    const name = byId("pole-name").value.trim();
    if (!ID_PATTERN.test(id) || !name) {
      structureStatus("Identifiant de pôle valide et nom obligatoires.", true);
      return;
    }
    if (poles.some((pole) => pole.id === id)) {
      structureStatus("Cet identifiant de pôle existe déjà.", true);
      return;
    }
    poles.push({ id, name, teams: [] });
    byId("pole-id").value = "";
    byId("pole-name").value = "";
    structureChanged("Pôle ajouté.");
  }

  function addTeam() {
    const pole = poles.find((item) => item.id === byId("team-pole").value);
    const id = byId("team-id").value.trim();
    const name = byId("team-name").value.trim();
    const agentIds = Array.from(byId("team-agent-ids").querySelectorAll("input:checked"), (box) => box.value);
    if (!pole) {
      structureStatus("Créez ou sélectionnez un pôle avant d’ajouter une équipe.", true);
      return;
    }
    if (!ID_PATTERN.test(id) || !name) {
      structureStatus("Identifiant d’équipe valide et nom obligatoires.", true);
      return;
    }
    pole.teams = Array.isArray(pole.teams) ? pole.teams : [];
    if (pole.teams.some((team) => team.id === id)) {
      structureStatus("Cet identifiant d’équipe existe déjà dans ce pôle.", true);
      return;
    }
    pole.teams.push({ id, name, agent_ids: agentIds });
    byId("team-id").value = "";
    byId("team-name").value = "";
    structureChanged("Équipe ajoutée.");
  }

  function applyOrganizationJson() {
    try {
      const document = JSON.parse(byId("organization-json").value);
      if (!document || typeof document !== "object" || Array.isArray(document) || !Array.isArray(document.poles)) {
        throw new Error("il faut une liste « poles ».");
      }
      poles = document.poles;
      structureChanged("JSON appliqué.");
    } catch (error) {
      structureStatus("JSON invalide : " + error.message, true);
    }
  }

  async function refresh() {
    try {
      const [organization, agentData] = await Promise.all([api.organization(), api.agentProfiles()]);
      profiles = Array.isArray(agentData.agents) ? agentData.agents : [];
      if (!dirty) {
        poles = Array.isArray(organization.poles) ? organization.poles : [];
        setDirty(false);
        structureStatus("");
      }
      renderProfiles();
      renderOrganization();
      agentStatus("");
    } catch (error) {
      structureStatus("Organisation indisponible : " + error.message, true);
      agentStatus("Agents indisponibles : " + error.message, true);
    }
  }

  async function saveOrganization() {
    byId("organization-save").disabled = true;
    try {
      const saved = await api.saveOrganization(poles);
      poles = Array.isArray(saved.poles) ? saved.poles : poles;
      setDirty(false);
      renderOrganization();
      structureStatus("Structure enregistrée. Elle s’applique dès la prochaine demande.");
    } catch (error) {
      setDirty(true);
      structureStatus(error.message, true);
    }
  }

  async function saveProfile() {
    const id = byId("agent-id").value.trim();
    const name = byId("agent-name").value.trim();
    if (!id || !name) {
      agentStatus("L’identifiant et le nom sont obligatoires.", true);
      return;
    }
    const profile = {
      id, name,
      role: byId("agent-role").value.trim() || "general assistant",
      model: byId("agent-model").value.trim(),
      description: byId("agent-description").value.trim(),
      capabilities: [
        ...toolBoxes.filter((box) => box.checked).map((box) => box.value),
        ...byId("agent-capabilities").value.split(",").map((item) => item.trim()).filter((item) => item && !isTool(item))
      ],
      enabled: byId("agent-enabled").checked
    };
    const next = profiles.slice();
    if (editingId) {
      const index = next.findIndex((item) => item.id === editingId);
      if (index < 0) {
        agentStatus("Ce profil n’existe plus. Actualisez la liste.", true);
        return;
      }
      next[index] = profile;
    } else {
      if (next.some((item) => item.id === id)) {
        agentStatus("Cet identifiant existe déjà.", true);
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
      showForm(false);
      agentStatus("Agent enregistré.");
    } catch (error) {
      agentStatus(error.message, true);
    } finally {
      byId("agent-save").disabled = false;
    }
  }

  async function deleteProfile() {
    if (!editingId) return;
    const profile = profiles.find((item) => item.id === editingId);
    if (!profile || !await confirmAction({
      title: "Supprimer l’agent " + profile.name + " ?", text: "Les conversations et les souvenirs sont conservés.",
      action: "Supprimer", danger: true
    })) return;
    const next = profiles.filter((item) => item.id !== editingId);
    byId("agent-delete").disabled = true;
    try {
      const result = await api.saveAgentProfiles(next);
      profiles = Array.isArray(result.agents) ? result.agents : next;
      renderProfiles();
      renderOrganization();
      clearForm();
      showForm(false);
      agentStatus("Agent supprimé.");
    } catch (error) {
      agentStatus(error.message, true);
      byId("agent-delete").disabled = false;
    }
  }

  byId("pole-add").addEventListener("click", addPole);
  byId("team-add").addEventListener("click", addTeam);
  byId("organization-json-apply").addEventListener("click", applyOrganizationJson);
  byId("organization-save").addEventListener("click", saveOrganization);
  byId("agent-new").addEventListener("click", () => {
    clearForm();
    showForm(true);
  });
  byId("agent-cancel").addEventListener("click", () => {
    clearForm();
    showForm(false);
  });
  window.addEventListener("beforeunload", (event) => {
    if (dirty) event.preventDefault();
  });
  byId("agent-save").addEventListener("click", saveProfile);
  byId("agent-delete").addEventListener("click", deleteProfile);
  function edit(id) {
    if (id) selectProfile(id);
    else byId("agent-new").click();
    byId("agent-form").scrollIntoView({ block: "nearest" });
  }

  return {
    refresh,
    async edit(id) {
      await refresh();
      edit(id);
    }
  };
}
