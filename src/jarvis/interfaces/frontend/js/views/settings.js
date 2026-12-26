import { api } from "../api.js";
import { renderMarkdown } from "../markdown.js";
import { speak, stopSpeech } from "../speech.js";
import { setMotion, watchMotion } from "../scene.js";
import { button, byId, confirmAction, make, setStatus, toast } from "../ui.js";

const PREF_KEY = "jarvis-interaction-preferences";
const VOICE_KEY = "jarvis-voice";
// Hermes can take long to download on a slow connection.
const UPDATE_LIMIT = 40 * 60 * 1000;
let speakResponses = localStorage.getItem("jarvis-speak-responses") === "true";
let localVoice = false;

export function getPreferences() {
  return {
    language: byId("pref-language").value,
    tone: byId("pref-tone").value,
    detail: byId("pref-detail").value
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

  function loadTheme() {
    const select = byId("pref-theme");
    const root = document.documentElement;
    select.value = root.dataset.theme || "auto";
    select.addEventListener("change", () => {
      if (select.value === "auto") delete root.dataset.theme;
      else root.dataset.theme = select.value;
      localStorage.setItem("jarvis-theme", select.value);
    });
  }

  function loadMotion() {
    const select = byId("pref-motion");
    watchMotion((active) => { select.value = active ? "on" : "off"; });
    select.addEventListener("change", () => setMotion(select.value === "on"));
  }

  async function refreshVoice() {
    let voices = [];
    let fallback = "";
    try {
      const status = await api.voiceStatus();
      localVoice = status.synthesis_available === true;
      voices = status.voices || [];
      fallback = status.default_voice;
      byId("voice-status").textContent = (localVoice
        ? "La voix installée sur ce PC lit les réponses."
        : "La voix du navigateur lit les réponses.") +
        (status.transcription_available ? " La dictée locale est disponible." : "");
    } catch {
      localVoice = false;
      byId("voice-status").textContent = "État vocal local indisponible.";
    }
    const choice = byId("voice-choice");
    const saved = localStorage.getItem(VOICE_KEY);
    choice.replaceChildren(...voices.map((id) => {
      const option = make("option", "", id.replace("homme-", "Homme ").replace("femme-", "Femme "));
      option.value = id;
      return option;
    }));
    choice.value = voices.includes(saved) ? saved : fallback;
    byId("voice-choice-field").hidden = !voices.length;
    byId("voice-local-status").hidden = !localVoice;
    byId("voice-hint").hidden = localVoice;
    updateVoiceButton();
  }

  function voiceOptions() {
    return { language: getPreferences().language, voice: byId("voice-choice").value, natural: localVoice };
  }

  // Follows the update until the new version answers. The server is closed in between.
  async function followUpdate(update) {
    const end = Date.now() + UPDATE_LIMIT;
    while (Date.now() < end) {
      await new Promise((resolve) => window.setTimeout(resolve, 3000));
      try {
        const { version } = await api.health();
        if (version !== update.installed) {
          location.reload();
          return;
        }
        const { state, message } = await api.updateStatus();
        if (state === "failed") throw Object.assign(new Error(message), { final: true });
        setStatus("update-status", "Téléchargement de la version " + update.latest + "…");
      } catch (error) {
        if (error.final) throw error;
        setStatus("update-status", "Installation de la version " + update.latest + "… Valko redémarre seul, gardez la fenêtre qui s’est ouverte.");
      }
    }
    throw new Error("La mise à jour dure plus longtemps que prévu. Regardez la fenêtre qui s’est ouverte.");
  }

  async function installUpdate(update, control) {
    if (!await confirmAction({
      title: "Installer Valko " + update.latest + " ?",
      text: "Valko se ferme, s’installe et redémarre seul en quelques minutes. Vos conversations et réglages sont gardés. En cas d’échec, la version " + update.installed + " revient.",
      action: "Installer et redémarrer"
    })) return;
    control.disabled = true;
    byId("update-check").disabled = true;
    try {
      setStatus("update-status", "Lancement de la mise à jour…");
      await api.installUpdate();
      await followUpdate(update);
    } catch (error) {
      setStatus("update-status", error.message, true);
    } finally {
      control.disabled = false;
      byId("update-check").disabled = false;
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
        setStatus("update-status", "Valko est à jour (version " + update.installed + ").");
        return;
      }
      setStatus("update-status", "Version " + update.latest + " disponible. Vous utilisez la " + update.installed + ".");
      const nodes = [];
      if (update.installable) {
        const install = button("Installer et redémarrer", "primary-button", () => installUpdate(update, install));
        const actions = make("div", "form-actions");
        actions.append(install);
        nodes.push(actions);
      }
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
        block.append(renderMarkdown((update.installable ? "Si le bouton échoue" : "Pour l’installer") + ", collez ces commandes dans un terminal, puis rechargez cette page :\n\n```\n" + commands + "\n```"));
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
    byId("voice-toggle").disabled = !localVoice && !("speechSynthesis" in window);
  }

  byId("update-check").addEventListener("click", checkUpdates);
  byId("aura").addEventListener("click", stopSpeech);
  byId("voice-choice").addEventListener("change", () => localStorage.setItem(VOICE_KEY, byId("voice-choice").value));
  byId("voice-toggle").addEventListener("click", () => {
    speakResponses = !speakResponses;
    localStorage.setItem("jarvis-speak-responses", String(speakResponses));
    if (!speakResponses) stopSpeech();
    updateVoiceButton();
  });
  byId("voice-local-status").addEventListener("click", async () => {
    const english = getPreferences().language === "en";
    try {
      await speak(english ? "Hello, I am Valko. Here is my voice." : "Bonjour, je suis Valko. Voici ma voix.", voiceOptions());
    } catch (error) {
      byId("voice-status").textContent = "Lecture impossible : " + error.message;
    }
  });

  loadTheme();
  loadMotion();
  loadPreferences();
  updateVoiceButton();
  refreshVoice();

  return {
    getPreferences,
    refresh: refreshVoice,
    speak(text) {
      if (!speakResponses || !text) return;
      speak(text, voiceOptions()).catch((error) => toast("Valko n’a pas pu lire sa réponse : " + error.message, true));
    }
  };
}
