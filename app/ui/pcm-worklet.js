/* AudioWorklet офлайн-слуха Бастет.

   Задача: забрать сырой микрофон и отдать ядру бинарными кадрами
   PCM 16 бит, моно, 16 кГц — ровно то, что ждёт Vosk на сервере.
   Данные идут в основной поток через port.postMessage (transferable
   ArrayBuffer — копий не делается).

   Частота: AudioWorklet выполняется на частоте AudioContext. Ядро
   просит контекст с sampleRate=16000 — тогда ресемплинг не нужен.
   Если браузер его не дал (например, 48000), делаем линейный
   ресемплинг на месте, иначе Vosk получил бы «кашу» из ускоренной
   речи. */

const TARGET_RATE = 16000;
const CHUNK_SAMPLES = 4096; // ~256 мс при 16 кГц

class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.inRate = sampleRate;                       // частота контекста
    this.resample = this.inRate !== TARGET_RATE;
    this.ratio = this.inRate / TARGET_RATE;
    this.bufSize = this.resample
      ? Math.ceil(CHUNK_SAMPLES * this.ratio) + 2
      : CHUNK_SAMPLES;
    this.buffer = new Float32Array(this.bufSize);
    this.filled = 0;
    this.running = true;
    this.port.onmessage = (event) => {
      if (event.data && event.data.type === "stop") this.running = false;
    };
  }

  process(inputs) {
    if (!this.running) return false;
    const channel = inputs[0] && inputs[0][0];
    if (!channel || !channel.length) return true;
    const need = this.resample
      ? Math.ceil(CHUNK_SAMPLES * this.ratio)
      : CHUNK_SAMPLES;
    for (let i = 0; i < channel.length; i++) {
      this.buffer[this.filled++] = channel[i];
      if (this.filled >= need) {
        const pcm = new Int16Array(CHUNK_SAMPLES);
        if (this.resample) {
          // Линейный ресемплинг: для голоса этого достаточно.
          for (let k = 0; k < CHUNK_SAMPLES; k++) {
            const pos = k * this.ratio;
            const i0 = Math.floor(pos);
            const frac = pos - i0;
            const s0 = this.buffer[i0] || 0;
            const s1 = this.buffer[i0 + 1] || s0;
            const s = Math.max(-1, Math.min(1, s0 + (s1 - s0) * frac));
            pcm[k] = s < 0 ? s * 0x8000 : s * 0x7fff;
          }
          this.buffer.copyWithin(0, need);
          this.filled -= need;
        } else {
          for (let k = 0; k < CHUNK_SAMPLES; k++) {
            const s = Math.max(-1, Math.min(1, this.buffer[k]));
            pcm[k] = s < 0 ? s * 0x8000 : s * 0x7fff;
          }
          this.filled = 0;
        }
        this.port.postMessage(pcm.buffer, [pcm.buffer]);
      }
    }
    return true;
  }
}

registerProcessor("pcm-capture", PcmCaptureProcessor);
