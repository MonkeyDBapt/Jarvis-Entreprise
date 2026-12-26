import { ASSISTANT, agentName, assistantTools, clock, describeApproval, gigabytes, isToday, modelsInMemory, readBody, readTools } from "../overview.js";
import { button, byId, emptyNote, formatDate, make, plural } from "../ui.js";

// "ok": usable now. "ask": waits for the owner. "off": idle or closed. "bad": broken.
const tones = { ok: "good", ask: "warn", off: "", bad: "bad" };
const order = { ask: 0, bad: 1, ok: 2, off: 3 };
const SHOWN = { agents: 4, engine: 4, tools: 5, services: 6 };
const MAX_TEAMS = 4;
const serviceNames = { audit_recorder: "Journal", mission_manager: "Missions", security_store: "Permissions", tool_environment: "Outils internes" };

function agentNodes({ agents, approvals, organization }, open) {
  const places = new Map();
  for (const pole of organization || []) {
    for (const team of pole.teams || []) {
      for (const id of team.agent_ids || []) places.set(id, [...(places.get(id) || []), { pole, team }]);
    }
  }
  const nodes = new Map();
  for (const agent of agents || []) {
    const waiting = (approvals || []).filter((item) => item.subject_id === agent.id);
    const enabled = agent.enabled !== false;
    const where = places.get(agent.id) || [];
    const tools = readTools.filter((tool) => (agent.capabilities || []).includes(tool.id)).map((tool) => tool.label);
    nodes.set(agent.id, {
      key: "agent:" + agent.id, label: agent.name, tone: !enabled ? "off" : waiting.length ? "ask" : "ok",
      state: !enabled ? "Désactivé" : waiting.length ? "Attend un accord" : "Actif",
      detail: agent.description || "Aucune description.", approvals: waiting,
      facts: [
        ["Rôle", agent.role || "Non défini"],
        ["Pôle", [...new Set(where.map((item) => item.pole.name))].join(", ") || "Aucun"],
        ["Équipe", where.map((item) => item.team.name).join(", ") || "Aucune"],
        ["Modèle", agent.model || "Automatique"],
        ["Outils", tools.join(", ") || "Aucun"]
      ],
      actions: [["Modifier l’agent", () => open("organization", agent.id)]]
    });
  }
  return nodes;
}

function agentGroups(data, nodes, open) {
  const groups = [];
  const placed = new Set();
  for (const pole of data.organization || []) {
    const ids = [...new Set((pole.teams || []).flatMap((team) => team.agent_ids || []))].filter((id) => nodes.has(id));
    ids.forEach((id) => placed.add(id));
    groups.push({ id: "pole:" + pole.id, title: pole.name, empty: "Aucun agent", nodes: ids.map((id) => nodes.get(id)) });
  }
  const alone = [...nodes].filter(([id]) => !placed.has(id)).map(([, node]) => node);
  if (alone.length) groups.push({ id: "alone", title: groups.length ? "Sans équipe" : "Agents", nodes: alone });
  if (!groups.length) groups.push({
    id: "alone", title: "Agents", nodes: [],
    empty: data.agents ? "Valko Assistant répond seul pour l’instant." : "Agents indisponibles.",
    action: data.agents && ["Créer un agent", () => open("organization", null)]
  });
  if (groups.length <= MAX_TEAMS) return groups;
  const rest = groups.slice(MAX_TEAMS - 1);
  return [...groups.slice(0, MAX_TEAMS - 1), { id: "rest", title: plural(rest.length, "autre groupe", "autres groupes"), nodes: [...new Set(rest.flatMap((group) => group.nodes))] }];
}

