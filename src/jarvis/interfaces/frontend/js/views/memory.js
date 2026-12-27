import { api } from "../api.js";
import { shorten } from "../overview.js";
import { drawGalaxy, fitCanvas } from "../scene.js";
import { button, byId, confirmAction, emptyNote, formatDate, listItem, make, plural, setStatus } from "../ui.js";

const SCOPE_KEY = "jarvis-memory-scope";
const TURN = Math.PI * 2;
// Beyond this number the globes would cover each other. The list always shows everything.
const MAX_GLOBES = 48;
const MAX_NAMES = 14;
const categories = [
  { id: "preference", label: "Préférence", title: "Préférences", color: "#7fd0ea" },
  { id: "profile", label: "Profil", title: "Profil", color: "#e0a04c" },
  { id: "project", label: "Projet", title: "Projets", color: "#69d6b8" },
  { id: "conversation", label: "Conversation", title: "Conversations", color: "#c79bff" }
];
const status = (message, isError) => setStatus("memory-status", message, isError);

function validScope(value) {
  return typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value);
}

const usable = (scope) => validScope(scope.user_id) && (!scope.project_id || validScope(scope.project_id));

export function categoryColor(id) {
  return (categories.find((item) => item.id === id) || categories[3]).color;
}

const categoryOf = (item) => (categories.some(({ id }) => id === item.category) ? item.category : "conversation");

export function getMemoryScope() {
  return {
    user_id: byId("memory-user-id").value.trim(),
    project_id: byId("memory-project-id").value.trim()
  };
}

