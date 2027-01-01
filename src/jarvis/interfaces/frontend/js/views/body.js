import { api } from "../api.js";
import { ASSISTANT, agentName, assistantTools, clock, describeApproval, gigabytes, isToday, missionStates, modelsInMemory, readBody, readTools, shorten } from "../overview.js";
import { createNetwork, drawDeck, drawMonitor, glassSphere } from "../network.js";
import { motionWanted, setMotion, watchMotion } from "../scene.js";
import { button, byId, emptyNote, formatDate, make, plural, toast } from "../ui.js";

// "ok": usable now. "ask": waits for the owner. "off": idle or closed. "bad": broken.
const tones = { ok: "good", ask: "warn", off: "", bad: "bad" };
const MAX_MISSIONS = 6;
// Where the spheres stand above the desk: x and y from 0 to 1, then their share of its height.
// The first ones are the ends of the cables, for what matters most.
const spots = {
  models: [[.87, .2, .15, true], [.085, .87, .2], [.31, .74, .15], [.665, .395, .09]],
  agents: [[.125, .27, .1], [.205, .385, .09], [.785, .93, .09], [.565, .09, .1], [.37, .265, .06], [.745, .8, .08], [.59, .87, .06], [.425, .115, .07], [.715, .06, .075], [.5, .28, .08]],
  others: [[.83, .52, .075], [.22, .56, .065], [.925, .64, .07], [.065, .5, .06], [.3, .4, .05], [.955, .4, .065], [.81, .74, .06], [.44, .86, .055], [.16, .7, .055], [.62, .2, .075], [.94, .84, .065], [.27, .09, .055], [.75, .3, .055], [.04, .12, .055], [.21, .93, .05], [.68, .68, .055], [.34, .56, .05], [.955, .07, .05]]
};
const families = { models: "models", agents: "agents", memory: "others", missions: "others", security: "others", voice: "others", tools: "others" };
// Beyond this number the names cover each other: the desk still lists everything.
const MAX_SPHERES = 44;
const serviceNames = { audit_recorder: "Journal", mission_manager: "Missions", security_store: "Permissions", tool_environment: "Outils internes" };

const teamKey = (pole, team) => "team:" + pole.id + "/" + team.id;

function toolLabel(resource) {
  return [...readTools.map((tool) => ["tool:" + tool.id, tool.label]), ...assistantTools.map((tool) => ["hermes:" + tool.id, tool.label])]
    .find(([id]) => id === resource)?.[1] || resource;
}

function teamNode(pole, team, agents, open) {
  const members = (team.agent_ids || []).map((id) => ({ id, name: agentName(id, agents), active: id === ASSISTANT || agents.some((agent) => agent.id === id && agent.enabled !== false) }));
  const active = members.filter((member) => member.active).length;
  return {
    key: teamKey(pole, team), label: team.name, tone: active ? "ok" : "off", state: active ? active + " sur " + plural(members.length, "actif") : members.length ? "Agents désactivés" : "Équipe vide",
    detail: "Équipe du pôle " + pole.name + ".", facts: [], team: { pole: pole.id, id: team.id, members: members.map((member) => member.id) },
    links: ["core", ...members.map((member) => (member.id === ASSISTANT ? "core" : "agent:" + member.id))],
    actions: [["Ouvrir l’organisation", () => open("organization")]]
  };
}

function agentNodes({ agents, approvals, organization, grants }, open) {
  const teams = new Map();
  for (const pole of organization || []) {
    for (const team of pole.teams || []) {
      for (const id of team.agent_ids || []) teams.set(id, [...(teams.get(id) || []), { pole, team }]);
    }
  }
  const nodes = new Map();
  for (const agent of agents || []) {
    const waiting = (approvals || []).filter((item) => item.subject_id === agent.id);
    const enabled = agent.enabled !== false;
    const where = teams.get(agent.id) || [];
    const tools = readTools.filter((tool) => (agent.capabilities || []).includes(tool.id));
    const rights = (grants || []).filter((item) => item.subject_id === agent.id).map((item) => toolLabel(item.resource));
    nodes.set(agent.id, {
      key: "agent:" + agent.id, label: agent.name, tone: !enabled ? "off" : waiting.length ? "ask" : "ok",
      state: !enabled ? "Désactivé" : waiting.length ? "Attend un accord" : "Actif",
      detail: agent.description || "Aucune description.", approvals: waiting,
      facts: [
        ["Pôle", [...new Set(where.map((item) => item.pole.name))].join(", ") || "Aucun"],
        ["Équipe", where.map((item) => item.team.name).join(", ") || "Aucune"],
        ["Modèle", agent.model || "Automatique"],
        ["Outils", tools.map((tool) => tool.label).join(", ") || "Aucun"],
        ["Autorisations", rights.join(", ") || "Aucune"]
      ],
      role: { id: agent.id, value: agent.role || "" },
      links: [...(where.length ? where.map(({ pole, team }) => teamKey(pole, team)) : ["core"]), ...tools.map((tool) => "tool:" + tool.id)],
      actions: [["Modifier l’agent", () => open("organization", agent.id)]]
    });
  }
  return nodes;
}

