import { api } from "../api.js";
import { drawBrain, fitCanvas, halo, neon } from "../scene.js";
import { button, byId, confirmAction, emptyNote, listItem, make, plural, setStatus } from "../ui.js";

const SCOPE_KEY = "jarvis-memory-scope";
const TURN = Math.PI * 2;
const RING = 9;
// Each category has its corner of the scene, x and y from 0 to 1.
const categories = [
  { id: "preference", label: "Préférence", title: "Préférences", color: "#3fd8ff", x: .26, y: .27 },
  { id: "profile", label: "Profil", title: "Profil", color: "#e98bff", x: .74, y: .27 },
  { id: "conversation", label: "Conversation", title: "Conversations", color: "#43e6b0", x: .26, y: .74 },
  { id: "project", label: "Projet", title: "Projets", color: "#b19bff", x: .74, y: .74 }
];
const status = (message, isError) => setStatus("memory-status", message, isError);

function validScope(value) {
  return typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value);
}

const usable = (scope) => validScope(scope.user_id) && (!scope.project_id || validScope(scope.project_id));

export function categoryColor(id) {
  return (categories.find((item) => item.id === id) || categories[2]).color;
}

export function getMemoryScope() {
  return {
    user_id: byId("memory-user-id").value.trim(),
    project_id: byId("memory-project-id").value.trim()
  };
}

export function initMemoryView() {
  const box = byId("memory-map");
  const canvas = byId("memory-canvas");
  let memories = [];
  let points = [];
  let chosen = null;

  // Rings of nine points around the name of the category, the first one half empty in the middle.
  function place() {
    points = [];
    for (const category of categories) {
      const items = memories.filter((item) => (categories.some(({ id }) => id === item.category) ? item.category : "conversation") === category.id);
      const rings = Math.ceil(items.length / RING);
      items.forEach((item, index) => {
        const level = Math.floor(index / RING);
        const count = Math.min(RING, items.length - level * RING);
        const angle = (index % RING) / count * TURN + level * .35 + category.x;
        const reach = rings > 1 ? .1 + .075 * (level + 1) / rings : index % 2 ? .125 : .165;
        points.push({ item, category, x: category.x + Math.cos(angle) * reach, y: category.y + Math.sin(angle) * reach });
      });
    }
  }

  function paint() {
    const width = box.clientWidth;
    const height = box.clientHeight;
    if (!width || !height) return;
    const g = fitCanvas(canvas, width, height);
    const cx = width / 2;
    const cy = height / 2;
    const size = Math.min(width * .1, 66);
    const line = (x1, y1, x2, y2) => () => {
      g.beginPath();
      g.moveTo(x1, y1);
      g.lineTo(x2, y2);
      g.stroke();
    };
    halo(g, cx, cy, width * .5, height * .5, "#2f5bff", .3);
    g.save();
    g.globalCompositeOperation = "lighter";
    for (const category of categories) {
      const x = category.x * width;
      const y = category.y * height;
      const mine = points.filter((point) => point.category === category);
      halo(g, x, y, width * .22, height * .26, category.color, mine.length ? .2 : .07);
      const color = g.createLinearGradient(cx, cy, x, y);
      color.addColorStop(0, "#fff");
      color.addColorStop(1, category.color);
      neon(g, () => {
        g.beginPath();
        g.moveTo(cx, cy);
        g.quadraticCurveTo(cx + (x - cx) * .2, y, x, y);
        g.stroke();
      }, color, mine.length ? 2 : 1, mine.length ? .7 : .25);
      mine.forEach((point, index) => {
        neon(g, line(x, y, point.x * width, point.y * height), category.color, 1, .5);
        const next = mine[index + 1];
        if (next && (index + 1) % RING) neon(g, line(point.x * width, point.y * height, next.x * width, next.y * height), category.color, .8, .25);
      });
    }
    g.restore();
    g.fillStyle = "#060817";
    g.beginPath();
    g.ellipse(cx, cy, size, size * .78, 0, 0, TURN);
    g.fill();
    drawBrain(g, cx, cy, size);
  }

  function dot(point) {
    const node = button("", "memory-dot", () => choose(point.item.id));
    node.style.left = point.x * 100 + "%";
    node.style.top = point.y * 100 + "%";
    node.style.setProperty("--tone", point.category.color);
    node.title = point.item.content;
    node.setAttribute("aria-label", point.item.content);
    node.dataset.id = point.item.id;
    return node;
  }

  function renderMap() {
    place();
    box.querySelectorAll(".memory-dot, .memory-name").forEach((node) => node.remove());
    const names = categories.map((category) => {
      const name = make("span", "memory-name", category.title);
      name.style.left = category.x * 100 + "%";
      name.style.top = category.y * 100 + "%";
      name.style.setProperty("--tone", category.color);
      return name;
    });
    box.append(...names, ...points.map(dot));
    paint();
  }

  function forgetButton(item) {
    return button("Oublier", "danger-button", async () => {
      if (!await confirmAction({ title: "Oublier ce souvenir ?", text: item.content, action: "Oublier", danger: true })) return;
      const scope = getMemoryScope();
      try {
        await api.forgetMemory(item.id, scope.user_id, scope.project_id);
        chosen = null;
        await refresh();
      } catch (error) {
        status(error.message, true);
      }
    });
  }

  function renderList() {
    const query = byId("memory-search").value.trim().toLowerCase();
    if (chosen && !memories.some((item) => item.id === chosen)) chosen = null;
    const found = memories.filter((item) => item.content.toLowerCase().includes(query));
    const shown = chosen ? memories.filter((item) => item.id === chosen) : found;
    for (const node of box.querySelectorAll(".memory-dot")) {
      node.classList.toggle("dim", chosen ? node.dataset.id !== chosen : !found.some((item) => item.id === node.dataset.id));
      node.setAttribute("aria-pressed", String(node.dataset.id === chosen));
    }
    const list = byId("memory-list");
    list.replaceChildren(...shown.map((item) => listItem({
      title: item.content,
      lines: [(categories.find(({ id }) => id === item.category)?.label || item.category || "Souvenir") + (item.project_id ? ", projet " + item.project_id : ", tous les projets")],
      actions: [forgetButton(item)]
    })));
    if (!memories.length) list.append(emptyNote("Aucun souvenir. Valko ne retient ici que ce que vous enregistrez."));
    else if (!shown.length) list.append(emptyNote("Aucun souvenir ne contient ces mots."));
    byId("memory-count").textContent = chosen ? "Souvenir choisi" : plural(found.length, "souvenir");
    byId("memory-all").hidden = !chosen;
  }

  function choose(id) {
    chosen = chosen === id ? null : id;
    renderList();
  }

  async function refresh() {
    const scope = getMemoryScope();
    if (!usable(scope)) {
      status("Renseignez des identifiants de profil et de projet valides.", true);
      return;
    }
    try {
      const data = await api.memories(scope.user_id, scope.project_id);
      memories = Array.isArray(data.memories) ? data.memories : [];
      status("");
    } catch (error) {
      memories = [];
      status("Mémoire indisponible : " + error.message, true);
    }
    renderMap();
    renderList();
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
  new ResizeObserver(paint).observe(box);
  loadScope();
  return {
    refresh,
    async select(id) {
      await refresh();
      chosen = id;
      renderList();
    }
  };
}
