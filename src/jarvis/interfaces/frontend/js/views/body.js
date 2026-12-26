import { ASSISTANT, agentName, assistantTools, clock, describeApproval, gigabytes, isToday, missionStates, modelsInMemory, readBody, readTools, shorten } from "../overview.js";
import { createScene, motionWanted, setMotion, watchMotion } from "../scene.js";
import { button, byId, emptyNote, formatDate, icon, make, plural } from "../ui.js";

// "ok": usable now. "ask": waits for the owner. "off": idle or closed. "bad": broken.
const tones = { ok: "good", ask: "warn", off: "", bad: "bad" };
const urgency = ["ask", "bad", "ok", "off"];
const MAX_MISSIONS = 6;
// Where each part stands on the scene, x and y from 0 to 1.
const places = {
  models: { x: .15, y: .24, icon: "chip" }, tools: { x: .85, y: .24, icon: "tool" },
  agents: { x: .12, y: .55, icon: "agent" }, memory: { x: .88, y: .55, icon: "memory" },
  missions: { x: .21, y: .83, icon: "missions" }, security: { x: .79, y: .83, icon: "security" },
  voice: { x: .5, y: .85, icon: "voice" }
};
const serviceNames = { audit_recorder: "Journal", mission_manager: "Missions", security_store: "Permissions", tool_environment: "Outils internes" };

