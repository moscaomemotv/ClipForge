import { engine, type Style } from './api'
import type { Layer, MotionContent, Slot } from '../motion/types'

export type Reframe = 'auto' | 'center' | 'fit' | 'split'
export type ZoomMode = 'none' | 'punch' | 'pulse' | 'push' | 'drift'
export type TransitionType = 'none' | 'flash' | 'glow'

export type Motion = {
  zoom: { mode: ZoomMode; intensity: number; interval: number }
  transition: { type: TransitionType; intensity: number }
  progress_bar: { enabled: boolean; color: string; height: number; position: 'top' | 'bottom' }
  hook: {
    enabled: boolean; text: string; duration: number; style: 'box' | 'plain' | 'glow'
    bg: string; color: string; font: string; size: number; position_v: number; uppercase: boolean
  }
}

export type Template = {
  id: string; name: string; niche: string; category: string; description: string; tags: string[]; accent: string
  reframe: Reframe; caption: Style; motion: Motion; sample?: string; reference?: unknown
  layers: Layer[]; slot: Slot | null
}

/** O que a pagina guarda: template escolhido + ajustes por cima dele. */
export type TemplateChoice = {
  id: string; caption: Style; motion: Motion; reframe: Reframe
  content?: MotionContent; brand_id?: string | null
}

export const DEFAULT_MOTION: Motion = {
  zoom: { mode: 'none', intensity: 1, interval: 3 },
  transition: { type: 'none', intensity: 0.5 },
  progress_bar: { enabled: false, color: '#FFFFFF', height: 10, position: 'bottom' },
  hook: { enabled: false, text: 'auto', duration: 3, style: 'box', bg: '#FFE600', color: '#000000',
    font: 'Montserrat Black', size: 60, position_v: 10, uppercase: true },
}

export const FONTS = ['Montserrat', 'Montserrat ExtraBold', 'Montserrat Black', 'Anton', 'Bebas Neue', 'Poppins', 'Instrument Serif',
  'Luckiest Guy', 'Bangers', 'Russo One', 'Permanent Marker', 'Pacifico', 'Archivo Black']

const DEFAULT_CAPTION: Style = {
  font: 'Montserrat', size: 78, bold: true, uppercase: true, primary: '#FFFFFF', highlight: '#FFE600',
  outline_color: '#000000', outline: 6, shadow: 2, box: false, box_color: '#000000', box_opacity: 0.6,
  position: 'bottom', margin_v: 22, margin_h: 8, animation: 'highlight', words_per_block: 3, max_chars: 22, glow: 0,
}

// reserva: os mesmos JSON da pasta /templates entram no bundle (galeria funciona mesmo com o motor desligado)
const bundled = Object.values(import.meta.glob('../../../templates/*.json', { eager: true, import: 'default' })) as any[]

export function normalizeTemplate(t: any): Template {
  const m = t.motion ?? {}
  return {
    id: t.id, name: t.name ?? t.id, niche: t.niche ?? t.category ?? 'Outros', category: t.category ?? 'Outros', description: t.description ?? '',
    tags: t.tags ?? [], accent: t.accent ?? t.caption?.highlight ?? '#22d3ee', reframe: t.reframe ?? 'auto',
    caption: { ...DEFAULT_CAPTION, ...t.caption },
    motion: {
      zoom: { ...DEFAULT_MOTION.zoom, ...m.zoom }, transition: { ...DEFAULT_MOTION.transition, ...m.transition },
      progress_bar: { ...DEFAULT_MOTION.progress_bar, ...m.progress_bar }, hook: { ...DEFAULT_MOTION.hook, ...m.hook },
    },
    sample: t.sample || undefined, reference: t.reference,
    layers: Array.isArray(t.layers) ? t.layers : [], slot: t.slot ?? t.layout?.video ?? null,
  }
}

export const BUNDLED_TEMPLATES: Template[] = bundled.map(normalizeTemplate)

export async function loadTemplates(): Promise<Template[]> {
  try {
    const res = await fetch(engine('/api/templates'))
    if (!res.ok) throw new Error()
    const list = (await res.json()) as any[]
    if (list.length) return list.map(normalizeTemplate)
  } catch { /* motor desligado: usa os do bundle */ }
  return BUNDLED_TEMPLATES
}