// The teams and agents by pole, then the agents without a team.
function agentSections(data, open) {
  const nodes = agentNodes(data, open);
  const sections = [];
  const placed = new Set();
  for (const pole of data.organization || []) {
    const ids = [...new Set((pole.teams || []).flatMap((team) => team.agent_ids || []))].filter((id) => nodes.has(id));
    ids.forEach((id) => placed.add(id));
    const teams = (pole.teams || []).map((team) => teamNode(pole, team, data.agents || [], open));
    if (teams.length) sections.push({ title: pole.name, nodes: [...teams, ...ids.map((id) => nodes.get(id))] });
  }
  const alone = [...nodes].filter(([id]) => !placed.has(id)).map(([, node]) => node);
  if (alone.length) sections.push({ title: sections.length ? "Sans équipe" : "", nodes: alone });
  return sections;
}

function engineNodes({ system, models }, open, chooseModel) {
  if (!system) return [];
  const { engine, ollama } = system;
  const nodes = [{
    key: "hermes", label: "Moteur Hermes", tone: engine.ready ? "ok" : "bad", state: engine.ready ? "Prêt" : "Non installé",
    detail: "Transmet vos demandes au modèle et rapporte ses réponses.",
    facts: [["Version", engine.version || "Inconnue"]],
    links: ["core"], actions: [["Voir les services", () => open("resources")]]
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
      size: model.loaded ? 46 : 34, links: model.loaded ? ["hermes", "core"] : ["hermes"],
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
      links: ["hermes"], actions: missing ? [["Retirer de la liste", () => open("settings", "config-models")]] : choose(model)
    });
  }
  if (!ollama.reachable) nodes.push({
    key: "ollama", label: "Ollama", tone: "off", state: "Ne répond pas",
    detail: "Ouvrez Ollama pour utiliser un modèle local.", facts: [], links: ["hermes"], actions: []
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
  const users = (given) => given.map((item) => (item.subject_id === ASSISTANT ? "core" : "agent:" + item.subject_id));
  const holders = (given) => [...new Set(given.map((item) => agentName(item.subject_id, agents)))].join(", ") || "Personne";
  const security = [["Voir les permissions", () => open("security")]];
  const nodes = [{
    key: "tool:web", label: "Recherche web", tone: "ok", state: "Disponible",
    detail: "Cherche et lit des pages publiques. Inactive quand Valko est en mode allégé.", facts: [["Accord", "Non requis"]], links: ["core"], actions: security
  }];
  for (const tool of assistantTools) {
    const { given, ...rest } = state("hermes:" + tool.id, "Fermé");
    nodes.push({ key: "hermes:" + tool.id, label: tool.label, detail: tool.detail, facts: [["Autorisé pour", holders(given)]], links: users(given), actions: security, ...rest });
  }
  for (const tool of readTools) {
    const { given, ...rest } = state("tool:" + tool.id, "Sur accord");
    const holding = (agents || []).filter((agent) => (agent.capabilities || []).includes(tool.id)).map((agent) => agent.name);
    nodes.push({
      key: "tool:" + tool.id, label: tool.label, detail: tool.detail,
      facts: [["Affecté à", holding.join(", ") || "Aucun agent"], ["Autorisé pour", holders(given)]], links: users(given), actions: security, ...rest
    });
  }
  for (const tool of tools || []) {
    const enabled = tool.enabled !== false;
    const { given, ...rest } = state("tool:" + tool.id, "Sur accord");
    nodes.push({
      key: "custom:" + tool.id, label: tool.name, detail: tool.description || "Outil personnalisé.",
      facts: [["Autorisé pour", holders(given)]], links: users(given), actions: [["Modifier les outils", () => open("resources")]],
      ...rest, ...(enabled ? {} : { tone: "off", state: "Désactivé" })
    });
  }
  return nodes;
}

function serviceNodes(data, open) {
  const { services, missions, memories, voice, approvals, grants, audit } = data;
  const nodes = { missions: [], memory: [], voice: [], security: [], tools: [] };
  const health = new Map((services || []).map((service) => [service.id, service]));
  const add = (family, id, node) => {
    const service = id && health.get(id);
    // A service that is merely not started yet is not a failure.
    const broken = service && ["unavailable", "error"].includes(service.status);
    node = { links: ["core"], ...node };
    nodes[family].push(broken ? { ...node, tone: "bad", state: "En panne" } : node);
  };
  const running = (missions || []).filter((mission) => mission.status === "running").length;
  add("missions", "mission_manager", {
    key: "service:missions", label: "Suivi des missions", tone: missions ? "ok" : "bad", state: !missions ? "Indisponible" : running ? running + " en cours" : "Disponible",
    detail: "Découpe une demande en étapes et suit leur avancement.",
    facts: missions ? [["Aujourd’hui", missions.filter((mission) => isToday(mission.updated_at)).length], ["En cours", running]] : [],
    actions: [["Ouvrir les missions", () => open("missions")]]
  });
  for (const mission of (missions || []).slice(0, MAX_MISSIONS)) {
    const [state, tone] = missionStates[mission.status] || [mission.status, ""];
    const steps = mission.steps || [];
    const workers = [...new Set(steps.map((step) => step.agent_id).filter(Boolean))];
    nodes.missions.push({
      list: true, links: ["service:missions", ...workers.map((id) => "agent:" + id)], key: "mission:" + mission.id, label: shorten(mission.goal, 70), state,
      tone: { good: "ok", active: "ok", warn: "ask", bad: "bad" }[tone] || "off", detail: shorten(mission.goal, 300),
      facts: [["Étapes", steps.filter((step) => step.status === "completed").length + " sur " + steps.length], ["Mise à jour", formatDate(mission.updated_at)]],
      actions: [["Ouvrir la mission", () => open("missions", mission.id)]]
    });
  }
  const count = memories && (memories.length >= 100 ? "100 souvenirs ou plus" : memories.length ? plural(memories.length, "souvenir") : "Vide");
  add("memory", null, {
    key: "service:memory", label: "Souvenirs", tone: memories ? "ok" : "bad", state: count || "Indisponible",
    detail: "Ce que vous avez demandé à Valko de retenir.", facts: [], actions: [["Ouvrir la mémoire", () => open("memory")]]
  });
  const speech = [["Régler la voix", () => open("settings", "voice-status")]];
  add("voice", null, {
    key: "service:voice", label: "Voix naturelle", tone: !voice ? "bad" : voice.synthesis_available ? "ok" : "off",
    state: !voice ? "Indisponible" : voice.synthesis_available ? "Prête" : "Non installée",
    detail: voice && !voice.synthesis_available ? "La voix du navigateur lit les réponses à sa place." : "Lit les réponses à voix haute, sur ce PC.", facts: [], actions: speech
  });
  add("voice", null, {
    key: "service:dictation", label: "Dictée locale", tone: voice?.transcription_available ? "ok" : "off",
    state: !voice ? "Indisponible" : voice.transcription_available ? "Prête" : "Non installée",
    detail: voice?.transcription_available ? "Écrit ce que vous dites, sur ce PC." : "La dictée du navigateur la remplace quand il en propose une.", facts: [], actions: speech
  });
  const waiting = (approvals || []).length;
  add("security", "security_store", {
    key: "service:permissions", label: "Permissions", tone: !approvals ? "bad" : waiting ? "ask" : "ok", state: !approvals ? "Indisponible" : waiting ? plural(waiting, "demande") : "À jour",
    detail: "Tout est refusé par défaut. Vous seul accordez les droits.", approvals: approvals || [],
    links: ["core", ...(grants || []).map((item) => item.resource)],
    facts: [["Droits actifs", (grants || []).length], ["En attente", waiting]], actions: [["Ouvrir la sécurité", () => open("security")]]
  });
  add("security", "audit_recorder", {
    key: "service:audit", label: "Journal", links: ["service:permissions"], tone: audit ? "ok" : "bad", state: audit ? "Disponible" : "Indisponible",
    detail: "Garde la trace des accords, des refus et des actions.",
    facts: [["Dernière entrée", audit?.length ? formatDate(audit[audit.length - 1].timestamp) : "Aucune"]], actions: [["Lire le journal", () => open("security", "audit-list")]]
  });
  for (const service of services || []) {
    if (["unavailable", "error"].includes(service.status) && service.id === "tool_environment") add("tools", service.id, {
      key: "service:" + service.id, label: serviceNames[service.id], detail: "Fait fonctionner les outils de Valko.", facts: [], actions: [["Voir les services", () => open("resources")]]
    });
  }
  return nodes;
}

// Everything Valko is made of, in the seven parts of the desk under the scene.
function readParts(data, open, chooseModel) {
  const services = serviceNodes(data, open);
  const count = (services.memory[0] || {}).state;
  const running = (data.missions || []).filter((mission) => mission.status === "running").length;
  const parts = {
    models: { label: "Modèles", detail: "Ce qui réfléchit, et l’endroit où il tourne.", sections: [{ title: "", nodes: engineNodes(data, open, chooseModel) }], empty: "État indisponible.", action: ["Ouvrir les ressources", () => open("resources")] },
    agents: {
      label: "Agents", detail: "Les spécialistes que Valko peut appeler.", sections: agentSections(data, open), summary: data.agents ? "" : "Indisponible",
      empty: data.agents ? "Valko Assistant répond seul pour l’instant." : "Agents indisponibles.",
      action: data.agents?.length ? ["Ouvrir l’organisation", () => open("organization")] : ["Créer un agent", () => open("organization", null)]
    },
    missions: { label: "Missions", detail: "Les demandes découpées en étapes, les plus récentes d’abord.", sections: [{ title: "", nodes: services.missions }], summary: running ? running + " en cours" : "", action: ["Ouvrir les missions", () => open("missions")] },
    tools: { label: "Outils", detail: "Ce que Valko peut utiliser, avec votre accord.", sections: [{ title: "", nodes: [...toolNodes(data, open), ...services.tools] }], action: ["Voir les permissions", () => open("security")] },
    memory: { label: "Mémoire", detail: "Ce que vous avez demandé à Valko de retenir.", sections: [{ title: "", nodes: services.memory }], summary: count, action: ["Ouvrir la mémoire", () => open("memory")] },
    security: { label: "Sécurité", detail: "Tout est refusé par défaut. Vous seul accordez les droits.", sections: [{ title: "", nodes: services.security }], action: ["Ouvrir la sécurité", () => open("security")] },
    voice: { label: "Voix", detail: "Parler à Valko et l’entendre répondre.", sections: [{ title: "", nodes: services.voice }], action: ["Régler la voix", () => open("settings", "voice-status")] }
  };
  for (const part of Object.values(parts)) {
    part.nodes = [...new Set(part.sections.flatMap((section) => section.nodes))];
    const total = (tone) => part.nodes.filter((node) => node.tone === tone).length;
    const [ask, bad, ok] = [total("ask"), total("bad"), total("ok")];
    part.tone = ask ? "ask" : bad ? "bad" : ok ? "ok" : "off";
    part.state = ask ? ask + " en attente" : bad ? plural(bad, "problème") : part.summary || (part.nodes.length ? ok + " sur " + plural(part.nodes.length, "actif") : "Aucun");
  }
  return parts;
}

export function initBodyView({ open, chooseModel, decide, scope, isActive, isBusy }) {
  const map = byId("body-map");
  const desk = byId("body-desk");
  const detail = byId("body-detail");
  const core = byId("body-core");
  let parts = {};
  // Every element by its key, "core" included.
  let nodes = new Map();
  let links = [];
  let places = new Map();
  let spotOf = new Map();
  // Either the key of an element, or the name of a part.
  let selected = null;
  let part = null;
  let ticket = 0;
  let drawn = "";
  let data = {};

  const scene = createNetwork(map, { isBusy, layout, chosen: () => (part ? [] : segments(links.filter((link) => link.includes(selected)))) });

  function segments(pairs) {
    return pairs.map(([from, to]) => [places.get(from), places.get(to)]).filter(([a, b]) => a && b)
      .map(([a, b]) => ({ x1: a.x, y1: a.y, x2: b.x, y2: b.y }));
  }

  const onScene = () => [...map.querySelectorAll(".body-node")];

  // The stage leaves room for the desk below, and for the details on its right.
  function layout({ width, height }) {
    const beside = window.matchMedia("(min-width: 1181px)").matches ? detail.offsetWidth + 12 : 0;
    const area = { width: width - beside, height: height - desk.offsetHeight + 6 };
    const unit = Math.min(area.width / 1.5, area.height);
    const put = (item, [x, y], size) => {
      // The name must stay inside, at the edges and above the desk.
      const half = Math.max(size, item.lastChild.offsetWidth) / 2 + 6;
      const place = { x: Math.min(area.width - half, Math.max(half, x * area.width)), y: Math.min(area.height - size / 2 - 26, Math.max(size / 2 + 6, y * area.height)) };
      places.set(item === core ? "core" : item.dataset.key, place);
      item.style.left = place.x + "px";
      item.style.top = place.y + "px";
      item.style.setProperty("--size", size + "px");
      return { ...place, size };
    };
    places = new Map();
    put(core, [.5, .565], unit * .17);
    const spheres = onScene().map((item) => {
      const [x, y, share, target] = spotOf.get(item.dataset.key);
      return { ...put(item, [x, y], Math.max(20, unit * share)), target };
    });
    return { area, nodes: spheres, links: segments(links) };
  }

  // Each element takes the first free place of its family, then of the others, then the emptiest one.
  function findSpots(shown) {
    const taken = new Set();
    const used = [[.5, .565]];
    const free = (list) => list.find((spot) => !taken.has(spot));
    return new Map(shown.map(({ node, family }) => {
      let spot = free(spots[family]) || (family === "others" ? null : free(spots.others)) || free(spots.models.slice(1)) || free(spots.agents);
      if (!spot) {
        const room = ([x, y]) => Math.min(...used.map(([a, b]) => Math.hypot((x - a) * 1.6, y - b)));
        for (let x = .05; x < .97; x += .046) {
          for (let y = .07; y < .95; y += .06) if (!spot || room([x, y]) > room(spot)) spot = [x, y, .045];
        }
      }
      taken.add(spot);
      used.push(spot);
      return [node.key, spot];
    }));
  }

  function drawNodes() {
    onScene().forEach((item) => item.remove());
    const shown = Object.entries(families).flatMap(([id, family]) => parts[id].nodes.filter((node) => !node.list).map((node) => ({ node, family }))).slice(0, MAX_SPHERES);
    spotOf = findSpots(shown);
    for (const { node } of shown) {
      const item = button("", "body-node " + node.tone, () => select(node.key));
      item.append(glassSphere(node.tone), make("span", "", node.label));
      item.dataset.key = node.key;
      item.setAttribute("aria-label", node.label + ", " + node.state);
      map.append(item);
    }
  }

  // A link is kept once, whichever side declares it.
  function readLinks() {
    const found = new Map();
    for (const node of nodes.values()) {
      for (const target of node.links || []) {
        if (target !== node.key && nodes.has(target)) found.set([node.key, target].sort().join("|"), [node.key, target]);
      }
    }
    return [...found.values()];
  }

  const neighbours = (key) => links.filter((link) => link.includes(key)).map(([from, to]) => (from === key ? to : from));
  const partOf = (key) => Object.keys(parts).find((id) => parts[id].nodes.some((node) => node.key === key));

  function select(key) {
    selected = key;
    part = null;
    renderSelection();
    // On a narrow screen the details are below the scene.
    if (window.matchMedia("(max-width: 1180px)").matches) detail.scrollIntoView({ block: "nearest" });
  }

  function selectPart(id) {
    part = id;
    renderSelection();
    if (window.matchMedia("(max-width: 1180px)").matches) detail.scrollIntoView({ block: "nearest" });
  }

  function renderSelection() {
    if (!part && !nodes.has(selected)) selected = "core";
    const near = part ? parts[part].nodes.map((node) => node.key) : [selected, ...neighbours(selected)];
    const everything = !part && selected === "core";
    core.setAttribute("aria-pressed", String(everything));
    for (const item of onScene()) {
      item.classList.toggle("near", near.includes(item.dataset.key));
      item.classList.toggle("dim", !everything && !near.includes(item.dataset.key));
      item.setAttribute("aria-pressed", String(!part && item.dataset.key === selected));
    }
    const current = part || partOf(selected);
    for (const item of byId("body-screens").children) item.setAttribute("aria-pressed", String(item.dataset.key === current));
    if (part) renderPart(parts[part]);
    else renderNode(nodes.get(selected));
    scene.choose();
  }

  function renderDesk() {
    byId("body-screens").replaceChildren(...Object.entries(parts).map(([id, { label, state, tone }]) => {
      const item = button("", "", () => selectPart(id));
      item.append(make("span", "", label), make("strong", tone === "ask" || tone === "bad" ? tones[tone] : "", state), make("canvas"));
      item.lastChild.setAttribute("aria-hidden", "true");
      item.dataset.key = id;
      return item;
    }));
    paintDesk();
  }

  function paintDesk() {
    for (const item of byId("body-screens").children) drawMonitor(item.lastChild, item.dataset.key, parts[item.dataset.key].nodes.map((node) => node.tone));
    drawDeck(byId("body-deck"));
  }

  function renderPart(shown) {
    detail.replaceChildren(make("h2", "", shown.label), make("p", "body-about", shown.detail));
    for (const section of shown.sections) {
      if (section.title) detail.append(make("h3", "", section.title));
      const list = make("div", "body-items");
      list.append(...section.nodes.map((node) => {
        const item = button("", "body-item", () => {
          select(node.key);
          detail.querySelector("button").focus();
        });
        const text = make("span");
        text.append(make("strong", "", node.label), make("small", tones[node.tone], node.state));
        item.append(make("i", "mark " + (tones[node.tone] || "idle")), text);
        item.dataset.key = node.key;
        return item;
      }));
      detail.append(list);
    }
    if (!shown.nodes.length) detail.append(emptyNote(shown.empty || "Rien à afficher."));
    detail.append(button(shown.action[0], "secondary-button body-action", shown.action[1]));
  }

  async function save(control, action, message) {
    control.disabled = true;
    try {
      await action();
      toast(message);
      await refresh();
    } catch (error) {
      toast(error.message, true);
      control.disabled = false;
    }
  }

  // The saved list is read again first: another screen may have changed it meanwhile.
  function roleEditor({ id, value }) {
    const form = make("form", "body-edit");
    const label = make("label", "", "Rôle");
    const input = make("input");
    input.maxLength = 120;
    input.value = value;
    input.required = true;
    label.append(input);
    const submit = make("button", "primary-button", "Enregistrer le rôle");
    form.append(label, submit);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      save(submit, async () => {
        const agents = (await api.agentProfiles()).agents || [];
        if (!agents.some((agent) => agent.id === id)) throw new Error("Cet agent n’existe plus.");
        await api.saveAgentProfiles(agents.map((agent) => (agent.id === id ? { ...agent, role: input.value.trim() } : agent)));
      }, "Rôle enregistré. Il s’applique dès la prochaine demande.");
    });
    return form;
  }

  function teamEditor({ pole, id, members }) {
    const form = make("form", "body-edit");
    const group = make("fieldset", "tool-choice");
    group.append(make("legend", "", "Composition"));
    const known = [{ id: ASSISTANT, name: "Valko Assistant" }, ...(data.agents || [])];
    // A member that no longer exists stays listed, so that saving does not drop it silently.
    for (const lost of members.filter((member) => !known.some((agent) => agent.id === member))) known.push({ id: lost, name: lost + " (introuvable)" });
    for (const agent of known) {
      const line = make("label", "checkbox-line");
      const box = make("input");
      box.type = "checkbox";
      box.value = agent.id;
      box.checked = members.includes(agent.id);
      line.append(box, agent.name);
      group.append(line);
    }
    const submit = make("button", "primary-button", "Enregistrer l’équipe");
    form.append(group, submit);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const chosen = [...group.querySelectorAll("input:checked")].map((box) => box.value);
      save(submit, async () => {
        const { poles } = await api.organization();
        const team = poles.find((item) => item.id === pole)?.teams?.find((item) => item.id === id);
        if (!team) throw new Error("Cette équipe n’existe plus.");
        team.agent_ids = chosen;
        await api.saveOrganization(poles);
      }, "Équipe enregistrée.");
    });
    return form;
  }

  function renderNode(node) {
    detail.replaceChildren();
    const home = partOf(node.key);
    if (home) {
      detail.append(button("Voir tout : " + parts[home].label, "quiet-button body-back", () => {
        selectPart(home);
        [...detail.querySelectorAll("[data-key]")].find((item) => item.dataset.key === node.key)?.focus();
      }));
    }
    detail.append(make("h2", "", node.label), make("span", "badge " + (tones[node.tone] || ""), node.state), make("p", "body-about", node.detail));
    const facts = make("dl", "body-facts");
    for (const [label, value] of node.facts) {
      const row = make("div");
      row.append(make("dt", "", label), make("dd", "", value));
      facts.append(row);
    }
    if (node.facts.length) detail.append(facts);
    if (node.role) detail.append(roleEditor(node.role));
    if (node.team) detail.append(teamEditor(node.team));
    for (const item of node.approvals || []) {
      const { who, wish } = describeApproval(item, data.agents);
      const card = make("div", "request-card");
      const actions = make("div", "form-actions");
      const answer = async (approve) => { if (await decide(item, approve)) refresh(); };
      actions.append(button("Autoriser une fois", "primary-button", () => answer(true)), button("Refuser", "secondary-button", () => answer(false)));
      card.append(make("strong", "", wish), make("p", "", "Demandé par " + who + (isToday(item.created_at) ? " à " + clock(item.created_at) : " le " + formatDate(item.created_at)) + "."), actions);
      detail.append(card);
    }
    const around = neighbours(node.key);
    detail.append(make("h3", "", around.length ? "Connexions" : "Aucune connexion pour l’instant"));
    const list = make("div", "body-links");
    list.append(...around.map((key) => button(nodes.get(key).label, "", () => select(key))));
    detail.append(list);
    for (const [label, run] of node.actions) detail.append(button(label, "secondary-button body-action", run));
  }

  function render() {
    parts = readParts(data, open, chooseModel);
    const ready = data.system?.engine.ready;
    const busy = isBusy() || data.system?.busy === true;
    const model = modelsInMemory(data.system)[0];
    const nucleus = {
      key: "core", label: "Noyau de Valko", tone: ready ? "ok" : "bad", state: !data.system ? "Ne répond pas" : !ready ? "Moteur manquant" : busy ? "Traite votre demande" : "Prêt",
      detail: "Choisit l’agent, le modèle et les étapes de chaque demande, dans la limite de vos permissions.",
      facts: [["Agent par défaut", "Valko Assistant"], ["Modèle en mémoire", model?.name || "Aucun"], ["Version", data.system?.version || "Inconnue"]],
      approvals: (data.approvals || []).filter((item) => item.subject_id === ASSISTANT), actions: [["Ouvrir la conversation", () => open("chat")]]
    };
    core.setAttribute("aria-label", "Noyau de Valko, " + nucleus.state);
    nodes = new Map([nucleus, ...Object.values(parts).flatMap((item) => item.nodes)].map((node) => [node.key, node]));
    links = readLinks();
    drawNodes();
    renderDesk();
    if (!selected) selected = Object.values(parts.agents.nodes).find((node) => node.tone === "ask")?.key || "core";
    renderSelection();
    scene.update();
  }

  async function refresh() {
    const current = ++ticket;
    const read = await readBody(scope());
    if (current !== ticket || !isActive()) return;
    // The memory of the PC changes at each reading and is not shown here.
    const signature = JSON.stringify([{ ...read, system: { ...read.system, memory: null } }, isBusy()]);
    // Someone typing a role keeps their text: the next reading will redraw.
    if (signature === drawn || detail.querySelector("input:focus")) return;
    drawn = signature;
    data = read;
    const focused = document.activeElement;
    const [holder, key, label] = [[detail, map, desk].find((box) => box.contains(focused)), focused?.dataset.key, focused?.textContent];
    render();
    if (holder) [...holder.querySelectorAll("button")].find((item) => (key ? item.dataset.key === key : item.textContent === label))?.focus({ preventScroll: true });
  }

  new ResizeObserver(paintDesk).observe(desk);
  core.append(glassSphere("ok"));
  core.addEventListener("click", () => select("core"));
  const motion = byId("body-motion");
  watchMotion((active) => motion.setAttribute("aria-checked", String(active)));
  motion.addEventListener("click", () => setMotion(!motionWanted()));
  return { refresh };
}
