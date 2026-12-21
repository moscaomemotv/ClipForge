// Acha as partes com fala (corta os silencios) a partir do audio 16 kHz mono.
import type { Segment } from './render'

export function speechSegments(pcm: Float32Array, sr: number, duration: number, opts: { minSilence: number; pad: number }): Segment[] {
  const hop = Math.floor(sr * 0.02) // janelas de 20 ms
  const n = Math.floor(pcm.length / hop)
  if (!n) return [{ start: 0, end: duration }]
  const db: number[] = new Array(n)
  for (let f = 0; f < n; f++) {
    let s = 0
    for (let i = f * hop; i < (f + 1) * hop; i++) s += pcm[i] * pcm[i]
    db[f] = 10 * Math.log10(s / hop + 1e-10)
  }
  // limiar relativo ao volume do proprio video: 30 dB abaixo da fala alta, e nunca abaixo de -50 dBFS
  const sorted = [...db].sort((a, b) => a - b)
  const loud = sorted[Math.floor(sorted.length * 0.95)]
  const floor = sorted[Math.floor(sorted.length * 0.1)]
  const thr = Math.max(-50, Math.min(loud - 30, floor + (loud - floor) * 0.35))
  const minRun = Math.round(opts.minSilence / 0.02)

  const segs: Segment[] = []
  let speechStart = -1, quiet = 0
  for (let f = 0; f <= n; f++) {
    const voiced = f < n && db[f] > thr
    if (voiced) {
      if (speechStart < 0) speechStart = f
      quiet = 0
    } else if (speechStart >= 0) {
      quiet++
      if (quiet >= minRun || f === n) {
        segs.push({ start: speechStart * 0.02, end: (f - quiet + 1) * 0.02 })
        speechStart = -1; quiet = 0
      }
    }
  }
  // folga antes/depois de cada fala, juntando trechos que se encostam
  const out: Segment[] = []
  for (const s of segs) {
    const a = Math.max(0, s.start - opts.pad), b = Math.min(duration, s.end + opts.pad)
    if (b - a < 0.15) continue
    const prev = out[out.length - 1]
    if (prev && a <= prev.end + 0.05) prev.end = Math.max(prev.end, b)
    else out.push({ start: a, end: b })
  }
  return out.length ? out : [{ start: 0, end: duration }]
}
