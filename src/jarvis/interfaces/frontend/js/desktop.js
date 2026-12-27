import { api } from "./api.js";

// Valko.exe shows this same interface in its own window.
const host = window.chrome?.webview;
export const inApp = Boolean(host);

// That window does not share the storage of the browser: the browser leaves its
// choices on this PC, and the window takes them once.
const CHOICES = [
  "jarvis-theme", "jarvis-voice", "jarvis-speak-responses", "jarvis-interaction-preferences",
  "jarvis-selected-model", "jarvis-selected-agent", "jarvis-memory-scope", "jarvis-session-id",
  "valko-animation", "valko-notifications-read"
];
const TAKEN_KEY = "valko-choices-taken";
// After an update, the browser page may reload a little after the window opens.
const TRIES = 12;
const PAUSE = 5000;

/** Opens the dictation of Windows, which types in the focused field. */
export function openWindowsDictation() {
  host.postMessage("dictate");
}

export async function shareChoices() {
  if (!inApp) {
    const choices = Object.fromEntries(CHOICES.map((key) => [key, localStorage.getItem(key)]).filter(([, value]) => value !== null));
    await api.saveUiPreferences(choices);
    return;
  }
  if (localStorage.getItem(TAKEN_KEY)) return;
  for (let index = 0; index < TRIES; index += 1) {
    const { choices } = await api.uiPreferences();
    if (Object.keys(choices).length) {
      // Reloading would lose what is being written: the next start takes the choices.
      if (index && [...document.querySelectorAll("textarea, input")].some((field) => field === document.activeElement && field.value)) return;
      for (const [key, value] of Object.entries(choices)) localStorage.setItem(key, value);
      localStorage.setItem(TAKEN_KEY, "1");
      location.reload();
      return;
    }
    await new Promise((resolve) => window.setTimeout(resolve, PAUSE));
  }
  localStorage.setItem(TAKEN_KEY, "1");
}
