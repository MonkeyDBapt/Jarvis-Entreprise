import { byId } from "./ui.js";

// Presence of JARVIS above the message box. Only transforms and opacity are
// animated, so the effect stays light while a local model uses the processor.
const labels = {
  thinking: "JARVIS réfléchit",
  answering: "JARVIS répond",
  speaking: "JARVIS parle. Cliquez pour couper la voix."
};
let rhythm = null;
let fall = null;

export function pulseAura(level) {
  const aura = byId("aura");
  aura.style.setProperty("--level", String(Math.min(1, level)));
  window.clearTimeout(fall);
  fall = window.setTimeout(() => aura.style.setProperty("--level", "0"), 170);
}

export function setAura(state) {
  const aura = byId("aura");
  if ((aura.dataset.state || "") === state) return;
  window.clearInterval(rhythm);
  rhythm = null;
  const conversation = byId("conversation");
  const following = conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight < 60;
  if (state) aura.dataset.state = state;
  else delete aura.dataset.state;
  // The aura takes its place from the conversation: keep the last message in sight.
  if (following) window.setTimeout(() => { conversation.scrollTop = conversation.scrollHeight; }, 300);
  // Only the voice can be stopped here: the send button already stops an answer.
  aura.disabled = state !== "speaking";
  aura.setAttribute("aria-hidden", String(state !== "speaking"));
  aura.title = labels[state] || "";
  aura.setAttribute("aria-label", labels[state] || "");
}

export function speakWithAura(text, lang) {
  const voice = window.speechSynthesis;
  voice.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang;
  let words = false;
  utterance.onstart = () => {
    setAura("speaking");
    // Many voices do not report their words: follow a speech-like rhythm instead.
    rhythm = window.setInterval(() => { if (!words) pulseAura(.35 + Math.random() * .65); }, 210);
  };
  utterance.onboundary = (event) => {
    words = true;
    pulseAura(.45 + Math.min(event.charLength || 4, 10) / 18);
  };
  utterance.onend = utterance.onerror = () => {
    if (byId("aura").dataset.state === "speaking") setAura("");
  };
  voice.speak(utterance);
}
