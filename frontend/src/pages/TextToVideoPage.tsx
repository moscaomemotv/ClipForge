import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowDown, ArrowUp, AudioLines, ClipboardCheck, Download, Film, ImageIcon, Images, Lightbulb, Loader2, Plus,
  RefreshCw, Rocket, Save, Search, Sparkles, Trash2, Upload, Wand2, X } from 'lucide-react'
import { api, fmtTime, uploadTo, type Platform, type T2VCandidate, type T2VOptions, type T2VProject, type T2VScene } from '../lib/api'
import { useJob } from '../lib/useJob'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'
import { QualityReview } from '../components/QualityReview'
import { CopyBtn, PublishPanel } from '../components/Social'
import { Advanced, Choice } from '../components/Choice'

const LAST = 'clipforge.t2v.last'
const TYPE_COLOR: Record<string, string> = {
  hook: 'bg-fuchsia-500/80', list: 'bg-cyan-500/80', compare: 'bg-amber-500/80', negation: 'bg-rose-500/80',
  keyword: 'bg-emerald-500/80', image: 'bg-slate-600/80', clean: 'bg-slate-700/80',
}
const INTENSITY: Record<string, string> = { sutil: 'Sutil', equilibrada: 'Equilibrada', dinamica: 'Dinâmica' }
const PROVIDERS: Record<string, string> = {
  auto: 'Fotos grátis da internet', local: 'Só as minhas imagens (assets/broll)', pexels: 'Pexels',
  pixabay: 'Pixabay', openverse: 'Openverse (sem chave)', icon: 'Só cartões com a palavra', ai: 'Figuras desenhadas por IA',
}

