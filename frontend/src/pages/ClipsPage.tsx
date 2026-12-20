import { useEffect, useState } from 'react'
import { Archive, Check, ClipboardCheck, Copy, Download, Flame, Link2, Palette, Scissors, Upload, RotateCw } from 'lucide-react'
import { api, fmtTime, type Media, type Presets } from '../lib/api'
import { useJob } from '../lib/useJob'
import { saveRender } from '../lib/cloud'
import { MediaPicker } from '../components/MediaPicker'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'
import { TemplateStudio } from '../components/TemplateStudio'
import { QualityReview } from '../components/QualityReview'
import { choicePayload, youtubeThumb, type TemplateChoice } from '../lib/templates'
import { edits, IntensityPicker, INTENSITY_KEY, SceneList, type Intensity, type SceneSummary } from '../components/Director'

const LAST_CLIPS = 'clipforge.lastClips'
const LAST_TEMPLATE = 'clipforge.template'

type Clip = { index: number; start: number; end: number; duration: number; score: number; title: string
  text: string; video: string; thumb: string | null; mode: string; features: Record<string, number> }

export function ClipsPage({ presets }: { presets: Presets | null }) {
  const [source, setSource] = useState<'url' | 'file'>('url')
  const [url, setUrl] = useState('')
  const [media, setMedia] = useState<Media | null>(null)
  const [opts, setOpts] = useState({ n_clips: 5, min_dur: 20, max_dur: 60, captions: true, model: 'small' })
  const [tpl, setTpl] = useState<TemplateChoice | null>(() => {
    try { return JSON.parse(localStorage.getItem(LAST_TEMPLATE) || 'null') } catch { return null }
  })
  useEffect(() => { if (tpl) localStorage.setItem(LAST_TEMPLATE, JSON.stringify(tpl)) }, [tpl])
  const [intensity, setIntensity] = useState<Intensity>(() => (localStorage.getItem(INTENSITY_KEY) as Intensity) || 'equilibrada')
  useEffect(() => { localStorage.setItem(INTENSITY_KEY, intensity) }, [intensity])
  const [error, setError] = useState<string | null>(null)
  const [clips, setClips] = useState<Clip[]>([])
  const [mediaId, setMediaId] = useState<string | null>(null)
  const [doneJob, setDoneJob] = useState<string | null>(null)
  // reabre os ultimos cortes gerados (sobrevive a recarregar a pagina; a Fila tambem abre por aqui)
  useEffect(() => {
    const id = localStorage.getItem(LAST_CLIPS)
    if (!id) return
    api.job(id).then((j) => {
      if (j.status === 'done' && j.result?.clips) { setClips(j.result.clips); setMediaId(j.result.media_id); setDoneJob(j.id) }
      else if (j.status === 'queued' || j.status === 'running') job.setJob(j)
    }).catch(() => {})
  }, [])
  const job = useJob((j) => {
    setClips(j.result.clips); setMediaId(j.result.media_id); setDoneJob(j.id)
    const source = source_name()
    for (const c of j.result.clips as Clip[]) {
      saveRender({ module: 'clips', title: c.title, source_name: source, duration: c.end - c.start, score: c.score,
        local_url: c.video, details: { start: c.start, end: c.end, media_id: j.result.media_id } }).catch(() => {})
    }
  })
  const source_name = () => (source === 'url' ? url : media?.name ?? null)
  const set = (k: string, v: any) => setOpts((o) => ({ ...o, [k]: v }))

  async function run() {
    setError(null); setClips([])
    try {
      const j = await api.runClips({
        url: source === 'url' ? url : undefined, media_id: source === 'file' ? media?.id : undefined,
        n_clips: opts.n_clips, min_dur: opts.min_dur, max_dur: opts.max_dur,
        captions: opts.captions, model: opts.model, ...(tpl ? choicePayload(tpl) : {}),
        director: { intensity },
      })
      localStorage.setItem(LAST_CLIPS, j.id)
      job.setJob(j)
    } catch (e: any) { setError(e.message) }
  }

  const ready = (source === 'url' ? /^https?:\/\//.test(url.trim()) : !!media) && !!tpl
  const previewBg = source === 'url' ? youtubeThumb(url) : media?.thumb ?? null

  return (
    <div className="grid gap-5">
      <Card title="Cortes automáticos" icon={<Scissors className="h-5 w-5" />}>
        <div className="mb-4 flex gap-2">
          <button className={`btn ${source === 'url' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setSource('url')}><Link2 className="h-4 w-4" />Link do YouTube</button>
          <button className={`btn ${source === 'file' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setSource('file')}><Upload className="h-4 w-4" />Enviar vídeo</button>
        </div>
        {source === 'url'
          ? <input className="field !py-3 text-base" placeholder="https://www.youtube.com/watch?v=..." value={url} onChange={(e) => setUrl(e.target.value)} />
          : <MediaPicker selected={media} onSelect={setMedia} hint="Vídeo longo em 16:9 ou 9:16" />}

        <div className="mt-5 grid gap-4 md:grid-cols-3">
          <Range label="Quantidade de cortes" value={opts.n_clips} min={1} max={15} onChange={(v) => set('n_clips', v)} />
          <Range label="Duração mínima" value={opts.min_dur} min={10} max={90} unit="s" onChange={(v) => set('min_dur', v)} />
          <Range label="Duração máxima" value={opts.max_dur} min={20} max={180} unit="s" onChange={(v) => set('max_dur', Math.max(v, opts.min_dur + 5))} />
          <Field label="Modelo Whisper">
            <select className="field" value={opts.model} onChange={(e) => set('model', e.target.value)}>
              {(presets?.whisper_models ?? ['small']).map((m) => <option key={m}>{m}</option>)}
            </select>
          </Field>
        </div>
      </Card>

      <Card title="Estilo visual" icon={<Palette className="h-5 w-5" />}>
        <TemplateStudio value={tpl} onChange={setTpl} background={previewBg} />
        <div className="mt-4"><IntensityPicker value={intensity} onChange={setIntensity} /></div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-white/5 pt-4">
          <Toggle label="Legendas dinâmicas" checked={opts.captions} onChange={(v) => set('captions', v)} />
          <button className="btn btn-primary" disabled={!ready || job.running} onClick={run}><Flame className="h-4 w-4" />Gerar cortes</button>
        </div>
        <JobBar job={job.job} />
        <ErrorNote error={error} />
      </Card>

      {clips.length > 0 && mediaId && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-slate-400">{clips.length} cortes, do maior potencial viral para o menor.</p>
          {doneJob && <a className="btn btn-primary" href={api.zipUrl(doneJob)} download><Archive className="h-4 w-4" />Baixar todos (.zip)</a>}
        </div>
      )}
      {clips.length > 0 && mediaId && (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {clips.map((c) => <ClipCard key={c.index} clip={c} mediaId={mediaId} captions={opts.captions} tpl={tpl} intensity={intensity} />)}
        </div>
      )}
    </div>
  )
}

function ClipCard({ clip, mediaId, captions, tpl, intensity }: { clip: Clip; mediaId: string; captions: boolean; tpl: TemplateChoice | null; intensity: Intensity }) {
  const [start, setStart] = useState(clip.start)
  const [end, setEnd] = useState(clip.end)
  const [video, setVideo] = useState(clip.video)
  const [range, setRange] = useState({ start: clip.start, end: clip.end })
  const [review, setReview] = useState(false)
  const [story, setStory] = useState<any>((clip as any).story ?? null)
  // cenas do Diretor: o que foi renderizado (ou replanejado) para este trecho/intensidade
  const [scenes, setScenes] = useState<SceneSummary[] | null>((clip as any).scenes ?? null)
  const [planned, setPlanned] = useState({ start: clip.start, end: clip.end, intensity: (clip as any).timeline?.intensity ?? intensity })
  const job = useJob((j) => {
    setVideo(j.result.video + '?v=' + j.id); setRange({ start: j.result.start, end: j.result.end }); setStory(j.result.story ?? null)
    setScenes(j.result.scenes ?? null); setPlanned({ start: j.result.start, end: j.result.end, intensity: j.result.timeline?.intensity ?? 'off' })
  })
  const samePlan = planned.start === start && planned.end === end && planned.intensity === intensity
  const director = intensity === 'off' ? undefined : { intensity, scenes: samePlan && scenes ? edits(scenes) : undefined }
  useEffect(() => { setVideo(clip.video) }, [clip.video])
  const hue = clip.score >= 70 ? 'from-emerald-400 to-cyan-400' : clip.score >= 50 ? 'from-yellow-300 to-orange-400' : 'from-slate-400 to-slate-500'

  return (
    <div className="glass glass-hud overflow-hidden p-3">
      <div className="relative">
        <video src={video} poster={clip.thumb ?? undefined} controls className="aspect-[9/16] w-full rounded-xl bg-black object-contain" />
        <span className={`absolute left-2 top-2 rounded-lg bg-gradient-to-r ${hue} px-2 py-0.5 font-hud text-lg text-slate-950`}>{Math.round(clip.score)}</span>
      </div>
      <p className="mt-3 line-clamp-2 text-sm font-semibold">{clip.title}</p>
      <p className="mt-1 text-xs text-slate-400">#{clip.index} · {fmtTime(start)} → {fmtTime(end)} · {(end - start).toFixed(0)}s · {clip.mode}</p>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Field label="Início (s)"><input type="number" step="0.5" className="field !py-1" value={start} onChange={(e) => setStart(+e.target.value)} /></Field>
        <Field label="Fim (s)"><input type="number" step="0.5" className="field !py-1" value={end} onChange={(e) => setEnd(+e.target.value)} /></Field>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        <DownloadLink href={video}><Download className="h-4 w-4" />Baixar</DownloadLink>
        <CopyPost clip={clip} />
        <button className="btn btn-ghost" title="Checklist antes de postar + comparar áudio" onClick={() => setReview(true)}><ClipboardCheck className="h-4 w-4" />Revisar</button>
        <button className="btn btn-ghost" disabled={job.running} onClick={async () =>
          job.setJob(await api.renderClip({ media_id: mediaId, start, end, captions, title: clip.title, ...(tpl ? choicePayload(tpl) : {}), director }))}
          title="Renderiza de novo com o início/fim e o template atuais">
          <RotateCw className="h-4 w-4" />Refazer
        </button>
      </div>
      <JobBar job={job.running || job.job?.status === 'error' ? job.job : null} />
      {(clip as any).warnings?.length > 0 && <p className="mt-2 text-xs text-amber-300">{(clip as any).warnings.join(' ')}</p>}
      {(clip as any).burned_subs && <p className="mt-2 text-xs text-slate-500">Legenda que já vinha no vídeo foi apagada ({(clip as any).burned_subs.where}); ficou só a do ClipForge.</p>}
      {intensity !== 'off' || scenes?.length ? (
        <SceneList scenes={scenes} onChange={(s) => { setScenes(s); if (!samePlan) setPlanned({ start, end, intensity }) }}
          plan={{ media_id: mediaId, start, end, template: tpl?.id, style: tpl?.caption, intensity, title: clip.title }} />
      ) : null}
      {!scenes?.length && <StoryView story={story} />}
      {review && <QualityReview video={video} mediaId={mediaId} start={range.start} end={range.end} onClose={() => setReview(false)} />}
    </div>
  )
}

const STOP = new Set('a o e de da do das dos que para com uma um não nao na no nas nos em por mais como mas foi ele ela isso esse essa você voce eu ser tem ter está esta vai muito também tambem quando então entao aqui ali só so pra pro já ja the and'.split(' '))

/** Texto pronto para colar no post: titulo + hashtags tiradas das palavras mais fortes do trecho. */
export function postText(clip: { title: string; text: string }) {
  const count = new Map<string, number>()
  for (const raw of clip.text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').split(/[^a-z0-9]+/)) {
    if (raw.length < 4 || STOP.has(raw)) continue
    count.set(raw, (count.get(raw) ?? 0) + 1)
  }
  const tags = [...count.entries()].sort((a, b) => b[1] - a[1] || b[0].length - a[0].length).slice(0, 4).map(([w]) => '#' + w)
  return `${clip.title}\n\n${[...tags, '#cortes', '#viral'].join(' ')}`
}

function CopyPost({ clip }: { clip: Clip }) {
  const [ok, setOk] = useState(false)
  return (
    <button className="btn btn-ghost" title="Copiar título e hashtags para o post" onClick={() => {
      navigator.clipboard.writeText(postText(clip)).then(() => { setOk(true); setTimeout(() => setOk(false), 1500) })
    }}>{ok ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}Post</button>
  )
}

/** Roteiro montado pela fala: o que entrou no template em cada momento. */
function StoryView({ story }: { story: any }) {
  if (!story?.beats?.length) return null
  return (
    <details className="mt-3 rounded-xl bg-slate-900/50 p-2 text-xs">
      <summary className="cursor-pointer text-slate-300">Roteiro pela fala ({story.beats.length} momentos{story.interpreter && story.interpreter !== 'regras' ? ` · ${story.interpreter}` : ''})</summary>
      <div className="mt-2 grid gap-1">
        {story.beats.map((b: any, i: number) => (
          <div key={i} className="flex gap-2"><span className="w-10 shrink-0 font-mono text-cyan-200">{fmtTime(b.t)}</span>
            <span className="text-slate-400">{b.what}:</span><span className="text-slate-100">{b.text}</span></div>
        ))}
      </div>
    </details>
  )
}
