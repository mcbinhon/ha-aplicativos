// Microfone -> PCM 16 bits a 16 kHz, em blocos de 100 ms (média das amostras ao reduzir a taxa)
class Mic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.passo = sampleRate / 16000;
    this.pos = 0; this.soma = 0; this.n = 0;
    this.bloco = new Int16Array(1600); this.i = 0;
  }
  process([entrada]) {
    const canal = entrada[0];
    if (!canal) return true;
    for (const a of canal) {
      this.soma += a; this.n++; this.pos++;
      if (this.pos < this.passo) continue;
      this.pos -= this.passo;
      const v = Math.max(-1, Math.min(1, this.soma / this.n));
      this.soma = 0; this.n = 0;
      this.bloco[this.i++] = v * 32767;
      if (this.i === 1600) {
        const pronto = this.bloco;
        this.port.postMessage(pronto.buffer, [pronto.buffer]);
        this.bloco = new Int16Array(1600); this.i = 0;
      }
    }
    return true;
  }
}
registerProcessor("mic", Mic);
