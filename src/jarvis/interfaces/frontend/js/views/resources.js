import { api } from "../api.js";
import { button, byId, confirmAction, emptyNote, listItem, make, plural, setStatus } from "../ui.js";

const kindLabels = { model: "Modèle", agent: "Agent", capability: "Capacité", tool: "Outil", service: "Service", other: "Autre" };
const riskLabels = { low: "faible", medium: "moyen", high: "élevé", critical: "critique" };
const serviceLabels = {
  available: ["Disponible", "good"], running: ["En marche", "good"], ready: ["Prêt", "good"], healthy: ["Disponible", "good"],
  registered: ["Déclaré", ""], stopped: ["Arrêté", ""], starting: ["Démarrage", "active"],
  unavailable: ["Indisponible", "bad"], failed: ["En échec", "bad"], degraded: ["Dégradé", "warn"]
};
const serviceNames = {
  audit_recorder: "Journal d’audit", hermes_runtime: "Moteur Hermes", mission_manager: "Missions",
  security_store: "Permissions", tool_environment: "Environnement des outils"
};
const adapterLabels = {
  file_read: "Lecture de fichiers", http_get: "Requête HTTP GET", github_read: "Lecture GitHub", system_info: "Informations système"
};
// The built-in registry is described in English; the interface is in French.
const builtins = {
  "agent/jarvis-assistant": ["JARVIS Assistant", "Répond par défaut quand aucun agent n’est choisi."],
  "capability/calculator": ["Calculatrice", "Évalue un calcul sans exécuter de code."],
  "capability/response": ["Réponse", "Renvoie une réponse déjà produite par JARVIS."],
  "capability/time_now": ["Heure actuelle", "Donne l’heure UTC."],
  "capability/unit_convert": ["Conversion d’unités", "Convertit longueurs, masses et températures."],
  "tool/file_read": ["Lecture de fichiers", "Lit du texte dans le dossier autorisé."],
  "tool/github_read": ["Lecture GitHub", "Lit les informations et les fichiers des dépôts publics."],
  "tool/http_get": ["Requête HTTP GET", "Lit une adresse HTTPS parmi les hôtes autorisés."],
  "tool/system_info": ["Informations système", "Lit des informations sur la machine, sans rien modifier."]
};
const toolStatus = (message, isError) => setStatus("tool-status", message, isError);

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
    if (!selected.length) grid.append(emptyNote(resources.length ? "Aucun résultat." : "Catalogue vide."));
    for (const resource of selected) {
      const risk = resource.constraints?.risk_level;
      const item = listItem({
        title: resource.name || resource.id,
        badge: resource.enabled === false ? "Désactivée" : kindLabels[resource.kind] || resource.kind,
        lines: [
          resource.description,
          [
            resource.metadata?.provider && "Fournisseur : " + resource.metadata.provider,
            risk && "Risque : " + (riskLabels[risk] || risk),
            resource.metadata?.permission_action && "Action : " + resource.metadata.permission_action,
            resource.capabilities?.length && "Capacités : " + resource.capabilities.join(", ")
          ].filter(Boolean).join(" · ")
        ]
      });
      item.title = resource.id;
      grid.append(item);
    }
  }

  function renderServices() {
    const list = byId("service-list");
    list.replaceChildren();
    if (!services.length) list.append(emptyNote("Aucun service déclaré."));
    for (const service of services) {
      const [badge, tone] = serviceLabels[service.status] || [service.status || "État inconnu", ""];
      const item = listItem({
        title: serviceNames[service.id] || service.id, badge, tone,
        lines: [service.dependencies?.length && "Dépend de : " + service.dependencies.join(", "), service.error]
      });
      item.title = service.id;
      list.append(item);
    }
  }

  function showForm(visible) {
    byId("tool-form").hidden = !visible;
    byId("tool-new").disabled = visible && !editingToolId;
    if (visible) byId("tool-name").focus();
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
    byId("tool-delete").hidden = true;
    byId("tool-form-title").textContent = "Nouvel outil";
  }

  function renderToolProfiles() {
    const list = byId("tool-profile-list");
    list.replaceChildren();
    if (!toolProfiles.length) list.append(emptyNote("Aucun outil personnalisé. Un outil donne un nom et un périmètre à un adaptateur intégré."));
    for (const profile of toolProfiles) {
      list.append(listItem({
        title: profile.name,
        badge: profile.enabled === false ? "Désactivé" : "",
        lines: [profile.description, (adapterLabels[profile.adapter] || profile.adapter) + " · " + profile.id],
        actions: [button("Modifier", "secondary-button", () => selectTool(profile))]
      }));
    }
  }

  function selectTool(profile) {
    editingToolId = profile.id;
    byId("tool-id").value = profile.id;
    byId("tool-id").disabled = true;
    byId("tool-name").value = profile.name || "";
    byId("tool-adapter").value = profile.adapter || "file_read";
    byId("tool-capabilities").value = Array.isArray(profile.capabilities) ? profile.capabilities.join(", ") : "";
    byId("tool-description").value = profile.description || "";
    byId("tool-enabled").checked = profile.enabled !== false;
    byId("tool-delete").hidden = false;
    byId("tool-delete").disabled = false;
    byId("tool-form-title").textContent = "Modifier " + profile.name;
    showForm(true);
  }

  async function refreshToolProfiles() {
    try {
      const data = await api.toolProfiles();
      toolProfiles = Array.isArray(data.tools) ? data.tools : [];
      renderToolProfiles();
      toolStatus("");
    } catch (error) {
      byId("tool-profile-list").replaceChildren();
      toolStatus("Outils indisponibles : " + error.message, true);
    }
  }

  async function saveToolProfile() {
    const id = byId("tool-id").value.trim();
    const name = byId("tool-name").value.trim();
    if (!id || !name) {
      toolStatus("Identifiant et nom obligatoires.", true);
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
        toolStatus("Cet outil n’existe plus. Actualisez la liste.", true);
        return;
      }
      next[index] = profile;
    } else {
      if (next.some((item) => item.id === id)) {
        toolStatus("Cet identifiant existe déjà.", true);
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
      showForm(false);
      await refresh();
      toolStatus("Outil enregistré." + (result.restart_required ? " Redémarrez JARVIS pour l’utiliser." : ""));
    } catch (error) {
      toolStatus(error.message, true);
    } finally {
      byId("tool-save").disabled = false;
    }
  }

  async function deleteToolProfile() {
    if (!editingToolId) return;
    const profile = toolProfiles.find((item) => item.id === editingToolId);
    if (!profile || !await confirmAction({
      title: "Supprimer l’outil " + profile.name + " ?", action: "Supprimer", danger: true
    })) return;
    const next = toolProfiles.filter((item) => item.id !== editingToolId);
    byId("tool-delete").disabled = true;
    try {
      const result = await api.saveToolProfiles(next);
      toolProfiles = Array.isArray(result.tools) ? result.tools : next;
      renderToolProfiles();
      clearToolForm();
      showForm(false);
      await refresh();
      toolStatus("Outil supprimé. Redémarrez JARVIS pour appliquer le changement.");
    } catch (error) {
      toolStatus(error.message, true);
      byId("tool-delete").disabled = false;
    }
  }

  async function refresh() {
    const [catalog, runtime] = await Promise.allSettled([api.resources(), api.services(), refreshToolProfiles()]);
    if (catalog.status === "fulfilled") {
      resources = (Array.isArray(catalog.value.resources) ? catalog.value.resources : []).map((item) => {
        const [name, description] = builtins[item.id] || [item.name, item.description];
        return { ...item, name, description };
      });
      render();
      byId("resource-search").placeholder = "Rechercher parmi " + plural(resources.length, "ressource");
      for (const warning of catalog.value.warnings || []) {
        byId("resource-grid").prepend(make("p", "notice", warning));
      }
    } else {
      resources = [];
      byId("resource-grid").replaceChildren(emptyNote("Catalogue indisponible : " + catalog.reason.message));
    }
    if (runtime.status === "fulfilled") {
      services = Array.isArray(runtime.value.services) ? runtime.value.services : [];
      renderServices();
      setStatus("service-note", "");
    } else {
      byId("service-list").replaceChildren();
      setStatus("service-note", "Services indisponibles : " + runtime.reason.message, true);
    }
  }

  byId("tool-new").addEventListener("click", () => {
    clearToolForm();
    showForm(true);
  });
  byId("tool-cancel").addEventListener("click", () => {
    clearToolForm();
    showForm(false);
  });
  byId("tool-save").addEventListener("click", saveToolProfile);
  byId("tool-delete").addEventListener("click", deleteToolProfile);
  byId("resource-search").addEventListener("input", render);
  byId("resource-kind").addEventListener("change", render);
  return { refresh };
}
