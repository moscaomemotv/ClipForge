import { useEffect, useState } from 'react'
import { Download, Flame, Link2, Scissors, Upload, RotateCw } from 'lucide-react'
import { api, fmtTime, type Media, type Presets } from '../lib/api'
import { useJob } from '../lib/useJob'
import { saveRender } from '../lib/cloud'
import { MediaPicker } from '../components/MediaPicker'
import { Card, DownloadLink, ErrorNote, Field, JobBar, Range, Toggle } from '../components/ui'

type Clip = { index: number; start: number; end: number; duration: number; score: number; title: string
  text: string; video: string; thumb: string | null; mode: string; features: Record<string, number> }

export function ClipsPage({ presets }: { presets: Presets | null }) {
  const [source, setSource] = useState<'url' | 'file'>('url')
  const [url, setUrl] = useState('')
  const [media, setMedia] = useState<Media | null>(null)
  const [opts, setOpts] = useState({ n_clips: 5, min_dur: 20, max_dur: 60, reframe: 'auto', captions: true,
    preset: 'viral', model: 'small' })
  const [error, setError] = useState<string | null>(null)
  const [clips, setClips] = useState<Clip[]>([])
  const [mediaId, setMediaId] = useState<string | null>(null)
  const job = useJob((j) => {
    setClips(j.result.clips); setMediaId(j.result.media_id)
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
      job.setJob(await api.runClips({
        url: source === 'url' ? url : undefined, media_id: source === 'file' ? media?.id : undefined,
        n_clips: opts.n_clips, min_dur: opts.min_dur, max_dur: opts.max_dur, reframe: opts.reframe,
        captions: opts.captions, style: { preset: opts.preset }, model: opts.model,
      }))
    } catch (e: any) { setError(e.message) }
  }

  const ready = source === 'url' ? /^https?:\/\//.test(url.trim()) : !!media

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
          <Field label="Enquadramento 9:16">
            <select className="field" value={opts.reframe} onChange={(e) => set('reframe', e.target.value)}>
              <option value="auto">Seguir o rosto (automático)</option>
              <option value="center">Centralizado</option>
              <option value="fit">Vídeo inteiro + fundo desfocado</option>
            </select>
          </Field>
          <Field label="Estilo da legenda">
            <select className="field" value={opts.preset} onChange={(e) => set('preset', e.target.value)}>
              {Object.keys(presets?.presets ?? { viral: 1 }).map((p) => <option key={p}>{p}</option>)}
            </select>
          </Field>
          <Field label="Modelo Whisper">
            <select className="field" value={opts.model} onChange={(e) => set('model', e.target.value)}>
              {(presets?.whisper_models ?? ['small']).map((m) => <option key={m}>{m}</option>)}
            </select>
          </Field>
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <Toggle label="Legendas dinâmicas" checked={opts.captions} onChange={(v) => set('captions', v)} />
          <button className="btn btn-primary" disabled={!ready || job.running} onClick={run}><Flame className="h-4 w-4" />Gerar cortes</button>
        </div>
        <JobBar job={job.job} />
        <ErrorNote error={error} />
      </Card>

      {clips.length > 0 && mediaId && (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {clips.map((c) => <ClipCard key={c.index} clip={c} mediaId={mediaId} opts={opts} />)}
        </div>
      )}
    </div>
  )
}

function ClipCard({ clip, mediaId, opts }: { clip: Clip; mediaId: string; opts: any }) {
  const [start, setStart] = useState(clip.start)
  const [end, setEnd] = useState(clip.end)
  const [video, setVideo] = useState(clip.video)
  const job = useJob((j) => setVideo(j.result.video + '?v=' + j.id))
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
      <div className="mt-3 flex gap-2">
        <DownloadLink href={video}><Download className="h-4 w-4" />Baixar</DownloadLink>
        <button className="btn btn-ghost" disabled={job.running} onClick={async () =>
          job.setJob(await api.renderClip({ media_id: mediaId, start, end, reframe: opts.reframe, captions: opts.captions, style: { preset: opts.preset } }))}>
          <RotateCw className="h-4 w-4" />Re-renderizar
        </button>
      </div>
      <JobBar job={job.running || job.job?.status === 'error' ? job.job : null} />
    </div>
  )
}