function agentNodes({ agents, approvals, organization }, open) {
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

// The agents by pole, then those without a team.
function agentSections(data, open) {
  const nodes = agentNodes(data, open);
  const sections = [];
  const placed = new Set();
  for (const pole of data.organization || []) {
    const ids = [...new Set((pole.teams || []).flatMap((team) => team.agent_ids || []))].filter((id) => nodes.has(id));
    ids.forEach((id) => placed.add(id));
    if (ids.length) sections.push({ title: pole.name, nodes: ids.map((id) => nodes.get(id)) });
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
  const nodes = { missions: [], memory: [], voice: [], security: [], tools: [] };
  const health = new Map((services || []).map((service) => [service.id, service]));
  const add = (family, id, node) => {
    const service = id && health.get(id);
    // A service that is merely not started yet is not a failure.
    const broken = service && ["unavailable", "error"].includes(service.status);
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
    nodes.missions.push({
      key: "mission:" + mission.id, label: shorten(mission.goal, 70), state,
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
    facts: [["Droits actifs", (grants || []).length], ["En attente", waiting]], actions: [["Ouvrir la sécurité", () => open("security")]]
  });
  add("security", "audit_recorder", {
    key: "service:audit", label: "Journal", tone: audit ? "ok" : "bad", state: audit ? "Disponible" : "Indisponible",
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

// Everything Valko is made of, in the seven parts shown on the scene.
function readParts(data, open, chooseModel) {
  const services = serviceNodes(data, open);
  const count = (services.memory[0] || {}).state;
  const running = (data.missions || []).filter((mission) => mission.status === "running").length;
  const parts = {
    models: { label: "Moteur et modèles", detail: "Ce qui réfléchit, et l’endroit où il tourne.", sections: [{ title: "", nodes: engineNodes(data, open, chooseModel) }], empty: "État indisponible.", action: ["Ouvrir les ressources", () => open("resources")] },
    agents: {
      label: "Agents et équipes", detail: "Les spécialistes que Valko peut appeler.", sections: agentSections(data, open), summary: data.agents ? "" : "Indisponible",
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
    part.nodes = part.sections.flatMap((section) => section.nodes);
    const total = (tone) => part.nodes.filter((node) => node.tone === tone).length;
    const [ask, bad, ok] = [total("ask"), total("bad"), total("ok")];
    part.tone = ask ? "ask" : bad ? "bad" : ok ? "ok" : "off";
    part.state = ask ? ask + " en attente" : bad ? plural(bad, "problème") : part.summary || (part.nodes.length ? ok + " sur " + plural(part.nodes.length, "actif") : "Aucun");
  }
  return parts;
}

export function initBodyView({ open, chooseModel, decide, scope, isActive, isBusy }) {
  const map = byId("body-map");
  const detail = byId("body-detail");
  const core = byId("body-core");
  let parts = {};
  let nucleus = null;
  let selected = null;
  let child = null;
  let ticket = 0;
  let drawn = "";
  let agents = [];

  const stands = new Map(Object.entries(places).map(([id, place]) => {
    const item = button("", "body-part", () => select(id));
    const [name, state] = [make("strong"), make("span")];
    item.append(icon(place.icon), make("i"), name, state);
    item.dataset.key = id;
    item.style.left = place.x * 100 + "%";
    map.append(item);
    return [id, { item, name, state }];
  }));

  const scene = createScene(map, {
    isBusy,
    spots: () => Object.entries(places).map(([id, place]) => ({
      x: place.x, y: place.y, selected: selected === id, waiting: parts[id]?.tone === "ask",
      // Past twelve lights the pedestal is unreadable: what needs attention comes first.
      tones: (parts[id]?.nodes || []).map((node) => node.tone).sort((a, b) => urgency.indexOf(a) - urgency.indexOf(b)).slice(0, 12)
    })),
    onLayout({ height, small, step, core: { x, y, size } }) {
      for (const [id, { item }] of stands) {
        item.style.top = places[id].y * height - (small ? 26 : 34) - step * .62 + "px";
        item.style.setProperty("--stand", step * 1.62 + "px");
      }
      core.style.left = x + "px";
      core.style.top = y + "px";
      core.style.width = size * 2.1 + "px";
      core.style.height = size * 1.7 + "px";
    }
  });

  function select(id, node = null) {
    const moved = selected !== id;
    selected = id;
    child = node;
    renderSelection(moved);
    // On a narrow screen the details are below the scene.
    if (window.matchMedia("(max-width: 1180px)").matches) detail.scrollIntoView({ block: "nearest" });
  }

  function renderSelection(repaint = true) {
    core.setAttribute("aria-pressed", String(selected === "core"));
    for (const [id, { item }] of stands) item.setAttribute("aria-pressed", String(selected === id));
    const part = parts[selected];
    const node = part?.nodes.find((item) => item.key === child);
    if (!node) child = null;
    if (node) renderNode(node, part);
    else if (part) renderPart(part);
    else renderNode(nucleus);
    if (repaint) scene.paint();
  }

  function renderPart(part) {
    detail.replaceChildren(make("h2", "", part.label), make("p", "body-about", part.detail));
    for (const section of part.sections) {
      if (section.title) detail.append(make("h3", "", section.title));
      const list = make("div", "body-nodes");
      list.append(...section.nodes.map((node) => {
        const item = button("", "body-node", () => {
          select(selected, node.key);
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
    if (!part.nodes.length) detail.append(emptyNote(part.empty || "Rien à afficher."));
    detail.append(button(part.action[0], "secondary-button body-action", part.action[1]));
  }

  function renderNode(node, part) {
    detail.replaceChildren();
    if (part) {
      detail.append(button("Retour : " + part.label, "quiet-button body-back", () => {
        const key = child;
        select(selected);
        [...detail.querySelectorAll("[data-key]")].find((item) => item.dataset.key === key)?.focus();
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
    agents = data.agents || [];
    parts = readParts(data, open, chooseModel);
    const ready = data.system?.engine.ready;
    const model = modelsInMemory(data.system)[0];
    nucleus = {
      key: "core", label: "Noyau de Valko", tone: ready ? "ok" : "bad", state: !data.system ? "Ne répond pas" : !ready ? "Moteur manquant" : isBusy() ? "Traite votre demande" : "Prêt",
      detail: "Choisit l’agent, le modèle et les étapes de chaque demande, dans la limite de vos permissions.",
      facts: [["Agent par défaut", "Valko Assistant"], ["Modèle en mémoire", model?.name || "Aucun"], ["Version", data.system?.version || "Inconnue"]],
      approvals: (data.approvals || []).filter((item) => item.subject_id === ASSISTANT), actions: [["Ouvrir la conversation", () => open("chat")]]
    };
    core.setAttribute("aria-label", "Noyau de Valko, " + nucleus.state);
    for (const [id, { name, state }] of stands) {
      name.textContent = parts[id].label;
      state.textContent = parts[id].state;
      state.className = tones[parts[id].tone];
    }
    if (!selected) selected = nucleus.approvals.length ? "core" : parts.agents.tone === "ask" ? "agents" : "core";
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
    const focused = detail.contains(document.activeElement) ? document.activeElement : null;
    const [key, label] = [focused?.dataset.key, focused?.textContent];
    render(data);
    if (focused) [...detail.querySelectorAll("button")].find((item) => (key ? item.dataset.key === key : item.textContent === label))?.focus();
  }

  core.addEventListener("click", () => select("core"));
  const motion = byId("body-motion");
  watchMotion((active) => motion.setAttribute("aria-checked", String(active)));
  motion.addEventListener("click", () => setMotion(!motionWanted()));
  return { refresh };
}
