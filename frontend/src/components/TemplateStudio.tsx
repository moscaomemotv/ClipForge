import { useEffect, useMemo, useRef, useState } from 'react'
import { Check, Copy, Heart, ImagePlus, LayoutTemplate, MessageCircle, Pause, Play, RotateCcw, Save, Send, ShieldCheck, Sparkles, X } from 'lucide-react'
import { Player, type PlayerRef } from '@remotion/player'
import { Overlay } from '../motion/Overlay'
import { FPS, H as CH, W as CW, type MotionContent } from '../motion/types'
import { engine } from '../lib/api'
import { CaptionText, hexA } from './Captions'
import { Field, Range, Toggle } from './ui'
import {
  BUNDLED_TEMPLATES, FONTS, SAMPLE_HOOK, applyBrand, brandsApi, buildBlocks, choiceFrom, flashAt, loadTemplates, sampleWords,
  saveTemplate, uploadImage, zoomAt, zoomEvents, type Brand, type Motion, type Reframe, type Template, type TemplateChoice,
} from '../lib/templates'

/**
 * Galeria de templates + preview 9:16 animado + ajustes rapidos.
 * Reutilizavel: Cortes usa tudo; Legendas/Auto-Editor podem esconder o enquadramento (showReframe=false).
 */
export function TemplateStudio({ value, onChange, background, showReframe = true, hookSample }: {
  value: TemplateChoice | null; onChange: (c: TemplateChoice) => void
  background?: string | null; showReframe?: boolean; hookSample?: string
}) {
  const [list, setList] = useState<Template[]>(BUNDLED_TEMPLATES)
  const [cat, setCat] = useState<string>('Todos')
  const [tab, setTab] = useState<'legenda' | 'motion' | 'gancho' | 'conteúdo' | 'enquadramento'>('legenda')
  const [brands, setBrands] = useState<Brand[]>([])
  useEffect(() => { loadTemplates().then(setList); brandsApi.list().then(setBrands).catch(() => {}) }, [])
  const current = list.find((t) => t.id === value?.id) ?? null
  // primeira vez (ou template apagado): escolhe o primeiro da lista
  useEffect(() => {
    if (list.length && (!value || !list.some((t) => t.id === value.id))) onChange(choiceFrom(list[0]))
  }, [list, value?.id])

  const cats = useMemo(() => ['Todos', ...new Set(list.map((t) => t.niche))], [list])
  const shown = cat === 'Todos' ? list : list.filter((t) => t.niche === cat)
  if (!value) return null

  const setCap = (k: string, v: any) => onChange({ ...value, caption: { ...value.caption, [k]: v } })
  const setMo = <K extends keyof Motion>(k: K, patch: Partial<Motion[K]>) =>
    onChange({ ...value, motion: { ...value.motion, [k]: { ...value.motion[k], ...patch } } })
  const edited = current && !sameChoice(choiceFrom(current, value), value)
  const brand = brands.find((b) => b.id === value.brand_id) ?? null
  const pick = (t: Template) => { const c = choiceFrom(t, value); onChange(brand ? applyBrand(c, brand) : c) }
  const hasLayers = !!current?.layers.length
  const tabs = ['legenda', 'motion', 'gancho', ...(hasLayers ? ['conteúdo'] : []), ...(showReframe ? ['enquadramento'] : [])]

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div className="grid min-w-0 content-start gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="label mr-1 flex items-center gap-1.5"><LayoutTemplate className="h-3.5 w-3.5" />Templates</span>
          {cats.map((c) => (
            <button key={c} onClick={() => setCat(c)}
              className={`rounded-full border px-3 py-1 text-xs font-semibold transition ${cat === c
                ? 'border-cyan-300 bg-cyan-400/15 text-cyan-100' : 'border-slate-600/60 text-slate-400 hover:border-slate-400'}`}>{c}</button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {shown.map((t) => <TemplateCard key={t.id} t={t} selected={t.id === value.id} onClick={() => pick(t)} />)}
        </div>

        <div className="glass p-4">
          <div className="mb-4 flex flex-wrap items-center gap-1.5">
            {tabs.map((k) => (
              <button key={k} onClick={() => setTab(k as typeof tab)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold uppercase tracking-wider transition ${tab === k
                  ? 'bg-gradient-to-r from-cyan-400/25 to-fuchsia-500/25 text-cyan-100' : 'text-slate-400 hover:bg-white/5'}`}>{k}</button>
            ))}
            <span className="ml-auto flex items-center gap-2">
              <select className="field !w-auto !py-1 text-xs" title="Perfil de marca (cores, fonte, logo e volume)" value={value.brand_id ?? ''}
                onChange={(e) => {
                  const b = brands.find((x) => x.id === e.target.value)
                  onChange(b ? applyBrand(value, b) : { ...value, brand_id: null })
                }}>
                <option value="">Sem marca</option>
                {brands.map((b) => <option key={b.id} value={b.id}>Marca: {b.name}</option>)}
              </select>
              {edited && current && (
                <button className="btn btn-ghost !px-2.5 !py-1 text-xs" onClick={() => onChange(choiceFrom(current, value))}>
                  <RotateCcw className="h-3.5 w-3.5" />Restaurar
                </button>
              )}
            </span>
          </div>

          {tab === 'legenda' && (
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Cor de destaque"><input type="color" className="field h-10 p-1" value={value.caption.highlight} onChange={(e) => setCap('highlight', e.target.value.toUpperCase())} /></Field>
              <Field label="Cor do texto"><input type="color" className="field h-10 p-1" value={value.caption.primary} onChange={(e) => setCap('primary', e.target.value.toUpperCase())} /></Field>
              <Field label="Fonte">
                <select className="field" value={value.caption.font} onChange={(e) => setCap('font', e.target.value)}>
                  {FONTS.map((f) => <option key={f} style={{ fontFamily: f }}>{f}</option>)}
                </select>
              </Field>
              <Field label="Animação">
                <select className="field" value={value.caption.animation} onChange={(e) => setCap('animation', e.target.value)}>
                  <option value="pop">Pop (palavra ativa cresce)</option>
                  <option value="highlight">Destaque da palavra</option>
                  <option value="karaoke">Karaokê</option>
                  <option value="word">Uma palavra por vez</option>
                  <option value="fade">Fade</option>
                  <option value="none">Estática</option>
                </select>
              </Field>
              <Range label="Tamanho" value={value.caption.size} min={30} max={170} onChange={(v) => setCap('size', v)} />
              <Range label="Palavras por bloco" value={value.caption.words_per_block} min={1} max={10} onChange={(v) => setCap('words_per_block', v)} />
              <Field label="Posição">
                <Chips value={value.caption.position} onChange={(v) => setCap('position', v)}
                  options={[['top', 'Topo'], ['middle', 'Centro'], ['bottom', 'Embaixo']]} />
              </Field>
              <Range label="Brilho neon" value={value.caption.glow ?? 0} min={0} max={16} onChange={(v) => setCap('glow', v)} />
              <div className="grid grid-cols-2 sm:col-span-2">
                <Toggle label="CAIXA ALTA" checked={!!value.caption.uppercase} onChange={(v) => setCap('uppercase', v)} />
                <Toggle label="Caixa de fundo" checked={!!value.caption.box} onChange={(v) => setCap('box', v)} />
              </div>
            </div>
          )}

          {tab === 'motion' && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Zoom">
                <Chips value={value.motion.zoom.mode} onChange={(v) => setMo('zoom', { mode: v as any })}
                  options={[['none', 'Sem'], ['punch', 'Punch-in'], ['pulse', 'Pulso'], ['push', 'Push lento'], ['drift', 'Respira']]} />
              </Field>
              <Range label="Intensidade do zoom" value={value.motion.zoom.intensity} min={0} max={2} step={0.05} onChange={(v) => setMo('zoom', { intensity: v })} />
              <Range label="Ritmo (1 movimento a cada)" value={value.motion.zoom.interval} min={1.5} max={8} step={0.1} unit="s" onChange={(v) => setMo('zoom', { interval: v })} />
              <div className="grid gap-1">
                <Field label="Brilho nas batidas">
                  <Chips value={value.motion.transition.type} onChange={(v) => setMo('transition', { type: v as any })}
                    options={[['none', 'Sem'], ['flash', 'Flash suave'], ['glow', 'Brilho leve']]} />
                </Field>
                {value.motion.transition.type !== 'none' && (
                  <Range label="Força do brilho" value={value.motion.transition.intensity} min={0.1} max={1} step={0.05} onChange={(v) => setMo('transition', { intensity: v })} />
                )}
              </div>
              <div className="grid gap-2 sm:col-span-2 sm:grid-cols-3 sm:items-end">
                <Toggle label="Barra de progresso" checked={value.motion.progress_bar.enabled} onChange={(v) => setMo('progress_bar', { enabled: v })} />
                <Field label="Cor da barra"><input type="color" className="field h-10 p-1" value={value.motion.progress_bar.color} onChange={(e) => setMo('progress_bar', { color: e.target.value.toUpperCase() })} /></Field>
                <Chips value={value.motion.progress_bar.position} onChange={(v) => setMo('progress_bar', { position: v as any })}
                  options={[['top', 'Topo'], ['bottom', 'Base']]} />
              </div>
              <Range label="Espessura da barra" value={value.motion.progress_bar.height} min={4} max={40} unit="px" onChange={(v) => setMo('progress_bar', { height: v })} />
            </div>
          )}

          {tab === 'gancho' && (
            <div className="grid gap-3 sm:grid-cols-2">
              <Toggle label="Título/gancho no topo" hint="Aparece nos primeiros segundos de cada corte"
                checked={value.motion.hook.enabled} onChange={(v) => setMo('hook', { enabled: v })} />
              <Field label="Texto do gancho" hint="Deixe 'auto' para usar o título de cada corte">
                <input className="field" value={value.motion.hook.text} onChange={(e) => setMo('hook', { text: e.target.value || 'auto' })} />
              </Field>
              <Field label="Estilo">
                <Chips value={value.motion.hook.style} onChange={(v) => setMo('hook', { style: v as any })}
                  options={[['box', 'Tarja'], ['plain', 'Simples'], ['glow', 'Neon']]} />
              </Field>
              <Range label="Duração" value={value.motion.hook.duration} min={1} max={8} step={0.5} unit="s" onChange={(v) => setMo('hook', { duration: v })} />
              <Field label="Cor da tarja / brilho"><input type="color" className="field h-10 p-1" value={value.motion.hook.bg} onChange={(e) => setMo('hook', { bg: e.target.value.toUpperCase() })} /></Field>
              <Field label="Cor do texto"><input type="color" className="field h-10 p-1" value={value.motion.hook.color} onChange={(e) => setMo('hook', { color: e.target.value.toUpperCase() })} /></Field>
              <Field label="Fonte do gancho">
                <select className="field" value={value.motion.hook.font} onChange={(e) => setMo('hook', { font: e.target.value })}>
                  {FONTS.map((f) => <option key={f}>{f}</option>)}
                </select>
              </Field>
              <Range label="Tamanho do gancho" value={value.motion.hook.size} min={30} max={120} onChange={(v) => setMo('hook', { size: v })} />
            </div>
          )}

          {tab === 'conteúdo' && current && (
            <ContentPanel template={current} content={value.content ?? {}} onChange={(content) => onChange({ ...value, content })} />
          )}

          {tab === 'enquadramento' && showReframe && (
            <div className="grid gap-2 sm:grid-cols-2">
              {([
                ['auto', 'Seguir o rosto', 'Câmera virtual acompanha quem fala'],
                ['center', 'Centralizado', 'Corte fixo no meio do quadro'],
                ['fit', 'Inteiro + fundo desfocado', 'Mostra o 16:9 todo, estilo notícia'],
                ['split', 'Split podcast', 'Lado esquerdo em cima, direito embaixo'],
              ] as [Reframe, string, string][]).map(([id, label, hint]) => (
                <button key={id} onClick={() => onChange({ ...value, reframe: id })}
                  className={`rounded-xl border p-3 text-left transition ${value.reframe === id
                    ? 'border-cyan-300 bg-cyan-400/10' : 'border-slate-600/50 hover:border-slate-400'}`}>
                  <span className="block text-sm font-semibold">{label}</span>
                  <span className="text-xs text-slate-400">{hint}</span>
                </button>
              ))}
            </div>
          )}
          <SaveBar value={value} current={current} onSaved={(t) => { setList((l) => [...l.filter((x) => x.id !== t.id), t]); onChange(choiceFrom(t, value)) }} />
        </div>
      </div>

      <div className="lg:sticky lg:top-4 lg:self-start">
        <PhonePreview choice={value} template={current} brand={brand} background={background} hookSample={hookSample} name={current?.name ?? value.id} />
      </div>
    </div>
  )
}

function Chips({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: [string, string][] }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map(([id, label]) => (
        <button key={id} type="button" onClick={() => onChange(id)}
          className={`rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition ${value === id
            ? 'border-cyan-300 bg-cyan-400/15 text-cyan-100' : 'border-slate-600/60 text-slate-300 hover:border-slate-400'}`}>{label}</button>
      ))}
    </div>
  )
}

function TemplateCard({ t, selected, onClick }: { t: Template; selected: boolean; onClick: () => void }) {
  const c = t.caption
  // frase do proprio template (cada nicho mostra a sua), so as 2 primeiras palavras
  const [w1, w2] = (t.sample || 'isso muda').replace(/[!?.,]/g, '').split(/\s+/)
  return (
    <button onClick={onClick} className={`group relative overflow-hidden rounded-2xl border p-3 text-left transition
      ${selected ? 'border-transparent' : 'border-slate-600/40 hover:border-slate-400/70'}`}
      style={selected ? { boxShadow: `0 0 0 2px ${t.accent}, 0 0 28px -6px ${t.accent}` } : undefined}>
      <div className="relative mb-2.5 flex h-24 items-center justify-center overflow-hidden rounded-xl"
        style={{ background: `radial-gradient(120% 90% at 50% 0%, ${hexA(t.accent, 0.35)}, #070b16 70%)` }}>
        {t.motion.hook.enabled && (
          <span className="absolute left-1/2 top-2 -translate-x-1/2 whitespace-nowrap rounded px-1.5 text-[9px] font-bold"
            style={{ background: t.motion.hook.style === 'box' ? t.motion.hook.bg : undefined, color: t.motion.hook.style === 'box' ? t.motion.hook.color : '#fff',
              fontFamily: `"${t.motion.hook.font}"`, textShadow: t.motion.hook.style === 'glow' ? `0 0 6px ${t.motion.hook.bg}` : undefined }}>GANCHO</span>
        )}
        <span style={{
          fontFamily: `"${c.font}"`, fontSize: 22, fontWeight: c.bold ? 800 : 400, color: c.primary,
          textTransform: c.uppercase ? 'uppercase' : 'none', WebkitTextStroke: c.box || !c.outline ? undefined : `2px ${c.outline_color}`,
          paintOrder: 'stroke fill', background: c.box ? hexA(c.box_color, c.box_opacity) : undefined,
          padding: c.box ? '2px 8px' : undefined, borderRadius: 6,
          textShadow: c.glow ? `0 0 8px ${c.outline_color}, 0 0 16px ${c.outline_color}` : undefined,
        }}>
          {w1} <span style={{ color: c.highlight }}>{w2}</span>
        </span>
        <span className="absolute bottom-1.5 left-2 rounded bg-black/55 px-1.5 text-[9px] font-semibold uppercase tracking-wider text-slate-200">{t.niche}</span>
        {t.motion.progress_bar.enabled && (
          <span className={`absolute left-0 h-1 w-3/5 ${t.motion.progress_bar.position === 'top' ? 'top-0' : 'bottom-0'}`}
            style={{ background: t.motion.progress_bar.color }} />
        )}
        {selected && <span className="absolute right-1.5 top-1.5 rounded-full p-0.5" style={{ background: t.accent }}><Check className="h-3 w-3 text-slate-950" /></span>}
      </div>
      <p className="text-sm font-semibold leading-tight">{t.name}</p>
      <p className="mt-1 line-clamp-2 text-[11px] leading-snug text-slate-400">{t.description}</p>
      <div className="mt-2 flex flex-wrap gap-1">
        {t.tags.slice(0, 3).map((g) => <span key={g} className="rounded bg-white/5 px-1.5 py-0.5 text-[10px] text-slate-300">{g}</span>)}
      </div>
    </button>
  )
}

function SaveBar({ value, current, onSaved }: { value: TemplateChoice; current: Template | null; onSaved: (t: Template) => void }) {
  const [name, setName] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const json = () => JSON.stringify({
    id: slug(name || `${value.id}-meu`), name: name || `${current?.name ?? value.id} (meu)`, niche: 'Meus templates', category: 'Meus templates',
    description: current?.description ?? '', tags: current?.tags ?? [], accent: value.caption.highlight,
    reframe: value.reframe, caption: Object.fromEntries(Object.entries(value.caption).filter(([k]) => k !== 'preset')),
    motion: value.motion,
    ...(current?.layers.length ? { layers: current.layers } : {}),
    ...(current?.slot ? { layout: { video: current.slot } } : {}),
  }, null, 2)
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-white/5 pt-3">
      <input className="field !w-auto flex-1 !py-1.5" placeholder="Nome para salvar como meu template" value={name} onChange={(e) => setName(e.target.value)} />
      <button className="btn btn-ghost !py-1.5 text-xs" disabled={!name.trim()} onClick={async () => {
        try { onSaved(await saveTemplate(JSON.parse(json()))); setMsg('Salvo na pasta templates'); setName('') }
        catch (e: any) { setMsg('Não salvou: ' + (e.message || 'motor desligado')) }
      }}><Save className="h-3.5 w-3.5" />Salvar</button>
      <button className="btn btn-ghost !py-1.5 text-xs" title="Copia o JSON do template atual"
        onClick={() => navigator.clipboard.writeText(json()).then(() => setMsg('JSON copiado'))}><Copy className="h-3.5 w-3.5" />JSON</button>
      {msg && <span className="w-full text-xs text-slate-400">{msg}</span>}
    </div>
  )
}

/** Compara escolhas ignorando ordem de chaves e o campo interno "preset". */
function sameChoice(a: TemplateChoice, b: TemplateChoice) {
  const norm = (c: TemplateChoice) => stable({ ...c, caption: { ...c.caption, preset: undefined } })
  return norm(a) === norm(b)
}
const stable = (v: any): string => (v && typeof v === 'object' && !Array.isArray(v)
  ? `{${Object.keys(v).filter((k) => v[k] !== undefined).sort().map((k) => `${k}:${stable(v[k])}`).join(',')}}`
  : JSON.stringify(v))

const slug = (s: string) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

// ------------------------------------------------------------------ preview

type SafeZone = 'off' | 'reels' | 'tiktok' | 'shorts'
/** Areas cobertas pela interface de cada app (em % da tela 9:16). Aproximadas a partir dos apps atuais. */
const SAFE: Record<Exclude<SafeZone, 'off'>, { top: number; bottom: number; right: { x: number; y0: number; y1: number } }> = {
  reels: { top: 7, bottom: 18, right: { x: 86, y0: 50, y1: 88 } },
  tiktok: { top: 8.5, bottom: 20, right: { x: 85, y0: 38, y1: 82 } },
  shorts: { top: 8, bottom: 22, right: { x: 84, y0: 45, y1: 86 } },
}

export function PhonePreview({ choice, template, brand, background, hookSample, name }: {
  choice: TemplateChoice; template?: Template | null; brand?: Brand | null
  background?: string | null; hookSample?: string; name?: string
}) {
  const box = useRef<HTMLDivElement>(null)
  const player = useRef<PlayerRef>(null)
  const [w, setW] = useState(270)
  const [t, setT] = useState(0)
  const [playing, setPlaying] = useState(true)
  const [safe, setSafe] = useState<SafeZone>(() => (localStorage.getItem('clipforge.safezone') as SafeZone) || 'off')
  useEffect(() => { localStorage.setItem('clipforge.safezone', safe) }, [safe])
  const cap = choice.caption
  const mo = choice.motion
  const layers = template?.layers ?? []
  const slot = layers.length ? template?.slot ?? null : null

  const words = useMemo(() => sampleWords(template?.sample || undefined), [template?.sample])
  const dur = words[words.length - 1].e + 1.2
  const blocks = useMemo(() => buildBlocks(words, cap.words_per_block, cap.max_chars), [words, cap.words_per_block, cap.max_chars])
  const zev = useMemo(() => zoomEvents(words, dur, mo.zoom), [words, dur, mo.zoom])
  const hookText = mo.hook.text.trim().toLowerCase() === 'auto' ? (hookSample || SAMPLE_HOOK) : mo.hook.text
  const content = useMemo<MotionContent>(() => {
    const c = choice.content ?? {}
    return { ...c, stats: c.stats?.map((x) => ({ ...x, image: x?.image ? engine(x.image) : x?.image })) }
  }, [choice.content])
  const inputProps = useMemo(() => ({ layers, slot, words, duration: dur, title: hookSample || SAMPLE_HOOK, content }),
    [layers, slot, words, dur, hookSample, content])

  useEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(() => setW(el.clientWidth))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  useEffect(() => { setT(0) }, [choice.id])
  useEffect(() => {
    if (!playing) return
    let raf = 0
    let last = performance.now()
    const tick = (now: number) => {
      setT((x) => (x + (now - last) / 1000) % dur)
      last = now
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, dur])
  // o Player do Remotion fica parado e segue o relogio do preview (legenda, zoom e camadas no mesmo tempo)
  useEffect(() => { player.current?.seekTo(Math.min(Math.round(t * FPS), Math.ceil(dur * FPS) - 1)) }, [t, dur, layers.length])

  const scale = w / 1080
  const zoom = zoomAt(t, zev)
  const flash = flashAt(t, zev, dur, mo.transition, mo.zoom.interval)
  const blockIdx = blocks.findIndex((b) => t >= b.s && t < b.e)
  const hook = mo.hook
  const hookOn = hook.enabled && t >= 0.05 && t < 0.05 + hook.duration
  const bh = Math.max(2, mo.progress_bar.height * scale)
  const pct = (v: number, of: number) => `${(v / of) * 100}%`
  const zone = safe !== 'off' ? SAFE[safe] : null
  const capBottom = cap.position === 'bottom' ? cap.margin_v : cap.position === 'middle' ? 50 : 100 - cap.margin_v
  const warn = zone && ((cap.position === 'bottom' && capBottom < zone.bottom)
    || (hook.enabled && hook.position_v < zone.top) || (cap.position === 'top' && cap.margin_v < zone.top))

  return (
    <div className="grid justify-items-center gap-3">
      <div className="flex w-full items-center justify-between text-xs text-slate-400">
        <span className="flex items-center gap-1.5"><Sparkles className="h-3.5 w-3.5 text-cyan-300" />Preview ao vivo</span>
        <span className="truncate font-semibold text-slate-200">{name}</span>
      </div>
      <div className="w-full max-w-[300px] rounded-[2.2rem] border border-slate-500/40 bg-black p-2 shadow-[0_0_50px_-12px_rgba(34,211,238,.45)]">
        <div ref={box} className="relative aspect-[9/16] w-full overflow-hidden rounded-[1.7rem] bg-slate-900">
          {slot ? (
            <div className="absolute overflow-hidden bg-black" style={{ left: pct(slot.x, CW), top: pct(slot.y, CH), width: pct(slot.w, CW), height: pct(slot.h, CH), borderRadius: (slot.radius ?? 0) * scale }}>
              <div className="absolute inset-0" style={{ transform: `scale(${zoom})` }}>
                <Scene reframe={choice.reframe === 'split' ? 'center' : choice.reframe} background={background} t={t} />
              </div>
            </div>
          ) : (
            <div className="absolute inset-0" style={{ transform: `scale(${zoom})`, transformOrigin: '50% 50%' }}>
              <Scene reframe={choice.reframe} background={background} t={t} />
            </div>
          )}
          {layers.length > 0 && (
            <div className="pointer-events-none absolute inset-0">
              <Player ref={player} component={Overlay} inputProps={inputProps} durationInFrames={Math.ceil(dur * FPS)}
                compositionWidth={CW} compositionHeight={CH} fps={FPS} style={{ width: '100%', height: '100%' }}
                controls={false} clickToPlay={false} doubleClickToFullscreen={false} spaceKeyToPlayOrPause={false} />
            </div>
          )}
          {flash > 0 && <div className="absolute inset-0 bg-white" style={{ opacity: flash }} />}
          {mo.progress_bar.enabled && (
            <div className="absolute left-0 right-0" style={{ [mo.progress_bar.position === 'top' ? 'top' : 'bottom']: 0, height: bh, background: 'rgba(0,0,0,.35)' }}>
              <div className="h-full" style={{ width: `${(t / dur) * 100}%`, background: mo.progress_bar.color }} />
            </div>
          )}
          {brand?.logo && (
            <img src={engine(brand.logo)} alt="" className="absolute" style={{
              width: `${brand.logo_size}%`, opacity: brand.logo_opacity,
              [brand.logo_position.startsWith('top') ? 'top' : 'bottom']: (brand.logo_position.startsWith('top') ? 100 : 120) * scale,
              [brand.logo_position.endsWith('left') ? 'left' : 'right']: 40 * scale }} />
          )}
          {hookOn && <HookView hook={hook} text={hookText} scale={scale} />}
          {blockIdx >= 0 && <CaptionText block={blocks[blockIdx]} blockKey={blockIdx} t={t} style={cap} scale={scale} />}
          {zone ? <SafeOverlay zone={zone} /> : <AppChrome />}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <button className="btn btn-ghost !px-3 !py-1.5" onClick={() => setPlaying((p) => !p)} title={playing ? 'Pausar' : 'Tocar'}>
          {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
        </button>
        <button className="btn btn-ghost !px-3 !py-1.5" onClick={() => setT(0)} title="Do começo"><RotateCcw className="h-4 w-4" /></button>
        <input type="range" className="!w-40" min={0} max={dur} step={0.01} value={t} onChange={(e) => { setPlaying(false); setT(+e.target.value) }} />
        <span className="w-10 font-mono text-xs text-slate-400">{t.toFixed(1)}s</span>
      </div>
      <div className="flex flex-wrap items-center justify-center gap-1.5">
        <span className="label flex items-center gap-1"><ShieldCheck className="h-3.5 w-3.5" />Zona segura</span>
        <Chips value={safe} onChange={(v) => setSafe(v as SafeZone)} options={[['off', 'Off'], ['reels', 'Reels'], ['tiktok', 'TikTok'], ['shorts', 'Shorts']]} />
      </div>
      {warn && <p className="rounded-lg border border-amber-400/30 bg-amber-950/40 px-3 py-1.5 text-center text-xs text-amber-200">A legenda ou o gancho estão embaixo dos botões do app. Suba a posição.</p>}
      <p className="text-center text-[11px] text-slate-500">Simulação. O corte final usa a fala real, o título de cada corte e o mesmo ritmo de zoom.</p>
    </div>
  )
}

function SafeOverlay({ zone }: { zone: (typeof SAFE)['reels'] }) {
  const red = 'rgba(244,63,94,.28)'
  return (
    <div className="pointer-events-none absolute inset-0">
      <div className="absolute inset-x-0 top-0 border-b border-dashed border-rose-300/70" style={{ height: `${zone.top}%`, background: red }} />
      <div className="absolute inset-x-0 bottom-0 border-t border-dashed border-rose-300/70" style={{ height: `${zone.bottom}%`, background: red }} />
      <div className="absolute right-0 border-l border-dashed border-rose-300/70" style={{ left: `${zone.right.x}%`, top: `${zone.right.y0}%`, bottom: `${100 - zone.right.y1}%`, background: red }} />
      <span className="absolute bottom-1 left-2 text-[9px] font-bold uppercase tracking-wider text-rose-100">área coberta pelo app</span>
    </div>
  )
}

function ContentPanel({ template, content, onChange }: { template: Template; content: MotionContent; onChange: (c: MotionContent) => void }) {
  const types = new Set(template.layers.map((l) => l.type))
  const list = content.list ?? []
  const stats = content.stats ?? []
  const setStat = (i: number, patch: Record<string, any>) => {
    const next = [0, 1].map((j) => ({ ...(stats[j] ?? {}) }))
    next[i] = { ...next[i], ...patch }
    onChange({ ...content, stats: next })
  }
  const defaults = (template.layers.find((l) => l.type === 'splitCompare') as any)?.items ?? []
  return (
    <div className="grid gap-4">
      <p className="text-xs text-slate-400">Textos e imagens das animações deste template. Campos vazios são preenchidos pelo roteiro da fala de cada corte: o ClipForge entende o que é dito (comparação, números, lista de passos) e gera os prints, os números e a lista no segundo em que são falados.</p>
      {types.has('neonTitle') && (
        <Field label="Título do topo" hint="Vazio = título de cada corte. As últimas palavras saem na fonte serifada.">
          <input className="field" value={content.title ?? ''} placeholder="ex.: Como o cérebro aprende rápido" onChange={(e) => onChange({ ...content, title: e.target.value })} />
        </Field>
      )}
      {types.has('numberedList') && (
        <div className="grid gap-2">
          <span className="label">Lista numerada (entra quando cada item é falado)</span>
          {[0, 1, 2, 3].map((i) => (
            <input key={i} className="field !py-1.5" placeholder={i < 3 ? `${i + 1}. automático` : `${i + 1}. (opcional)`} value={list[i] ?? ''}
              onChange={(e) => { const n = [...list]; n[i] = e.target.value; onChange({ ...content, list: n.map((x) => x ?? '') }) }} />
          ))}
        </div>
      )}
      {types.has('splitCompare') && (
        <div className="grid gap-3 sm:grid-cols-2">
          {[0, 1].map((i) => (
            <div key={i} className="grid gap-2 rounded-xl border border-white/10 p-3">
              <span className="label">Coluna {i + 1}</span>
              <input className="field !py-1.5" placeholder={defaults[i]?.label ?? 'Rótulo'} value={stats[i]?.label ?? ''} onChange={(e) => setStat(i, { label: e.target.value || undefined })} />
              <div className="grid grid-cols-2 gap-2">
                <input className="field !py-1.5" placeholder={defaults[i]?.stat ?? '487K'} value={stats[i]?.stat ?? ''} onChange={(e) => setStat(i, { stat: e.target.value || undefined })} />
                <input className="field !py-1.5" placeholder={defaults[i]?.sub ?? 'views'} value={stats[i]?.sub ?? ''} onChange={(e) => setStat(i, { sub: e.target.value || undefined })} />
              </div>
              <div className="flex items-center gap-2">
                <label className="btn btn-ghost !py-1.5 text-xs">
                  <ImagePlus className="h-3.5 w-3.5" />{stats[i]?.image ? 'Trocar print' : 'Enviar print'}
                  <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden"
                    onChange={async (e) => { const f = e.target.files?.[0]; if (f) setStat(i, { image: await uploadImage(f) }) }} />
                </label>
                {stats[i]?.image && (
                  <>
                    <img src={engine(stats[i]!.image!)} className="h-10 w-10 rounded object-cover" alt="" />
                    <button className="text-slate-400 hover:text-rose-300" title="Remover" onClick={() => setStat(i, { image: null })}><X className="h-4 w-4" /></button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      {(types.has('lineChart') || types.has('scriptCard') || types.has('neonIcons')) && (
        <p className="text-xs text-slate-500">Gráfico, ícones e card de roteiro seguem a fala sozinhos. Para mudar cenários, cores ou ícones, edite o JSON do template (botão JSON abaixo).</p>
      )}
    </div>
  )
}

function HookView({ hook, text, scale }: { hook: Motion['hook']; text: string; scale: number }) {
  const size = hook.size * scale
  const box = hook.style === 'box'
  return (
    <div className="absolute left-[6%] right-[6%] flex justify-center text-center" style={{ top: `${hook.position_v}%` }}>
      <div style={{ animation: 'cf-hook .25s ease-out', lineHeight: 1.35 }}>
        <span style={{
          fontFamily: `"${hook.font}"`, fontSize: size, fontWeight: 800, color: hook.color,
          textTransform: hook.uppercase ? 'uppercase' : 'none',
          background: box ? hook.bg : undefined, padding: box ? `${size * 0.12}px ${size * 0.3}px` : undefined,
          boxDecorationBreak: 'clone', WebkitBoxDecorationBreak: 'clone',
          WebkitTextStroke: hook.style === 'plain' ? `${5 * scale * 2}px #000` : undefined, paintOrder: 'stroke fill',
          textShadow: hook.style === 'glow' ? `0 0 ${10 * scale}px ${hook.bg}, 0 0 ${24 * scale}px ${hook.bg}` : undefined,
        }}>{text}</span>
      </div>
    </div>
  )
}

/** Fundo do preview: miniatura do video escolhido ou uma cena desenhada. */
function Scene({ reframe, background, t }: { reframe: Reframe; background?: string | null; t: number }) {
  if (reframe === 'split') {
    return (
      <div className="grid h-full grid-rows-2">
        <Panel background={background} pos="20% 40%" tint="#1e3a8a" t={t} />
        <div className="relative"><Panel background={background} pos="80% 40%" tint="#7c2d12" t={t + 1.3} />
          <div className="absolute inset-x-0 top-0 h-[3px] -translate-y-1/2 bg-black" /></div>
      </div>
    )
  }
  if (reframe === 'fit') {
    return (
      <div className="relative h-full">
        <div className="absolute inset-0 scale-110 blur-xl brightness-75"><Panel background={background} pos="50% 50%" tint="#334155" t={t} /></div>
        <div className="absolute inset-x-0 top-1/2 aspect-video -translate-y-1/2"><Panel background={background} pos="50% 50%" tint="#334155" t={t} wide /></div>
      </div>
    )
  }
  return <Panel background={background} pos={reframe === 'center' ? '50% 40%' : '45% 35%'} tint="#312e81" t={t} />
}

function Panel({ background, pos, tint, t, wide }: { background?: string | null; pos: string; tint: string; t: number; wide?: boolean }) {
  if (background) {
    return <div className="h-full w-full bg-cover" style={{ backgroundImage: `url("${background}")`, backgroundPosition: pos }} />
  }
  const talk = 1 + Math.abs(Math.sin(t * 9)) * 0.06
  return (
    <div className="relative h-full w-full overflow-hidden" style={{ background: `radial-gradient(90% 60% at 50% 30%, ${tint}, #05070d 75%)` }}>
      <div className="absolute inset-0 opacity-30" style={{ backgroundImage: 'linear-gradient(rgba(255,255,255,.06) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.06) 1px,transparent 1px)', backgroundSize: '22px 22px' }} />
      <svg viewBox="0 0 100 100" preserveAspectRatio={wide ? 'xMidYMax meet' : 'xMidYMax slice'} className="absolute inset-0 h-full w-full">
        <ellipse cx="50" cy="104" rx="34" ry="30" fill="#0f172a" />
        <ellipse cx="50" cy="56" rx="13" ry="15.5" fill="#1e293b" />
        <ellipse cx="50" cy="66" rx={4} ry={1.6 * talk} fill="#0b1120" />
      </svg>
    </div>
  )
}

function AppChrome() {
  return (
    <div className="pointer-events-none absolute bottom-[14%] right-2 flex flex-col items-center gap-3 text-white/70">
      <Heart className="h-4 w-4" /><MessageCircle className="h-4 w-4" /><Send className="h-4 w-4" />
    </div>
  )
}
