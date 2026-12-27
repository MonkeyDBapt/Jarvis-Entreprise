"""Browser user interface for JARVIS Enterprise."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files

INTERFACE_ID = "ui"
CONTENT_TYPE = "text/html; charset=utf-8"

_HTML = r'''<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0b1020">
  <title>Valko</title>
  <style>
    :root {
      color-scheme: dark;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --bg: #080b14;
      --panel: #111827;
      --panel-2: #172033;
      --border: #273449;
      --text: #f3f4f6;
      --muted: #9ca3af;
      --accent: #8ab4ff;
      --danger: #fca5a5;
    }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; background: var(--bg); color: var(--text); }
    button, textarea { font: inherit; }
    button { border: 1px solid var(--border); border-radius: 9px; padding: 9px 12px; background: var(--panel-2); color: var(--text); cursor: pointer; }
    button:hover { border-color: var(--accent); }
    button:disabled { opacity: .55; cursor: wait; }
    .app { min-height: 100vh; display: grid; grid-template-columns: 260px minmax(0, 1fr); }
    aside { background: #0c111d; border-right: 1px solid var(--border); padding: 18px 12px; display: flex; flex-direction: column; gap: 16px; min-width: 0; }
    .brand { padding: 4px 8px; }
    h1, h2, p { margin: 0; }
    h1 { font-size: 1.1rem; }
    .muted, .hint { color: var(--muted); }
    .muted { font-size: .82rem; margin-top: 4px; }
    #new-session { width: 100%; text-align: left; }
    details.settings { border: 1px solid var(--border); border-radius: 10px; padding: 10px; background: var(--panel); }
    details.settings summary { cursor: pointer; font-weight: 600; font-size: .9rem; }
    .setting { display: grid; gap: 5px; margin-top: 12px; color: var(--muted); font-size: .8rem; }
    .setting select { width: 100%; min-width: 0; padding: 8px; border: 1px solid var(--border); border-radius: 8px; background: var(--panel-2); color: var(--text); }
    #memory-content { min-height: 76px; max-height: 220px; resize: vertical; }
    #memory-list { display: grid; gap: 8px; list-style: none; margin: 10px 0 0; padding: 0; }
    .memory-item { border: 1px solid var(--border); border-radius: 10px; padding: 10px; overflow-wrap: anywhere; }
    .memory-item p { margin: 0 0 8px; white-space: pre-wrap; }
    .memory-item small { display: block; color: var(--muted); margin-bottom: 8px; }
    .memory-item button { width: auto; padding: 6px 10px; }
    .mission-list { display: grid; gap: 8px; margin-top: 10px; }
    .mission-item { border: 1px solid var(--border); border-radius: 10px; padding: 10px; overflow-wrap: anywhere; }
    .mission-item p { margin-top: 6px; }
    .mission-item ul { margin: 8px 0; padding-left: 20px; color: var(--muted); font-size: .82rem; }
    .memory-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
    .memory-actions button { width: auto; font-size: .78rem; padding: 7px 9px; }
    #memory-delete-all { border-color: var(--danger); }
    .section-label { color: var(--muted); font-size: .75rem; text-transform: uppercase; letter-spacing: .08em; padding: 0 8px; }
    #sessions { display: flex; flex-direction: column; gap: 5px; overflow-y: auto; }
    .session-item { display: block; width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; background: transparent; border-color: transparent; padding: 9px 10px; }
    .session-item.active { background: var(--panel-2); border-color: var(--border); }
    .sidebar-bottom { margin-top: auto; border-top: 1px solid var(--border); padding: 12px 8px 0; color: var(--muted); font-size: .78rem; }
    main { min-width: 0; min-height: 100vh; display: flex; flex-direction: column; max-width: 1050px; width: 100%; margin: 0 auto; padding: 0 24px; }
    header { min-height: 70px; padding: 16px 0; display: flex; justify-content: space-between; gap: 16px; align-items: center; border-bottom: 1px solid var(--border); }
    #runtime-status { font-size: .8rem; color: var(--muted); }
    #conversation { flex: 1; min-height: 50vh; padding: 22px 0; display: flex; flex-direction: column; gap: 16px; }
    .empty { margin: auto; max-width: 560px; text-align: center; color: var(--muted); line-height: 1.6; }
    .message { max-width: 86%; padding: 12px 15px; border: 1px solid var(--border); border-radius: 14px; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.55; }
    .user { align-self: flex-end; background: var(--panel-2); }
    .assistant { align-self: flex-start; background: var(--panel); }
    .error { align-self: flex-start; color: var(--danger); border-color: #7f1d1d; background: #2a1115; }
    form { position: sticky; bottom: 0; padding: 14px 0 20px; background: linear-gradient(transparent, var(--bg) 18%); }
    textarea { width: 100%; min-height: 82px; max-height: 280px; resize: vertical; padding: 13px 14px; border-radius: 12px; border: 1px solid var(--border); background: var(--panel); color: inherit; }
    textarea:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
    .composer { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 9px; }
    .hint { font-size: .78rem; margin-top: 4px; }
    .voice-controls { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    #status { min-height: 1.4em; font-size: .85rem; color: var(--muted); }
    @media (max-width: 720px) {
      .app { grid-template-columns: 1fr; }
      aside { border-right: 0; border-bottom: 1px solid var(--border); padding: 10px 12px; }
      .brand { display: none; }
      #sessions { flex-direction: row; overflow-x: auto; }
      .session-item { min-width: 150px; max-width: 220px; }
      .sidebar-bottom { display: none; }
      main { padding: 0 14px; }
      header { align-items: flex-start; flex-direction: column; }
      .message { max-width: 96%; }
      .composer { align-items: flex-start; }
    }
  </style>
</head>
<body>
<div class="app">
  <aside aria-label="Navigation des conversations">
    <div class="brand">
      <h1>Valko</h1>
      <p class="muted">Assistant personnel</p>
    </div>
    <button id="new-session" type="button">＋ Nouvelle session · Nouvelle conversation</button>
    <details class="settings">
      <summary>Personnalisation</summary>
      <label class="setting" for="preference-model">Modèle de réponse
        <select id="preference-model">
          <option value="">Automatique (Valko)</option>
        </select>
      </label>
      <div id="model-status" class="hint">Chargement des modèles déclarés…</div>
      <label class="setting" for="preference-agent">Agent de réponse
        <select id="preference-agent">
          <option value="">Automatique (Valko Assistant)</option>
        </select>
      </label>
      <div id="agent-status" class="hint">Chargement des agents personnalisés…</div>
      <details id="agent-management" class="settings-subsection">
        <summary>Gérer les agents personnalisés</summary>
        <label class="setting" for="agent-profile-picker">Profil à modifier
          <select id="agent-profile-picker"><option value="">Nouvel agent…</option></select>
        </label>
        <label class="setting" for="agent-profile-id">Identifiant stable
          <input id="agent-profile-id" type="text" maxlength="128" placeholder="custom/researcher" autocomplete="off" />
        </label>
        <label class="setting" for="agent-profile-name">Nom
          <input id="agent-profile-name" type="text" maxlength="120" autocomplete="off" />
        </label>
        <label class="setting" for="agent-profile-role">Rôle
          <input id="agent-profile-role" type="text" maxlength="120" autocomplete="off" />
        </label>
        <label class="setting" for="agent-profile-description">Description
          <textarea id="agent-profile-description" maxlength="500" rows="3"></textarea>
        </label>
        <label class="setting" for="agent-profile-capabilities">Capacités déclarées (séparées par des virgules)
          <input id="agent-profile-capabilities" type="text" maxlength="2100" placeholder="analysis, research.summarize" autocomplete="off" />
        </label>
        <label class="setting" for="agent-profile-model">Modèle par défaut (facultatif)
          <input id="agent-profile-model" type="text" maxlength="200" autocomplete="off" />
        </label>
        <label class="setting" for="agent-profile-enabled">
          <input id="agent-profile-enabled" type="checkbox" checked />
          Agent activé
        </label>
        <div class="voice-controls">
          <button id="agent-profile-new" type="button">Nouveau</button>
          <button id="agent-profile-save" type="button">Enregistrer</button>
          <button id="agent-profile-delete" type="button" disabled>Supprimer</button>
        </div>
        <div id="agent-management-status" class="hint" role="status">La gestion est disponible uniquement sur une API liée à loopback.</div>
      </details>
      <details id="organization-management" class="settings-subsection">
        <summary>Organisation · Pôles et équipes</summary>
        <p class="hint">Les équipes regroupent des agents existants. Leur appartenance ne leur accorde aucune permission d'outil.</p>
        <label class="setting" for="organization-json">Configuration de l'organisation (JSON)
          <textarea id="organization-json" rows="10" maxlength="1048576" spellcheck="false" placeholder='{"poles":[{"id":"finance","name":"Finance","teams":[{"id":"analysis","name":"Analysis","agent_ids":["custom/finance-analyst"]}]}]}'></textarea>
        </label>
        <div class="voice-controls">
          <button id="organization-load" type="button">Charger</button>
          <button id="organization-save" type="button">Enregistrer</button>
        </div>
        <p id="organization-status" class="hint" role="status">Gestion disponible uniquement sur une API liée à loopback.</p>
      </details>
      <label class="setting" for="preference-user-id">Identifiant de profil mémoire
        <input id="preference-user-id" type="text" maxlength="128" value="local-user" autocomplete="off" />
      </label>
      <label class="setting" for="preference-project-id">Espace projet
        <input id="preference-project-id" type="text" maxlength="128" value="default" autocomplete="off" />
      </label>
      <p class="hint">Ces identifiants servent uniquement à séparer le contexte mémoire. Ils sont conservés dans ce navigateur, pas dans un compte utilisateur.</p>
      <label class="setting" for="preference-language">Langue de réponse
        <select id="preference-language">
          <option value="fr">Français</option>
          <option value="en">English</option>
        </select>
      </label>
      <label class="setting" for="preference-tone">Style de réponse
        <select id="preference-tone">
          <option value="professional">Professionnel</option>
          <option value="pedagogical">Pédagogique</option>
          <option value="concise">Concis et orienté action</option>
          <option value="analytical">Analytique et structuré</option>
        </select>
      </label>
      <label class="setting" for="preference-detail">Niveau de détail
        <select id="preference-detail">
          <option value="concise">Court</option>
          <option value="balanced">Équilibré</option>
          <option value="detailed">Détaillé</option>
        </select>
      </label>
      <p class="hint">Ces préférences sont conservées dans ce navigateur et ne changent pas les permissions de Valko.</p>
    </details>
    <details class="settings mission-panel">
      <summary>Suivi des missions</summary>
      <p class="hint">Consultez les missions planifiées, leurs étapes et leur état. Une mission en attente peut être reprise si toutes ses étapes restantes sont explicitement sûres ; les actions incertaines nécessitent une réconciliation.</p>
      <button id="mission-refresh" type="button">Actualiser les missions</button>
      <p id="mission-status" class="hint" role="status">Chargement des missions…</p>
      <div id="mission-list" class="mission-list" aria-live="polite"></div>
    </details>
    <details class="settings memory-panel">
      <summary>Mémoire utilisateur</summary>
      <p class="hint">Enregistrez uniquement les souvenirs que vous choisissez explicitement. N'y placez pas de mots de passe, de clés ni d'informations sensibles.</p>
      <label class="setting" for="memory-content">Souvenir à enregistrer
        <textarea id="memory-content" rows="3" maxlength="2000" placeholder="Ex. Je préfère les réponses courtes et structurées."></textarea>
      </label>
      <label class="setting" for="memory-category">Catégorie
        <select id="memory-category">
          <option value="preference">Préférence</option>
          <option value="profile">Profil</option>
          <option value="project">Projet</option>
          <option value="conversation">Contexte de conversation</option>
        </select>
      </label>
      <button id="memory-save" type="button">Enregistrer explicitement</button>
      <div class="memory-actions">
        <button id="memory-export" type="button">Exporter le profil JSON</button>
        <button id="memory-delete-project" type="button" disabled>Effacer ce projet</button>
        <button id="memory-delete-all" type="button">Effacer tout le profil</button>
      </div>
      <p id="memory-status" class="hint">Chargement des souvenirs…</p>
      <ul id="memory-list" aria-live="polite"></ul>
    </details>
    <div class="section-label">Historique</div>
    <nav id="sessions" aria-label="Conversations enregistrées">
      <p class="muted" id="sessions-empty">Chargement des conversations…</p>
    </nav>
    <div class="sidebar-bottom">Les conversations sont stockées localement dans la base de données Valko.</div>
  </aside>
  <main>
    <header>
      <div>
        <h1>Conversation</h1>
        <p class="muted">Interface navigateur · Phase 12.5 / Bloc 3</p>
      </div>
      <div id="runtime-status" role="status">État du runtime non vérifié</div>
    </header>
    <section id="conversation" aria-live="polite">
      <div id="empty" class="empty">Que souhaitez-vous faire ?<br>Posez une question, demandez une analyse ou décrivez une tâche.</div>
    </section>
    <form id="request-form">
      <textarea id="message" name="message" placeholder="Écrivez votre demande à Valko…" aria-label="Message à Valko" required></textarea>
      <div class="composer">
        <div>
          <div id="status">Prêt.</div>
          <div class="hint">Entrée : envoyer · Maj+Entrée : nouvelle ligne</div>
          <div class="hint">La dictée du navigateur peut utiliser un service externe. La dictée locale et la voix locale exigent des moteurs installés par vous ; aucun modèle n'est téléchargé.</div>
        </div>
        <div class="voice-controls">
          <button id="dictation-toggle" type="button" aria-pressed="false" title="Dictée du navigateur : peut utiliser un service vocal externe.">Dicter</button>
          <button id="local-dictation-toggle" type="button" aria-pressed="false" title="Transcrire localement avec Whisper.cpp ; nécessite un moteur et un modèle installés.">Dictée locale</button>
          <button id="voice-toggle" type="button" aria-pressed="false" title="Lire les prochaines réponses à voix haute">Voix : désactivée</button>
          <button id="local-voice-toggle" type="button" aria-pressed="false" title="Utiliser Piper installé localement pour lire les réponses">Voix locale : désactivée</button>
          <button id="send" type="submit">Envoyer</button>
        </div>
      </div>
    </form>
  </main>
</div>
<script>
(() => {
  const form = document.getElementById('request-form');
  const message = document.getElementById('message');
  const send = document.getElementById('send');
  const status = document.getElementById('status');
  const conversation = document.getElementById('conversation');
  const empty = document.getElementById('empty');
  const sessionList = document.getElementById('sessions');
  const sessionsEmpty = document.getElementById('sessions-empty');
  const newSession = document.getElementById('new-session');
  const runtimeStatus = document.getElementById('runtime-status');
  const voiceToggle = document.getElementById('voice-toggle');
  const dictationToggle = document.getElementById('dictation-toggle');
  const localDictationToggle = document.getElementById('local-dictation-toggle');
  const localVoiceToggle = document.getElementById('local-voice-toggle');
  const languageSelect = document.getElementById('preference-language');
  const toneSelect = document.getElementById('preference-tone');
  const detailSelect = document.getElementById('preference-detail');
  const modelSelect = document.getElementById('preference-model');
  const modelStatus = document.getElementById('model-status');
  const agentSelect = document.getElementById('preference-agent');
  const agentStatus = document.getElementById('agent-status');
  const agentManagementStatus = document.getElementById('agent-management-status');
  const agentProfilePicker = document.getElementById('agent-profile-picker');
  const agentProfileId = document.getElementById('agent-profile-id');
  const agentProfileName = document.getElementById('agent-profile-name');
  const agentProfileRole = document.getElementById('agent-profile-role');
  const agentProfileDescription = document.getElementById('agent-profile-description');
  const agentProfileCapabilities = document.getElementById('agent-profile-capabilities');
  const agentProfileModel = document.getElementById('agent-profile-model');
  const agentProfileEnabled = document.getElementById('agent-profile-enabled');
  const agentProfileNewButton = document.getElementById('agent-profile-new');
  const agentProfileSaveButton = document.getElementById('agent-profile-save');
  const agentProfileDeleteButton = document.getElementById('agent-profile-delete');
  const organizationJson = document.getElementById('organization-json');
  const organizationLoadButton = document.getElementById('organization-load');
  const organizationSaveButton = document.getElementById('organization-save');
  const organizationStatus = document.getElementById('organization-status');
  const missionRefreshButton = document.getElementById('mission-refresh');
  const missionStatus = document.getElementById('mission-status');
  const missionList = document.getElementById('mission-list');
  const userIdInput = document.getElementById('preference-user-id');
  const projectIdInput = document.getElementById('preference-project-id');
  const memoryContentInput = document.getElementById('memory-content');
  const memoryCategorySelect = document.getElementById('memory-category');
  const memorySaveButton = document.getElementById('memory-save');
  const memoryExportButton = document.getElementById('memory-export');
  const memoryDeleteProjectButton = document.getElementById('memory-delete-project');
  const memoryDeleteAllButton = document.getElementById('memory-delete-all');
  const memoryStatus = document.getElementById('memory-status');
  const memoryList = document.getElementById('memory-list');
  const storageKey = 'jarvis-session-id';
  const preferencesStorageKey = 'jarvis-interaction-preferences';
  const voiceStorageKey = 'jarvis-speak-responses';
  const localVoiceStorageKey = 'jarvis-local-voice';
  const modelStorageKey = 'jarvis-selected-model';
  const agentStorageKey = 'jarvis-selected-agent';
  const memoryScopeStorageKey = 'jarvis-memory-scope';
  let preferences = {language: 'fr', tone: 'professional', detail: 'balanced'};
  let speakResponses = localStorage.getItem(voiceStorageKey) === 'true';
  let localVoiceEnabled = localStorage.getItem(localVoiceStorageKey) === 'true';
  let localVoiceStatus = {transcription_available: false, synthesis_available: false};
  let localRecording = null;
  let localSpeechAudio = null;
  let localSpeechAudioUrl = null;
  let recognition = null;
  let listening = false;
  let editableAgentProfiles = [];
  let editingAgentId = null;

  function loadPreferences() {
    const defaults = {language: 'fr', tone: 'professional', detail: 'balanced'};
    try {
      const saved = JSON.parse(localStorage.getItem(preferencesStorageKey) || '{}');
      return {
        language: ['fr', 'en'].includes(saved.language) ? saved.language : defaults.language,
        tone: ['professional', 'pedagogical', 'concise', 'analytical'].includes(saved.tone) ? saved.tone : defaults.tone,
        detail: ['concise', 'balanced', 'detailed'].includes(saved.detail) ? saved.detail : defaults.detail
      };
    } catch (_) {
      return defaults;
    }
  }

  function getPreferences() {
    return {language: languageSelect.value, tone: toneSelect.value, detail: detailSelect.value};
  }

  function savePreferences() {
    preferences = getPreferences();
    localStorage.setItem(preferencesStorageKey, JSON.stringify(preferences));
    status.textContent = 'Préférences enregistrées sur cet appareil.';
  }

  function saveModelSelection() {
    localStorage.setItem(modelStorageKey, modelSelect.value);
    status.textContent = modelSelect.value
      ? 'Modèle préféré enregistré sur cet appareil.'
      : 'Sélection automatique des modèles activée.';
  }

  function isValidScopeId(value) {
    return value === '' || /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value);
  }

  function getMemoryScope() {
    return {
      user_id: userIdInput.value.trim(),
      project_id: projectIdInput.value.trim()
    };
  }

  function loadMemoryScope() {
    try {
      const saved = JSON.parse(localStorage.getItem(memoryScopeStorageKey) || '{}');
      if (typeof saved.user_id === 'string') userIdInput.value = saved.user_id;
      if (typeof saved.project_id === 'string') projectIdInput.value = saved.project_id;
    } catch (_) {}
  }

  function saveMemoryScope() {
    const scope = getMemoryScope();
    if (!isValidScopeId(scope.user_id) || !isValidScopeId(scope.project_id)) {
      status.textContent = 'Identifiants mémoire invalides : utilisez 1 à 128 lettres, chiffres, points, tirets ou tirets bas.';
      return;
    }
    localStorage.setItem(memoryScopeStorageKey, JSON.stringify(scope));
    memoryDeleteProjectButton.disabled = !scope.project_id;
    status.textContent = 'Portée mémoire enregistrée sur cet appareil.';
    refreshUserMemories();
  }

  function memoryScopeQuery() {
    const scope = getMemoryScope();
    const params = new URLSearchParams();
    if (scope.user_id) params.set('user_id', scope.user_id);
    if (scope.project_id) params.set('project_id', scope.project_id);
    return params.toString();
  }

  function renderUserMemories(memories) {
    memoryList.replaceChildren();
    if (!memories.length) {
      const empty = document.createElement('li');
      empty.className = 'hint';
      empty.textContent = 'Aucun souvenir enregistré pour cette portée.';
      memoryList.appendChild(empty);
      return;
    }
    memories.forEach(memory => {
      const item = document.createElement('li');
      item.className = 'memory-item';
      const content = document.createElement('p');
      content.textContent = '[' + memory.category + '] ' + memory.content;
      const scope = document.createElement('small');
      scope.textContent = memory.project_id ? 'Projet : ' + memory.project_id : 'Profil global';
      const forget = document.createElement('button');
      forget.type = 'button';
      forget.textContent = 'Oublier';
      forget.addEventListener('click', () => forgetUserMemory(memory));
      item.append(content, scope, forget);
      memoryList.appendChild(item);
    });
  }

  async function refreshUserMemories() {
    const scope = getMemoryScope();
    if (!scope.user_id) {
      memoryList.replaceChildren();
      memoryStatus.textContent = 'Renseignez un identifiant de profil mémoire pour consulter les souvenirs.';
      return;
    }
    if (!isValidScopeId(scope.user_id) || !isValidScopeId(scope.project_id)) {
      memoryList.replaceChildren();
      memoryStatus.textContent = 'Identifiants mémoire invalides.';
      return;
    }
    try {
      const query = memoryScopeQuery();
      const response = await fetch('/v1/memories' + (query ? '?' + query : ''));
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Impossible de charger les souvenirs.');
      const memories = Array.isArray(payload.memories) ? payload.memories : [];
      renderUserMemories(memories);
      memoryStatus.textContent = memories.length + ' souvenir(s) dans la portée actuelle.';
    } catch (error) {
      memoryList.replaceChildren();
      memoryStatus.textContent = error instanceof Error ? error.message : String(error);
    }
  }

  async function saveUserMemory() {
    const scope = getMemoryScope();
    const content = memoryContentInput.value.trim();
    if (!scope.user_id) {
      memoryStatus.textContent = 'Renseignez un identifiant de profil mémoire.';
      return;
    }
    if (!isValidScopeId(scope.user_id) || !isValidScopeId(scope.project_id)) {
      memoryStatus.textContent = 'Identifiants mémoire invalides.';
      return;
    }
    if (!content) {
      memoryStatus.textContent = 'Saisissez un souvenir avant de l’enregistrer.';
      return;
    }
    if (content.length > 2000) {
      memoryStatus.textContent = 'Le souvenir ne doit pas dépasser 2000 caractères.';
      return;
    }
    memorySaveButton.disabled = true;
    try {
      const response = await fetch('/v1/memories', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          user_id: scope.user_id,
          project_id: scope.project_id || null,
          content,
          category: memoryCategorySelect.value
        })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Impossible d’enregistrer le souvenir.');
      memoryContentInput.value = '';
      memoryStatus.textContent = 'Souvenir enregistré explicitement.';
      await refreshUserMemories();
    } catch (error) {
      memoryStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      memorySaveButton.disabled = false;
    }
  }

  async function exportUserMemories() {
    const scope = getMemoryScope();
    if (!scope.user_id || !isValidScopeId(scope.user_id)) {
      memoryStatus.textContent = 'Renseignez un identifiant de profil mémoire valide.';
      return;
    }
    memoryExportButton.disabled = true;
    try {
      const response = await fetch('/v1/memories/export?user_id=' + encodeURIComponent(scope.user_id));
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Impossible d’exporter les souvenirs.');
      const blob = new Blob([JSON.stringify(payload, null, 2)], {type: 'application/json;charset=utf-8'});
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'jarvis-memory-' + scope.user_id + '.json';
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      memoryStatus.textContent = payload.memories.length + ' souvenir(s) exporté(s). Les données sensibles sont exclues.';
    } catch (error) {
      memoryStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      memoryExportButton.disabled = false;
    }
  }

  async function deleteAllUserMemories(projectOnly) {
    const scope = getMemoryScope();
    if (!scope.user_id || !isValidScopeId(scope.user_id) || !isValidScopeId(scope.project_id)) {
      memoryStatus.textContent = 'Renseignez des identifiants mémoire valides.';
      return;
    }
    if (projectOnly && !scope.project_id) {
      memoryStatus.textContent = 'Renseignez un identifiant de projet pour effacer ce projet.';
      return;
    }
    const target = projectOnly
      ? 'le projet "' + scope.project_id + '" du profil "' + scope.user_id + '"'
      : 'tout le profil "' + scope.user_id + '", tous projets confondus';
    if (!window.confirm('Supprimer définitivement ' + target + ' ? Cette action est irréversible.')) return;
    const button = projectOnly ? memoryDeleteProjectButton : memoryDeleteAllButton;
    button.disabled = true;
    try {
      const params = new URLSearchParams({
        user_id: scope.user_id,
        confirm: 'true',
        scope: projectOnly ? 'project' : 'profile'
      });
      if (projectOnly) params.set('project_id', scope.project_id);
      const response = await fetch('/v1/memories?' + params.toString(), {method: 'DELETE'});
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Impossible de supprimer les souvenirs.');
      await refreshUserMemories();
      memoryStatus.textContent = payload.deleted_count + ' souvenir(s) supprimé(s).';
    } catch (error) {
      memoryStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      button.disabled = projectOnly && !getMemoryScope().project_id;
    }
  }

  async function forgetUserMemory(memory) {
    if (!window.confirm('Oublier ce souvenir ?\n\n' + memory.content)) return;
    const query = memoryScopeQuery();
    try {
      const response = await fetch('/v1/memories/' + encodeURIComponent(memory.id) + (query ? '?' + query : ''), {
        method: 'DELETE'
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Impossible d’oublier ce souvenir.');
      memoryStatus.textContent = 'Souvenir oublié.';
      await refreshUserMemories();
    } catch (error) {
      memoryStatus.textContent = error instanceof Error ? error.message : String(error);
    }
  }

  loadMemoryScope();
  memoryDeleteProjectButton.disabled = !projectIdInput.value.trim();
  [userIdInput, projectIdInput].forEach(control => control.addEventListener('change', saveMemoryScope));
  memorySaveButton.addEventListener('click', saveUserMemory);
  memoryExportButton.addEventListener('click', exportUserMemories);
  memoryDeleteProjectButton.addEventListener('click', () => deleteAllUserMemories(true));
  memoryDeleteAllButton.addEventListener('click', () => deleteAllUserMemories(false));

  async function refreshOrganization() {
    organizationLoadButton.disabled = true;
    try {
      const response = await fetch('/v1/organization', {headers: {Accept: 'application/json'}});
      const payload = await response.json();
      if (!response.ok || !Array.isArray(payload.poles)) {
        throw new Error(payload.error || 'Configuration de l’organisation indisponible.');
      }
      organizationJson.value = JSON.stringify(payload, null, 2);
      organizationStatus.textContent = payload.poles.length + ' pôle(s) chargé(s).';
    } catch (error) {
      organizationStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      organizationLoadButton.disabled = false;
    }
  }

  async function saveOrganization() {
    let document;
    try {
      document = JSON.parse(organizationJson.value);
    } catch (_) {
      organizationStatus.textContent = 'JSON invalide : vérifiez la syntaxe avant l’enregistrement.';
      return;
    }
    if (!document || typeof document !== 'object' || Array.isArray(document) || !Array.isArray(document.poles)) {
      organizationStatus.textContent = 'La configuration doit contenir une liste "poles".';
      return;
    }
    organizationSaveButton.disabled = true;
    try {
      const response = await fetch('/v1/organization', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({poles: document.poles})
      });
      const payload = await response.json();
      if (!response.ok || !Array.isArray(payload.poles)) {
        throw new Error(payload.error || 'Impossible d’enregistrer l’organisation.');
      }
      organizationJson.value = JSON.stringify(payload, null, 2);
      organizationStatus.textContent = 'Organisation enregistrée. Les changements seront chargés aux prochaines requêtes.';
    } catch (error) {
      organizationStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      organizationSaveButton.disabled = false;
    }
  }

  organizationLoadButton.addEventListener('click', refreshOrganization);
  organizationSaveButton.addEventListener('click', saveOrganization);
  refreshOrganization();

  function renderMissionList(missions) {
    missionList.replaceChildren();
    if (!missions.length) {
      missionList.textContent = 'Aucune mission enregistrée.';
      return;
    }
    missions.forEach(mission => {
      const item = document.createElement('section');
      item.className = 'mission-item';
      const heading = document.createElement('strong');
      heading.textContent = mission.goal + ' · ' + mission.status;
      item.appendChild(heading);
      const meta = document.createElement('p');
      meta.className = 'hint';
      meta.textContent = 'ID : ' + mission.id + ' · Mise à jour : ' + mission.updated_at;
      item.appendChild(meta);
      const steps = document.createElement('ul');
      mission.steps.forEach(step => {
        const entry = document.createElement('li');
        entry.textContent = step.objective + ' — ' + step.status;
        steps.appendChild(entry);
      });
      item.appendChild(steps);
      if (mission.status === 'pending') {
        const actions = document.createElement('div');
        actions.className = 'memory-actions';
        if (mission.can_resume === true) {
          const resume = document.createElement('button');
          resume.type = 'button';
          resume.textContent = 'Reprendre la mission';
          resume.addEventListener('click', async () => {
            if (!window.confirm('Reprendre les étapes sûres de cette mission ? Les appels au modèle peuvent entraîner une nouvelle consommation ou facturation.')) return;
            resume.disabled = true;
            try {
              const response = await fetch('/v1/missions/' + encodeURIComponent(mission.id) + '/resume', {method: 'POST'});
              const payload = await response.json();
              if (!response.ok) throw new Error(payload.error || 'Reprise impossible.');
              missionStatus.textContent = 'Mission reprise : ' + (payload.mission?.status || 'état mis à jour') + '.';
              await refreshMissions();
            } catch (error) {
              missionStatus.textContent = error instanceof Error ? error.message : String(error);
              resume.disabled = false;
            }
          });
          actions.appendChild(resume);
        }
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.textContent = 'Annuler la mission';
        cancel.addEventListener('click', async () => {
          if (!window.confirm('Annuler cette mission en attente ?')) return;
          cancel.disabled = true;
          try {
            const response = await fetch('/v1/missions/' + encodeURIComponent(mission.id) + '/cancel', {method: 'POST'});
            const payload = await response.json();
            if (!response.ok) throw new Error(payload.error || 'Annulation impossible.');
            await refreshMissions();
          } catch (error) {
            missionStatus.textContent = error instanceof Error ? error.message : String(error);
            cancel.disabled = false;
          }
        });
        actions.appendChild(cancel);
        item.appendChild(actions);
      }
      missionList.appendChild(item);
    });
  }

  async function refreshMissions() {
    missionRefreshButton.disabled = true;
    try {
      const response = await fetch('/v1/missions?limit=50', {headers: {Accept: 'application/json'}});
      const payload = await response.json();
      if (!response.ok || !Array.isArray(payload.missions)) {
        throw new Error(payload.error || 'Historique des missions indisponible.');
      }
      renderMissionList(payload.missions);
      missionStatus.textContent = payload.count + ' mission(s) enregistrée(s).';
    } catch (error) {
      missionList.replaceChildren();
      missionStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      missionRefreshButton.disabled = false;
    }
  }

  missionRefreshButton.addEventListener('click', refreshMissions);
  refreshMissions();

  async function loadAvailableModels() {
    try {
      const response = await fetch('/v1/models', {headers: {Accept: 'application/json'}});
      const payload = await response.json();
      if (!response.ok || !Array.isArray(payload.models)) throw new Error('Liste de modèles invalide');
      const models = payload.models;
      models.forEach(model => {
        const option = document.createElement('option');
        option.value = model.id;
        option.textContent = model.name + ' (' + model.provider + ')';
        modelSelect.appendChild(option);
      });
      const saved = localStorage.getItem(modelStorageKey) || '';
      const available = models.some(model => model.id === saved);
      modelSelect.value = available ? saved : '';
      modelStatus.textContent = models.length
        ? models.length + ' modèle(s) de génération déclarés.'
        : 'Aucun modèle déclaré : Valko utilisera le modèle configuré par défaut.';
      if (saved && !available) {
        localStorage.removeItem(modelStorageKey);
        status.textContent = 'Le modèle précédemment choisi n’est plus disponible ; retour à la sélection automatique.';
      }
    } catch (_) {
      modelStatus.textContent = 'Liste des modèles indisponible. La sélection automatique reste disponible.';
    }
  }

  modelSelect.addEventListener('change', saveModelSelection);
  loadAvailableModels();

  async function loadAvailableAgents() {
    try {
      const response = await fetch('/v1/agents', {headers: {Accept: 'application/json'}});
      const payload = await response.json();
      if (!response.ok || !Array.isArray(payload.agents)) throw new Error('Liste d’agents invalide');
      const agents = payload.agents;
      agentSelect.replaceChildren();
      const defaultOption = document.createElement('option');
      defaultOption.value = '';
      defaultOption.textContent = 'Automatique (Valko Assistant)';
      agentSelect.appendChild(defaultOption);
      agents.forEach(agent => {
        if (!agent || typeof agent.id !== 'string' || typeof agent.name !== 'string') return;
        const option = document.createElement('option');
        option.value = agent.id;
        option.textContent = agent.name + (agent.role ? ' — ' + agent.role : '');
        agentSelect.appendChild(option);
      });
      const saved = localStorage.getItem(agentStorageKey) || '';
      const available = agents.some(agent => agent && agent.id === saved);
      agentSelect.value = available ? saved : '';
      agentStatus.textContent = agents.length
        ? agents.length + ' agent(s) personnalisé(s) disponibles.'
        : 'Aucun agent personnalisé : Valko conserve son comportement par défaut.';
      if (saved && !available) {
        localStorage.removeItem(agentStorageKey);
        status.textContent = 'L’agent précédemment choisi n’est plus disponible ; retour à Valko Assistant.';
      }
    } catch (_) {
      agentStatus.textContent = 'Liste des agents indisponible. Valko Assistant reste disponible.';
    }
  }

  function renderEditableAgentProfiles() {
    agentProfilePicker.replaceChildren();
    const newOption = document.createElement('option');
    newOption.value = '';
    newOption.textContent = 'Nouvel agent…';
    agentProfilePicker.appendChild(newOption);
    editableAgentProfiles.forEach(profile => {
      const option = document.createElement('option');
      option.value = profile.id;
      option.textContent = profile.name + (profile.enabled === false ? ' (désactivé)' : '');
      agentProfilePicker.appendChild(option);
    });
    if (editingAgentId) agentProfilePicker.value = editingAgentId;
  }

  function clearAgentProfileForm() {
    editingAgentId = null;
    agentProfilePicker.value = '';
    agentProfileId.value = '';
    agentProfileId.disabled = false;
    agentProfileName.value = '';
    agentProfileRole.value = 'general assistant';
    agentProfileDescription.value = '';
    agentProfileCapabilities.value = '';
    agentProfileModel.value = '';
    agentProfileEnabled.checked = true;
    agentProfileDeleteButton.disabled = true;
  }

  function selectEditableAgentProfile(profileId) {
    const profile = editableAgentProfiles.find(item => item.id === profileId);
    if (!profile) {
      clearAgentProfileForm();
      return;
    }
    editingAgentId = profile.id;
    agentProfileId.value = profile.id;
    agentProfileId.disabled = true;
    agentProfileName.value = profile.name || '';
    agentProfileRole.value = profile.role || 'general assistant';
    agentProfileDescription.value = profile.description || '';
    agentProfileCapabilities.value = Array.isArray(profile.capabilities) ? profile.capabilities.join(', ') : '';
    agentProfileModel.value = profile.model || '';
    agentProfileEnabled.checked = profile.enabled !== false;
    agentProfileDeleteButton.disabled = false;
  }

  async function loadEditableAgentProfiles() {
    try {
      const response = await fetch('/v1/agents/manage', {headers: {Accept: 'application/json'}});
      const payload = await response.json();
      if (!response.ok || !Array.isArray(payload.agents)) {
        throw new Error(payload.error || 'Gestion des agents indisponible.');
      }
      editableAgentProfiles = payload.agents;
      renderEditableAgentProfiles();
      clearAgentProfileForm();
      agentManagementStatus.textContent = editableAgentProfiles.length
        ? editableAgentProfiles.length + ' profil(s) enregistré(s). Les capacités restent déclaratives et ne donnent aucun droit.'
        : 'Aucun profil personnalisé. Crée un agent pour l’ajouter au sélecteur.';
    } catch (_) {
      agentManagementStatus.textContent = 'Gestion désactivée : démarre Valko sur une adresse loopback et vérifie le registre local.';
      [agentProfilePicker, agentProfileId, agentProfileName, agentProfileRole, agentProfileDescription,
        agentProfileCapabilities, agentProfileModel, agentProfileEnabled, agentProfileNewButton,
        agentProfileSaveButton, agentProfileDeleteButton].forEach(control => { control.disabled = true; });
    }
  }

  async function persistEditableAgentProfiles(nextProfiles, successMessage) {
    agentProfileSaveButton.disabled = true;
    agentProfileDeleteButton.disabled = true;
    try {
      const response = await fetch('/v1/agents/manage', {
        method: 'PUT',
        headers: {'Content-Type': 'application/json', Accept: 'application/json'},
        body: JSON.stringify({agents: nextProfiles})
      });
      const payload = await response.json();
      if (!response.ok || !Array.isArray(payload.agents)) {
        throw new Error(payload.error || 'Impossible d’enregistrer les profils.');
      }
      editableAgentProfiles = payload.agents;
      renderEditableAgentProfiles();
      clearAgentProfileForm();
      agentManagementStatus.textContent = successMessage;
      await loadAvailableAgents();
    } catch (error) {
      agentManagementStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      agentProfileSaveButton.disabled = false;
      agentProfileDeleteButton.disabled = !editingAgentId;
    }
  }

  async function saveEditableAgentProfile() {
    const id = agentProfileId.value.trim();
    const name = agentProfileName.value.trim();
    if (!id || !name) {
      agentManagementStatus.textContent = 'L’identifiant et le nom sont obligatoires.';
      return;
    }
    const capabilities = agentProfileCapabilities.value
      .split(',')
      .map(value => value.trim())
      .filter(Boolean);
    const profile = {
      id,
      name,
      role: agentProfileRole.value.trim() || 'general assistant',
      description: agentProfileDescription.value,
      capabilities,
      model: agentProfileModel.value.trim(),
      enabled: agentProfileEnabled.checked
    };
    const nextProfiles = editableAgentProfiles.slice();
    if (editingAgentId) {
      const index = nextProfiles.findIndex(item => item.id === editingAgentId);
      if (index < 0) {
        agentManagementStatus.textContent = 'Ce profil n’existe plus. Recharge la liste avant de continuer.';
        return;
      }
      nextProfiles[index] = profile;
    } else {
      if (nextProfiles.some(item => item.id === id)) {
        agentManagementStatus.textContent = 'Cet identifiant existe déjà.';
        return;
      }
      nextProfiles.push(profile);
    }
    await persistEditableAgentProfiles(nextProfiles, 'Profil enregistré. Les capacités déclarées ne modifient pas les permissions.');
  }

  async function deleteEditableAgentProfile() {
    if (!editingAgentId) return;
    const profile = editableAgentProfiles.find(item => item.id === editingAgentId);
    if (!profile || !window.confirm('Supprimer le profil « ' + profile.name + ' » ? Cette action ne supprime pas les sessions ni les souvenirs.')) return;
    const nextProfiles = editableAgentProfiles.filter(item => item.id !== editingAgentId);
    await persistEditableAgentProfiles(nextProfiles, 'Profil supprimé. Les sessions et souvenirs sont conservés.');
  }

  agentProfilePicker.addEventListener('change', () => selectEditableAgentProfile(agentProfilePicker.value));
  agentProfileNewButton.addEventListener('click', clearAgentProfileForm);
  agentProfileSaveButton.addEventListener('click', saveEditableAgentProfile);
  agentProfileDeleteButton.addEventListener('click', deleteEditableAgentProfile);

  function saveAgentSelection() {
    localStorage.setItem(agentStorageKey, agentSelect.value);
    status.textContent = agentSelect.value
      ? 'Agent personnalisé sélectionné sur cet appareil.'
      : 'Valko Assistant sélectionné.';
  }

  agentSelect.addEventListener('change', saveAgentSelection);
  loadAvailableAgents();
  loadEditableAgentProfiles();

  preferences = loadPreferences();
  languageSelect.value = preferences.language;
  toneSelect.value = preferences.tone;
  detailSelect.value = preferences.detail;

  function stopSpeechPlayback() {
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    if (localSpeechAudio) {
      localSpeechAudio.pause();
      localSpeechAudio.currentTime = 0;
      localSpeechAudio = null;
    }
    if (localSpeechAudioUrl) {
      URL.revokeObjectURL(localSpeechAudioUrl);
      localSpeechAudioUrl = null;
    }
  }

  async function speakResponse(text) {
    if (!speakResponses) return;
    if (localVoiceEnabled) {
      if (!localVoiceStatus.synthesis_available) {
        status.textContent = 'Voix locale indisponible : configurez Piper et un modèle local.';
        return;
      }
      try {
        stopSpeechPlayback();
        const response = await fetch('/v1/voice/synthesize', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({text: String(text || '').slice(0, 4000)})
        });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        localSpeechAudio = audio;
        localSpeechAudioUrl = url;
        audio.onended = () => {
          URL.revokeObjectURL(url);
          if (localSpeechAudio === audio) {
            localSpeechAudio = null;
            localSpeechAudioUrl = null;
          }
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          if (localSpeechAudio === audio) {
            localSpeechAudio = null;
            localSpeechAudioUrl = null;
          }
          status.textContent = 'Lecture locale impossible ; vérifiez le moteur Piper.';
        };
        await audio.play();
      } catch (_) {
        stopSpeechPlayback();
        status.textContent = 'Voix locale indisponible ; vérifiez Piper et son modèle local.';
      }
      return;
    }
    if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) return;
    stopSpeechPlayback();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = preferences.language === 'en' ? 'en-US' : 'fr-FR';
    window.speechSynthesis.speak(utterance);
  }

  function newId() {
    if (globalThis.crypto && typeof globalThis.crypto.randomUUID === 'function') {
      return globalThis.crypto.randomUUID();
    }
    return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
  }

  function getSessionId() {
    const existing = localStorage.getItem(storageKey);
    const value = existing || newId();
    localStorage.setItem(storageKey, value);
    return value;
  }

  let sessionId = getSessionId();

  function addMessage(text, kind) {
    if (!text) return;
    empty.hidden = true;
    const node = document.createElement('div');
    node.className = 'message ' + kind;
    node.textContent = text;
    conversation.appendChild(node);
    node.scrollIntoView({block: 'nearest'});
  }

  function resetConversation() {
    conversation.querySelectorAll('.message').forEach(node => node.remove());
    empty.hidden = false;
    status.textContent = 'Conversation sélectionnée.';
  }

  function renderSessions(items) {
    sessionList.replaceChildren();
    if (!items.length) {
      const note = document.createElement('p');
      note.className = 'muted';
      note.id = 'sessions-empty';
      note.textContent = 'Aucune conversation enregistrée.';
      sessionList.appendChild(note);
      return;
    }
    for (const item of items) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'session-item' + (item.session_id === sessionId ? ' active' : '');
      button.textContent = item.title || 'Conversation sans titre';
      button.title = item.title || item.session_id;
      button.addEventListener('click', async () => {
        sessionId = item.session_id;
        localStorage.setItem(storageKey, sessionId);
        resetConversation();
        renderSessions(items);
        await restoreSession();
      });
      sessionList.appendChild(button);
    }
  }

  async function refreshSessions() {
    try {
      const result = await fetch('/v1/sessions');
      if (!result.ok) throw new Error('HTTP ' + result.status);
      const data = await result.json();
      renderSessions(Array.isArray(data.sessions) ? data.sessions : []);
    } catch (_) {
      sessionList.replaceChildren();
      const note = document.createElement('p');
      note.className = 'muted';
      note.textContent = 'Historique temporairement indisponible.';
      sessionList.appendChild(note);
    }
  }

  async function restoreSession() {
    try {
      const result = await fetch('/v1/sessions/' + encodeURIComponent(sessionId) + '/messages');
      if (!result.ok) throw new Error('HTTP ' + result.status);
      const data = await result.json();
      for (const item of (data.messages || [])) {
        if (typeof item.user === 'string') {
          addMessage(item.user, 'user');
          if (item.assistant) addMessage(item.assistant, 'assistant');
          continue;
        }
        const content = String(item.content || '');
        const parts = content.split('\nJARVIS: ');
        if (parts.length >= 2) {
          addMessage(parts[0].replace(/^Utilisateur: /, ''), 'user');
          addMessage(parts.slice(1).join('\nJARVIS: '), 'assistant');
        } else if (content) {
          addMessage(content, 'assistant');
        }
      }
      if ((data.messages || []).length) status.textContent = 'Conversation restaurée.';
    } catch (_) {
      status.textContent = 'Historique indisponible ; vous pouvez continuer à discuter.';
    }
  }

  async function refreshRuntimeStatus() {
    try {
      const result = await fetch('/ready');
      const data = await result.json();
      runtimeStatus.textContent = data.status === 'ready' ? '● Runtime prêt' : '○ Runtime indisponible';
      runtimeStatus.style.color = data.status === 'ready' ? '#86efac' : '#fca5a5';
    } catch (_) {
      runtimeStatus.textContent = '○ API inaccessible';
      runtimeStatus.style.color = '#fca5a5';
    }
  }

  async function refreshLocalVoiceStatus() {
    try {
      const response = await fetch('/v1/voice/status', {headers: {Accept: 'application/json'}});
      if (!response.ok) throw new Error('HTTP ' + response.status);
      localVoiceStatus = await response.json();
    } catch (_) {
      localVoiceStatus = {transcription_available: false, synthesis_available: false};
    }
    localDictationToggle.disabled = !localVoiceStatus.transcription_available;
    localDictationToggle.title = localVoiceStatus.transcription_available
      ? 'Transcrire localement avec Whisper.cpp ; le microphone reste sur cet appareil.'
      : 'Dictée locale indisponible : configurez JARVIS_WHISPER_CPP et JARVIS_WHISPER_MODEL.';
    const browserVoiceAvailable = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
    voiceToggle.disabled = !browserVoiceAvailable && !localVoiceStatus.synthesis_available;
    voiceToggle.title = browserVoiceAvailable || localVoiceStatus.synthesis_available
      ? 'Lire les prochaines réponses à voix haute.'
      : 'Aucun moteur de synthèse vocale disponible.';
    localVoiceToggle.disabled = false;
    localVoiceToggle.title = localVoiceStatus.synthesis_available
      ? 'Utiliser Piper installé localement pour lire les réponses.'
      : 'Voix locale indisponible : configurez JARVIS_PIPER_EXECUTABLE et JARVIS_PIPER_MODEL. Vous pouvez désactiver une préférence locale déjà enregistrée.';
    localVoiceToggle.textContent = localVoiceEnabled
      ? (localVoiceStatus.synthesis_available ? 'Voix locale : activée' : 'Voix locale : activée (indisponible)')
      : 'Voix locale : désactivée';
    localVoiceToggle.setAttribute('aria-pressed', String(localVoiceEnabled));
  }

  function resampleAudio(samples, sourceRate, targetRate) {
    if (sourceRate === targetRate) return samples;
    const outputLength = Math.max(1, Math.round(samples.length * targetRate / sourceRate));
    const output = new Float32Array(outputLength);
    const ratio = sourceRate / targetRate;
    for (let index = 0; index < outputLength; index += 1) {
      const position = index * ratio;
      const left = Math.min(Math.floor(position), samples.length - 1);
      const right = Math.min(left + 1, samples.length - 1);
      const fraction = position - left;
      output[index] = samples[left] * (1 - fraction) + samples[right] * fraction;
    }
    return output;
  }

  function encodeWav(samples, sampleRate) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    const writeText = (offset, value) => {
      for (let index = 0; index < value.length; index += 1) {
        view.setUint8(offset + index, value.charCodeAt(index));
      }
    };
    writeText(0, 'RIFF');
    view.setUint32(4, 36 + samples.length * 2, true);
    writeText(8, 'WAVE');
    writeText(12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeText(36, 'data');
    view.setUint32(40, samples.length * 2, true);
    for (let index = 0; index < samples.length; index += 1) {
      const value = Math.max(-1, Math.min(1, samples[index]));
      view.setInt16(44 + index * 2, value < 0 ? value * 0x8000 : value * 0x7fff, true);
    }
    return new Blob([buffer], {type: 'audio/wav'});
  }

  async function startLocalRecording() {
    if (!localVoiceStatus.transcription_available) {
      status.textContent = 'Dictée locale indisponible : configurez Whisper.cpp et son modèle.';
      return;
    }
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!navigator.mediaDevices?.getUserMedia || !AudioContextClass) {
      status.textContent = 'Ce navigateur ne permet pas la capture audio locale requise.';
      return;
    }
    let acquiredStream = null;
    let acquiredContext = null;
    try {
      if (listening && recognition) recognition.stop();
      acquiredStream = await navigator.mediaDevices.getUserMedia({
        audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}
      });
      const stream = acquiredStream;
      acquiredContext = new AudioContextClass();
      const context = acquiredContext;
      const source = context.createMediaStreamSource(stream);
      const processor = context.createScriptProcessor(4096, 1, 1);
      const silentGain = context.createGain();
      silentGain.gain.value = 0;
      const chunks = [];
      processor.onaudioprocess = event => {
        if (localRecording) chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
      };
      source.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(context.destination);
      localRecording = {stream, context, sampleRate: context.sampleRate, source, processor, silentGain, chunks, timer: null};
      localRecording.timer = window.setTimeout(() => {
        if (localRecording) {
          status.textContent = 'Limite de 60 secondes atteinte ; transcription locale en cours.';
          stopLocalRecording();
        }
      }, 60000);
      localDictationToggle.textContent = 'Arrêter dictée locale';
      localDictationToggle.setAttribute('aria-pressed', 'true');
      status.textContent = 'Enregistrement local actif. L’audio sera envoyé uniquement à l’API locale.';
    } catch (_) {
      if (acquiredStream) acquiredStream.getTracks().forEach(track => track.stop());
      if (acquiredContext && acquiredContext.state !== 'closed') {
        try { await acquiredContext.close(); } catch (_) {}
      }
      status.textContent = 'Impossible d’accéder au microphone. Vérifiez l’autorisation du navigateur.';
    }
  }

  async function stopLocalRecording() {
    if (!localRecording) return;
    const recording = localRecording;
    localRecording = null;
    window.clearTimeout(recording.timer);
    recording.processor.onaudioprocess = null;
    try { recording.source.disconnect(); } catch (_) {}
    try { recording.processor.disconnect(); } catch (_) {}
    try { recording.silentGain.disconnect(); } catch (_) {}
    recording.stream.getTracks().forEach(track => track.stop());
    try { await recording.context.close(); } catch (_) {}
    localDictationToggle.textContent = 'Dictée locale';
    localDictationToggle.setAttribute('aria-pressed', 'false');

    const totalLength = recording.chunks.reduce((total, chunk) => total + chunk.length, 0);
    if (!totalLength) {
      status.textContent = 'Aucun son capturé. Réessayez ou saisissez le texte manuellement.';
      return;
    }
    const combined = new Float32Array(totalLength);
    let offset = 0;
    for (const chunk of recording.chunks) {
      combined.set(chunk, offset);
      offset += chunk.length;
    }
    const samples = resampleAudio(combined, recording.sampleRate, 16000);
    const wav = encodeWav(samples, 16000);
    if (wav.size > 12 * 1024 * 1024) {
      status.textContent = 'Audio trop volumineux ; réduisez la durée de la dictée.';
      return;
    }
    status.textContent = 'Transcription locale en cours…';
    try {
      const response = await fetch('/v1/voice/transcribe', {
        method: 'POST',
        headers: {'Content-Type': 'audio/wav'},
        body: wav
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || ('HTTP ' + response.status));
      const transcript = String(result.text || '').trim();
      if (!transcript) throw new Error('Aucun texte reconnu.');
      const prefix = message.value.trim();
      message.value = prefix ? prefix + ' ' + transcript : transcript;
      message.focus();
      status.textContent = 'Dictée locale ajoutée. Vérifiez le texte avant envoi.';
    } catch (error) {
      status.textContent = error instanceof Error
        ? 'Dictée locale impossible : ' + error.message
        : 'Dictée locale impossible ; vérifiez le moteur Whisper.cpp.';
    }
  }

  localDictationToggle.addEventListener('click', () => {
    if (localRecording) stopLocalRecording();
    else startLocalRecording();
  });

  localVoiceToggle.textContent = localVoiceEnabled
    ? 'Voix locale : activée'
    : 'Voix locale : désactivée';
  localVoiceToggle.setAttribute('aria-pressed', String(localVoiceEnabled));
  localVoiceToggle.addEventListener('click', () => {
    if (!localVoiceEnabled && !localVoiceStatus.synthesis_available) {
      status.textContent = 'Voix locale indisponible : configurez Piper et son modèle local.';
      return;
    }
    localVoiceEnabled = !localVoiceEnabled;
    localStorage.setItem(localVoiceStorageKey, String(localVoiceEnabled));
    localVoiceToggle.textContent = localVoiceEnabled ? 'Voix locale : activée' : 'Voix locale : désactivée';
    localVoiceToggle.setAttribute('aria-pressed', String(localVoiceEnabled));
    stopSpeechPlayback();
    if (localVoiceEnabled) {
      status.textContent = localVoiceStatus.synthesis_available
        ? 'Voix locale activée : les réponses utilisent Piper local.'
        : 'Voix locale sélectionnée mais indisponible : configurez Piper et son modèle.';
    }
  });
  refreshLocalVoiceStatus();

  if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) {
    voiceToggle.disabled = true;
    voiceToggle.title = 'La synthèse vocale du navigateur n’est pas disponible.';
  }
  voiceToggle.textContent = speakResponses ? 'Voix : activée' : 'Voix : désactivée';
  voiceToggle.setAttribute('aria-pressed', String(speakResponses));
  voiceToggle.addEventListener('click', () => {
    speakResponses = !speakResponses;
    localStorage.setItem(voiceStorageKey, String(speakResponses));
    voiceToggle.textContent = speakResponses ? 'Voix : activée' : 'Voix : désactivée';
    voiceToggle.setAttribute('aria-pressed', String(speakResponses));
    if (!speakResponses) stopSpeechPlayback();
  });

  [languageSelect, toneSelect, detailSelect].forEach(control => {
    control.addEventListener('change', savePreferences);
  });

  const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognitionAPI) {
    dictationToggle.disabled = true;
    dictationToggle.title = 'La dictée vocale n’est pas prise en charge par ce navigateur.';
  } else {
    try {
      recognition = new SpeechRecognitionAPI();
    } catch (_) {
      recognition = null;
    }
    if (!recognition) {
      dictationToggle.disabled = true;
      dictationToggle.title = 'La dictée vocale ne peut pas être initialisée dans ce navigateur.';
    } else {
      recognition.continuous = false;
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      recognition.onstart = () => {
        listening = true;
        dictationToggle.textContent = 'Arrêter';
        dictationToggle.setAttribute('aria-pressed', 'true');
        status.textContent = 'Dictée active. Le navigateur peut utiliser son service vocal externe.';
      };
      recognition.onresult = event => {
        const transcript = event.results?.[0]?.[0]?.transcript;
        if (typeof transcript === 'string' && transcript.trim()) {
          const prefix = message.value.trim();
          message.value = prefix ? prefix + ' ' + transcript.trim() : transcript.trim();
          message.focus();
          status.textContent = 'Dictée ajoutée au message. Vérifiez le texte avant envoi.';
        }
      };
      recognition.onerror = event => {
        const error = event.error || 'unknown';
        status.textContent = error === 'not-allowed' || error === 'service-not-allowed'
          ? 'Dictée refusée : autorisez le microphone dans le navigateur si vous souhaitez l’utiliser.'
          : 'Dictée indisponible (' + error + '). Vous pouvez saisir le texte manuellement.';
      };
      recognition.onend = () => {
        listening = false;
        dictationToggle.textContent = 'Dicter';
        dictationToggle.setAttribute('aria-pressed', 'false');
      };
      dictationToggle.addEventListener('click', () => {
        if (listening) {
          recognition.stop();
          return;
        }
        recognition.lang = preferences.language === 'en' ? 'en-US' : 'fr-FR';
        try {
          recognition.start();
        } catch (_) {
          status.textContent = 'Impossible de démarrer la dictée. Réessayez ou saisissez le texte manuellement.';
        }
      });
    }
  }

  newSession.addEventListener('click', () => {
    sessionId = newId();
    localStorage.setItem(storageKey, sessionId);
    resetConversation();
    refreshSessions();
    message.focus();
  });

  message.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const text = message.value.trim();
    if (!text || send.disabled) return;
    const memoryScope = getMemoryScope();
    if (!isValidScopeId(memoryScope.user_id) || !isValidScopeId(memoryScope.project_id)) {
      status.textContent = 'Identifiants mémoire invalides : corrigez-les dans Personnalisation.';
      return;
    }
    localStorage.setItem(memoryScopeStorageKey, JSON.stringify(memoryScope));

    addMessage(text, 'user');
    message.value = '';
    send.disabled = true;
    status.textContent = 'Valko traite la demande…';

    try {
      const result = await fetch('/v1/requests', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        // Do not force multi-step planning for every chat turn. When omitted,
        // the decision core retains control over whether planning is necessary.
        body: JSON.stringify({message: text, session_id: sessionId, preferences: getPreferences(), model_selection_id: modelSelect.value || null, agent_id: agentSelect.value || null, user_id: memoryScope.user_id || null, project_id: memoryScope.project_id || null})
      });
      const data = await result.json();
      if (!result.ok || !data.success) {
        throw new Error(data.error || ('La requête a échoué (HTTP ' + result.status + ').'));
      }
      const answer = data.payload?.response ?? '';
      addMessage(answer, 'assistant');
      speakResponse(answer);
      status.textContent = 'Réponse reçue.';
      await refreshSessions();
    } catch (error) {
      addMessage(error instanceof Error ? error.message : String(error), 'error');
      status.textContent = 'Erreur pendant le traitement.';
    } finally {
      send.disabled = false;
      message.focus();
    }
  });

  refreshSessions();
  restoreSession();
  refreshRuntimeStatus();
  refreshUserMemories();
})();
</script>
</body>
</html>
'''


_STATIC_ASSETS = {
    "css/app.css": "text/css; charset=utf-8",
    "fonts/chakra-petch-600.woff2": "font/woff2",
    "js/network.js": "text/javascript; charset=utf-8",
    "img/valko.svg": "image/svg+xml",
    "js/api.js": "text/javascript; charset=utf-8",
    "js/app.js": "text/javascript; charset=utf-8",
    "js/charts.js": "text/javascript; charset=utf-8",
    "js/aura.js": "text/javascript; charset=utf-8",
    "js/scene.js": "text/javascript; charset=utf-8",
    "js/speech.js": "text/javascript; charset=utf-8",
    "js/markdown.js": "text/javascript; charset=utf-8",
    "js/notifications.js": "text/javascript; charset=utf-8",
    "js/overview.js": "text/javascript; charset=utf-8",
    "js/theme.js": "text/javascript; charset=utf-8",
    "js/ui.js": "text/javascript; charset=utf-8",
    "js/views/body.js": "text/javascript; charset=utf-8",
    "js/views/home.js": "text/javascript; charset=utf-8",
    "js/views/memory.js": "text/javascript; charset=utf-8",
    "js/views/missions.js": "text/javascript; charset=utf-8",
    "js/views/tasks.js": "text/javascript; charset=utf-8",
    "js/views/organization.js": "text/javascript; charset=utf-8",
    "js/views/resources.js": "text/javascript; charset=utf-8",
    "js/views/security.js": "text/javascript; charset=utf-8",
    "js/desktop.js": "text/javascript; charset=utf-8",
    "js/plans.js": "text/javascript; charset=utf-8",
    "js/views/skills.js": "text/javascript; charset=utf-8",
    "js/views/settings.js": "text/javascript; charset=utf-8",
}


def render() -> str:
    """Return the packaged modular browser UI, with the previous UI as fallback."""
    return content_bytes().decode("utf-8")


@lru_cache(maxsize=None)
def content_bytes() -> bytes:
    """Return the packaged UI document encoded for HTTP transport."""
    try:
        return files(__package__).joinpath("frontend", "index.html").read_bytes()
    except (FileNotFoundError, ModuleNotFoundError, OSError):
        return _HTML.encode("utf-8")


def legacy_content_bytes() -> bytes:
    """Return the previous self-contained UI for a temporary compatibility route."""
    return _HTML.encode("utf-8")


@lru_cache(maxsize=None)
def static_asset(asset_path: str) -> tuple[str, bytes]:
    """Read one allow-listed packaged frontend asset; never resolve arbitrary paths."""
    content_type = _STATIC_ASSETS.get(asset_path)
    if content_type is None:
        raise FileNotFoundError(asset_path)
    data = files(__package__).joinpath("frontend", *asset_path.split("/")).read_bytes()
    return content_type, data


def preload() -> None:
    """Keep the whole UI in memory, so updating the files never mixes two versions."""
    content_bytes()
    for asset_path in _STATIC_ASSETS:
        static_asset(asset_path)


__all__ = [
    "CONTENT_TYPE", "INTERFACE_ID", "content_bytes", "legacy_content_bytes",
    "preload", "render", "static_asset",
]
