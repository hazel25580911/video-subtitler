// Speech recognition in the browser. Runs in a module Web Worker so the page stays responsive.
// Receives 16 kHz mono samples, returns words with timestamps (seconds from the start).
import { pipeline, env } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2";

env.allowLocalModels = false;

const MODELS = {
  turbo: "onnx-community/whisper-large-v3-turbo_timestamped",
  base: "onnx-community/whisper-base_timestamped",
};
const SR = 16000;
const MAX_WIN = 30 * SR;      // Whisper looks at 30 s at a time
const MIN_WIN = 20 * SR;      // look for a quiet spot between 20 and 30 s to cut
const FRAME = SR / 10;        // 0.1 s frames for loudness
const SILENT_RMS = 0.004;     // windows quieter than this are skipped (Whisper invents text on silence)

let asr = null, loadedKey = null;

async function getAsr(model, device) {
  const key = model + "|" + device;
  if (asr && loadedKey === key) return asr;
  let dtype;
  if (device === "webgpu") {
    const adapter = await navigator.gpu?.requestAdapter();
    const f16 = adapter?.features.has("shader-f16");
    dtype = f16 ? { encoder_model: "q4f16", decoder_model_merged: "q4f16" }
                : { encoder_model: "q4", decoder_model_merged: "q4" };
  } else {
    dtype = { encoder_model: "q8", decoder_model_merged: "q8" };
  }
  const files = {};
  asr = await pipeline("automatic-speech-recognition", MODELS[model], {
    device, dtype,
    progress_callback: (p) => {
      if (p.status === "progress" && p.total) {
        files[p.file] = [p.loaded, p.total];
        let l = 0, t = 0;
        for (const [a, b] of Object.values(files)) { l += a; t += b; }
        postMessage({ type: "download", loaded: l, total: t });
      }
    },
  });
  loadedKey = key;
  return asr;
}

function rms(a, s, e) {
  let sum = 0;
  for (let i = s; i < e; i++) sum += a[i] * a[i];
  return Math.sqrt(sum / Math.max(1, e - s));
}

// Cut the audio into pieces of at most 30 s, preferring the quietest 0.1 s between 20 and 30 s.
function windows(audio) {
  const out = [];
  let s = 0;
  while (s < audio.length) {
    let e = Math.min(s + MAX_WIN, audio.length);
    if (e < audio.length) {
      let best = e, bestR = Infinity;
      for (let f = s + MIN_WIN; f + FRAME <= e; f += FRAME) {
        const r = rms(audio, f, f + FRAME);
        if (r < bestR) { bestR = r; best = f + FRAME / 2; }
      }
      e = Math.round(best);
    }
    out.push([s, e]);
    s = e;
  }
  return out;
}

self.onmessage = async ({ data }) => {
  if (data.type !== "run") return;
  const { audio, language, model, device } = data;
  try {
    postMessage({ type: "stage", stage: "model" });
    const t = await getAsr(model, device);
    postMessage({ type: "stage", stage: "transcribing" });
    const wins = windows(audio);
    const t0 = performance.now();
    for (let i = 0; i < wins.length; i++) {
      const [s, e] = wins[i];
      const piece = audio.subarray(s, e);
      let words = [];
      if (rms(piece, 0, piece.length) >= SILENT_RMS) {
        // transformers.js has no initial prompt, so there is no key-term hint here
        const res = await t(piece, { language, task: "transcribe", return_timestamps: "word" });
        const off = s / SR, len = (e - s) / SR;
        words = (res.chunks || []).map((c) => {
          const [a, b] = c.timestamp;
          const st = off + Math.min(a ?? 0, len);
          return { text: c.text, s: st, e: off + Math.min(b ?? a ?? len, len) };
        });
        if (!words.length && res.text?.trim()) words = [{ text: res.text, s: off, e: off + len }];
      }
      postMessage({ type: "words", words, done: e / SR, total: audio.length / SR,
                    elapsed: (performance.now() - t0) / 1000 });
    }
    postMessage({ type: "finished" });
  } catch (err) {
    postMessage({ type: "error", message: String(err?.message || err) });
  }
};
