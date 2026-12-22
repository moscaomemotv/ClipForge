import { useEffect, useState } from 'react'
import { AlertTriangle, Archive, CheckCircle2, Clock, ListChecks, Loader2, Play, X } from 'lucide-react'
import { api, type Job } from '../lib/api'
import { Card } from '../components/ui'
import type { Page } from '../App'

const KIND: Record<string, string> = {
  voice_tts: 'Texto em voz', voice_preview: 'Prévia de voz', voice_clone_install: 'Motor de clonagem',
  clips: 'Cortes automáticos', clip_render: 'Refazer corte', transcribe: 'Transcrição',
  t2v_auto: 'Vídeo por texto', t2v_plan: 'Cenas do vídeo', t2v_script: 'Roteiro por IA', t2v_draw: 'Figura por IA', t2v_narrate: 'Narração',
  t2v_render: 'Vídeo por texto',
  captions_render: 'Vídeo legendado', autoedit: 'Auto-edição',
}

function when(ts: number) {
  const d = new Date(ts * 1000)
  return d.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function videosOf(j: Job): string[] {
  const r = j.result ?? {}
  if (Array.isArray(r.clips)) return r.clips.map((c: any) => c.video).filter(Boolean)
  return r.video ? [r.video] : []
}

/** Fila e historico: tudo que o motor processou, com progresso, cancelar e reabrir resultados. */
export function QueuePage({ go }: { go: (p: Page) => void }) {
  const [jobs, setJobs] = useState<Job[] | null>(null)
  const [err, setErr] = useState(false)
  const [names, setNames] = useState<Record<string, string>>({})
  useEffect(() => { api.media().then((ms) => setNames(Object.fromEntries(ms.map((m) => [m.id, m.name])))).catch(() => {}) }, [jobs?.length])

  useEffect(() => {
    let alive = true
    let t: ReturnType<typeof setTimeout>
    const load = () => api.jobs().then((js) => { if (alive) { setJobs(js); setErr(false) } })
      .catch(() => alive && setErr(true))
      .finally(() => { if (alive) t = setTimeout(load, 2000) })
    load()
    return () => { alive = false; clearTimeout(t) }
  }, [])

  const active = jobs?.filter((j) => j.status === 'queued' || j.status === 'running') ?? []

  return (
    <Card title="Fila e histórico" icon={<ListChecks className="h-5 w-5" />}
      right={<span className="text-xs text-slate-400">{active.length ? `${active.length} em andamento` : 'Motor livre'}</span>}>
      {err && !jobs && <p className="text-sm text-slate-400">Não consegui carregar a fila. Tentando de novo...</p>}
      {jobs && jobs.length === 0 && <p className="text-sm text-slate-400">Nada processado ainda. Comece pelos Cortes, Legendas ou Auto-Editor.</p>}
      <div className="grid gap-2">
        {jobs?.map((j) => <Row key={j.id} job={j} go={go} names={names} />)}
      </div>
    </Card>
  )
}

function Row({ job: j, go, names }: { job: Job; go: (p: Page) => void; names: Record<string, string> }) {
  const running = j.status === 'queued' || j.status === 'running'
  const pct = Math.round((j.progress || 0) * 100)
  const vids = videosOf(j)
  const icon = running ? <Loader2 className="h-4 w-4 animate-spin text-cyan-300" />
    : j.status === 'done' ? <CheckCircle2 className="h-4 w-4 text-emerald-400" />
    : j.status === 'error' ? <AlertTriangle className="h-4 w-4 text-rose-400" />
    : <Clock className="h-4 w-4 text-slate-500" />
  const mid = j.params?.media_id || j.result?.media_id
  const name = (mid && names[mid]) || j.params?.url || mid || ''

  return (
    <div className="rounded-xl border border-white/5 bg-white/[.03] px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        {icon}
        <span className="font-semibold">{KIND[j.kind] ?? j.kind}</span>
        <span className="max-w-[40ch] truncate text-xs text-slate-500" title={name}>{name}</span>
        <span className="ml-auto text-xs text-slate-500">{when(j.created_at)}</span>
      </div>
      {running && (
        <div className="mt-2 flex items-center gap-3">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-800">
            <div className="h-full bg-gradient-to-r from-cyan-400 to-fuchsia-500 transition-all" style={{ width: `${pct}%` }} />
          </div>
          <span className="w-10 text-right font-mono text-xs text-cyan-200">{pct}%</span>
          <button className="text-slate-400 hover:text-rose-300" title="Cancelar" onClick={() => api.cancel(j.id)}><X className="h-4 w-4" /></button>
        </div>
      )}
      {running && <p className="mt-1 text-xs text-slate-400">{j.status === 'queued' ? 'Aguardando a vez...' : j.message}</p>}
      {j.status === 'error' && <p className="mt-1 line-clamp-2 text-xs text-rose-300">{j.error}</p>}
      {j.status === 'done' && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {j.kind === 'clips' && (
            <button className="btn btn-ghost !py-1 text-xs" onClick={() => { localStorage.setItem('clipforge.lastClips', j.id); go('clips') }}>
              <Play className="h-3.5 w-3.5" />Abrir {vids.length} cortes
            </button>
          )}
          {j.kind !== 'clips' && vids[0] && <a className="btn btn-ghost !py-1 text-xs" href={vids[0]} target="_blank" rel="noreferrer"><Play className="h-3.5 w-3.5" />Assistir</a>}
          {vids.length > 0 && <a className="btn btn-ghost !py-1 text-xs" href={api.zipUrl(j.id)} download><Archive className="h-3.5 w-3.5" />Baixar .zip</a>}
          {j.kind === 'transcribe' && <button className="btn btn-ghost !py-1 text-xs" onClick={() => go('captions')}>Abrir no editor</button>}
        </div>
      )}
    </div>
  )
}
