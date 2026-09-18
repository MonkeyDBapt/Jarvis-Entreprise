"""Browser user interface for JARVIS Enterprise."""

from __future__ import annotations

INTERFACE_ID = "ui"
CONTENT_TYPE = "text/html; charset=utf-8"

_HTML = r'''<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0b1020">
  <title>JARVIS Enterprise</title>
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
    main { width: min(980px, calc(100% - 24px)); margin: 0 auto; min-height: 100vh; display: flex; flex-direction: column; }
    header { padding: 22px 0 14px; display: flex; justify-content: space-between; gap: 16px; align-items: center; }
    h1, h2, p { margin: 0; }
    h1 { font-size: 1.25rem; }
    .muted { color: var(--muted); }
    .session { font-size: .78rem; color: var(--muted); word-break: break-all; text-align: right; }
    .toolbar { display: flex; gap: 8px; }
    button { border: 1px solid var(--border); border-radius: 9px; padding: 9px 13px; background: var(--panel-2); color: var(--text); cursor: pointer; }
    button:hover { border-color: var(--accent); }
    button:disabled { opacity: .55; cursor: wait; }
    #conversation { flex: 1; min-height: 55vh; padding: 18px 0; display: flex; flex-direction: column; gap: 12px; }
    .empty { margin: auto; text-align: center; color: var(--muted); }
    .message { max-width: 86%; padding: 12px 14px; border: 1px solid var(--border); border-radius: 14px; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.5; }
    .user { align-self: flex-end; background: var(--panel-2); }
    .assistant { align-self: flex-start; background: var(--panel); }
    .error { align-self: flex-start; color: var(--danger); border-color: #7f1d1d; background: #2a1115; }
    form { position: sticky; bottom: 0; padding: 14px 0 20px; background: linear-gradient(transparent, var(--bg) 18%); }
    textarea { width: 100%; min-height: 92px; max-height: 280px; resize: vertical; padding: 13px 14px; border-radius: 12px; border: 1px solid var(--border); background: var(--panel); color: inherit; font: inherit; }
    textarea:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
    .composer { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-top: 9px; }
    .hint { font-size: .78rem; color: var(--muted); }
    #status { min-height: 1.4em; font-size: .85rem; color: var(--muted); }
    @media (max-width: 640px) {
      header { align-items: flex-start; flex-direction: column; }
      .session { text-align: left; }
      .message { max-width: 94%; }
      .composer { align-items: flex-start; flex-direction: column; }
    }
  </style>
</head>
<body>
<main>
  <header>
    <div>
      <h1>JARVIS Enterprise</h1>
      <p class="muted">Interface utilisateur · Phase 12.5 / Bloc 3</p>
    </div>
    <div>
      <div id="session" class="session"></div>
      <div class="toolbar">
        <button id="new-session" type="button">Nouvelle session</button>
      </div>
    </div>
  </header>

  <section id="conversation" aria-live="polite">
    <div id="empty" class="empty">Écrivez une demande pour commencer.</div>
  </section>

  <form id="request-form">
    <textarea id="message" name="message" placeholder="Écrivez votre demande à JARVIS…" aria-label="Message à JARVIS" required></textarea>
    <div class="composer">
      <div>
        <div id="status">Prêt.</div>
        <div class="hint">Entrée : envoyer · Maj+Entrée : nouvelle ligne</div>
      </div>
      <button id="send" type="submit">Envoyer</button>
    </div>
  </form>
</main>

<script>
(() => {
  const form = document.getElementById('request-form');
  const message = document.getElementById('message');
  const send = document.getElementById('send');
  const status = document.getElementById('status');
  const conversation = document.getElementById('conversation');
  const empty = document.getElementById('empty');
  const sessionLabel = document.getElementById('session');
  const newSession = document.getElementById('new-session');
  const storageKey = 'jarvis-session-id';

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

  function refreshSessionLabel() {
    sessionLabel.textContent = 'Session : ' + sessionId;
  }

  function addMessage(text, kind) {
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
    status.textContent = 'Nouvelle session.';
  }

  async function restoreSession() {
    try {
      const result = await fetch('/v1/sessions/' + encodeURIComponent(sessionId) + '/messages');
      if (!result.ok) return;
      const data = await result.json();
      for (const item of (data.messages || [])) {
        const parts = String(item.content || '').split('\\nJARVIS: ');
        if (parts.length >= 2) {
          addMessage(parts[0].replace(/^Utilisateur: /, ''), 'user');
          addMessage(parts.slice(1).join('\\nJARVIS: '), 'assistant');
        }
      }
      if ((data.messages || []).length) status.textContent = 'Session restaurée.';
    } catch (_) {
      // The conversation remains usable even if restoration is unavailable.
    }
  }

  refreshSessionLabel();
  restoreSession();

  newSession.addEventListener('click', () => {
    sessionId = newId();
    localStorage.setItem(storageKey, sessionId);
    refreshSessionLabel();
    resetConversation();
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

    addMessage(text, 'user');
    message.value = '';
    send.disabled = true;
    status.textContent = 'JARVIS traite la demande…';

    try {
      const result = await fetch('/v1/requests', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({message: text, session_id: sessionId, planning: true})
      });
      const data = await result.json();
      if (!result.ok || !data.success) {
        throw new Error(data.error || 'La requête a échoué.');
      }
      addMessage(data.payload?.response ?? '', 'assistant');
      status.textContent = 'Réponse reçue.';
    } catch (error) {
      addMessage(error instanceof Error ? error.message : String(error), 'error');
      status.textContent = 'Erreur.';
    } finally {
      send.disabled = false;
      message.focus();
    }
  });
})();
</script>
</body>
</html>
'''


def render() -> str:
    """Return the self-contained browser UI document."""
    return _HTML


def content_bytes() -> bytes:
    """Return the UI document encoded for HTTP transport."""
    return _HTML.encode("utf-8")


__all__ = ["CONTENT_TYPE", "INTERFACE_ID", "content_bytes", "render"]
