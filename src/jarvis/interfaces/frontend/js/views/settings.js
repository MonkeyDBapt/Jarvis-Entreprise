import { api } from "../api.js";
import { inApp } from "../desktop.js";
import { renderMarkdown } from "../markdown.js";
import { speak, stopSpeech } from "../speech.js";
import { ASSISTANT, assistantTools, clock, gigabytes, isToday } from "../overview.js";
import { motionWanted, setMotion, watchMotion } from "../scene.js";
import { button, byId, confirmAction, emptyNote, formatDate, icon, listItem, make, plural, setStatus, toast } from "../ui.js";
import { toolState } from "./security.js";

const PREF_KEY = "jarvis-interaction-preferences";
const VOICE_KEY = "jarvis-voice";
const toolIcons = { terminal: "terminal", file: "doc", browser: "globe", code_execution: "bolt" };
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

function setSwitch(node, active) {
  node.setAttribute("aria-checked", String(active));
}

export function initSettingsView({ security, skills, reloadModels, stopAnswer, isBusy }) {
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
    const saved = localStorage.getItem("jarvis-theme");
    select.value = ["light", "auto"].includes(saved) ? saved : "dark";
    select.addEventListener("change", () => {
      localStorage.setItem("jarvis-theme", select.value);
      window.dispatchEvent(new Event("valko-theme"));
    });
  }

  function loadMotion() {
    const control = byId("pref-motion");
    watchMotion((active) => setSwitch(control, active));
    control.addEventListener("click", () => setMotion(!motionWanted()));
  }

  function line(label, state, tone, share) {
    const row = make("div", "config-line");
    row.append(make("span", "", label), make("span", "online " + tone, state));
    if (share !== undefined) {
      const bar = make("i");
      bar.style.setProperty("--share", Math.round(share * 100) + "%");
      row.append(bar);
    }
    return row;
  }

  // One word for the whole, then the state of each part. Unknown stays unknown.
  function renderState({ system, approvals }) {
    const { engine, ollama, memory } = system || {};
    const [title, note, tone] = !system ? ["État inconnu", "Le serveur ne donne pas son état.", "warn"]
      : !engine.ready ? ["Moteur absent", "Hermes n’est pas installé : Valko ne peut pas répondre.", "bad"]
      : !ollama.reachable ? ["Ollama ne répond pas", "Ouvrez Ollama pour utiliser un modèle local.", "warn"]
      : approvals?.length ? ["Accord attendu", plural(approvals.length, "demande attend votre décision", "demandes attendent votre décision") + ".", "warn"]
      : ["Tout fonctionne", "Le moteur et les modèles locaux répondent.", ""];
    byId("config-orb").className = "orb " + tone;
    byId("config-state").textContent = title;
    byId("config-note").textContent = note;
    if (!system) {
      byId("config-services").replaceChildren(emptyNote("Indisponible."));
      return;
    }
    const rows = [
      line("Moteur Hermes", engine.ready ? "Prêt" : "Absent", engine.ready ? "" : "bad"),
      line("Ollama", ollama.reachable ? "Connecté" : "Ne répond pas", ollama.reachable ? "" : "warn"),
      line("Voix naturelle", localVoice ? "Prête" : "Non installée", localVoice ? "" : "off")
    ];
    if (memory) rows.push(line("Mémoire du PC", gigabytes(memory.used) + " sur " + gigabytes(memory.total), memory.used / memory.total >= .85 ? "warn" : "off", memory.used / memory.total));
    byId("config-services").replaceChildren(...rows);
  }

  async function changeModels(action, message) {
    try {
      await action();
      await Promise.all([refreshOverview(), reloadModels()]);
      setStatus("model-status", message);
    } catch (error) {
      setStatus("model-status", error.message, true);
    }
  }

  // The declared models, then those Ollama has and that Valko does not offer yet.
  function renderModels({ models, system }) {
    const holder = byId("config-models");
    const ollama = system?.ollama || { reachable: false, models: [] };
    const nodes = (models || []).map((model) => {
      const local = !model.online && ollama.models.find((item) => item.name === model.model_id);
      const missing = model.provider === "ollama" && ollama.reachable && !local;
      const [badge, tone] = missing ? ["Introuvable", "bad"] : model.online ? ["En ligne", "warn"] : local ? [local.loaded ? "En mémoire" : "Installé", local.loaded ? "good" : ""] : ["État inconnu", ""];
      return listItem({
        title: model.name, badge, tone,
        lines: [model.provider + (local?.size ? ", " + gigabytes(local.size) : ""), model.online && "Vos messages sortent de ce PC avec ce modèle."],
        actions: [button("Retirer", "danger-button", async () => {
          if (!await confirmAction({ title: "Retirer « " + model.name + " » de la liste ?", text: "Le modèle reste installé. Seule la liste de Valko change.", action: "Retirer", danger: true })) return;
          await changeModels(() => api.removeModel(model.id), "Modèle retiré : " + model.name + ".");
        })]
      });
    });
    const known = new Set((models || []).filter((model) => !model.online).map((model) => model.model_id));
    for (const model of ollama.models.filter((item) => !known.has(item.name))) {
      nodes.push(listItem({
        title: model.name, badge: "Non proposé",
        lines: ["Installé dans Ollama" + (model.size ? ", " + gigabytes(model.size) : "")],
        actions: [button("Ajouter", "secondary-button", () => changeModels(() => api.addModel(model.name), "Modèle ajouté : " + model.name + "."))]
      }));
    }
    holder.replaceChildren(...nodes);
    if (!nodes.length) holder.append(emptyNote(models ? "Aucun modèle. Installez-en un avec Ollama : il apparaîtra ici." : "Liste des modèles indisponible."));
  }

  function renderAccess({ grants, approvals }) {
    byId("config-grants").textContent = grants ? grants.length : "?";
    byId("config-waiting").textContent = approvals ? approvals.length : "?";
    const holder = byId("config-tools");
    if (!grants) {
      holder.replaceChildren(emptyNote("Accès indisponibles."));
      return;
    }
    holder.replaceChildren(...assistantTools.map((tool) => {
      const { open, until } = toolState(tool, grants);
      const row = make("div", "switch-row");
      const text = make("span");
      text.append(make("strong", "", tool.label), make("small", "", !open ? tool.detail : until ? "Ouvert jusqu’" + (isToday(until) ? "à " + clock(until) : "au " + formatDate(until)) : "Ouvert sans limite de durée"));
      const control = button("", "switch", async () => {
        await security.changeTool(tool, !open, 3600);
        await refreshOverview();
      });
      control.setAttribute("role", "switch");
      control.setAttribute("aria-label", tool.label);
      setSwitch(control, open);
      row.append(icon(toolIcons[tool.id]), text, control);
      return row;
    }));
  }

  async function refreshOverview() {
    const readings = await Promise.allSettled([api.system(), api.models(), api.grants(), api.approvals()]);
    const [system, models, grants, approvals] = readings.map((reading) => reading.value);
    const data = { system, models: models?.models, grants: grants?.grants, approvals: approvals?.approvals };
    renderState(data);
    renderModels(data);
    renderAccess(data);
  }

  // Everything that acts on its own stops. Each part is tried, even when another one fails.
  async function stopAll() {
    if (!await confirmAction({
      title: "Tout arrêter ?",
      text: "La réponse et les missions en cours s’arrêtent, les tâches planifiées passent en pause et les accès de l’assistant se ferment. Rien n’est supprimé.",
      action: "Tout arrêter", danger: true
    })) return;
    const control = byId("stop-all");
    control.disabled = true;
    setStatus("stop-status", "Arrêt en cours…");
    const answer = isBusy();
    const done = { missions: 0, tasks: 0, grants: 0 };
    let failures = 0;
    const each = async (name, read, act) => {
      try {
        const results = await Promise.allSettled((await read()).map(act));
        done[name] = results.filter((result) => result.status === "fulfilled").length;
        failures += results.length - done[name];
      } catch {
        failures += 1;
      }
    };
    // The tasks first: none may start while the rest is being stopped.
    await each("tasks", async () => (await api.tasks()).tasks.filter((task) => ["active", "running"].includes(task.status)), (task) => api.changeTask(task.id, "pause"));
    if (answer) await stopAnswer();
    await each("missions", async () => (await api.missions(500)).missions.filter((mission) => ["pending", "running", "waiting_approval", "waiting_reconciliation"].includes(mission.status)), (mission) => api.cancelMission(mission.id));
    await each("grants", async () => (await api.grants()).grants.filter((grant) => grant.subject_id === ASSISTANT), (grant) => api.revokeGrant(grant));
    const report = [
      answer && "réponse arrêtée", done.missions && plural(done.missions, "mission arrêtée", "missions arrêtées"),
      done.tasks && plural(done.tasks, "tâche en pause", "tâches en pause"), done.grants && plural(done.grants, "accès fermé", "accès fermés")
    ].filter(Boolean).join(", ");
    setStatus("stop-status", failures ? plural(failures, "élément n’a pas pu être arrêté", "éléments n’ont pas pu être arrêtés") + (report ? ". Fait : " + report + "." : ".") : report ? "Fait : " + report + "." : "Rien n’était en cours.", failures > 0);
    control.disabled = false;
    await Promise.all([refreshOverview(), skills.refresh()]);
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
        setStatus("update-status", "Installation de la version " + update.latest + "… Valko redémarre seul" + (inApp ? "." : ", gardez la fenêtre qui s’est ouverte."));
      }
    }
    throw new Error("La mise à jour dure plus longtemps que prévu." + (inApp ? " Fermez puis rouvrez Valko." : " Regardez la fenêtre qui s’est ouverte."));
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
    setSwitch(byId("voice-toggle"), speakResponses);
    byId("voice-toggle").disabled = !localVoice && !("speechSynthesis" in window);
  }

  byId("stop-all").addEventListener("click", stopAll);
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
    async refresh() {
      await refreshVoice();
      await refreshOverview();
    },
    speak(text) {
      if (!speakResponses || !text) return;
      speak(text, voiceOptions()).catch((error) => toast("Valko n’a pas pu lire sa réponse : " + error.message, true));
    }
  };
}
