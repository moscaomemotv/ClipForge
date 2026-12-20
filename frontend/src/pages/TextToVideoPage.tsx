import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowDown, ArrowUp, AudioLines, ClipboardCheck, Download, Film, ImageIcon, Images, Lightbulb, Loader2, Mic, Plus,
  RefreshCw, Rocket, Save, Search, Sparkles, Trash2, Upload, Wand2, X } from 'lucide-react'
import { api, fmtTime, uploadTo, type Platform, type T2VCandidate, type T2VOptions, type T2VProject, type T2VScene } from '../lib/api'
import { useJob } from '../lib/useJob'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'
import { QualityReview } from '../components/QualityReview'
import { CopyBtn, PublishPanel } from '../components/Social'

const LAST = 'clipforge.t2v.last'
const TYPE_COLOR: Record<string, string> = {
  hook: 'bg-fuchsia-500/80', list: 'bg-cyan-500/80', compare: 'bg-amber-500/80', negation: 'bg-rose-500/80',
  keyword: 'bg-emerald-500/80', image: 'bg-slate-600/80', clean: 'bg-slate-700/80',
}
const INTENSITY: Record<string, string> = { sutil: 'Sutil', equilibrada: 'Equilibrada', dinamica: 'Dinâmica' }
const PROVIDERS: Record<string, string> = {
  auto: 'Automático (pasta local → Pexels → Pixabay → Openverse → ícone)', local: 'Só pasta local', pexels: 'Pexels',
  pixabay: 'Pixabay', openverse: 'Openverse (sem chave)', icon: 'Ícones do tema (offline)', ai: 'IA de imagem (conector)',
}

