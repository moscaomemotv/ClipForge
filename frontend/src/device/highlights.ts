// Momentos virais (mesma heuristica do motor do PC, em TypeScript).
import type { Word } from './captions'

const norm = (t: string) => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
const HOOKS = ['voce sabia', 'ninguem te conta', 'ninguem fala', 'o segredo', 'a verdade', 'o maior erro', 'pare de', 'nunca',
  'jamais', 'presta atencao', 'olha so', 'imagina', 'o problema', 'por que', 'porque voce', 'como eu', 'como voce',
  'o que acontece', 'deixa eu te contar', 'a real', 'sabe qual', 'sabe o que', 'isso mudou', 'mudou minha vida',
  'vou te mostrar', 'o motivo', 'simples', 'ninguem acredita', 'chocante', 'absurdo', 'inacreditavel', 'cuidado',
  'atencao', 'dica', 'erro', 'segredo', 'melhor', 'pior', 'primeiro', 'ultimo', 'rico', 'dinheiro']
const IMPACT = new Set(('incrivel absurdo loucura louco impressionante insano bizarro surreal nunca sempre todo todos ninguem ' +
  'milhao milhoes mil dinheiro rico pobre vida morte medo amor odio verdade mentira segredo erro sucesso fracasso problema ' +
  'solucao importante serio real exatamente caramba nossa gente mano cara kkk haha rs socorro pqp').split(' '))

type Sent = { s: number; e: number; words: Word[]; text: string }
export type Highlight = { start: number; end: number; duration: number; score: number; title: string; text: string }

function sentences(words: Word[], maxGap = 0.9): Sent[] {
  const out: Word[][] = []
  let cur: Word[] = []
  for (const w of words) {
    if (cur.length && w.s - cur[cur.length - 1].e > maxGap) { out.push(cur); cur = [] }
    cur.push(w)
    if (/[.!?…]$/.test(w.w)) { out.push(cur); cur = [] }
  }
  if (cur.length) out.push(cur)
  return out.map((ws) => ({ s: ws[0].s, e: ws[ws.length - 1].e, words: ws, text: ws.map((x) => x.w).join(' ') }))
}

const clip = (x: number) => Math.max(0, Math.min(1, x))

function score(win: Sent[], energy: number[], hop: number, target: number): Highlight {
  const words = win.flatMap((s) => s.words)
  const s = win[0].s, e = win[win.length - 1].e, dur = e - s
  const text = win.map((x) => x.text).join(' ')
  const ntext = norm(text)
  const hookWords = words.filter((w) => w.s < s + 3.5)
  const hookText = norm(hookWords.map((w) => w.w).join(' '))
  let hook = 0.5 * Math.min(2, HOOKS.filter((h) => hookText.includes(h)).length)
  hook += hookWords.some((w) => w.w.includes('?')) ? 0.4 : 0
  hook += /\d/.test(hookText) ? 0.3 : 0
  hook += /\b(voce|vc|teu|sua?)\b/.test(hookText) ? 0.2 : 0
  hook = Math.min(1, hook)
  const tokens = ntext.match(/\w+/g) ?? []
  let impact = Math.min(1, (8 * tokens.filter((t) => IMPACT.has(t)).length) / Math.max(1, tokens.length))
  impact = Math.min(1, impact + (0.15 * HOOKS.filter((h) => ntext.includes(h)).length) / 3)
  const questions = Math.min(1, (text.split('?').length - 1) / 3)
  const exclam = Math.min(1, (text.split('!').length - 1) / 3)
  const seg = energy.slice(Math.floor(s / hop), Math.max(Math.floor(s / hop) + 1, Math.floor(e / hop)))
  const mean = seg.length ? seg.reduce((a, b) => a + b, 0) / seg.length : 1
  const p90 = seg.length ? [...seg].sort((a, b) => a - b)[Math.floor(seg.length * 0.9)] : 1
  const en = clip((mean - 0.8) / 0.8), peaks = clip((p90 - 1.2) / 1.2)
  const pace = clip(1 - Math.abs(words.length / Math.max(1, dur) - 3) / 2)
  const complete = /[.!?…]$/.test(words[words.length - 1].w) ? 1 : 0.4
  const durFit = clip(1 - Math.abs(dur - target) / target)
  const total = 30 * hook + 18 * impact + 6 * questions + 4 * exclam + 12 * en + 6 * peaks + 10 * pace + 6 * complete + 5 * durFit + 2.4
  const title = (win.find((x) => x.text.length > 12) ?? win[0]).text.slice(0, 90)
  return { start: Math.max(0, +(s - 0.15).toFixed(2)), end: +(e + 0.35).toFixed(2), duration: +dur.toFixed(2),
    score: Math.round(Math.min(100, total) * 10) / 10, title, text }
}

export function findHighlights(words: Word[], energy: number[], hop: number, n: number, minDur: number, maxDur: number): Highlight[] {
  const sents = sentences(words)
  if (!sents.length) return []
  const target = (minDur + maxDur) / 2
  const cands: Highlight[] = []
  for (let i = 0; i < sents.length; i++) {
    for (let j = i; j < sents.length; j++) {
      const dur = sents[j].e - sents[i].s
      if (dur > maxDur) break
      if (dur >= minDur) cands.push(score(sents.slice(i, j + 1), energy, hop, target))
    }
  }
  if (!cands.length) cands.push(score(sents, energy, hop, target))
  cands.sort((a, b) => b.score - a.score)
  const chosen: Highlight[] = []
  for (const c of cands) {
    if (chosen.every((o) => c.end <= o.start || c.start >= o.end)) chosen.push(c)
    if (chosen.length >= n) break
  }
  return chosen
}
