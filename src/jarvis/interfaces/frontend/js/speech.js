import { api } from "./api.js";
import { isListening, isSpeaking, pulseAura, setAura } from "./aura.js";

// Reads answers aloud: with the natural voice installed on this PC, or else
// with the voice of the browser.
const MAX_PART = 260;
const FIRST_PARTS = [60, 140];
let audio = null;
let speech = null;

// What a person would say of an answer: no Markdown signs, code or addresses.
export function spokenText(markdown) {
  return String(markdown)
    .replace(/```[\s\S]*?(```|$)/g, "\n")
    .replace(/^\s*\|?[\s:|-]*-{3,}[\s:|-]*$/gm, "")
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/^\s*(?:#{1,6}|>|[-*+]|\d+[.)])\s+/gm, "")
    .replace(/(\*\*|__|~~|`)/g, "")
    .replace(/(^|[^\p{L}\p{N}])[*_]([^*_\n]+)[*_](?![\p{L}\p{N}])/gu, "$1$2")
    .replace(/[ \t]*\|[ \t]*/g, ", ")
    .replace(/\p{Extended_Pictographic}|\uFE0F|\u200D/gu, "")
    .split("\n")
    .map((line) => line.replace(/^[\s,]+|[\s,]+$/g, ""))
    .filter((line) => /[\p{L}\p{N}]/u.test(line))
    // A title or a list item has no full stop, but the voice must pause there.
    .map((line) => /[.!?…:;]$/.test(line) ? line : line + ".")
    .join("\n");
}

function cut(sentence) {
  const parts = [];
  let rest = sentence;
  while (rest.length > MAX_PART) {
    const comma = rest.lastIndexOf(", ", MAX_PART);
    const space = rest.lastIndexOf(" ", MAX_PART);
    const end = comma > 60 ? comma + 1 : space > 0 ? space : MAX_PART;
    parts.push(rest.slice(0, end));
    rest = rest.slice(end).trim();
  }
  if (rest) parts.push(rest);
  return parts;
}

// Short parts first: JARVIS starts to speak quickly, and each part is ready
// before the previous one ends, even on a slow PC.
export function speechParts(text) {
  const sentences = text.split(/\n|(?<=[.!?…])\s+(?=[\p{Lu}\p{N}«"])/u).map((part) => part.trim()).filter(Boolean).flatMap(cut);
  const parts = [];
  for (const sentence of sentences) {
    const last = parts.length - 1;
    if (last >= 0 && parts[last].length + sentence.length < (FIRST_PARTS[last] || MAX_PART)) parts[last] += " " + sentence;
    else parts.push(sentence);
  }
  return parts;
}

export function stopSpeech() {
  const stopped = speech;
  speech = null;
  if (stopped) {
    stopped.request.abort();
    window.clearInterval(stopped.timer);
    try { stopped.source?.stop(); } catch { /* It had not started. */ }
  }
  window.speechSynthesis?.cancel();
  if (isSpeaking()) setAura("");
}

function play(current, buffer) {
  return new Promise((resolve) => {
    const source = audio.createBufferSource();
    const analyser = audio.createAnalyser();
    const samples = new Float32Array(analyser.fftSize);
    source.buffer = buffer;
    source.connect(analyser);
    analyser.connect(audio.destination);
    current.source = source;
    setAura("speaking");
    // The aura follows the sound that is really played.
    current.timer = window.setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const level = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
      pulseAura(Math.min(1, level * 7));
    }, 70);
    source.onended = () => {
      window.clearInterval(current.timer);
      analyser.disconnect();
      resolve();
    };
    source.start();
  });
}

async function speakNaturally(parts, options) {
  const current = { request: new AbortController(), source: null, timer: null };
  speech = current;
  audio ||= new (window.AudioContext || window.webkitAudioContext)();
  const load = async (index) => {
    const blob = await api.synthesize(parts[index], options, current.request.signal);
    return audio.decodeAudioData(await blob.arrayBuffer());
  };
  try {
    if (audio.state === "suspended") await audio.resume();
    let next = load(0);
    for (let index = 0; index < parts.length; index += 1) {
      const buffer = await next;
      if (speech !== current) return;
      // The next part is prepared during this one, to leave no silence between them.
      next = index + 1 < parts.length ? load(index + 1) : null;
      next?.catch(() => {});
      await play(current, buffer);
      if (speech !== current) return;
    }
  } catch (error) {
    if (speech === current) throw error;
  } finally {
    if (speech === current) stopSpeech();
  }
}

function speakWithBrowser(text, language) {
  const voice = window.speechSynthesis;
  if (!voice) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = language === "en" ? "en-US" : "fr-FR";
  const current = { request: new AbortController(), source: null, timer: null };
  speech = current;
  let lastWord = 0;
  utterance.onstart = () => {
    if (speech !== current) return;
    setAura("speaking");
    // Many voices do not report their words: follow a speech-like rhythm instead.
    current.timer = window.setInterval(() => {
      const known = performance.now() - lastWord < 600;
      pulseAura((known ? .25 : .3) + Math.random() * (known ? .35 : .7));
    }, 130);
  };
  utterance.onboundary = (event) => {
    lastWord = performance.now();
    pulseAura(.6 + Math.min(event.charLength || 4, 10) / 25);
  };
  utterance.onend = utterance.onerror = () => {
    if (speech === current) stopSpeech();
  };
  voice.speak(utterance);
}

// Rejects when the voice of this PC fails: no other voice then takes over on
// its own, because some browser voices send the text to an online service.
export async function speak(markdown, { language, voice, natural }) {
  stopSpeech();
  // JARVIS never talks over a dictation: the microphone would hear it.
  if (isListening()) return;
  const text = spokenText(markdown);
  if (!text) return;
  if (natural) await speakNaturally(speechParts(text), voice ? { language, voice } : { language });
  else speakWithBrowser(text, language);
}
