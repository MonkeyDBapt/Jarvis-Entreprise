import { api } from "../api.js";
import { curve } from "../charts.js";
import { button, byId, confirmAction, emptyNote, icon, listItem, make, plural, setStatus } from "../ui.js";

const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
const READ_TOOLS = [
  ["file_read", "Fichiers du dossier de travail"],
  ["http_get", "Pages des sites autorisés"],
  ["system_info", "Informations système du PC"]
];
const isTool = (capability) => READ_TOOLS.some(([id]) => id === capability);
const DAYS = 7;
const COLUMN = 158;
const ROW = 104;
const ASSISTANT = { id: "jarvis-assistant", name: "Valko Assistant" };

export function initOrganizationView() {
  const list = byId("agent-profile-list");
  let profiles = [];
  let poles = [];
  let missions = [];
  // The team being changed, or null when the form adds a new one.
  let editedTeam = null;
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
        lines: [profile.description, (profile.role || "rôle non défini") + " · " + profile.id, activity(profile.id)],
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

  // Agents that passed work to each other: a step that waits for the step of another agent.
  function readRelays() {
    const relays = new Map();
    for (const mission of missions) {
      const workers = new Map((mission.steps || []).map((step) => [step.id, step.agent_id]));
      for (const step of mission.steps || []) {
        for (const before of step.depends_on || []) {
          const [from, to] = [workers.get(before), step.agent_id];
          if (from && to && from !== to) relays.set(from + "|" + to, { from, to, day: mission.updated_at });
        }
      }
    }
    return [...relays.values()];
  }

  // From left to right: Valko, the poles, the teams, then the agents. Agents stand in
  // staggered columns, so that the links draw diamonds.
  function readLattice() {
    const columns = [[{ key: "root", name: "Valko", detail: "Orchestrateur", kind: "root", icon: "organization" }], [], []];
    const agents = new Map();
    const links = [];
    const addAgent = (id, from) => {
      const profile = profiles.find((item) => item.id === id);
      const known = profile || id === ASSISTANT.id;
      const off = !known || profile?.enabled === false;
      if (!agents.has(id)) agents.set(id, { key: "agent:" + id, id, name: agentName(id), detail: !known ? "Introuvable" : off ? "Désactivé" : profile?.role || "Répond par défaut", kind: "agent" + (off ? " off" : ""), icon: "agent", profile });
      links.push([from, "agent:" + id]);
    };
    for (const pole of poles) {
      columns[1].push({ key: "pole:" + pole.id, name: pole.name, detail: "Pôle", kind: "pole", icon: "resources" });
      links.push(["root", "pole:" + pole.id]);
      for (const team of pole.teams || []) {
        const key = "team:" + pole.id + "/" + team.id;
        columns[2].push({ key, name: team.name, detail: "Équipe", kind: "team", icon: "chat", pole, team });
        links.push(["pole:" + pole.id, key]);
        for (const id of team.agent_ids || []) addAgent(id, key);
      }
    }
    for (const profile of profiles) if (!agents.has(profile.id)) addAgent(profile.id, "root");
    const all = [...agents.values()];
    const rows = Math.max(2, columns[1].length, columns[2].length);
    const wide = Math.max(1, Math.ceil(all.length / rows));
    for (let index = 0; index < wide; index += 1) columns.push(all.filter((_, place) => place % wide === index));
    return { columns: columns.filter((column) => column.length), links };
  }

  function renderMap() {
    const holder = byId("organization-map");
    const { columns, links } = readLattice();
    const rows = Math.max(3, ...columns.map((column) => column.length));
    const [width, height] = [columns.length * COLUMN, rows * ROW + 40];
    holder.style.minWidth = width + "px";
    holder.style.height = height + "px";
    const places = new Map();
    const nodes = columns.flatMap((column, x) => column.map((item, y) => {
      const gap = (height - 30) / column.length;
      // Half a step up or down, one column out of two.
      const shift = column.length > 1 && x % 2 ? Math.min(20, gap / 5) * (x % 4 === 1 ? 1 : -1) : 0;
      const place = { x: (x + .5) / columns.length * 100, y: 26 + gap * (y + .5) - 18 + shift };
      places.set(item.key, place);
      return latticeNode(item, place);
    }));
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("aria-hidden", "true");
    const draw = (from, to, color, strokes, dash) => {
      const [a, b] = [places.get(from), places.get(to)];
      if (!a || !b) return;
      for (const [size, opacity] of strokes) {
        const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
        for (const [name, value] of Object.entries({ x1: a.x + "%", y1: a.y, x2: b.x + "%", y2: b.y, stroke: color, "stroke-width": size, "stroke-opacity": opacity, "stroke-linecap": "round", ...(dash ? { "stroke-dasharray": dash } : {}) })) line.setAttribute(name, value);
        svg.append(line);
      }
    };
    for (const [from, to] of links) draw(from, to, "#9d74e8", [[9, .4], [2, 1]]);
    for (const { from, to } of readRelays()) draw("agent:" + from, "agent:" + to, "#7cc4ff", [[2, .9]], "2 7");
    holder.replaceChildren(svg, ...nodes);
  }

  function latticeNode(item, place) {
    const act = item.profile ? () => edit(item.id) : item.team ? () => editTeam(item.pole, item.team) : null;
    const node = act ? button("", "lattice-node " + item.kind, act) : make("div", "lattice-node " + item.kind);
    const base = make("i");
    base.append(icon(item.icon));
    const text = make("span");
    text.append(make("strong", "", item.name), make("small", "", item.detail));
    node.append(base, text);
    node.title = item.name + ", " + item.detail;
    node.style.left = place.x + "%";
    node.style.top = place.y + "px";
    if (item.id) {
      node.draggable = true;
      node.addEventListener("dragstart", (event) => event.dataTransfer.setData("text/valko-agent", item.id));
    }
    if (item.team) {
      const accept = (event) => {
        if (!event.dataTransfer.types.includes("text/valko-agent")) return;
        event.preventDefault();
        node.classList.add("drop");
      };
      node.addEventListener("dragover", accept);
      node.addEventListener("dragleave", () => node.classList.remove("drop"));
      node.addEventListener("drop", (event) => {
        event.preventDefault();
        moveAgent(event.dataTransfer.getData("text/valko-agent"), item.team);
      });
    }
    return node;
  }

  function moveAgent(id, target) {
    if (!id || (target.agent_ids || []).includes(id)) return;
    for (const pole of poles) {
      for (const team of pole.teams || []) team.agent_ids = (team.agent_ids || []).filter((item) => item !== id);
    }
    target.agent_ids = [...(target.agent_ids || []), id];
    structureChanged(agentName(id) + " rejoint l’équipe " + target.name + ".");
  }

  // The last seven days, counted from the missions kept on this PC.
  function renderCharts() {
    const days = Array.from({ length: DAYS }, (_, index) => {
      const day = new Date();
      day.setDate(day.getDate() - (DAYS - 1 - index));
      return day.toDateString();
    });
    const byDay = days.map((day) => missions.filter((mission) => new Date(mission.updated_at).toDateString() === day));
    const sum = (values) => values.reduce((total, value) => total + value, 0);
    const count = (measure) => byDay.map((items) => sum(items.map(measure)));
    const steps = (status) => (mission) => (mission.steps || []).filter((step) => step.status === status).length;
    const workers = (items) => new Set(items.flatMap((mission) => (mission.steps || []).map((step) => step.agent_id).filter(Boolean))).size;
    const charts = [
      ["Étapes terminées", count(steps("completed")), "#a06bff", "#6b35e0"], ["Missions", count(() => 1), "#5fb2ff", "#6b35d8"],
      ["Étapes en échec", count(steps("failed")), "#ff6480", "#b02a50"], ["Agents au travail", byDay.map(workers), "#7cc4ff", "#8a3fe0", workers(byDay.flat())]
    ];
    byId("organization-charts").replaceChildren(...charts.map(([title, values, from, to, total = sum(values)]) => {
      const card = make("article", "surface");
      const [head, holder] = [make("header"), make("div", "chart")];
      head.append(make("h2", "", title), make("strong", "", total));
      holder.append(curve(values, [from, to], title + ", sept derniers jours : " + values.join(", ")));
      card.title = "Sept derniers jours";
      card.append(head, holder);
      return card;
    }));
  }

  function activity(id) {
    const steps = missions.flatMap((mission) => (mission.steps || []).filter((step) => step.agent_id === id).map((step) => ({ ...step, mission })));
    if (!steps.length) return "Aucune étape récente";
    const total = (status) => steps.filter((step) => step.status === status).length;
    const partners = [...new Set(readRelays().filter(({ from, to }) => from === id || to === id).map(({ from, to }) => agentName(from === id ? to : from)))];
    return [plural(total("completed"), "étape terminée", "étapes terminées"), total("running") && total("running") + " en cours", total("failed") && total("failed") + " en échec", partners.length && "travaille avec " + partners.join(", ")]
      .filter(Boolean).join(", ");
  }

  function renderOrganization() {
    renderMap();
    renderCharts();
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
          actions: [button("Modifier", "secondary-button", () => editTeam(pole, team)), button("Retirer", "danger-button", () => {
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
      box.checked = Boolean(editedTeam?.team.agent_ids?.includes(agent.id));
      label.append(box, agent.name);
      return label;
    }));
    syncOrganizationJson();
  }

  // The same form adds a team or changes one.
  function showTeam(edited) {
    editedTeam = edited;
    byId("team-form-title").textContent = edited ? "Modifier l’équipe " + edited.team.name : "Ajouter une équipe";
    byId("team-add").textContent = edited ? "Appliquer" : "Ajouter l’équipe";
    byId("team-cancel").hidden = !edited;
    byId("team-id").disabled = byId("team-pole").disabled = Boolean(edited);
    byId("team-id").value = edited?.team.id || "";
    byId("team-name").value = edited?.team.name || "";
    if (edited) byId("team-pole").value = edited.pole.id;
    for (const box of byId("team-agent-ids").querySelectorAll("input")) box.checked = Boolean(edited?.team.agent_ids?.includes(box.value));
  }

  function editTeam(pole, team) {
    showTeam({ pole, team });
    byId("team-form").open = true;
    byId("team-form").scrollIntoView({ block: "center" });
    byId("team-name").focus({ preventScroll: true });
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
    if (editedTeam) {
      if (!name) {
        structureStatus("Le nom de l’équipe est obligatoire.", true);
        return;
      }
      const { team } = editedTeam;
      // Members this list cannot show, because they no longer exist, are kept.
      const shown = Array.from(byId("team-agent-ids").querySelectorAll("input"), (box) => box.value);
      team.name = name;
      team.agent_ids = [...(team.agent_ids || []).filter((item) => !shown.includes(item)), ...agentIds];
      showTeam(null);
      structureChanged("Équipe modifiée.");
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
      showTeam(null);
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
      const [organization, agentData, missionData] = await Promise.all([api.organization(), api.agentProfiles(), api.missions(200).catch(() => ({}))]);
      missions = Array.isArray(missionData.missions) ? missionData.missions : [];
      profiles = Array.isArray(agentData.agents) ? agentData.agents : [];
      if (!dirty) {
        // The list is replaced: a team being edited would no longer be part of it.
        if (editedTeam) showTeam(null);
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
  byId("team-cancel").addEventListener("click", () => showTeam(null));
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
