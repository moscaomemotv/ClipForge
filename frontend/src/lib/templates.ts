import { engine, type Style } from './api'
import type { Layer, MotionContent, Slot } from '../motion/types'

export type Reframe = 'auto' | 'center' | 'fit' | 'split'
export type ZoomMode = 'none' | 'punch' | 'pulse' | 'push'

export type Motion = {
  zoom: { mode: ZoomMode; intensity: number; interval: number }
  transition: { type: 'flash' | 'none'; intensity: number }
  progress_bar: { enabled: boolean; color: string; height: number; position: 'top' | 'bottom' }
  hook: {
    enabled: boolean; text: string; duration: number; style: 'box' | 'plain' | 'glow'
    bg: string; color: string; font: string; size: number; position_v: number; uppercase: boolean
  }
}

export type Template = {
  id: string; name: string; category: string; description: string; tags: string[]; accent: string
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

export const FONTS = ['Montserrat', 'Montserrat ExtraBold', 'Montserrat Black', 'Anton', 'Bebas Neue', 'Poppins', 'Instrument Serif']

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
    id: t.id, name: t.name ?? t.id, category: t.category ?? 'Outros', description: t.description ?? '',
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

type ZEv = { s: number; e: number; z: number; ramp: number }

/** Mesma regra de backend/app/modules/clips/effects.py (zoom_events). */
export function zoomEvents(words: PWord[], dur: number, zoom: Motion['zoom']): ZEv[] {
  const { mode, intensity: k, interval: every } = zoom
  if (mode === 'none' || k <= 0) return []
  if (mode === 'push') return [{ s: 0, e: dur, z: 0.1 * k, ramp: -1 }]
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
    const hold = Math.min(1.6, every * 0.55)
    return taken.map((s) => ({ s: Math.max(0, s - 0.05), e: Math.min(dur, s + hold), z: 0.12 * k, ramp: 0.12 }))
  }
  return taken.map((s) => ({ s: Math.max(0, s - 0.02), e: Math.min(dur, s + 0.38), z: 0.06 * k, ramp: 0.1 }))
}

export function zoomAt(t: number, evs: ZEv[]) {
  let z = 1
  for (const p of evs) {
    if (p.ramp < 0) z += p.z * Math.min(1, t / Math.max(p.e, 0.1))
    else z += p.z * Math.min(1, Math.max(0, (t - p.s) / p.ramp)) * Math.min(1, Math.max(0, (p.e - t) / p.ramp))
  }
  return Math.min(1.4, z)
}

export function flashAt(t: number, evs: ZEv[], dur: number, tr: Motion['transition'], interval: number) {
  if (tr.type !== 'flash' || tr.intensity <= 0) return 0
  let starts = evs.filter((e) => e.ramp >= 0).map((e) => e.s)
  if (!starts.length) starts = Array.from({ length: Math.floor(dur / interval) }, (_, i) => (i + 1) * interval)
  const hit = starts.some((s) => s > 0.2 && t >= s && t < s + 0.07)
  return hit ? Math.min(0.85, 0.6 * tr.intensity) : 0
}

export function youtubeThumb(url: string): string | null {
  const m = url.match(/(?:youtu\.be\/|v=|shorts\/|embed\/)([\w-]{11})/)
  return m ? `https://i.ytimg.com/vi/${m[1]}/hqdefault.jpg` : null
}
