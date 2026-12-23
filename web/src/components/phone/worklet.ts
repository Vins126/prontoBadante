/**
 * Microphone and loudspeaker of a simulated call, in the browser's audio thread. Mic: pieces of
 * 20 ms at 8 kHz, as on a phone line. Loudspeaker: the same pieces back, after a short store that
 * hides the hiccups of the network.
 *
 * Kept as text and loaded from a Blob: `web/public` is not in the Docker image, and the bundler does
 * not know AudioWorklet modules.
 */
export const WORKLET = `
const RATE = 8000, PIECE = 160, START = 800, TOO_LATE = 4000;
registerProcessor("phone", class extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = RATE / sampleRate;
    this.sum = 0; this.count = 0; this.phase = 0;
    this.piece = new Int16Array(PIECE); this.filled = 0;
    this.store = []; this.at = 0; this.playing = false;
    this.port.onmessage = ({ data }) => {
      for (const sample of new Int16Array(data)) this.store.push(sample / 32768);
      if (this.store.length > TOO_LATE) this.store.splice(0, this.store.length - START);
    };
  }
  process([input], [output]) {
    const mic = input[0];
    if (mic) for (const sample of mic) {
      this.sum += sample; this.count += 1; this.phase += this.step;
      if (this.phase < 1) continue;
      this.phase -= 1;
      this.piece[this.filled++] = Math.max(-1, Math.min(1, this.sum / this.count)) * 32767;
      this.sum = 0; this.count = 0;
      if (this.filled === PIECE) {
        this.port.postMessage(this.piece.slice().buffer);
        this.filled = 0;
      }
    }
    if (!this.playing && this.store.length >= START) this.playing = true;
    const out = output[0];
    for (let i = 0; i < out.length; i++) {
      const next = Math.floor(this.at) + 1;
      if (!this.playing || next >= this.store.length) { this.playing = false; break; }
      const part = this.at - (next - 1);
      out[i] = this.store[next - 1] * (1 - part) + this.store[next] * part;
      this.at += this.step;
    }
    const used = Math.floor(this.at);
    if (used > 0) { this.store.splice(0, used); this.at -= used; }
    for (let channel = 1; channel < output.length; channel++) output[channel].set(out);
    return true;
  }
});`;
