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
  let toolProfiles = [];
  let editingToolId = null;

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
      if (resource.constraints?.risk_level) details.push("Risque : " + resource.constraints.risk_level);
      if (resource.metadata?.permission_action) details.push("Action : " + resource.metadata.permission_action);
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
      if (service.error) info.append(make("small", "", "Diagnostic : " + service.error));
      row.append(info, state);
      list.append(row);
    }
  }

  function clearToolForm() {
    editingToolId = null;
    byId("tool-id").value = "";
    byId("tool-id").disabled = false;
    byId("tool-name").value = "";
    byId("tool-adapter").value = "file_read";
    byId("tool-capabilities").value = "";
    byId("tool-description").value = "";
    byId("tool-enabled").checked = true;
    byId("tool-delete").disabled = true;
  }

  function renderToolProfiles() {
    const list = byId("tool-profile-list");
    list.replaceChildren();
    if (!toolProfiles.length) {
      list.append(make("p", "muted small", "Aucun alias d’outil personnalisé."));
      return;
    }
    for (const profile of toolProfiles) {
      const row = make("div", "stack-item");
      row.append(make("strong", "", profile.name + (profile.enabled === false ? " · désactivé" : "")));
      row.append(make("p", "", profile.id + " · adaptateur " + profile.adapter));
      const edit = make("button", "secondary-button", "Modifier");
      edit.type = "button";
      edit.addEventListener("click", () => {
        editingToolId = profile.id;
        byId("tool-id").value = profile.id;
        byId("tool-id").disabled = true;
        byId("tool-name").value = profile.name || "";
        byId("tool-adapter").value = profile.adapter || "file_read";
        byId("tool-capabilities").value = Array.isArray(profile.capabilities) ? profile.capabilities.join(", ") : "";
        byId("tool-description").value = profile.description || "";
        byId("tool-enabled").checked = profile.enabled !== false;
        byId("tool-delete").disabled = false;
      });
      row.append(edit);
      list.append(row);
    }
  }

  async function refreshToolProfiles() {
    try {
      const data = await api.toolProfiles();
      toolProfiles = Array.isArray(data.tools) ? data.tools : [];
      renderToolProfiles();
      byId("tool-status").textContent = toolProfiles.length + " outil(s) configuré(s). Les modifications exigent un redémarrage du runtime.";
    } catch (error) {
      toolProfiles = [];
      renderToolProfiles();
      byId("tool-status").textContent = "Gestion des outils indisponible : " + error.message;
    }
  }

  async function saveToolProfile() {
    const id = byId("tool-id").value.trim();
    const name = byId("tool-name").value.trim();
    if (!id || !name) {
      byId("tool-status").textContent = "Identifiant et nom obligatoires.";
      return;
    }
    const profile = {
      id, name,
      description: byId("tool-description").value.trim(),
      adapter: byId("tool-adapter").value,
      capabilities: byId("tool-capabilities").value.split(",").map((item) => item.trim()).filter(Boolean),
      enabled: byId("tool-enabled").checked
    };
    const next = toolProfiles.slice();
    if (editingToolId) {
      const index = next.findIndex((item) => item.id === editingToolId);
      if (index < 0) {
        byId("tool-status").textContent = "Cet outil n’existe plus. Actualisez la liste.";
        return;
      }
      next[index] = profile;
    } else {
      if (next.some((item) => item.id === id)) {
        byId("tool-status").textContent = "Cet identifiant existe déjà.";
        return;
      }
      next.push(profile);
    }
    byId("tool-save").disabled = true;
    try {
      const result = await api.saveToolProfiles(next);
      toolProfiles = Array.isArray(result.tools) ? result.tools : next;
      renderToolProfiles();
      clearToolForm();
      byId("tool-status").textContent = result.restart_required
        ? "Manifeste enregistré et validé. Redémarrage de JARVIS requis avant exécution."
        : "Manifeste enregistré.";
      await refresh();
    } catch (error) {
      byId("tool-status").textContent = error.message;
    } finally {
      byId("tool-save").disabled = false;
    }
  }

  async function deleteToolProfile() {
    if (!editingToolId) return;
    const profile = toolProfiles.find((item) => item.id === editingToolId);
    if (!profile || !window.confirm("Supprimer l’alias " + profile.name + " ?")) return;
    const next = toolProfiles.filter((item) => item.id !== editingToolId);
    byId("tool-delete").disabled = true;
    try {
      const result = await api.saveToolProfiles(next);
      toolProfiles = Array.isArray(result.tools) ? result.tools : next;
      renderToolProfiles();
      clearToolForm();
      byId("tool-status").textContent = "Outil supprimé du manifeste. Redémarrage de JARVIS requis.";
      await refresh();
    } catch (error) {
      byId("tool-status").textContent = error.message;
      byId("tool-delete").disabled = false;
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
    await refreshToolProfiles();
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
  byId("tool-new").addEventListener("click", clearToolForm);
  byId("tool-save").addEventListener("click", saveToolProfile);
  byId("tool-delete").addEventListener("click", deleteToolProfile);
  byId("resource-search").addEventListener("input", render);
  byId("resource-kind").addEventListener("change", render);
  return { refresh };
}
