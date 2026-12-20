import type { MWord } from './types'

const norm = (s: string) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, '')

/** Momento em que algum termo forte do texto e falado (>= after). null se nao encontrar. */
export function spokenAt(text: string, words: MWord[], after = 0): number | null {
  const keys = text.split(/\s+/).map(norm).filter((k) => k.length >= 4)
  if (!keys.length) return null
  for (const w of words) {
    if (w.s < after) continue
    const n = norm(w.w)
    if (keys.some((k) => n === k || (n.length >= 5 && (k.startsWith(n) || n.startsWith(k))))) return w.s
  }
  return null
}

/** Tempos de entrada de uma lista: quando cada item e falado, senao espalhado pelo corte. */
export function itemTimes(items: string[], words: MWord[], duration: number, start = 0.4): number[] {
  const out: number[] = []
  let last = start
  items.forEach((it, i) => {
    const even = start + ((duration - start - 1) * i) / Math.max(1, items.length)
    const hit = spokenAt(it, words, last)
    const t = hit !== null && hit < duration - 0.5 ? hit : Math.max(even, last + 0.3)
    out.push(t)
    last = t + 0.2
  })
  return out
}

/** Itens automaticos: uma frase curta por trecho do corte. */
export function autoItems(words: MWord[], count: number): string[] {
  if (!words.length) return Array.from({ length: count }, (_, i) => `Passo ${i + 1}`)
  const per = Math.max(1, Math.floor(words.length / count))
  return Array.from({ length: count }, (_, i) => {
    const chunk = words.slice(i * per, i * per + Math.min(per, 4)).map((w) => w.w.replace(/[.,!?;:]+$/, ''))
    const s = chunk.join(' ')
    return s ? s.charAt(0).toUpperCase() + s.slice(1) : `Passo ${i + 1}`
  })
}

/** Quantas palavras ja foram faladas ate t (0..1). */
export function speechProgress(words: MWord[], t: number): number {
  if (!words.length) return 0
  let n = 0
  for (const w of words) if (w.s <= t) n++
  return n / words.length
}

export const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v))
export const easeOut = (x: number) => 1 - Math.pow(1 - clamp(x), 3)
/** Mola simples (0 -> 1 com leve overshoot), sem depender do fps. */
export const pop = (x: number) => {
  const k = clamp(x)
  return k >= 1 ? 1 : 1 + Math.sin(k * Math.PI * 1.15) * (1 - k) * 0.35 - Math.pow(1 - k, 3)
}
