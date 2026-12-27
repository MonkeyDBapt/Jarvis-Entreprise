// What the home, body and notification screens share: one reading of the
// existing endpoints, and the words used to describe their content.
import { api } from "./api.js";

export const ASSISTANT = "jarvis-assistant";

export const missionStates = {
  pending: ["En attente", "warn"], running: ["En cours", "active"], waiting_approval: ["Accord requis", "warn"],
  waiting_reconciliation: ["À vérifier", "warn"], completed: ["Terminée", "good"], failed: ["Échec", "bad"],
  cancelled: ["Annulée", ""], timed_out: ["Délai dépassé", "bad"]
};

// Tools JARVIS gives to agents, then those of the assistant, closed until the owner opens them.
export const readTools = [
  { id: "file_read", label: "Lecture de fichiers", wish: "lire un fichier du dossier de travail", detail: "Lit du texte dans le dossier de travail, sans rien modifier." },
  { id: "http_get", label: "Pages web", wish: "lire une page d’un site autorisé", detail: "Lit une adresse parmi les sites autorisés." },
  { id: "system_info", label: "Infos système", wish: "lire les informations système de ce PC", detail: "Lit le système et le processeur de ce PC, sans rien modifier." }
];
export const assistantTools = [
  { id: "terminal", label: "Terminal", wish: "lancer des commandes sur ce PC", detail: "Lance des commandes sur ce PC. Celles que Hermes juge dangereuses restent bloquées." },
  { id: "file", label: "Fichiers du PC", wish: "lire et modifier des fichiers de ce PC", detail: "Lit, crée et modifie les fichiers accessibles à votre compte." },
  { id: "browser", label: "Navigateur", wish: "ouvrir des pages web et agir dessus", detail: "Ouvre des pages web et agit dessus." },
  { id: "code_execution", label: "Exécution de code", wish: "lancer des programmes", detail: "Lance des programmes. Lève aussi le blocage des commandes dangereuses." }
];

const list = (value) => (Array.isArray(value) ? value : []);

// Each reading may fail alone: the screens then say so instead of showing nothing.
async function readAll(readers) {
  const names = Object.keys(readers);
  const results = await Promise.allSettled(names.map((name) => readers[name]()));
  const data = {};
  names.forEach((name, index) => {
    data[name] = results[index].status === "fulfilled" ? results[index].value : null;
  });
  return data;
}

const readers = {
  system: () => api.system(),
  approvals: async () => list((await api.approvals()).approvals),
  missions: async () => list((await api.missions(20)).missions),
  tasks: async () => list((await api.tasks()).tasks),
  agents: async () => list((await api.agentProfiles()).agents),
  plans: async () => list((await api.skills()).plans),
  voice: () => api.voiceStatus()
};

const memoryReader = (scope) => async () => list((await api.memories(scope.user_id, scope.project_id)).memories);

export function readActivity() {
  const { approvals, missions, tasks, agents, plans } = readers;
  return readAll({ approvals, missions, tasks, agents, plans });
}

export function readHome(scope) {
  return readAll({ ...readers, memories: memoryReader(scope) });
}

export function readBody(scope) {
  return readAll({
    ...readers,
    models: async () => list((await api.models()).models),
    organization: async () => list((await api.organization()).poles),
    grants: async () => list((await api.grants()).grants),
    services: async () => list((await api.services()).services),
    tools: async () => list((await api.toolProfiles()).tools),
    memories: memoryReader(scope),
    audit: async () => list((await api.audit(1)).events)
  });
}

export function agentName(id, agents) {
  return id === ASSISTANT ? "Valko" : list(agents).find((agent) => agent.id === id)?.name || id;
}

export function describeApproval(item, agents) {
  const [prefix, id] = [item.resource.split(":")[0], item.resource.split(":").slice(1).join(":")];
  const known = prefix === "tool" ? readTools : prefix === "hermes" ? assistantTools : [];
  const wish = known.find((tool) => tool.id === id)?.wish;
  return {
    who: agentName(item.subject_id, agents),
    wish: wish ? "Pour " + wish + "." : "Action « " + item.action + " » sur " + item.resource + "."
  };
}

export function modelsInMemory(system) {
  return list(system?.ollama?.models).filter((model) => model.loaded);
}

export function gigabytes(bytes) {
  return (bytes / 1073741824).toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + " Go";
}

export function clock(value) {
  return new Date(value).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

export function isToday(value) {
  return Boolean(value) && new Date(value).toDateString() === new Date().toDateString();
}

export function shorten(text, length = 90) {
  const line = String(text || "").replace(/\s+/g, " ").trim();
  return line.length > length ? line.slice(0, length - 1) + "…" : line;
}