function engineNodes({ system, models }, open, chooseModel) {
  if (!system) return [];
  const { engine, ollama } = system;
  const nodes = [{
    key: "hermes", label: "Moteur Hermes", tone: engine.ready ? "ok" : "bad", state: engine.ready ? "Prêt" : "Non installé",
    detail: "Transmet vos demandes au modèle et rapporte ses réponses.",
    facts: [["Version", engine.version || "Inconnue"]],
    actions: [["Voir les services", () => open("resources")]]
  }];
  const declared = models || [];
  const seen = new Set();
  const choose = (model) => (model ? [["Choisir pour la conversation", () => chooseModel(model.id)]] : []);
  for (const model of ollama.models) {
    const entry = declared.find((item) => item.model_id === model.name && !item.online);
    if (entry) seen.add(entry.id);
    nodes.push({
      key: "model:" + model.name, label: entry?.name || model.name, tone: model.loaded ? "ok" : "off", state: model.loaded ? "En mémoire" : "Au repos",
      detail: model.loaded ? "Ce modèle est chargé et répond sur ce PC." : "Installé sur ce PC. Ollama le charge quand une demande l’utilise.",
      facts: [
        ["Fournisseur", "Ollama, en local"],
        ["Taille", model.size ? gigabytes(model.size) : "Inconnue"],
        ...(model.memory ? [["Mémoire occupée", gigabytes(model.memory)]] : []),
        ...(model.context ? [["Contexte", model.context.toLocaleString("fr-FR")]] : []),
        ...(entry ? [] : [["Liste de choix", "Non déclaré"]])
      ],
      actions: choose(entry)
    });
  }
  for (const model of declared) {
    if (seen.has(model.id)) continue;
    // Ollama answered without this model: it was removed. Otherwise its state cannot be known.
    const missing = model.provider === "ollama" && ollama.reachable;
    nodes.push({
      key: "declared:" + model.id, label: model.name, tone: missing ? "bad" : "off",
      state: missing ? "Introuvable" : model.online ? "En ligne" : "État inconnu",
      detail: missing ? "Déclaré dans Valko, mais absent d’Ollama."
        : model.online ? "Vos messages sortent de ce PC si vous choisissez ce modèle." : "Déclaré dans Valko. Son serveur ne donne pas son état.",
      facts: [["Fournisseur", model.provider], ["Identifiant", model.model_id]],
      actions: missing ? [] : choose(model)
    });
  }
  if (!ollama.reachable) nodes.push({
    key: "ollama", label: "Ollama", tone: "off", state: "Ne répond pas",
    detail: "Ouvrez Ollama pour utiliser un modèle local.", facts: [], actions: []
  });
  return nodes;
}

function toolNodes({ grants, approvals, agents, tools }, open) {
  const state = (resource, idle) => {
    const waiting = (approvals || []).filter((item) => item.resource === resource);
    const given = (grants || []).filter((item) => item.resource === resource);
    if (waiting.length) return { tone: "ask", state: "Attend un accord", approvals: waiting, given };
    return { tone: given.length ? "ok" : "off", state: given.length ? "Ouvert" : idle, approvals: [], given };
  };
  const holders = (given) => [...new Set(given.map((item) => agentName(item.subject_id, agents)))].join(", ") || "Personne";
  const security = [["Voir les permissions", () => open("security")]];
  const nodes = [{
    key: "tool:web", label: "Recherche web", tone: "ok", state: "Disponible",
    detail: "Cherche et lit des pages publiques. Inactive quand Valko est en mode allégé.", facts: [["Accord", "Non requis"]], actions: security
  }];
  for (const tool of assistantTools) {
    const { given, ...rest } = state("hermes:" + tool.id, "Fermé");
    nodes.push({ key: "hermes:" + tool.id, label: tool.label, detail: tool.detail, facts: [["Autorisé pour", holders(given)]], actions: security, ...rest });
  }
  for (const tool of readTools) {
    const { given, ...rest } = state("tool:" + tool.id, "Sur accord");
    const users = (agents || []).filter((agent) => (agent.capabilities || []).includes(tool.id)).map((agent) => agent.name);
    nodes.push({
      key: "tool:" + tool.id, label: tool.label, detail: tool.detail,
      facts: [["Affecté à", users.join(", ") || "Aucun agent"], ["Autorisé pour", holders(given)]], actions: security, ...rest
    });
  }
  for (const tool of tools || []) {
    const enabled = tool.enabled !== false;
    const { given, ...rest } = state("tool:" + tool.id, "Sur accord");
    nodes.push({
      key: "custom:" + tool.id, label: tool.name, detail: tool.description || "Outil personnalisé.",
      facts: [["Autorisé pour", holders(given)]], actions: [["Modifier les outils", () => open("resources")]],
      ...rest, ...(enabled ? {} : { tone: "off", state: "Désactivé" })
    });
  }
  return nodes;
}