export const choiceFrom = (t: Template, keep?: TemplateChoice | null): TemplateChoice =>
  ({ id: t.id, caption: structuredClone(t.caption), motion: structuredClone(t.motion), reframe: t.reframe,
    content: keep?.content ?? {}, brand_id: keep?.brand_id ?? null })

/** Campos para mandar ao backend junto do pedido de corte. */
export const choicePayload = (c: TemplateChoice) =>
  ({ template: c.id, style: c.caption, motion: c.motion, reframe: c.reframe, content: c.content ?? {}, brand_id: c.brand_id || undefined })

// ------------------------------------------------------------------ perfis de marca

export type Brand = {
  id: string; name: string; primary: string; highlight: string; accent: string; font: string
  logo: string | null; logo_position: 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right'
  logo_opacity: number; logo_size: number; lufs: number; handle: string
}

export const brandsApi = {
  list: () => fetch(engine('/api/brands')).then((r) => (r.ok ? r.json() : [])) as Promise<Brand[]>,
  save: (b: Partial<Brand>) => fetch(engine('/api/brands'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then((r) => r.json()) as Promise<Brand>,
  remove: (id: string) => fetch(engine(`/api/brands/${id}`), { method: 'DELETE' }),
}

export async function uploadImage(file: File): Promise<string> {
  const fd = new FormData()
  fd.append('file', file)
  const r = await fetch(engine('/api/assets/upload'), { method: 'POST', body: fd })
  if (!r.ok) throw new Error((await r.json()).detail ?? 'falhou')
  return (await r.json()).url as string
}

/** Aplica cores/fonte da marca no template escolhido (1 clique). */
export function applyBrand(c: TemplateChoice, b: Brand): TemplateChoice {
  return {
    ...c, brand_id: b.id,
    caption: { ...c.caption, primary: b.primary, highlight: b.highlight, font: b.font },
    motion: { ...c.motion, progress_bar: { ...c.motion.progress_bar, color: b.highlight },
      hook: { ...c.motion.hook, bg: c.motion.hook.style === 'plain' ? c.motion.hook.bg : b.highlight, font: b.font } },
  }
}

export const saveTemplate = (t: Partial<Template> & { id: string; name: string }) =>
  fetch(engine('/api/templates'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(t) })
    .then(async (r) => { if (!r.ok) throw new Error((await r.json()).detail ?? r.statusText); return normalizeTemplate(await r.json()) })

// ------------------------------------------------------------------ simulacao do preview

export type PWord = { w: string; s: number; e: number; emph?: boolean }
export type PBlock = { s: number; e: number; words: PWord[] }

const SAMPLE = 'Você está editando seus vídeos do jeito errado! Isso aqui muda tudo em 30 segundos.'
export const SAMPLE_HOOK = 'O erro que trava seus cortes'

/** Fala falsa com tempos de palavra, para o preview animar sem video. */
export function sampleWords(text = SAMPLE): PWord[] {
  const out: PWord[] = []
  let t = 0.35
  for (const raw of text.split(/\s+/).filter(Boolean)) {
    const d = 0.2 + Math.min(0.3, raw.length * 0.035)
    out.push({ w: raw, s: t, e: t + d, emph: /[!?]$/.test(raw) || /^(tudo|errado|nunca|segredo)/i.test(raw) })
    t += d + (/[.!?]$/.test(raw) ? 0.35 : 0.04)
  }
  return out
}

/** Porta simplificada do build_blocks do backend. */
export function buildBlocks(words: PWord[], perBlock: number, maxChars: number): PBlock[] {
  const blocks: PBlock[] = []
  let cur: PWord[] = []
  const flush = () => { if (cur.length) { blocks.push({ s: cur[0].s, e: cur[cur.length - 1].e, words: cur }); cur = [] } }
  for (const w of words) {
    if (cur.length) {
      const len = cur.reduce((a, x) => a + x.w.length + 1, 0) + w.w.length
      if (cur.length >= perBlock || len > maxChars) flush()
    }
    cur.push(w)
    if (/[.!?…]$/.test(w.w) || (/[,;:]$/.test(w.w) && cur.length >= 2)) flush()
  }
  flush()
  for (let i = 0; i + 1 < blocks.length; i++) if (blocks[i + 1].s - blocks[i].e < 0.25) blocks[i].e = blocks[i + 1].s
  return blocks
}

type ZEv = { s: number; e: number; z: number; ramp: number; rin: number; rout: number }

const merge = (evs: ZEv[], gap: number) => {
  const out: ZEv[] = []
  for (const ev of [...evs].sort((a, b) => a.s - b.s)) {
    const last = out[out.length - 1]
    if (last && ev.s - last.e < gap) { last.e = Math.max(last.e, ev.e); last.z = Math.max(last.z, ev.z) } else out.push({ ...ev })
  }
  return out
}

/** Mesma regra de backend/app/modules/clips/effects.py (zoom_events). */
export function zoomEvents(words: PWord[], dur: number, zoom: Motion['zoom']): ZEv[] {
  const { mode, intensity: k, interval: every } = zoom
  if (mode === 'none' || k <= 0) return []
  if (mode === 'push') return [{ s: 0, e: dur, z: 0.1 * k, ramp: -1, rin: 0, rout: 0 }]
  if (mode === 'drift') return [{ s: 0, e: dur, z: 0.07 * k, ramp: -2, rin: Math.max(2, every * 2), rout: 0 }]
  const taken: number[] = []
  let last = -99
  if (mode === 'punch') {
    for (const w of words) {
      if ((/[!?]$/.test(w.w) || w.emph) && w.s - last >= every * 0.7 && w.s > 0.4) { taken.push(w.s); last = w.s }
    }
  }
  for (const w of words) {
    if (w.s < 0.4) continue
    const prev = Math.max(-99, ...taken.filter((x) => x <= w.s))
    const next = Math.min(99999, ...taken.filter((x) => x > w.s))
    if (w.s - prev >= every && next - w.s >= every * 0.5) { taken.push(w.s); taken.sort((a, b) => a - b) }
  }
  if (mode === 'punch') {
    const hold = Math.min(1.8, every * 0.6)
    return merge(taken.map((s) => ({ s: Math.max(0, s - 0.12), e: Math.min(dur, s + hold), z: 0.1 * k, ramp: 0.25, rin: 0.25, rout: 0.45 })), 0.7)
  }
  return merge(taken.map((s) => ({ s: Math.max(0, s - 0.06), e: Math.min(dur, s + 0.5), z: 0.05 * k, ramp: 0.14, rin: 0.14, rout: 0.3 })), 0.25)
}

const smooth = (u: number) => { const x = Math.min(1, Math.max(0, u)); return x * x * (3 - 2 * x) }

export function zoomAt(t: number, evs: ZEv[]) {
  let z = 1
  for (const p of evs) {
    if (p.ramp === -1) z += p.z * smooth(t / Math.max(p.e, 0.1))
    else if (p.ramp === -2) z += (p.z * (1 - Math.cos((2 * Math.PI * t) / p.rin))) / 2
    else z += p.z * smooth((t - p.s) / p.rin) * smooth((p.e - t) / p.rout)
  }
  return Math.min(1.4, z)
}

/** Brilho do flash suave (0..1): sobe em 50 ms e apaga devagar, igual ao eq do backend. */
export function flashAt(t: number, evs: ZEv[], dur: number, tr: Motion['transition'], interval: number) {
  if ((tr.type !== 'flash' && tr.type !== 'glow') || tr.intensity <= 0) return 0
  let starts = evs.filter((e) => e.ramp >= 0).map((e) => e.s + e.rin * 0.5)
  if (!starts.length) starts = Array.from({ length: Math.floor(dur / interval) }, (_, i) => (i + 1) * interval)
  const [amp, decay] = tr.type === 'flash' ? [Math.min(0.45, 0.32 * tr.intensity), 0.12] : [Math.min(0.25, 0.16 * tr.intensity), 0.3]
  let v = 0
  for (const s of starts) if (s > 0.2 && s < dur - 0.2 && t >= s) v += Math.min(1, (t - s) / 0.05) * Math.exp(-(t - s) / decay)
  return Math.min(0.85, amp * v)
}

export function youtubeThumb(url: string): string | null {
  const m = url.match(/(?:youtu\.be\/|v=|shorts\/|embed\/)([\w-]{11})/)
  return m ? `https://i.ytimg.com/vi/${m[1]}/hqdefault.jpg` : null
}
