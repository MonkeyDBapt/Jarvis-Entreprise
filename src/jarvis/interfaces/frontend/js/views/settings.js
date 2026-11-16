import { api } from "../api.js";

const byId = (id) => document.getElementById(id);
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
          byId("memory-status").textContent = "Identifiants invalides.";
          return;
        }
        localStorage.setItem(SCOPE_KEY, JSON.stringify(scope));
        refreshMemories();
      });
    });
  }

  function renderMemories(items) {
    const list = byId("memory-list");
    list.replaceChildren();
    if (!items.length) {
      const note = document.createElement("p");
      note.className = "muted small";
      note.textContent = "Aucun souvenir dans cette portée.";
      list.append(note);
      return;
    }
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "stack-item";
      const title = document.createElement("strong");
      title.textContent = "[" + (item.category || "souvenir") + "] " + item.content;
      const meta = document.createElement("p");
      meta.textContent = item.project_id ? "Projet : " + item.project_id : "Profil global";
      const remove = document.createElement("button");
      remove.className = "danger-button";
      remove.type = "button";
      remove.textContent = "Oublier";
      remove.addEventListener("click", async () => {
        if (!window.confirm("Supprimer ce souvenir ?")) return;
        const scope = getMemoryScope();
        try {
          await api.forgetMemory(item.id, scope.user_id, scope.project_id);
          await refreshMemories();
        } catch (error) {
          byId("memory-status").textContent = error.message;
        }
      });
      row.append(title, meta, remove);
      list.append(row);
    }
  }

  async function refreshMemories() {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id) || (scope.project_id && !validScope(scope.project_id))) {
      byId("memory-status").textContent = "Renseignez des identifiants de profil et de projet valides.";
      return;
    }
    try {
      const data = await api.memories(scope.user_id, scope.project_id);
      const items = Array.isArray(data.memories) ? data.memories : [];
      renderMemories(items);
      byId("memory-status").textContent = items.length + " souvenir(s) chargés.";
    } catch (error) {
      renderMemories([]);
      byId("memory-status").textContent = "Mémoire indisponible : " + error.message;
    }
  }

  async function saveMemory() {
    const scope = getMemoryScope();
    const content = byId("memory-content").value.trim();
    if (!validScope(scope.user_id) || (scope.project_id && !validScope(scope.project_id)) || !content) {
      byId("memory-status").textContent = "Identifiants valides et contenu non vide requis.";
      return;
    }
    byId("memory-save").disabled = true;
    try {
      await api.saveMemory({
        user_id: scope.user_id, project_id: scope.project_id || null,
        content, category: byId("memory-category").value
      });
      byId("memory-content").value = "";
      byId("memory-status").textContent = "Souvenir enregistré explicitement.";
      await refreshMemories();
    } catch (error) {
      byId("memory-status").textContent = error.message;
    } finally {
      byId("memory-save").disabled = false;
    }
  }

  async function exportMemory() {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id)) {
      byId("memory-status").textContent = "Identifiant de profil invalide.";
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
      byId("memory-status").textContent = (data.memories || []).length + " souvenir(s) exporté(s).";
    } catch (error) {
      byId("memory-status").textContent = error.message;
    }
  }

  async function deleteMemories(projectOnly) {
    const scope = getMemoryScope();
    if (!validScope(scope.user_id) || (projectOnly && !validScope(scope.project_id))) {
      byId("memory-status").textContent = "Identifiants invalides pour cette suppression.";
      return;
    }
    const target = projectOnly ? "les souvenirs du projet " + scope.project_id : "tout le profil " + scope.user_id;
    if (!window.confirm("Supprimer définitivement " + target + " ? Cette action est irréversible.")) return;
    try {
      const result = await api.deleteMemories(scope.user_id, projectOnly ? scope.project_id : null);
      byId("memory-status").textContent = result.deleted_count + " souvenir(s) supprimé(s).";
      await refreshMemories();
    } catch (error) {
      byId("memory-status").textContent = error.message;
    }
  }

  async function refreshVoice() {
    try {
      const status = await api.voiceStatus();
      const parts = [];
      parts.push(status.transcription_available ? "Dictée locale disponible" : "Dictée locale non configurée");
      parts.push(status.synthesis_available ? "Synthèse locale disponible" : "Synthèse locale non configurée");
      byId("voice-status").textContent = parts.join(" · ");
      byId("voice-local-status").textContent = status.synthesis_available ? "Tester Piper local" : "Piper local indisponible";
      byId("voice-local-status").disabled = !status.synthesis_available;
    } catch {
      byId("voice-status").textContent = "État vocal local indisponible.";
      byId("voice-local-status").textContent = "Voix locale non vérifiée";
      byId("voice-local-status").disabled = true;
    }
  }

  function updateVoiceButton() {
    byId("voice-toggle").textContent = "Lecture vocale navigateur : " + (speakResponses ? "activée" : "désactivée");
    byId("voice-toggle").setAttribute("aria-pressed", String(speakResponses));
    byId("voice-toggle").disabled = !("speechSynthesis" in window);
  }

  byId("memory-save").addEventListener("click", saveMemory);
  byId("memory-export").addEventListener("click", exportMemory);
  byId("memory-delete-project").addEventListener("click", () => deleteMemories(true));
  byId("memory-delete-all").addEventListener("click", () => deleteMemories(false));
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
      byId("voice-status").textContent = "Piper local a produit un fichier audio.";
    } catch (error) {
      if (url) URL.revokeObjectURL(url);
      byId("voice-status").textContent = "Synthèse locale impossible : " + error.message;
    } finally {
      byId("voice-local-status").disabled = false;
    }
  });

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
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(String(text || ""));
      utterance.lang = getPreferences().language === "en" ? "en-US" : "fr-FR";
      window.speechSynthesis.speak(utterance);
    }
  };
}