function serviceNodes(data, open) {
  const { services, missions, memories, voice, approvals, grants, audit } = data;
  const nodes = [];
  const health = new Map((services || []).map((service) => [service.id, service]));
  const add = (id, node) => {
    const service = id && health.get(id);
    // A service that is merely not started yet is not a failure.
    const broken = service && ["unavailable", "error"].includes(service.status);
    nodes.push(broken ? { ...node, tone: "bad", state: "En panne" } : node);
  };
  const running = (missions || []).filter((mission) => mission.status === "running").length;
  add("mission_manager", {
    key: "missions", label: "Missions", tone: missions ? "ok" : "bad", state: !missions ? "Indisponible" : running ? running + " en cours" : "Disponible",
    detail: "Découpe une demande en étapes et suit leur avancement.",
    facts: missions ? [["Aujourd’hui", missions.filter((mission) => isToday(mission.updated_at)).length], ["En cours", running]] : [],
    actions: [["Ouvrir les missions", () => open("missions")]]
  });
  const count = memories && (memories.length >= 100 ? "100 souvenirs ou plus" : memories.length ? plural(memories.length, "souvenir") : "Vide");
  add(null, {
    key: "memory", label: "Mémoire", tone: memories ? "ok" : "bad", state: count || "Indisponible",
    detail: "Ce que vous avez demandé à Valko de retenir.", facts: [], actions: [["Ouvrir la mémoire", () => open("settings", "memory-list")]]
  });
  add(null, {
    key: "voice", label: "Voix", tone: !voice ? "bad" : voice.synthesis_available ? "ok" : "off", state: !voice ? "Indisponible" : voice.synthesis_available ? "Prête" : "Navigateur",
    detail: "Lit les réponses à voix haute.",
    facts: voice ? [["Voix naturelle", voice.synthesis_available ? "Installée" : "Non installée"], ["Dictée locale", voice.transcription_available ? "Installée" : "Non installée"]] : [],
    actions: [["Régler la voix", () => open("settings", "voice-status")]]
  });
  const waiting = (approvals || []).length;
  add("security_store", {
    key: "permissions", label: "Permissions", tone: !approvals ? "bad" : waiting ? "ask" : "ok", state: !approvals ? "Indisponible" : waiting ? plural(waiting, "demande") : "À jour",
    detail: "Tout est refusé par défaut. Vous seul accordez les droits.", approvals: approvals || [],
    facts: [["Droits actifs", (grants || []).length], ["En attente", waiting]], actions: [["Ouvrir la sécurité", () => open("security")]]
  });
  add("audit_recorder", {
    key: "audit", label: "Journal", tone: audit ? "ok" : "bad", state: audit ? "Disponible" : "Indisponible",
    detail: "Garde la trace des accords, des refus et des actions.",
    facts: [["Dernière entrée", audit?.length ? formatDate(audit[audit.length - 1].timestamp) : "Aucune"]], actions: [["Lire le journal", () => open("security", "audit-list")]]
  });
  for (const service of services || []) {
    if (["unavailable", "error"].includes(service.status) && service.id === "tool_environment") add(service.id, {
      key: service.id, label: serviceNames[service.id], detail: "Fait fonctionner les outils de Valko.", facts: [], actions: [["Voir les services", () => open("resources")]]
    });
  }
  return nodes;
}