/** Texto para Video: roteiro -> narracao (edge-tts com tempo por palavra) -> storyboard editavel -> video pronto. */
export function TextToVideoPage({ platforms }: { platforms: Platform[] }) {
  const [opts, setOpts] = useState<T2VOptions | null>(null)
  const [error, setError] = useState<string | null>(null)
  // entrada
  const [kind, setKind] = useState<'script' | 'idea'>('script')
  const [text, setText] = useState('')
  const [title, setTitle] = useState('')
  const [format, setFormat] = useState<'9:16' | '16:9'>('9:16')
  const [template, setTemplate] = useState<string | null>('dark-grid-neon')
  const [intensity, setIntensity] = useState('equilibrada')
  const [narr, setNarr] = useState<'tts' | 'upload'>('tts')
  const [voice, setVoice] = useState('edge:pt-BR-FranciscaNeural')
  const [rate, setRate] = useState(0)
  const [pitch, setPitch] = useState(0)
  const [audio, setAudio] = useState<{ audio_id: string; seconds: number; name: string } | null>(null)
  const [uploading, setUploading] = useState(false)
  const [provider, setProvider] = useState('auto')
  const [music, setMusic] = useState<{ enabled: boolean; file: string; volume: number }>({ enabled: true, file: '', volume: 0.12 })
  const [sfxOn, setSfxOn] = useState(true)
  // projeto / storyboard
  const [project, setProject] = useState<T2VProject | null>(null)
  const [scenes, setScenes] = useState<T2VScene[]>([])
  const [dirty, setDirty] = useState(false)
  const [picker, setPicker] = useState<T2VScene | null>(null)
  const [recent, setRecent] = useState<{ id: string; title: string; format: string; scenes: number; thumb: string | null }[]>([])
  const [review, setReview] = useState(false)
  const [thumbSel, setThumbSel] = useState(0)

  const load = (p: T2VProject) => { setProject(p); setScenes(p.scenes); setDirty(false); localStorage.setItem(LAST, p.id) }
  const plan = useJob((j) => { load(j.result.project); if (j.result.notes?.length) setError(null) })
  const narrate = useJob((j) => load(j.result.project))
  const render = useJob(() => { setThumbSel(0); api.t2vProjects().then(setRecent).catch(() => {}) })
  const busy = plan.running || narrate.running || render.running
  const result = render.job?.status === 'done' ? render.job.result : null

  useEffect(() => {
    api.t2vOptions().then((o) => { setOpts(o); if (o.default_voice) setVoice(o.default_voice) }).catch((e) => setError(e.message))
    api.t2vProjects().then(setRecent).catch(() => {})
    const last = localStorage.getItem(LAST)
    if (last) api.t2vProject(last).then(load).catch(() => localStorage.removeItem(LAST))
  }, [])

  async function start() {
    setError(null)
    try {
      plan.setJob(await api.t2vPlan({
        text, input_kind: kind, title, format, template, intensity,
        voice: { ref: voice, rate, pitch }, audio_id: narr === 'upload' ? audio?.audio_id : null,
        images: { provider }, music: { ...music, file: music.file || null }, sfx: { enabled: sfxOn },
      }))
    } catch (e: any) { setError(e.message) }
  }
  async function sendAudio(f: File) {
    setUploading(true); setError(null)
    try { setAudio(await uploadTo('/api/t2v/audio', f)) } catch (e: any) { setError(e.message) } finally { setUploading(false) }
  }
  async function save(extra: any = {}): Promise<T2VProject | null> {
    if (!project) return null
    try {
      const p = await api.t2vSave(project.id, { scenes, ...extra })
      load(p)
      return p
    } catch (e: any) { setError(e.message); return null }
  }
  async function redoNarration() {
    const p = await save()
    if (p) narrate.setJob(await api.t2vNarrate(p.id))
  }
  async function doRender() {
    setError(null)
    const p = dirty ? await save() : project
    if (p) try { render.setJob(await api.t2vRender(p.id)) } catch (e: any) { setError(e.message) }
  }
  const edit = (id: string, patch: Partial<T2VScene>) => { setScenes((ss) => ss.map((s) => (s.id === id ? { ...s, ...patch } : s))); setDirty(true) }
  const move = (i: number, d: number) => {
    setScenes((ss) => { const n = [...ss]; const j = i + d; if (j < 0 || j >= n.length) return ss; [n[i], n[j]] = [n[j], n[i]]; return n }); setDirty(true)
  }
  const addAfter = (i: number) => {
    setScenes((ss) => [...ss.slice(0, i + 1), { id: '', type: 'image', start: 0, end: 0, text: 'Nova cena: escreva a fala aqui.', keyword: '', query: '', data: {},
      zoom: 'light', kenburns: 'in', transition: 'auto', enabled: true, image: null } as T2VScene, ...ss.slice(i + 1)]); setDirty(true)
  }
  const stale = scenes.some((s) => s.stale) || (dirty && project?.mode === 'tts')
  const total = useMemo(() => scenes.filter((s) => s.enabled).reduce((a, s) => a + (s.audio?.seconds ?? Math.max(0, s.end - s.start)) + 0.16, 0.25), [scenes])
  const nets = (project?.format ?? format) === '16:9' ? ['youtube', 'facebook'] : ['instagram', 'tiktok', 'youtube', 'facebook', 'kwai']

  return (
    <div className="grid gap-5">
      {/* 1. roteiro */}
      <div className="grid gap-5 xl:grid-cols-[1.35fr_1fr]">
        <Card title="Roteiro" icon={<Film className="h-5 w-5" />}
          right={<div className="flex rounded-lg bg-slate-900/60 p-1 text-xs">
            {(['script', 'idea'] as const).map((k) => (
              <button key={k} onClick={() => setKind(k)} className={`rounded-md px-3 py-1.5 font-semibold ${kind === k ? 'bg-cyan-400/20 text-cyan-100' : 'text-slate-400'}`}>
                {k === 'script' ? 'Roteiro completo' : 'Ideia curta'}
              </button>))}
          </div>}>
          <div className="grid gap-3">
            <Field label="Título do vídeo (opcional)"><input className="field" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Ex.: 3 erros que travam seus vídeos" /></Field>
            {narr === 'tts' && (
              <Field label={kind === 'script' ? 'Cole o roteiro (cada linha vira uma frase)' : 'Descreva a ideia em uma ou duas frases'}
                hint={kind === 'idea' ? 'Com o Ollama aberto no PC, a ideia vira roteiro por IA local. Sem ele, o app monta um roteiro-base para você ajustar no storyboard.'
                  : 'Use "Primeiro / Segundo", "antes / depois", "não faça" e números: o diretor transforma isso em lista, comparação, risco e destaque.'}>
                <textarea className="field min-h-48 font-mono text-sm" value={text} onChange={(e) => setText(e.target.value)} maxLength={12000}
                  placeholder={kind === 'script' ? 'Você está perdendo dinheiro com vídeos longos demais.\nPrimeiro: corte os silêncios do começo.\n...' : 'Como editar vídeos curtos que prendem a atenção'} />
              </Field>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Formato">
                <div className="grid grid-cols-2 gap-2">
                  {(['9:16', '16:9'] as const).map((f) => (
                    <button key={f} onClick={() => setFormat(f)} className={`rounded-xl border px-3 py-2 text-sm ${format === f ? 'border-cyan-400/70 bg-cyan-400/10 text-cyan-100' : 'border-slate-700/60 text-slate-300'}`}>
                      <b>{f}</b><span className="block text-[11px] text-slate-400">{f === '9:16' ? 'Reels, TikTok, Shorts' : 'YouTube'}</span>
                    </button>))}
                </div>
              </Field>
              <Field label="Intensidade da edição automática">
                <div className="grid grid-cols-3 gap-1.5">
                  {(opts?.intensities ?? Object.keys(INTENSITY)).map((k) => (
                    <button key={k} onClick={() => setIntensity(k)} className={`rounded-xl border px-2 py-2 text-xs font-semibold ${intensity === k ? 'border-fuchsia-400/70 bg-fuchsia-500/10 text-fuchsia-100' : 'border-slate-700/60 text-slate-300'}`}>{INTENSITY[k] ?? k}</button>))}
                </div>
              </Field>
            </div>
          </div>
        </Card>

        <Card title="Narração" icon={<Mic className="h-5 w-5" />}>
          <div className="mb-3 grid grid-cols-2 gap-2">
            <button onClick={() => setNarr('tts')} className={`rounded-xl border px-3 py-2 text-sm ${narr === 'tts' ? 'border-cyan-400/70 bg-cyan-400/10 text-cyan-100' : 'border-slate-700/60 text-slate-300'}`}><AudioLines className="mr-1 inline h-4 w-4" />Voz de IA</button>
            <button onClick={() => setNarr('upload')} className={`rounded-xl border px-3 py-2 text-sm ${narr === 'upload' ? 'border-cyan-400/70 bg-cyan-400/10 text-cyan-100' : 'border-slate-700/60 text-slate-300'}`}><Upload className="mr-1 inline h-4 w-4" />Meu áudio</button>
          </div>
          {narr === 'tts' ? (
            <div className="grid gap-3">
              <Field label="Voz" hint="Vozes Edge (online, grátis) dão o tempo exato de cada palavra. Piper e a sua voz clonada funcionam offline.">
                <select className="field" value={voice} onChange={(e) => setVoice(e.target.value)}>
                  {opts && Object.entries(opts.voices).sort(([a], [b]) => (b.startsWith('edge:') ? 1 : 0) - (a.startsWith('edge:') ? 1 : 0))
                    .map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                </select>
              </Field>
              <Range label="Velocidade" value={rate} min={-50} max={50} onChange={setRate} unit="%" />
              <Range label="Tom" value={pitch} min={-6} max={6} step={0.5} onChange={setPitch} unit=" st" />
            </div>
          ) : (
            <div className="grid gap-2">
              <label className="btn btn-ghost cursor-pointer justify-center">
                {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
                {audio ? 'Trocar áudio' : 'Enviar narração (MP3, WAV, M4A...)'}
                <input type="file" accept="audio/*,.mp3,.wav,.m4a,.ogg,.flac,.opus" hidden onChange={(e) => e.target.files?.[0] && sendAudio(e.target.files[0])} />
              </label>
              {audio && <p className="text-sm text-emerald-300">{audio.name} · {fmtTime(audio.seconds)}</p>}
              <p className="text-xs text-slate-500">O Whisper transcreve o seu áudio (tempo por palavra) e o app divide em cenas pela fala.</p>
            </div>
          )}
          <div className="mt-4 grid gap-3">
            <Field label="Imagens das cenas">
              <select className="field" value={provider} onChange={(e) => setProvider(e.target.value)}>
                {Object.entries(PROVIDERS).filter(([k]) => k !== 'ai' || opts?.ai.enabled).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            {opts && <p className="text-[11px] text-slate-500">
              Pasta local: {opts.images.local} arquivos · Pexels {opts.images.pexels ? 'ligado' : 'sem chave'} · Pixabay {opts.images.pixabay ? 'ligado' : 'sem chave'} · IA {opts.ai.enabled ? `ligada (${opts.ai.kind})` : 'desligada'}
            </p>}
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label="Trilha de fundo (auto-ducking)">
                <select className="field" value={music.enabled ? music.file : '__off'} onChange={(e) => setMusic({ ...music, enabled: e.target.value !== '__off', file: e.target.value === '__off' ? '' : e.target.value })}>
                  <option value="">Automática (assets/music)</option>
                  {opts?.music.map((m) => <option key={m} value={m}>{m}</option>)}
                  <option value="__off">Sem trilha</option>
                </select>
              </Field>
              <div className="pt-5"><Toggle label="Efeitos sonoros (whoosh, pop...)" checked={sfxOn} onChange={setSfxOn} /></div>
            </div>
          </div>
        </Card>
      </div>

      <Card title="Template (tema visual)" icon={<Sparkles className="h-5 w-5" />}
        right={<span className="text-xs text-slate-400">cores, fontes, fundo, legenda e efeitos</span>}>
        <div className="grid max-h-72 grid-cols-2 gap-2 overflow-auto pr-1 sm:grid-cols-3 lg:grid-cols-5">
          <ThemeCard active={template === null} onClick={() => setTemplate(null)} name="Padrão ClipForge" niche="Neutro" accent="#22D3EE" />
          {opts?.templates.map((t) => <ThemeCard key={t.id} active={template === t.id} onClick={() => setTemplate(t.id)} name={t.name} niche={t.niche} accent={t.accent} grid={t.dark_grid} font={t.font} />)}
        </div>
      </Card>

      <div className="flex flex-wrap items-center gap-3">
        <button className="btn btn-primary !px-6 !py-3" disabled={busy || (narr === 'upload' ? !audio : text.trim().split(/\s+/).length < 3)} onClick={start}>
          {kind === 'idea' && narr === 'tts' ? <Lightbulb className="h-5 w-5" /> : <Wand2 className="h-5 w-5" />}Gerar narração e storyboard
        </button>
        {recent.length > 0 && (
          <select className="field !w-auto" value="" onChange={(e) => e.target.value && api.t2vProject(e.target.value).then(load).catch((er) => setError(er.message))}>
            <option value="">Abrir projeto recente...</option>
            {recent.map((r) => <option key={r.id} value={r.id}>{r.title} · {r.format} · {r.scenes} cenas</option>)}
          </select>
        )}
      </div>
      <ErrorNote error={error} />
      <JobBar job={plan.job} />

      {/* 2. storyboard */}
      {project && (
        <Card title={`Storyboard · ${scenes.length} cenas · ~${fmtTime(total)}`} icon={<Images className="h-5 w-5" />}
          right={<div className="flex flex-wrap gap-2">
            {project.mode === 'tts' && <button className="btn btn-ghost" disabled={busy} onClick={redoNarration} title="Gera de novo só as cenas cujo texto mudou"><RefreshCw className="h-4 w-4" />Refazer narração</button>}
            <button className="btn btn-ghost" disabled={busy || !dirty} onClick={() => save()}><Save className="h-4 w-4" />Salvar</button>
            <button className="btn btn-primary" disabled={busy} onClick={doRender}><Rocket className="h-4 w-4" />Gerar vídeo</button>
          </div>}>
          <div className="mb-3 flex flex-wrap gap-2 text-xs text-slate-300">
            <Chip>{project.format}</Chip><Chip>tema: {project.theme?.name ?? 'Padrão'}</Chip><Chip>intensidade: {INTENSITY[project.intensity] ?? project.intensity}</Chip>
            <Chip>{project.mode === 'upload' ? 'áudio próprio' : `voz: ${opts?.voices[project.voice.ref] ?? project.voice.ref}`}</Chip>
            {project.planner && <Chip>cenas por: {project.planner === 'diretor' ? 'Diretor de Edição' : 'regras locais'}</Chip>}
            {stale && <span className="rounded-full bg-amber-400/15 px-2.5 py-1 text-amber-200">Texto mudou: a narração dessas cenas é refeita ao gerar o vídeo</span>}
          </div>
          {project.notes?.map((n) => <p key={n} className="mb-2 text-xs text-amber-200">{n}</p>)}
          <style>{KB_CSS}</style>
          <div className={`grid gap-3 ${project.format === '16:9' ? 'sm:grid-cols-2 xl:grid-cols-3' : 'grid-cols-2 lg:grid-cols-4 2xl:grid-cols-5'}`}>
            {scenes.map((s, i) => (
              <SceneCard key={s.id || `novo${i}`} s={s} i={i} n={scenes.length} format={project.format} opts={opts} disabled={busy}
                onEdit={(patch) => edit(s.id, patch)} onMove={(d) => move(i, d)} onAdd={() => addAfter(i)}
                onRemove={() => { setScenes((ss) => ss.filter((_, k) => k !== i)); setDirty(true) }}
                onPick={async () => { if (dirty || !s.id) { const p = await save(); if (!p) return; setPicker(p.scenes[i]) } else setPicker(s) }} />
            ))}
          </div>
          <JobBar job={narrate.job} />
        </Card>
      )}
      <JobBar job={render.job} />

      {/* 3. resultado */}
      {result && (
        <div className="grid gap-5 xl:grid-cols-[1fr_1fr]">
          <Card title="Vídeo pronto" icon={<Sparkles className="h-5 w-5" />}
            right={<div className="flex gap-2">
              <button className="btn btn-ghost" onClick={() => setReview(true)}><ClipboardCheck className="h-4 w-4" />Revisão rápida</button>
              <DownloadLink href={result.video}><Download className="h-4 w-4" />Baixar MP4</DownloadLink>
            </div>}>
            <video src={result.video} controls className={`mx-auto rounded-xl bg-black ${result.format === '16:9' ? 'w-full' : 'max-h-[70vh]'}`} />
            <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-300">
              <Chip>{fmtTime(result.duration)}</Chip><Chip>{result.sfx} efeitos sonoros</Chip>
              {result.music && <Chip>trilha: {result.music}</Chip>}
              <a className="rounded-full bg-slate-800/70 px-2.5 py-1 underline" href={result.timeline} target="_blank">timeline.json</a>
            </div>
            {result.notes?.map((n: string) => <p key={n} className="mt-2 text-xs text-amber-200">{n}</p>)}
            <p className="label mt-4">Capa / thumbnail</p>
            <div className="mt-2 grid grid-cols-4 gap-2">
              {result.thumbnails.map((t: any, i: number) => (
                <button key={t.url} onClick={() => setThumbSel(i)} className={`overflow-hidden rounded-xl ring-2 ${thumbSel === i ? 'ring-cyan-400' : 'ring-transparent hover:ring-slate-600'}`}>
                  <img src={t.url} className={`w-full object-cover ${t.layout === 'vertical' ? 'aspect-[9/16]' : 'aspect-video'}`} />
                </button>))}
            </div>
          </Card>
          <Card title="Redes sociais" icon={<Upload className="h-5 w-5" />}>
            <p className="label">Sugestões de título</p>
            <p className="mb-2 mt-1 text-sm text-slate-300">{result.post.titles.join(' · ')}</p>
            <div className="mb-3 flex items-center gap-2"><span className="label">Descrição</span><CopyBtn text={result.post.description} /></div>
            <PublishPanel video={result.video} platforms={platforms} allowed={nets} kind={result.format === '16:9' ? 'video' : 'short'}
              thumbnail={result.thumbnails[thumbSel]?.url} defaults={{ title: project?.title || result.post.titles[0], description: result.post.description, tags: result.post.tags }} />
          </Card>
        </div>
      )}
      {review && result && <QualityReview video={result.video} mediaId="" start={0} end={0} onClose={() => setReview(false)} />}
      {picker && project && <ImagePicker project={project} scene={picker} aiOn={!!opts?.ai.enabled} onClose={() => setPicker(null)} onDone={(p) => { load(p); setPicker(null) }} />}
    </div>
  )
}

const KB_CSS = `
@keyframes kb-in { from { transform: scale(1) } to { transform: scale(1.15) } }
@keyframes kb-out { from { transform: scale(1.15) } to { transform: scale(1) } }
@keyframes kb-left { from { transform: scale(1.15) translateX(6%) } to { transform: scale(1.15) translateX(-6%) } }
@keyframes kb-right { from { transform: scale(1.15) translateX(-6%) } to { transform: scale(1.15) translateX(6%) } }
@keyframes kb-up { from { transform: scale(1.15) translateY(6%) } to { transform: scale(1.15) translateY(-6%) } }
@keyframes kb-down { from { transform: scale(1.15) translateY(-6%) } to { transform: scale(1.15) translateY(6%) } }
.kb { animation-duration: 5s; animation-timing-function: linear; animation-iteration-count: infinite; animation-direction: alternate; }
`

function Chip({ children }: { children: React.ReactNode }) {
  return <span className="rounded-full bg-slate-800/70 px-2.5 py-1">{children}</span>
}

function ThemeCard({ active, onClick, name, niche, accent, grid, font }: { active: boolean; onClick: () => void; name: string; niche: string; accent: string; grid?: boolean; font?: string }) {
  return (
    <button onClick={onClick} className={`overflow-hidden rounded-xl border text-left transition ${active ? 'border-cyan-400/80 shadow-[0_0_20px_-6px_rgba(34,211,238,.7)]' : 'border-slate-700/60 hover:border-slate-500'}`}>
      <div className="relative h-14" style={{ background: grid ? `linear-gradient(${accent}22 1px, transparent 1px) 0 0/12px 12px, linear-gradient(90deg, ${accent}22 1px, #0b1020 1px) 0 0/12px 12px` : `radial-gradient(circle at 50% 60%, ${accent}55, #0b1020 70%)` }}>
        <span className="absolute bottom-1.5 left-2 rounded px-1.5 text-[11px] font-black uppercase text-slate-950" style={{ background: accent, fontFamily: font }}>Aa</span>
      </div>
      <div className="p-2"><p className="truncate text-xs font-semibold">{name}</p><p className="text-[10px] text-slate-500">{niche}</p></div>
    </button>
  )
}

function SceneCard({ s, i, n, format, opts, disabled, onEdit, onMove, onAdd, onRemove, onPick }: {
  s: T2VScene; i: number; n: number; format: string; opts: T2VOptions | null; disabled: boolean
  onEdit: (p: Partial<T2VScene>) => void; onMove: (d: number) => void; onAdd: () => void; onRemove: () => void; onPick: () => void
}) {
  const aud = useRef<HTMLAudioElement>(null)
  const dur = s.audio?.seconds ?? Math.max(0, s.end - s.start)
  const img = s.image
  return (
    <div className={`overflow-hidden rounded-xl border bg-slate-950/50 ${s.enabled ? 'border-slate-700/60' : 'border-slate-800 opacity-50'}`}>
      <div className={`relative overflow-hidden bg-black ${format === '16:9' ? 'aspect-video' : 'aspect-[9/12]'}`}>
        {img?.url && (img.kind === 'video'
          ? <video src={img.url} muted loop autoPlay playsInline className="h-full w-full object-cover" />
          : <img src={img.url} className="kb h-full w-full object-cover" style={{ animationName: `kb-${s.kenburns}` }} />)}
        {!img?.url && <div className="grid h-full place-items-center text-xs text-slate-500">sem imagem</div>}
        <span className="absolute left-2 top-2 rounded-md bg-black/70 px-1.5 py-0.5 text-[11px] font-bold">#{i + 1} · {dur.toFixed(1)} s</span>
        <span className={`absolute right-2 top-2 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${TYPE_COLOR[s.type] ?? 'bg-slate-700'}`}>{opts?.types[s.type] ?? s.type}</span>
        {s.stale && <span className="absolute bottom-2 left-2 rounded-md bg-amber-400/90 px-1.5 py-0.5 text-[10px] font-bold text-slate-950">narração desatualizada</span>}
        {img && <span className="absolute bottom-2 right-2 max-w-[60%] truncate rounded-md bg-black/60 px-1.5 py-0.5 text-[10px] text-slate-300" title={img.credit}>{img.source}</span>}
      </div>
      <div className="grid gap-2 p-2.5">
        <textarea className="field min-h-16 text-sm" value={s.text} onChange={(e) => onEdit({ text: e.target.value })} />
        <div className="grid grid-cols-2 gap-1.5">
          <input className="field !py-1 text-xs" value={s.keyword ?? ''} onChange={(e) => onEdit({ keyword: e.target.value })} placeholder="palavra-chave" title="Palavra-chave visual" />
          <select className="field !py-1 text-xs" value={s.type} onChange={(e) => onEdit({ type: e.target.value })} title="Elemento por cima da imagem">
            {opts && Object.entries(opts.types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="field !py-1 text-xs" value={s.kenburns} onChange={(e) => onEdit({ kenburns: e.target.value })} title="Movimento da imagem (Ken Burns)">
            {opts && Object.entries(opts.kenburns).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="field !py-1 text-xs" value={s.transition} onChange={(e) => onEdit({ transition: e.target.value })} title="Transição de entrada">
            {opts && Object.entries(opts.transitions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          <button className="btn btn-ghost !px-2 !py-1 text-xs" disabled={disabled} onClick={onPick}><ImageIcon className="h-3.5 w-3.5" />Trocar imagem</button>
          {s.audio?.url && <button className="btn btn-ghost !px-2 !py-1 text-xs" onClick={() => aud.current?.play()} title="Ouvir a fala desta cena"><AudioLines className="h-3.5 w-3.5" /></button>}
          {s.audio?.url && <audio ref={aud} src={s.audio.url} preload="none" />}
          <span className="flex-1" />
          <button className="text-slate-500 hover:text-slate-200 disabled:opacity-30" disabled={i === 0} onClick={() => onMove(-1)} title="Subir"><ArrowUp className="h-4 w-4" /></button>
          <button className="text-slate-500 hover:text-slate-200 disabled:opacity-30" disabled={i === n - 1} onClick={() => onMove(1)} title="Descer"><ArrowDown className="h-4 w-4" /></button>
          <button className="text-slate-500 hover:text-cyan-200" onClick={onAdd} title="Nova cena depois desta"><Plus className="h-4 w-4" /></button>
          <input type="checkbox" checked={s.enabled} onChange={(e) => onEdit({ enabled: e.target.checked })} title="Usar esta cena" />
          <button className="text-slate-500 hover:text-rose-300" onClick={onRemove} title="Apagar cena"><Trash2 className="h-4 w-4" /></button>
        </div>
      </div>
    </div>
  )
}

function ImagePicker({ project, scene, aiOn, onClose, onDone }: {
  project: T2VProject; scene: T2VScene; aiOn: boolean; onClose: () => void; onDone: (p: T2VProject) => void
}) {
  const [q, setQ] = useState(scene.query || scene.keyword || '')
  const [prov, setProv] = useState('auto')
  const [res, setRes] = useState<T2VCandidate[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [prompt, setPrompt] = useState('')
  async function search() {
    setBusy(true); setErr(null)
    try { const r = await api.t2vSearch(q, prov, project.format, scene.query_en ?? ''); setRes(r.results); if (!r.results.length) setErr('Nada encontrado (sem internet ou sem chave do banco de imagens). Tente outra palavra, envie uma imagem ou use o ícone do tema.') }
    catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  useEffect(() => { if (q) search() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  async function pick(body: any) {
    setBusy(true); setErr(null)
    try { onDone(await api.t2vPick(project.id, scene.id, body)) } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  async function upload(f: File) {
    setBusy(true); setErr(null)
    try { onDone(await uploadTo(`/api/t2v/projects/${project.id}/scenes/${scene.id}/upload`, f)) } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className="glass glass-hud grid max-h-[92vh] w-full max-w-4xl gap-3 overflow-auto p-5" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h3 className="font-hud text-xl tracking-wider text-cyan-200">Imagem da cena</h3>
          <button onClick={onClose}><X className="h-5 w-5" /></button>
        </div>
        <p className="text-sm text-slate-400">“{scene.text}”</p>
        <div className="flex flex-wrap gap-2">
          <input className="field flex-1" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && search()} placeholder="O que mostrar nesta cena" />
          <select className="field !w-auto" value={prov} onChange={(e) => setProv(e.target.value)}>
            {['auto', 'local', 'pexels', 'pixabay', 'openverse'].map((k) => <option key={k} value={k}>{k === 'auto' ? 'Todas as fontes' : PROVIDERS[k]}</option>)}
          </select>
          <button className="btn btn-primary" disabled={busy || !q.trim()} onClick={search}>{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}Buscar</button>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="btn btn-ghost cursor-pointer"><Upload className="h-4 w-4" />Enviar imagem/vídeo
            <input type="file" hidden accept="image/*,video/*" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} /></label>
          <button className="btn btn-ghost" disabled={busy} onClick={() => pick({ provider: 'icon' })}><Sparkles className="h-4 w-4" />Ícone do tema</button>
          {aiOn && <>
            <input className="field flex-1" value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Prompt da IA (opcional)" />
            <button className="btn btn-ghost" disabled={busy} onClick={() => pick({ provider: 'ai', prompt: prompt || undefined })}><Wand2 className="h-4 w-4" />Gerar com IA</button>
          </>}
        </div>
        <ErrorNote error={err} />
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-6">
          {res?.map((c) => (
            <button key={c.provider + c.id} disabled={busy} onClick={() => pick({ candidate: c })} title={c.credit}
              className="group relative overflow-hidden rounded-lg ring-2 ring-transparent hover:ring-cyan-400">
              <img src={c.thumb} loading="lazy" className={`w-full object-cover ${project.format === '16:9' ? 'aspect-video' : 'aspect-[9/14]'}`} />
              <span className="absolute bottom-1 left-1 rounded bg-black/70 px-1 text-[10px]">{c.provider}{c.kind === 'video' ? ' · vídeo' : ''}</span>
            </button>))}
        </div>
      </div>
    </div>
  )
}
