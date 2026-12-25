import { byId } from "./ui.js";

// Presence of JARVIS above the message box. Only transforms and opacity are
// animated, so the effect stays light while a local model uses the processor.
const labels = {
  thinking: "JARVIS réfléchit",
  answering: "JARVIS répond",
  speaking: "JARVIS parle. Cliquez pour couper la voix.",
  listening: "JARVIS écoute. Cliquez pour arrêter la dictée."
};
const VOICE_BARS = 32;
let bars = [];
let current = "";
let listening = false;
let rhythm = null;
let fall = null;

function drawBars(level) {
  // Two moving bumps make the ring look like a voice rather than random noise.
  const shift = performance.now() / 420;
  bars.forEach((bar, index) => {
    const angle = index / bars.length * Math.PI * 2;
    const wave = .5 + .3 * Math.sin(angle * 3 + shift) + .2 * Math.sin(angle * 5 - shift * 1.7);
    bar.style.setProperty("--height", (level * wave * (.7 + Math.random() * .5)).toFixed(2));
  });
}

export function pulseAura(level) {
  const aura = byId("aura");
  const height = Math.max(0, Math.min(1, level));
  aura.style.setProperty("--level", height.toFixed(2));
  if (aura.dataset.state === "speaking" || aura.dataset.state === "listening") drawBars(height);
  window.clearTimeout(fall);
  fall = window.setTimeout(() => {
    aura.style.setProperty("--level", "0");
    drawBars(0);
  }, 190);
}

function show(state) {
  const aura = byId("aura");
  if ((aura.dataset.state || "") === state) return;
  const conversation = byId("conversation");
  const following = conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight < 60;
  const voice = state === "speaking" || state === "listening";
  if (voice && !bars.length) {
    const ring = document.createElement("span");
    ring.className = "aura-voice";
    bars = Array.from({ length: VOICE_BARS }, (_, index) => {
      const bar = document.createElement("b");
      bar.style.setProperty("--turn", index / VOICE_BARS + "turn");
      return bar;
    });
    ring.append(...bars);
    aura.prepend(ring);
  }
  if (state) aura.dataset.state = state;
  else delete aura.dataset.state;
  // The aura takes its place from the conversation: keep the last message in sight.
  if (following) window.setTimeout(() => { conversation.scrollTop = conversation.scrollHeight; }, 300);
  // Only the voice and the dictation stop here: the send button already stops an answer.
  aura.disabled = !voice;
  aura.setAttribute("aria-hidden", String(!voice));
  aura.title = labels[state] || "";
  aura.setAttribute("aria-label", labels[state] || "");
}

export function setAura(state) {
  if (state !== "speaking") {
    window.clearInterval(rhythm);
    rhythm = null;
  }
  current = state;
  // An answer may arrive during a dictation: the microphone stays the state to show.
  if (!listening) show(state);
}

export function setListening(active) {
  listening = active;
  show(active ? "listening" : current);
}

export function speakWithAura(text, lang) {
  // JARVIS never talks over a dictation: the microphone would hear it.
  if (listening) return;
  const voice = window.speechSynthesis;
  voice.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang;
  let lastWord = 0;
  utterance.onstart = () => {
    setAura("speaking");
    // Many voices do not report their words: follow a speech-like rhythm instead.
    window.clearInterval(rhythm);
    rhythm = window.setInterval(() => {
      const known = performance.now() - lastWord < 600;
      pulseAura((known ? .25 : .3) + Math.random() * (known ? .35 : .7));
    }, 130);
  };
  utterance.onboundary = (event) => {
    lastWord = performance.now();
    pulseAura(.6 + Math.min(event.charLength || 4, 10) / 25);
  };
  utterance.onend = utterance.onerror = () => {
    if (current === "speaking") setAura("");
  };
  voice.speak(utterance);
}