export function initBodyView({ open, chooseModel, decide, scope, isActive, isBusy }) {
  const map = byId("body-map");
  const lines = byId("body-lines");
  let nodes = new Map();
  let links = [];
  let selected = null;
  let ticket = 0;
  let drawn = "";
  let agents = [];

  function nodeButton(node) {
    const item = button("", "body-node", () => select(node.key));
    const text = make("span");
    text.append(make("strong", "", node.label), make("small", "", node.state));
    item.append(make("i", "mark " + (tones[node.tone] || "idle")), text);
    item.title = node.label;
    item.dataset.key = node.key;
    item.setAttribute("aria-pressed", "false");
    return item;
  }

  function group({ id, title, nodes: content, empty, action }, area, limit) {
    const box = make("section", "body-group " + area);
    box.append(make("h2", "", title));
    const holder = make("div", "body-nodes");
    // Sorting first keeps what needs attention visible when the group is cut.
    const sorted = content.length > limit ? content.slice().sort((a, b) => order[a.tone] - order[b.tone]) : content;
    const shown = sorted.length > limit ? sorted.slice(0, limit - 1) : sorted;
    for (const node of content) nodes.set(node.key, node);
    for (const node of shown) {
      const item = nodeButton(node);
      holder.append(item);
      links.push({ item, node, area });
    }
    if (shown.length < sorted.length) {
      const more = {
        key: "more:" + id, label: "+ " + plural(sorted.length - shown.length, "autre"), state: "Tout afficher", tone: "off",
        title, detail: "", facts: [], actions: [], content: sorted
      };
      nodes.set(more.key, more);
      holder.append(nodeButton(more));
    }
    if (!content.length && empty) holder.append(emptyNote(empty));
    if (action) holder.append(button(action[0], "secondary-button", action[1]));
    box.append(holder);
    return box;
  }

  function drawLines() {
    const frame = map.getBoundingClientRect();
    if (!frame.width || getComputedStyle(lines).display === "none") return;
    const core = byId("body-core").getBoundingClientRect();
    const x = core.left + core.width / 2 - frame.left;
    const y = core.top + core.height / 2 - frame.top;
    lines.setAttribute("viewBox", "0 0 " + frame.width + " " + frame.height);
    lines.replaceChildren(...links.map(({ item, node, area }) => {
      const box = item.getBoundingClientRect();
      const side = area === "left" || area === "right";
      const tx = (area === "left" ? box.right : area === "right" ? box.left : box.left + box.width / 2) - frame.left;
      const ty = (area === "top" ? box.bottom : area === "bottom" ? box.top : box.top + box.height / 2) - frame.top;
      const mx = (x + tx) / 2;
      // Turning close to the node keeps the line clear of the groups on each side.
      const near = area === "top" ? 1 : -1;
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", side ? `M${x} ${y}C${mx} ${y} ${mx} ${ty} ${tx} ${ty}` : `M${x} ${y}C${x} ${ty + near * 20} ${tx} ${ty + near * 60} ${tx} ${ty}`);
      path.setAttribute("class", node.tone + (node.key === selected ? " selected" : ""));
      return path;
    }));
  }

  function select(key) {
    selected = key;
    renderSelection();
    // On a narrow screen the details are below the map.
    if (window.matchMedia("(max-width: 1180px)").matches) byId("body-detail").scrollIntoView({ block: "nearest" });
  }

  function renderSelection() {
    for (const item of map.querySelectorAll("[data-key]")) item.setAttribute("aria-pressed", String(item.dataset.key === selected));
    renderDetail(nodes.get(selected));
    drawLines();
  }

  function renderDetail(node) {
    const detail = byId("body-detail");
    detail.replaceChildren(make("h2", "", node.title || node.label));
    if (node.content) {
      const holder = make("div", "body-nodes");
      holder.append(...node.content.map(nodeButton));
      detail.append(holder);
      return;
    }
    detail.append(make("span", "badge " + (tones[node.tone] || ""), node.state), make("p", "body-about", node.detail));
    const facts = make("dl", "body-facts");
    for (const [label, value] of node.facts) {
      const row = make("div");
      row.append(make("dt", "", label), make("dd", "", value));
      facts.append(row);
    }
    if (node.facts.length) detail.append(facts);
    for (const item of node.approvals || []) {
      const { who, wish } = describeApproval(item, agents);
      const card = make("div", "request-card");
      const actions = make("div", "form-actions");
      const answer = async (approve) => { if (await decide(item, approve)) refresh(); };
      actions.append(button("Autoriser une fois", "primary-button", () => answer(true)), button("Refuser", "secondary-button", () => answer(false)));
      card.append(make("strong", "", wish), make("p", "", "Demandé par " + who + (isToday(item.created_at) ? " à " + clock(item.created_at) : " le " + formatDate(item.created_at)) + "."), actions);
      detail.append(card);
    }
    for (const [label, run] of node.actions) detail.append(button(label, "secondary-button body-action", run));
  }

  function render(data) {
    nodes = new Map();
    links = [];
    agents = data.agents || [];
    const ready = data.system?.engine.ready;
    const busy = isBusy();
    const model = modelsInMemory(data.system)[0];
    const waiting = (data.approvals || []).filter((item) => item.subject_id === ASSISTANT);
    const core = {
      key: "core", label: "Noyau de Valko", tone: ready ? "ok" : "bad", state: !data.system ? "Ne répond pas" : !ready ? "Moteur manquant" : busy ? "Traite votre demande" : "Prêt",
      detail: "Choisit l’agent, le modèle et les étapes de chaque demande, dans la limite de vos permissions.",
      facts: [["Agent par défaut", "Valko Assistant"], ["Modèle en mémoire", model?.name || "Aucun"], ["Version", data.system?.version || "Inconnue"]],
      approvals: waiting, actions: [["Ouvrir la conversation", () => open("chat")]]
    };
    nodes.set(core.key, core);
    byId("body-core").querySelector("span").textContent = busy ? "Au travail" : "Noyau";

    const top = make("div", "body-top");
    top.append(...agentGroups(data, agentNodes(data, open), open).map((item) => group(item, "top", SHOWN.agents)));
    map.querySelectorAll(".body-top, .body-group").forEach((node) => node.remove());
    map.prepend(top);
    byId("body-core").before(group({ id: "engine", title: "Moteur et modèles", empty: "État indisponible.", nodes: engineNodes(data, open, chooseModel) }, "left", SHOWN.engine));
    map.append(
      group({ id: "tools", title: "Outils", nodes: toolNodes(data, open) }, "right", SHOWN.tools),
      group({ id: "services", title: "Services", nodes: serviceNodes(data, open) }, "bottom", SHOWN.services)
    );
    if (!nodes.has(selected)) selected = [...nodes.values()].find((node) => node.key.startsWith("agent:") && node.tone === "ask")?.key || "core";
    renderSelection();
  }

  async function refresh() {
    const current = ++ticket;
    const data = await readBody(scope());
    if (current !== ticket || !isActive()) return;
    // The memory of the PC changes at each reading and is not shown here.
    const signature = JSON.stringify([{ ...data, system: { ...data.system, memory: null } }, isBusy()]);
    if (signature === drawn) return;
    drawn = signature;
    const focused = map.contains(document.activeElement) ? document.activeElement.dataset.key : null;
    render(data);
    if (focused) [...map.querySelectorAll("[data-key]")].find((item) => item.dataset.key === focused)?.focus();
  }

  byId("body-core").addEventListener("click", () => select("core"));
  new ResizeObserver(drawLines).observe(map);
  return { refresh };
}
