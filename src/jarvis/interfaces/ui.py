"""Minimal browser user interface for JARVIS Enterprise."""

from __future__ import annotations

INTERFACE_ID = "ui"
CONTENT_TYPE = "text/html; charset=utf-8"

_HTML = r'''<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>JARVIS Enterprise</title>
  <style>
    :root { color-scheme: dark; font-family: system-ui, sans-serif; }
    body { margin: 0; background: #111827; color: #f3f4f6; }
    main { width: min(900px, calc(100% - 32px)); margin: 40px auto; }
    header { margin-bottom: 24px; }
    h1 { margin: 0 0 6px; }
    .muted { color: #9ca3af; }
    textarea { width: 100%; min-height: 150px; box-sizing: border-box; resize: vertical; padding: 14px; border-radius: 10px; border: 1px solid #374151; background: #1f2937; color: inherit; }
    button { margin-top: 12px; padding: 10px 18px; border: 0; border-radius: 8px; cursor: pointer; background: #e5e7eb; color: #111827; font-weight: 600; }
    button:disabled { opacity: .6; cursor: wait; }
    pre { white-space: pre-wrap; word-break: break-word; padding: 16px; border-radius: 10px; background: #1f2937; min-height: 80px; }
    .status { margin-top: 12px; min-height: 1.5em; }
  </style>
</head>
<body>
<main>
  <header>
    <h1>JARVIS Enterprise</h1>
    <div class="muted">Interface utilisateur · Phase 12.5</div>
  </header>
  <form id="request-form">
    <label for="message">Message</label>
    <textarea id="message" name="message" placeholder="Écrivez votre demande à JARVIS…" required></textarea>
    <button id="send" type="submit">Envoyer</button>
  </form>
  <div id="status" class="status muted" aria-live="polite"></div>
  <h2>Réponse</h2>
  <pre id="response" aria-live="polite">Aucune réponse.</pre>
</main>
<script>
(() => {
  const form = document.getElementById('request-form');
  const message = document.getElementById('message');
  const send = document.getElementById('send');
  const status = document.getElementById('status');
  const response = document.getElementById('response');
  const storageKey = 'jarvis-session-id';
  const sessionId = localStorage.getItem(storageKey) || crypto.randomUUID();
  localStorage.setItem(storageKey, sessionId);

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const text = message.value.trim();
    if (!text) return;
    send.disabled = true;
    status.textContent = 'JARVIS traite la demande…';
    try {
      const result = await fetch('/v1/requests', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({message: text, session_id: sessionId})
      });
      const data = await result.json();
      if (!result.ok || !data.success) throw new Error(data.error || 'La requête a échoué.');
      response.textContent = data.payload?.response ?? '';
      status.textContent = 'Réponse reçue.';
    } catch (error) {
      response.textContent = '';
      status.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      send.disabled = false;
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