/** Texto para Video: roteiro -> narracao (edge-tts com tempo por palavra) -> storyboard editavel -> video pronto. */
export function TextToVideoPage({ platforms }: { platforms: Platform[] }) {
  const [opts, setOpts] = useState<T2VOptions | null>(null)
  const [error, setError] = useState<string | null>(null)
  // entrada
  const [source, setSource] = useState<'idea' | 'script' | 'audio'>('idea')
  const [idea, setIdea] = useState('')
  const [tone, setTone] = useState('dark')
  const [style, setStyle] = useState('')          // vazio = o estilo do tipo de video
  const [mood, setMood] = useState('')            // vazio = a trilha do tipo de video
  const [seconds, setSeconds] = useState(60)
  const [scriptNote, setScriptNote] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [title, setTitle] = useState('')
  const [format, setFormat] = useState<'9:16' | '16:9'>('9:16')
  const [template, setTemplate] = useState<string | null>('dark-grid-neon')
  const [intensity, setIntensity] = useState('equilibrada')
  const [voice, setVoice] = useState('edge:pt-BR-FranciscaNeural')
  const [rate, setRate] = useState(0)
  const [pitch, setPitch] = useState(0)
  const [audio, setAudio] = useState<{ audio_id: string; seconds: number; name: string } | null>(null)
  const [uploading, setUploading] = useState(false)
  const [provider, setProvider] = useState('auto')
  const [music, setMusic] = useState<{ enabled: boolean; file: string; volume: number }>({ enabled: true, file: '', volume: 0.2 })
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
  const plan = useJob((j) => {
    load(j.result.project)
    if (j.result.video) { setThumbSel(0); render.setJob(j) }      // "Criar video" ja traz o video pronto
    refreshOptions()
  })
  const script = useJob((j) => {
    setText(j.result.text); if (j.result.title) setTitle(j.result.title)
    setScriptNote(j.result.note); setSource('script'); refreshOptions()
  })
  const refreshOptions = () => {
    api.t2vOptions().then(setOpts).catch(() => {})
    api.t2vProjects().then(setRecent).catch(() => {})
  }
  const narrate = useJob((j) => load(j.result.project))
  const render = useJob(() => { setThumbSel(0); api.t2vProjects().then(setRecent).catch(() => {}) })
  const busy = script.running || plan.running || narrate.running || render.running
  const result = render.job?.status === 'done' ? render.job.result : null

  useEffect(() => {
    api.t2vOptions().then((o) => { setOpts(o); if (o.default_voice) setVoice(o.default_voice); if (o.ai.enabled) setProvider('ai') }).catch((e) => setError(e.message))
    api.t2vProjects().then(setRecent).catch(() => {})
    const last = localStorage.getItem(LAST)
    if (last) api.t2vProject(last).then(load).catch(() => localStorage.removeItem(LAST))
  }, [])

  const ready = source === 'audio' ? !!audio : source === 'idea' ? idea.trim().split(/\s+/).length >= 2 : text.trim().split(/\s+/).length >= 3
  // o que a IA local ainda precisa baixar, ou por que ela nao roda aqui
  const lai = opts?.local_ai
  const drawing = provider === 'ai' && opts?.ai.kind === 'local'
  const need = lai ? ([...(source === 'idea' || drawing ? ['text'] : []), ...(drawing ? ['image'] : [])] as ('text' | 'image')[]) : []
  const gb = lai ? need.filter((k) => !lai[k].installed && !lai[k].problem).reduce((x, k) => x + lai[k].size_gb, 0) : 0
  const why = lai && ((source === 'idea' ? lai.text.problem : null) ?? (opts?.ai.enabled ? null : lai.image.problem))
  const aiNote = why ? `${why}${source === 'idea' && lai?.text.problem ? ' O roteiro sai de um modelo pronto. Melhor colar um texto seu.' : ''}`
    : gb > 0 ? `Na primeira vez, o app baixa a IA para este computador (${gb.toFixed(0)} GB, grátis). Se parar no meio, continua de onde estava.` : null

  async function writeScript() {
    setError(null)
    try { script.setJob(await api.t2vScript({ text: idea, tone, seconds })) } catch (e: any) { setError(e.message) }
  }
  async function start(auto: boolean) {
    setError(null); render.setJob(null); script.setJob(null)
    try {
      plan.setJob(await api.t2vPlan({
        text: source === 'idea' ? idea : source === 'script' ? text : '', input_kind: source === 'idea' ? 'idea' : 'script',
        title, format, template, intensity, tone, seconds, auto,
        voice: { ref: voice, rate, pitch }, audio_id: source === 'audio' ? audio?.audio_id : null,
        images: { provider, style: style || null }, music: { ...music, file: music.file || null, mood: mood || null }, sfx: { enabled: sfxOn },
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
    <div className="grid grid-cols-1 gap-5">
      {/* 1. texto e escolhas */}
      <Card>
        <div className="grid grid-cols-1 gap-5">
          <div className="grid gap-2 sm:grid-cols-3">
            <Choice on={source === 'idea'} onClick={() => { setSource('idea'); if (scriptNote) { setTitle(''); setScriptNote(null) } }} title="Só tenho a ideia" desc="A IA escreve o roteiro" icon={<Lightbulb className="h-4 w-4" />} />
            <Choice on={source === 'script'} onClick={() => setSource('script')} title="Já tenho o texto" desc="Cole do ChatGPT como veio, o app limpa" icon={<Film className="h-4 w-4" />} />
            <Choice on={source === 'audio'} onClick={() => setSource('audio')} title="Tenho a narração" desc="O vídeo segue o seu áudio" icon={<Upload className="h-4 w-4" />} />
          </div>

          {source !== 'audio' ? (
            <Field label={source === 'idea' ? 'Sobre o que é o vídeo' : 'Texto do vídeo'}>
              <textarea className={`field text-sm ${source === 'idea' ? 'min-h-20' : 'min-h-48'}`} value={source === 'idea' ? idea : text} maxLength={source === 'idea' ? 2000 : 12000}
                onChange={(e) => (source === 'idea' ? setIdea : setText)(e.target.value)}
                placeholder={source === 'idea' ? 'Ex.: o navio fantasma Mary Celeste e o que pode ter acontecido com a tripulação' : 'Cole o roteiro inteiro. Títulos, "Cena 1", "Narrador:", tabelas e emojis não são narrados.'} />
            </Field>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <label className="btn btn-ghost cursor-pointer">
                {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
                {audio ? 'Trocar áudio' : 'Enviar narração (MP3, WAV, M4A...)'}
                <input type="file" accept="audio/*,.mp3,.wav,.m4a,.ogg,.flac,.opus" hidden onChange={(e) => e.target.files?.[0] && sendAudio(e.target.files[0])} />
              </label>
              {audio && <p className="text-sm text-emerald-300">{audio.name} · {fmtTime(audio.seconds)}</p>}
            </div>
          )}
          {scriptNote && source === 'script' && <p className="text-xs text-amber-200">{scriptNote}</p>}

          <div>
            <p className="label mb-2">Tipo de vídeo</p>
            <div className="flex flex-wrap gap-2">
              {Object.entries(opts?.tones ?? {}).map(([k, t]) => (
                <button key={k} type="button" aria-pressed={tone === k} onClick={() => { setTone(k); setStyle(''); setMood('') }}
                  className={`rounded-full border px-4 py-2 text-sm font-semibold ${tone === k ? 'border-cyan-400/70 bg-cyan-400/10 text-cyan-100' : 'border-slate-700/60 text-slate-300 hover:border-slate-500'}`}>{t.label}</button>))}
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Formato">
              <select className="field" value={format} onChange={(e) => setFormat(e.target.value as '9:16' | '16:9')}>
                <option value="9:16">Vertical (Reels, TikTok, Shorts)</option><option value="16:9">Horizontal (YouTube)</option>
              </select>
            </Field>
            {source === 'idea' && (
              <Field label="Duração">
                <select className="field" value={seconds} onChange={(e) => setSeconds(+e.target.value)}>
                  {Object.entries(opts?.lengths ?? { 60: '1 minuto' }).map(([k, v]) => <option key={k} value={k}>cerca de {v}</option>)}
                </select>
              </Field>
            )}
            {source !== 'audio' && (
              <Field label="Voz">
                <select className="field" value={voice} onChange={(e) => setVoice(e.target.value)}>
                  {opts && Object.entries(opts.voices).sort(([x], [y]) => (y.startsWith('edge:') ? 1 : 0) - (x.startsWith('edge:') ? 1 : 0))
                    .map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                </select>
              </Field>
            )}
            <Field label="Figuras">
              <select className="field" value={provider} onChange={(e) => setProvider(e.target.value)}>
                {['ai', 'auto', 'local', 'pexels', 'pixabay', 'icon'].filter((k) => (k !== 'ai' || opts?.ai.enabled) && (k !== 'pexels' || opts?.images.pexels) && (k !== 'pixabay' || opts?.images.pixabay))
                  .map((k) => <option key={k} value={k}>{PROVIDERS[k]}</option>)}
              </select>
            </Field>
            {provider === 'ai' && (
              <Field label="Estilo das figuras">
                <select className="field" value={style || opts?.tones[tone]?.style || ''} onChange={(e) => setStyle(e.target.value)}>
                  {Object.entries(opts?.styles ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Field>
            )}
          </div>
          {aiNote && <p className="text-xs text-amber-200">{aiNote}</p>}

          <div className="flex flex-wrap items-center gap-3">
            <button className="btn btn-primary !px-6 !py-3" disabled={busy || !ready} onClick={() => start(true)}><Wand2 className="h-5 w-5" />Criar vídeo</button>
            {source === 'idea' && <button className="btn btn-ghost !py-3" disabled={busy || !ready} onClick={writeScript}><Lightbulb className="h-4 w-4" />Só escrever o roteiro</button>}
            <button className="btn btn-ghost !py-3" disabled={busy || !ready} onClick={() => start(false)}><Images className="h-4 w-4" />Ver as cenas antes</button>
            {recent.length > 0 && (
              <select className="field !w-auto max-w-full" aria-label="Abrir projeto recente" value="" onChange={(e) => e.target.value && api.t2vProject(e.target.value).then(load).catch((er) => setError(er.message))}>
                <option value="">Abrir projeto recente...</option>
                {recent.map((r) => <option key={r.id} value={r.id}>{r.title} · {r.format} · {r.scenes} cenas</option>)}
              </select>
            )}
          </div>
          {provider === 'ai' && opts?.ai.kind === 'local' && <p className="text-[11px] text-slate-500">Figuras: Powered by Stability AI. Uso comercial grátis para quem fatura até US$ 1 milhão por ano.</p>}
        </div>
        <ErrorNote error={error} />
        <JobBar job={script.running || script.job?.status === 'error' ? script.job : plan.job} />
      </Card>

      <Advanced title="Título, trilha, efeitos e tema visual">
        <Card>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Título (vazio = o app escolhe)"><input className="field" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Ex.: 3 mistérios do oceano" /></Field>
            <Field label="Trilha de fundo">
              <select className="field" value={!music.enabled ? '__off' : music.file ? `f:${music.file}` : `m:${mood || opts?.tones[tone]?.music || 'calmo'}`}
                onChange={(e) => { const v = e.target.value; setMood(v.startsWith('m:') ? v.slice(2) : ''); setMusic({ ...music, enabled: v !== '__off', file: v.startsWith('f:') ? v.slice(2) : '' }) }}>
                {Object.entries(opts?.moods ?? {}).map(([k, v]) => <option key={k} value={`m:${k}`}>{v}</option>)}
                {opts?.music.map((m) => <option key={m} value={`f:${m}`}>{m}</option>)}
                <option value="__off">Sem trilha</option>
              </select>
            </Field>
            <Range label="Volume da trilha" value={music.volume} min={0.05} max={0.5} step={0.01} onChange={(v) => setMusic({ ...music, volume: v })} />
            <Field label="Movimento da edição">
              <select className="field" value={intensity} onChange={(e) => setIntensity(e.target.value)}>
                {(opts?.intensities ?? Object.keys(INTENSITY)).map((k) => <option key={k} value={k}>{INTENSITY[k] ?? k}</option>)}
              </select>
            </Field>
            <Range label="Velocidade da voz" value={rate} min={-50} max={50} onChange={setRate} unit="%" />
            <Range label="Tom da voz" value={pitch} min={-6} max={6} step={0.5} onChange={setPitch} unit=" st" />
            <Toggle label="Efeitos sonoros" checked={sfxOn} onChange={setSfxOn} />
          </div>
        </Card>
        <Card title="Tema visual" icon={<Sparkles className="h-5 w-5" />} right={<span className="text-xs text-slate-400">cores, fontes e legenda</span>}>
          <div className="grid max-h-72 grid-cols-2 gap-2 overflow-auto pr-1 sm:grid-cols-3 lg:grid-cols-5">
            <ThemeCard active={template === null} onClick={() => setTemplate(null)} name="Padrão ClipForge" niche="Neutro" accent="#22D3EE" />
            {opts?.templates.map((t) => <ThemeCard key={t.id} active={template === t.id} onClick={() => setTemplate(t.id)} name={t.name} niche={t.niche} accent={t.accent} grid={t.dark_grid} font={t.font} />)}
          </div>
        </Card>
      </Advanced>

      <JobBar job={render.running || render.job?.status === 'error' ? render.job : null} />
      {/* 2. resultado */}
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
      {/* 3. cenas, para ajustar */}
      {project && (
        <Card title={`Ajustar cenas · ${scenes.length} cenas · ~${fmtTime(total)}`} icon={<Images className="h-5 w-5" />}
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
      {review && result && <QualityReview video={result.video} mediaId="" start={0} end={0} onClose={() => setReview(false)} />}
      {picker && project && <ImagePicker project={project} scene={picker} aiOn={!!opts?.ai.enabled} localAi={opts?.ai.kind === 'local'} onClose={() => setPicker(null)} onDone={(p) => { load(p); setPicker(null) }} />}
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

function ImagePicker({ project, scene, aiOn, localAi, onClose, onDone }: {
  project: T2VProject; scene: T2VScene; aiOn: boolean; localAi: boolean; onClose: () => void; onDone: (p: T2VProject) => void
}) {
  const [q, setQ] = useState(scene.query || scene.keyword || '')
  const [prov, setProv] = useState('auto')
  const [res, setRes] = useState<T2VCandidate[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [prompt, setPrompt] = useState(scene.prompt ?? '')
  const draw = useJob((j) => onDone(j.result.project))
  async function drawAi() {
    if (!localAi) return pick({ provider: 'ai', prompt: prompt || undefined })
    setErr(null)
    try { draw.setJob(await api.t2vDraw(project.id, scene.id, prompt || undefined)) } catch (e: any) { setErr(e.message) }
  }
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
            <input className="field flex-1" value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="O que desenhar (em inglês funciona melhor)" />
            <button className="btn btn-ghost" disabled={busy || draw.running} onClick={drawAi}><Wand2 className="h-4 w-4" />Desenhar outra</button>
          </>}
        </div>
        <JobBar job={draw.job} />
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
