import { WORKLET } from "./worklet";

/** How a simulated call ended, or why it did not start. */
export type CallEnd = "end" | "person" | "dropped" | "no-microphone" | "unreachable";

export type PhoneCall = { press: (key: string) => void; hangUp: () => void };

const KEY = 0x03;
const SOUND = 0x10;

/**
 * Calls the voice assistant from the page. Must start inside a click: browsers open the sound and
 * ask for the microphone only then. `onEnd` is called once, never after `hangUp`.
 */
export function startCall(
  url: string,
  { onAnswer, onEnd }: { onAnswer: () => void; onEnd: (end: CallEnd) => void },
): PhoneCall {
  const sound = new AudioContext();
  let microphone: MediaStream | undefined;
  let line: WebSocket | undefined;
  let over = false;

  function close() {
    over = true;
    line?.close();
    microphone?.getTracks().forEach((track) => track.stop());
    void sound.close();
  }
  function end(reason: CallEnd) {
    if (over) return;
    close();
    onEnd(reason);
  }
  function send(kind: number, content: Uint8Array) {
    if (line?.readyState !== WebSocket.OPEN) return;
    const piece = new Uint8Array(content.length + 1);
    piece[0] = kind;
    piece.set(content, 1);
    line.send(piece);
  }

  async function connect() {
    try {
      void sound.resume();
      microphone = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch {
      return end("no-microphone");
    }
    // The answer to the browser's question can arrive after the page has hung up.
    if (over) return microphone.getTracks().forEach((track) => track.stop());
    const code = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" }));
    await sound.audioWorklet.addModule(code);
    URL.revokeObjectURL(code);
    if (over) return;
    const phone = new AudioWorkletNode(sound, "phone");
    // A phone line carries nothing above 3400 Hz: higher sounds would come back as noise.
    const [before, after] = [0, 1].map(
      () => new BiquadFilterNode(sound, { type: "lowpass", frequency: 3400 }),
    );
    sound.createMediaStreamSource(microphone).connect(before).connect(phone);
    phone.connect(after).connect(sound.destination);

    line = new WebSocket(url);
    line.binaryType = "arraybuffer";
    let answered = false;
    line.onmessage = ({ data }: MessageEvent<ArrayBuffer | string>) => {
      if (typeof data === "string") {
        const { next } = JSON.parse(data) as { next: "end" | "person" };
        // The last words are still in the loudspeaker's store.
        setTimeout(() => end(next), 400);
        answered = true;
        return;
      }
      if (!answered) {
        answered = true;
        onAnswer();
      }
      if (new Uint8Array(data)[0] === SOUND) {
        const samples = data.slice(1);
        phone.port.postMessage(samples, [samples]);
      }
    };
    line.onclose = () => setTimeout(() => end(answered ? "dropped" : "unreachable"), 500);
    phone.port.onmessage = ({ data }: MessageEvent<ArrayBuffer>) =>
      send(SOUND, new Uint8Array(data));
  }

  void connect().catch(() => end("unreachable"));
  return { press: (key) => send(KEY, new TextEncoder().encode(key)), hangUp: close };
}