export function initMemoryView({ openConversation }) {
  const box = byId("memory-map");
  const canvas = byId("memory-canvas");
  let memories = [];
  let sessions = [];
  let chosen = null;
  // null shows everything. For a context, "" stands for the memories shared by all projects.
  let category = null;
  let context = null;
  let tab = "items";

  const inContext = (item) => context === null || (item.project_id || "") === context;
  const inView = () => memories.filter((item) => inContext(item) && (!category || categoryOf(item) === category));

  // The globes turn around the heart, grouped by category, on three distances.
  function renderMap() {
    const [width, height] = [box.clientWidth, box.clientHeight];
    // A hidden panel has no size: it is painted when it opens.
    if (!width || !height) return;
    const shown = inView().slice(0, MAX_GLOBES).sort((a, b) => categories.findIndex(({ id }) => id === categoryOf(a)) - categories.findIndex(({ id }) => id === categoryOf(b)));
    const chosenItem = memories.find((item) => item.id === chosen);
    if (chosenItem && inView().includes(chosenItem) && !shown.includes(chosenItem)) shown[shown.length - 1] = chosenItem;
    const radius = Math.min(width, height) * (shown.length > 26 ? .03 : shown.length > MAX_NAMES ? .04 : .052);
    const globes = shown.map((item, index) => {
      const angle = index / shown.length * TURN - Math.PI / 2 + .3;
      const far = [.78, .58, .94][index % 3];
      return {
        item, radius, color: categoryColor(item.category),
        x: width / 2 + Math.cos(angle) * far * (width / 2 - radius - 60), y: height / 2 + Math.sin(angle) * far * (height / 2 - radius - 26)
      };
    });
    drawGalaxy(fitCanvas(canvas, width, height), width, height, globes);
    box.querySelectorAll(".memory-globe").forEach((node) => node.remove());
    box.append(...globes.map((globe) => {
      const node = button("", "memory-globe", () => choose(globe.item.id));
      node.style.left = globe.x + "px";
      node.style.top = globe.y + "px";
      node.style.width = node.style.height = globe.radius * 2.2 + "px";
      node.title = globe.item.content;
      node.setAttribute("aria-label", globe.item.content);
      node.dataset.id = globe.item.id;
      if (globes.length <= MAX_NAMES && width > 560) node.append(make("span", "", shorten(globe.item.content, 26)));
      return node;
    }));
    markGlobes();
  }

  function matches(item) {
    return item.content.toLowerCase().includes(byId("memory-search").value.trim().toLowerCase());
  }

  function markGlobes() {
    const found = new Set(inView().filter(matches).map((item) => item.id));
    for (const node of box.querySelectorAll(".memory-globe")) {
      node.classList.toggle("dim", chosen ? node.dataset.id !== chosen : !found.has(node.dataset.id));
      node.setAttribute("aria-pressed", String(node.dataset.id === chosen));
    }
  }

  function chip(label, count, active, tone, onClick) {
    const node = button("", "chip", () => {
      chosen = null;
      onClick();
      render();
    });
    node.append(label, make("b", "", count));
    node.setAttribute("aria-pressed", String(active));
    if (tone) node.style.setProperty("--tone", tone);
    return node;
  }

  function renderFilters() {
    const near = memories.filter(inContext);
    byId("memory-categories").replaceChildren(
      chip("Tout", near.length, !category, "", () => { category = null; }),
      ...categories.map(({ id, title, color }) => chip(title, near.filter((item) => categoryOf(item) === id).length, category === id, color, () => { category = category === id ? null : id; }))
    );
    const projects = [...new Set(memories.map((item) => item.project_id || ""))].sort();
    const nodes = [chip("Tous les contextes", memories.length, context === null, "", () => { context = null; }),
      ...projects.map((id) => chip(id ? "Projet " + id : "Communs", memories.filter((item) => (item.project_id || "") === id).length, context === id, "", () => { context = id; }))];
    if (context && context !== getMemoryScope().project_id) {
      nodes.push(button("Utiliser ce projet en conversation", "quiet-button", () => {
        byId("memory-project-id").value = context;
        byId("memory-project-id").dispatchEvent(new Event("change"));
      }));
    }
    byId("memory-contexts").replaceChildren(...nodes);
  }

  function render() {
    renderFilters();
    renderMap();
    renderList();
  }

  function forgetButton(item) {
    return button("Oublier", "danger-button", async () => {
      if (!await confirmAction({ title: "Oublier ce souvenir ?", text: item.content, action: "Oublier", danger: true })) return;
      try {
        await api.forgetMemory(item.id, item.user_id, item.project_id);
        chosen = null;
        await refresh();
      } catch (error) {
        status(error.message, true);
      }
    });
  }

  function renderSessions(list) {
    const query = byId("memory-search").value.trim().toLowerCase();
    const found = sessions.filter((item) => item.session_id && String(item.title || "").toLowerCase().includes(query));
    list.replaceChildren(...found.map((item) => listItem({
      title: item.title || "Conversation",
      lines: [[formatDate(item.updated_at), item.message_count && plural(item.message_count, "échange")].filter(Boolean).join(", ")],
      actions: [button("Ouvrir", "quiet-button", () => openConversation(item.session_id))]
    })));
    if (!found.length) list.append(emptyNote(sessions.length ? "Aucune conversation ne contient ces mots." : "Vos conversations apparaîtront ici."));
    byId("memory-count").textContent = plural(found.length, "conversation");
    byId("memory-all").hidden = true;
  }

  function renderList() {
    byId("memory-tab-items").setAttribute("aria-pressed", String(tab === "items"));
    byId("memory-tab-sessions").setAttribute("aria-pressed", String(tab === "sessions"));
    markGlobes();
    const list = byId("memory-list");
    if (tab === "sessions") {
      renderSessions(list);
      return;
    }
    if (chosen && !memories.some((item) => item.id === chosen)) chosen = null;
    const found = inView().filter(matches);
    const shown = chosen ? memories.filter((item) => item.id === chosen) : found;
    list.replaceChildren(...shown.map((item) => listItem({
      title: item.content,
      lines: [
        (categories.find(({ id }) => id === item.category)?.label || item.category || "Souvenir") + (item.project_id ? ", projet " + item.project_id : ", tous les projets"),
        item.created_at && "Retenu le " + formatDate(item.created_at)
      ],
      actions: [forgetButton(item)]
    })));
    if (!memories.length) list.append(emptyNote("Aucun souvenir. Valko ne retient ici que ce que vous enregistrez."));
    else if (!shown.length) list.append(emptyNote("Aucun souvenir ici."));
    byId("memory-count").textContent = chosen ? "Souvenir choisi" : plural(found.length, "souvenir");
    byId("memory-all").hidden = !chosen;
  }

  function choose(id) {
    chosen = chosen === id ? null : id;
    tab = "items";
    renderList();
  }

  function showTab(name) {
    tab = name;
    chosen = null;
    renderList();
  }

  async function refresh() {
    const scope = getMemoryScope();
    if (!usable(scope)) {
      status("Renseignez des identifiants de profil et de projet valides.", true);
      return;
    }
    const [stored, talks] = await Promise.allSettled([api.exportMemories(scope.user_id), api.sessions()]);
    memories = stored.value?.memories || [];
    sessions = talks.value?.sessions || [];
    status(stored.reason ? "Mémoire indisponible : " + stored.reason.message : "", Boolean(stored.reason));
    // The last memory of a project may be gone, and its button with it.
    if (context !== null && !memories.some(inContext)) context = null;
    render();
  }

  async function save() {
    const scope = getMemoryScope();
    const content = byId("memory-content").value.trim();
    if (!usable(scope) || !content) {
      status("Identifiants valides et contenu non vide requis.", true);
      return;
    }
    byId("memory-save").disabled = true;
    try {
      await api.saveMemory({
        user_id: scope.user_id, project_id: scope.project_id || null,
        content, category: byId("memory-category").value
      });
      byId("memory-content").value = "";
      await refresh();
      status("Souvenir enregistré.");
    } catch (error) {
      status(error.message, true);
    } finally {
      byId("memory-save").disabled = false;
    }
  }

  async function exportAll() {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id)) {
      status("Identifiant de profil invalide.", true);
      return;
    }
    try {
      const data = await api.exportMemories(scope.user_id);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "jarvis-memory-" + scope.user_id + ".json";
      link.click();
      URL.revokeObjectURL(url);
      status(plural((data.memories || []).length, "souvenir exporté", "souvenirs exportés") + ".");
    } catch (error) {
      status(error.message, true);
    }
  }

  async function erase(projectOnly) {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id) || (projectOnly && !validScope(scope.project_id))) {
      status("Identifiants invalides pour cette suppression.", true);
      return;
    }
    const target = projectOnly ? "les souvenirs du projet " + scope.project_id : "tous les souvenirs du profil " + scope.user_id;
    if (!await confirmAction({
      title: "Effacer " + target + " ?", text: "Cette suppression est définitive.", action: "Effacer", danger: true
    })) return;
    try {
      const result = await api.deleteMemories(scope.user_id, projectOnly ? scope.project_id : null);
      await refresh();
      status(plural(result.deleted_count, "souvenir supprimé", "souvenirs supprimés") + ".");
    } catch (error) {
      status(error.message, true);
    }
  }

  function loadScope() {
    try {
      const saved = JSON.parse(localStorage.getItem(SCOPE_KEY) || "{}");
      if (typeof saved.user_id === "string") byId("memory-user-id").value = saved.user_id;
      if (typeof saved.project_id === "string") byId("memory-project-id").value = saved.project_id;
    } catch {}
    for (const id of ["memory-user-id", "memory-project-id"]) {
      byId(id).addEventListener("change", () => {
        const scope = getMemoryScope();
        if (!usable(scope)) {
          status("Identifiants invalides.", true);
          return;
        }
        localStorage.setItem(SCOPE_KEY, JSON.stringify(scope));
        refresh();
      });
    }
  }

  byId("memory-save").addEventListener("click", save);
  byId("memory-export").addEventListener("click", exportAll);
  byId("memory-delete-project").addEventListener("click", () => erase(true));
  byId("memory-delete-all").addEventListener("click", () => erase(false));
  byId("memory-search").addEventListener("input", () => {
    chosen = null;
    renderList();
  });
  byId("memory-all").addEventListener("click", () => choose(chosen));
  byId("memory-tab-items").addEventListener("click", () => showTab("items"));
  byId("memory-tab-sessions").addEventListener("click", () => showTab("sessions"));
  new ResizeObserver(renderMap).observe(box);
  loadScope();
  return {
    refresh,
    async select(id) {
      category = context = null;
      tab = "items";
      byId("memory-search").value = "";
      chosen = id;
      await refresh();
    }
  };
}
