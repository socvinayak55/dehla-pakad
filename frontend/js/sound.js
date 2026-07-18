// All sound effects are synthesized in code via the Web Audio API - no
// audio files, so the game works with zero internet access. A shared
// AudioContext is created lazily on first user gesture (browsers block
// autoplay before that).

const STORAGE_KEY = "dehla-pakad:muted";

let ctx = null;
let muted = localStorage.getItem(STORAGE_KEY) === "1";

function ensureContext() {
  if (!ctx) {
    const Ctor = window.AudioContext || window.webkitAudioContext;
    ctx = new Ctor();
  }
  if (ctx.state === "suspended") ctx.resume();
  return ctx;
}

export function primeAudio() {
  ensureContext();
}

export function isMuted() {
  return muted;
}

export function setMuted(value) {
  muted = !!value;
  localStorage.setItem(STORAGE_KEY, muted ? "1" : "0");
}

export function toggleMuted() {
  setMuted(!muted);
  return muted;
}

function tone({ freq = 440, freqEnd = null, duration = 0.15, type = "sine", volume = 0.2, when = 0 }) {
  if (muted) return;
  const ac = ensureContext();
  const t0 = ac.currentTime + when;
  const osc = ac.createOscillator();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, t0);
  if (freqEnd) osc.frequency.exponentialRampToValueAtTime(Math.max(freqEnd, 1), t0 + duration);

  const gain = ac.createGain();
  gain.gain.setValueAtTime(0, t0);
  gain.gain.linearRampToValueAtTime(volume, t0 + 0.008);
  gain.gain.exponentialRampToValueAtTime(0.0001, t0 + duration);

  osc.connect(gain).connect(ac.destination);
  osc.start(t0);
  osc.stop(t0 + duration + 0.02);
}

function noiseBurst({ duration = 0.12, volume = 0.18, when = 0, filterFreq = 1800, filterType = "bandpass", q = 1 }) {
  if (muted) return;
  const ac = ensureContext();
  const t0 = ac.currentTime + when;
  const size = Math.max(1, Math.floor(ac.sampleRate * duration));
  const buffer = ac.createBuffer(1, size, ac.sampleRate);
  const data = buffer.getChannelData(0);
  for (let i = 0; i < size; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / size);

  const src = ac.createBufferSource();
  src.buffer = buffer;
  const filter = ac.createBiquadFilter();
  filter.type = filterType;
  filter.frequency.value = filterFreq;
  filter.Q.value = q;
  const gain = ac.createGain();
  gain.gain.setValueAtTime(volume, t0);
  gain.gain.exponentialRampToValueAtTime(0.0001, t0 + duration);

  src.connect(filter).connect(gain).connect(ac.destination);
  src.start(t0);
}

export function sfxCardPlay() {
  noiseBurst({ duration: 0.07, volume: 0.22, filterFreq: 2600, q: 2.2 });
  tone({ freq: 720, duration: 0.05, type: "triangle", volume: 0.05, when: 0.01 });
}

export function sfxTrickWon() {
  tone({ freq: 520, duration: 0.12, volume: 0.18 });
  tone({ freq: 780, duration: 0.18, volume: 0.16, when: 0.09 });
}

export function sfxTrumpReveal() {
  tone({ freq: 100, freqEnd: 210, duration: 0.55, type: "sawtooth", volume: 0.1 });
  noiseBurst({ duration: 0.3, volume: 0.12, filterFreq: 900, filterType: "lowpass", when: 0.02 });
  tone({ freq: 330, duration: 0.4, volume: 0.13, when: 0.18 });
  tone({ freq: 440, duration: 0.5, volume: 0.14, when: 0.24 });
  tone({ freq: 660, duration: 0.6, volume: 0.12, when: 0.3 });
}

export function sfxYourTurn() {
  tone({ freq: 660, duration: 0.1, volume: 0.15 });
  tone({ freq: 880, duration: 0.14, volume: 0.13, when: 0.12 });
}

export function sfxRoundTally(steps = 6) {
  const base = 440;
  for (let i = 0; i < steps; i++) {
    tone({ freq: base * Math.pow(1.12, i), duration: 0.09, type: "triangle", volume: 0.12, when: i * 0.07 });
  }
}

export function sfxCleanSweep() {
  [523.25, 659.25, 783.99, 1046.5].forEach((f, i) =>
    tone({ freq: f, duration: 0.32, volume: 0.2, when: i * 0.1 })
  );
  noiseBurst({ duration: 0.35, volume: 0.08, filterFreq: 3200, when: 0 });
}

export function sfxMatchWin() {
  [392, 523.25, 659.25, 783.99, 1046.5, 1318.5].forEach((f, i) =>
    tone({ freq: f, duration: 0.36, type: "triangle", volume: 0.2, when: i * 0.12 })
  );
}

export function sfxError() {
  tone({ freq: 220, duration: 0.15, type: "square", volume: 0.09 });
  tone({ freq: 160, duration: 0.2, type: "square", volume: 0.09, when: 0.1 });
}

export function sfxUiClick() {
  tone({ freq: 900, duration: 0.04, volume: 0.07 });
}
