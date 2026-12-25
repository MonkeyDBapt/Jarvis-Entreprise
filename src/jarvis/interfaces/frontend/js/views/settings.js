import { api } from "../api.js";
import { setAura, speakWithAura } from "../aura.js";
import { renderMarkdown } from "../markdown.js";
import { button, byId, confirmAction, emptyNote, listItem, make, plural, setStatus } from "../ui.js";

const categoryLabels = { preference: "Préférence", profile: "Profil", project: "Projet", conversation: "Conversation" };
const memoryStatus = (message, isError) => setStatus("memory-status", message, isError);
const PREF_KEY = "jarvis-interaction-preferences";
const SCOPE_KEY = "jarvis-memory-scope";
let speakResponses = localStorage.getItem("jarvis-speak-responses") === "true";

function validScope(value) {
  return typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value);
}

export function getPreferences() {
  return {
    language: byId("pref-language").value,
    tone: byId("pref-tone").value,
    detail: byId("pref-detail").value
  };
}

export function getMemoryScope() {
  return {
    user_id: byId("memory-user-id").value.trim(),
    project_id: byId("memory-project-id").value.trim()
  };
}

export function initSettingsView() {
  function loadPreferences() {
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(PREF_KEY) || "{}"); } catch {}
    byId("pref-language").value = ["fr", "en"].includes(saved.language) ? saved.language : "fr";
    byId("pref-tone").value = ["professional", "pedagogical", "concise", "analytical"].includes(saved.tone) ? saved.tone : "professional";
    byId("pref-detail").value = ["concise", "balanced", "detailed"].includes(saved.detail) ? saved.detail : "balanced";
    [ "pref-language", "pref-tone", "pref-detail" ].forEach((id) => {
      byId(id).addEventListener("change", () => localStorage.setItem(PREF_KEY, JSON.stringify(getPreferences())));
    });
  }

  function loadScope() {
    try {
      const saved = JSON.parse(localStorage.getItem(SCOPE_KEY) || "{}");
      if (typeof saved.user_id === "string") byId("memory-user-id").value = saved.user_id;
      if (typeof saved.project_id === "string") byId("memory-project-id").value = saved.project_id;
    } catch {}
    [ "memory-user-id", "memory-project-id" ].forEach((id) => {
      byId(id).addEventListener("change", () => {
        const scope = getMemoryScope();
        if (!validScope(scope.user_id) || (scope.project_id && !validScope(scope.project_id))) {
          memoryStatus("Identifiants invalides.", true);
          return;
        }
        localStorage.setItem(SCOPE_KEY, JSON.stringify(scope));
        refreshMemories();
      });
    });
  }

  function loadTheme() {
    const select = byId("pref-theme");
    const root = document.documentElement;
    select.value = root.dataset.theme || "auto";
    select.addEventListener("change", () => {
      if (select.value === "auto") {
        delete root.dataset.theme;
        localStorage.removeItem("jarvis-theme");
      } else {
        root.dataset.theme = select.value;
        localStorage.setItem("jarvis-theme", select.value);
      }
    });
  }

  function renderMemories(items) {
    const list = byId("memory-list");
    list.replaceChildren();
    if (!items.length) list.append(emptyNote("Aucun souvenir. JARVIS ne retient ici que ce que vous enregistrez."));
    for (const item of items) {
      list.append(listItem({
        title: item.content,
        lines: [(categoryLabels[item.category] || item.category || "Souvenir") + (item.project_id ? ", projet " + item.project_id : ", tous les projets")],
        actions: [button("Oublier", "danger-button", async () => {
          if (!await confirmAction({ title: "Oublier ce souvenir ?", text: item.content, action: "Oublier", danger: true })) return;
          const scope = getMemoryScope();
          try {
            await api.forgetMemory(item.id, scope.user_id, scope.project_id);
            await refreshMemories();
          } catch (error) {
            memoryStatus(error.message, true);
          }
        })]
      }));
    }
  }

  async function refreshMemories() {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id) || (scope.project_id && !validScope(scope.project_id))) {
      memoryStatus("Renseignez des identifiants de profil et de projet valides.", true);
      return;
    }
    try {
      const data = await api.memories(scope.user_id, scope.project_id);
      const items = Array.isArray(data.memories) ? data.memories : [];
      renderMemories(items);
      memoryStatus("");
    } catch (error) {
      renderMemories([]);
      memoryStatus("Mémoire indisponible : " + error.message, true);
    }
  }

  async function saveMemory() {
    const scope = getMemoryScope();
    const content = byId("memory-content").value.trim();
    if (!validScope(scope.user_id) || (scope.project_id && !validScope(scope.project_id)) || !content) {
      memoryStatus("Identifiants valides et contenu non vide requis.", true);
      return;
    }
    byId("memory-save").disabled = true;
    try {
      await api.saveMemory({
        user_id: scope.user_id, project_id: scope.project_id || null,
        content, category: byId("memory-category").value
      });
      byId("memory-content").value = "";
      await refreshMemories();
      memoryStatus("Souvenir enregistré.");
    } catch (error) {
      memoryStatus(error.message, true);
    } finally {
      byId("memory-save").disabled = false;
    }
  }

  async function exportMemory() {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id)) {
      memoryStatus("Identifiant de profil invalide.", true);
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
      memoryStatus(plural((data.memories || []).length, "souvenir exporté", "souvenirs exportés") + ".");
    } catch (error) {
      memoryStatus(error.message, true);
    }
  }

  async function deleteMemories(projectOnly) {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id) || (projectOnly && !validScope(scope.project_id))) {
      memoryStatus("Identifiants invalides pour cette suppression.", true);
      return;
    }
    const target = projectOnly ? "les souvenirs du projet " + scope.project_id : "tous les souvenirs du profil " + scope.user_id;
    if (!await confirmAction({
      title: "Effacer " + target + " ?", text: "Cette suppression est définitive.", action: "Effacer", danger: true
    })) return;
    try {
      const result = await api.deleteMemories(scope.user_id, projectOnly ? scope.project_id : null);
      await refreshMemories();
      memoryStatus(plural(result.deleted_count, "souvenir supprimé", "souvenirs supprimés") + ".");
    } catch (error) {
      memoryStatus(error.message, true);
    }
  }

  async function refreshVoice() {
    try {
      const status = await api.voiceStatus();
      byId("voice-status").textContent =
        "Dictée locale " + (status.transcription_available ? "disponible" : "non installée") +
        ", voix locale " + (status.synthesis_available ? "disponible" : "non installée") + ".";
      byId("voice-local-status").hidden = !status.synthesis_available;
    } catch {
      byId("voice-status").textContent = "État vocal local indisponible.";
      byId("voice-local-status").hidden = true;
    }
  }

  async function checkUpdates() {
    const control = byId("update-check");
    const detail = byId("update-detail");
    control.disabled = true;
    detail.hidden = true;
    setStatus("update-status", "Recherche en cours…");
    try {
      const update = await api.checkUpdates();
      if (!update.available) {
        setStatus("update-status", "JARVIS est à jour (version " + update.installed + ").");
        return;
      }
      setStatus("update-status", "Version " + update.latest + " disponible. Vous utilisez la " + update.installed + ".");
      const nodes = [];
      if (update.steps.length) {
        const commands = update.steps.join("\n");
        const copy = button("Copier les commandes", "secondary-button", async () => {
          try {
            await navigator.clipboard.writeText(commands);
            copy.textContent = "Commandes copiées";
          } catch {
            copy.textContent = "Copie impossible";
          }
          window.setTimeout(() => { copy.textContent = "Copier les commandes"; }, 1800);
        });
        const block = make("div", "markdown");
        block.append(renderMarkdown("Pour l’installer, collez ces commandes dans un terminal, puis rechargez cette page :\n\n```\n" + commands + "\n```"));
        const actions = make("div", "form-actions");
        actions.append(copy);
        nodes.push(block, actions);
      } else {
        const block = make("div", "markdown");
        block.append(renderMarkdown("Cette copie n’a pas été installée avec Git. [Téléchargez la nouvelle version](" + update.download_url + ")."));
        nodes.push(block);
      }
      for (const change of update.changes) {
        const notes = make("div", "markdown");
        notes.append(renderMarkdown(change.notes));
        nodes.push(make("h3", "update-version", "Version " + change.version), notes);
      }
      detail.replaceChildren(...nodes);
      detail.hidden = false;
    } catch (error) {
      setStatus("update-status", error.message, true);
    } finally {
      control.disabled = false;
    }
  }

  function updateVoiceButton() {
    byId("voice-toggle").textContent = speakResponses ? "Lecture à voix haute activée" : "Lire les réponses à voix haute";
    byId("voice-toggle").setAttribute("aria-pressed", String(speakResponses));
    byId("voice-toggle").disabled = !("speechSynthesis" in window);
  }

  byId("memory-save").addEventListener("click", saveMemory);
  byId("memory-export").addEventListener("click", exportMemory);
  byId("memory-delete-project").addEventListener("click", () => deleteMemories(true));
  byId("memory-delete-all").addEventListener("click", () => deleteMemories(false));
  byId("update-check").addEventListener("click", checkUpdates);
  byId("aura").addEventListener("click", () => {
    window.speechSynthesis?.cancel();
    setAura("");
  });
  byId("voice-toggle").addEventListener("click", () => {
    speakResponses = !speakResponses;
    localStorage.setItem("jarvis-speak-responses", String(speakResponses));
    if (!speakResponses && "speechSynthesis" in window) window.speechSynthesis.cancel();
    updateVoiceButton();
  });
  byId("voice-local-status").addEventListener("click", async () => {
    byId("voice-local-status").disabled = true;
    byId("voice-status").textContent = "Synthèse locale en cours…";
    let url = null;
    try {
      const audioBlob = await api.synthesize("La synthèse vocale locale de JARVIS Enterprise fonctionne.");
      url = URL.createObjectURL(audioBlob);
      const player = new Audio(url);
      player.onended = () => URL.revokeObjectURL(url);
      player.onerror = () => URL.revokeObjectURL(url);
      await player.play();
      byId("voice-status").textContent = "La voix locale fonctionne.";
    } catch (error) {
      if (url) URL.revokeObjectURL(url);
      byId("voice-status").textContent = "Synthèse locale impossible : " + error.message;
    } finally {
      byId("voice-local-status").disabled = false;
    }
  });

  loadTheme();
  loadPreferences();
  loadScope();
  updateVoiceButton();
  refreshVoice();
  refreshMemories();

  return {
    getPreferences,
    getMemoryScope,
    refresh: refreshMemories,
    speak(text) {
      if (!speakResponses || !("speechSynthesis" in window)) return;
      if (!text) return;
      speakWithAura(String(text), getPreferences().language === "en" ? "en-US" : "fr-FR");
    }
  };
}
