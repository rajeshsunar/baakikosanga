/**
 * Records the microphone as a 16 kHz, 16-bit mono WAV file — the one format
 * every speech provider accepts, so there's no codec to guess (Phase 7).
 * Stops by itself after a pause once speech has started, or at the limit.
 */

const TARGET_RATE = 16000;
const SPEECH_LEVEL = 0.02; // RMS above this counts as speech
const SILENCE_AFTER_SPEECH_MS = 1500;
const NOTHING_SAID_MS = 8000;

export type RecorderEvents = {
  /** 0–1, for a level meter. */
  onLevel?: (level: number) => void;
  /** Called once when recording ends by itself (pause or time limit). */
  onAutoStop?: () => void;
};

export type Recording = {
  /** Stop and get the WAV (null when nothing was recorded). */
  stop: () => Promise<{ wav: Blob; seconds: number; heardSpeech: boolean } | null>;
  /** Stop and throw the audio away. */
  cancel: () => void;
};

export function recordingSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    window.isSecureContext &&
    !!navigator.mediaDevices?.getUserMedia &&
    typeof AudioContext !== "undefined"
  );
}

/** Throws DOMException "NotAllowedError" when the microphone is refused. */
export async function startRecording(maxSeconds: number, events: RecorderEvents = {}): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const context = new AudioContext();
  await context.resume();
  const source = context.createMediaStreamSource(stream);
  // ScriptProcessorNode is deprecated but works everywhere, including older Android WebViews.
  const processor = context.createScriptProcessor(4096, 1, 1);
  const chunks: Float32Array[] = [];
  let samples = 0;
  let heardSpeech = false;
  let lastSpeechAt = performance.now();
  const startedAt = performance.now();
  let finished = false;
  const maxSamples = maxSeconds * context.sampleRate;

  processor.onaudioprocess = (event) => {
    if (finished) return;
    const input = event.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(input));
    samples += input.length;
    let sum = 0;
    for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
    const rms = Math.sqrt(sum / input.length);
    events.onLevel?.(Math.min(1, rms * 8));
    const now = performance.now();
    if (rms > SPEECH_LEVEL) {
      heardSpeech = true;
      lastSpeechAt = now;
    }
    const pauseAfterSpeech = heardSpeech && now - lastSpeechAt > SILENCE_AFTER_SPEECH_MS;
    const nothingSaid = !heardSpeech && now - startedAt > NOTHING_SAID_MS;
    if (pauseAfterSpeech || nothingSaid || samples >= maxSamples) events.onAutoStop?.();
  };
  source.connect(processor);
  processor.connect(context.destination);

  const release = () => {
    finished = true;
    processor.disconnect();
    source.disconnect();
    stream.getTracks().forEach((track) => track.stop());
    void context.close();
  };

  return {
    async stop() {
      if (finished) return null;
      const rate = context.sampleRate;
      release();
      if (samples === 0) return null;
      const joined = new Float32Array(Math.min(samples, maxSamples));
      let offset = 0;
      for (const chunk of chunks) {
        if (offset >= joined.length) break;
        const part = chunk.subarray(0, joined.length - offset);
        joined.set(part, offset);
        offset += part.length;
      }
      const pcm = downsample(joined, rate, TARGET_RATE);
      return { wav: encodeWav(pcm, TARGET_RATE), seconds: pcm.length / TARGET_RATE, heardSpeech };
    },
    cancel() {
      if (!finished) release();
    },
  };
}

/** Average into the lower rate (a simple low-pass that's fine for speech). */
export function downsample(input: Float32Array, from: number, to: number): Float32Array {
  if (from === to) return input;
  const ratio = from / to;
  const output = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < output.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j];
    output[i] = sum / Math.max(1, end - start);
  }
  return output;
}

export function encodeWav(samples: Float32Array, rate: number): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i++) view.setUint8(offset + i, value.charCodeAt(i));
  };
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}
