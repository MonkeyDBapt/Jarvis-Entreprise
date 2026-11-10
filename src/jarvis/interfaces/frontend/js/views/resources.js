import { api } from "../api.js";

const byId = (id) => document.getElementById(id);
const make = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
};

export function initResourcesView() {
  let resources = [];
  let services = [];

  function render() {
    const grid = byId("resource-grid");
    const query = byId("resource-search").value.trim().toLowerCase();
    const kind = byId("resource-kind").value;
    grid.replaceChildren();
    const selected = resources.filter((item) => {
      const matchesKind = !kind || item.kind === kind;
      const haystack = [item.name, item.id, item.description, item.kind, item.metadata?.provider].filter(Boolean).join(" ").toLowerCase();
      return matchesKind && (!query || haystack.includes(query));
    });
    if (!selected.length) {
      grid.append(make("p", "muted small", "Aucune ressource ne correspond au filtre."));
      return;
    }
    for (const resource of selected) {
      const card = make("article", "resource-card");
      card.append(make("span", "badge", resource.kind || "ressource"));
      card.append(make("h3", "", resource.name || resource.id));
      card.append(make("p", "resource-id", resource.id));
      if (resource.description) card.append(make("p", "", resource.description));
      const details = [];
      if (resource.metadata?.provider) details.push("Fournisseur : " + resource.metadata.provider);
      if (resource.enabled === false) details.push("Désactivée");
      else details.push("Déclarée");
      if (Array.isArray(resource.capabilities) && resource.capabilities.length) details.push("Capacités : " + resource.capabilities.join(", "));
      card.append(make("p", "", details.join(" · ")));
      grid.append(card);
    }
  }

  function renderServices() {
    const list = byId("service-list");
    list.replaceChildren();
    if (!services.length) {
      list.append(make("p", "muted small", "Aucun service n’est exposé par le registre."));
      return;
    }
    for (const service of services) {
      const row = make("div", "service-row");
      const info = make("div");
      info.append(make("strong", "", service.id));
      info.append(make("small", "", (service.managed_externally ? "Géré à l’extérieur" : "Géré par JARVIS") + (service.dependencies?.length ? " · Dépendances : " + service.dependencies.join(", ") : "")));
      const state = make("span", "badge", service.status || "inconnu");
      row.append(info, state);
      list.append(row);
    }
  }

  async function refresh() {
    byId("resource-grid").replaceChildren(make("p", "muted small", "Chargement du catalogue…"));
    try {
      const result = await api.resources();
      resources = Array.isArray(result.resources) ? result.resources : [];
      render();
    } catch (error) {
      resources = [];
      byId("resource-grid").replaceChildren(make("p", "muted small", "Catalogue indisponible : " + error.message));
    }
    try {
      const result = await api.services();
      services = Array.isArray(result.services) ? result.services : [];
      renderServices();
      byId("service-note").textContent = "État vérifié sans initialiser ni démarrer de service.";
    } catch (error) {
      services = [];
      renderServices();
      byId("service-note").textContent = "État des services indisponible : " + error.message;
    }
  }

  byId("resources-refresh").addEventListener("click", refresh);
  byId("resource-search").addEventListener("input", render);
  byId("resource-kind").addEventListener("change", render);
  return { refresh };
}
