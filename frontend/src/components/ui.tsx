import type { ReactNode } from 'react'
import { Loader2, X, AlertTriangle, CheckCircle2 } from 'lucide-react'
import { api, type Job } from '../lib/api'

export function Card({ title, icon, children, className = '', right }: {
  title?: string; icon?: ReactNode; children: ReactNode; className?: string; right?: ReactNode
}) {
  return (
    <section className={`glass glass-hud p-5 ${className}`}>
      {title && (
        <header className="mb-4 flex items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 font-hud text-xl tracking-wider text-cyan-200">
            {icon}{title}
          </h2>
          {right}
        </header>
      )}
      {children}
    </section>
  )
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="text-xs text-slate-500">{hint}</span>}
    </label>
  )
}

export function Toggle({ label, checked, onChange, hint }: {
  label: string; checked: boolean; onChange: (v: boolean) => void; hint?: string
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-xl px-2 py-1.5 hover:bg-white/5">
      <input type="checkbox" className="mt-0.5" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span className="flex flex-col">
        <span className="text-sm">{label}</span>
        {hint && <span className="text-xs text-slate-500">{hint}</span>}
      </span>
    </label>
  )
}

export function Range({ label, value, min, max, step = 1, onChange, unit = '' }: {
  label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; unit?: string
}) {
  return (
    <Field label={`${label}: ${Number(value).toFixed(step < 1 ? 2 : 0)}${unit}`}>
      <input type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))} />
    </Field>
  )
}

export function JobBar({ job }: { job: Job | null }) {
  if (!job) return null
  const pct = Math.round((job.progress || 0) * 100)
  const running = job.status === 'queued' || job.status === 'running'
  return (
    <div className="glass mt-4 p-4">
      <div className="mb-2 flex items-center justify-between gap-3 text-sm">
        <span className="flex items-center gap-2">
          {running && <Loader2 className="h-4 w-4 animate-spin text-cyan-300" />}
          {job.status === 'done' && <CheckCircle2 className="h-4 w-4 text-emerald-400" />}
          {job.status === 'error' && <AlertTriangle className="h-4 w-4 text-rose-400" />}
          {job.status === 'queued' ? 'Na fila...' : job.message}
        </span>
        <span className="flex items-center gap-3 font-mono text-cyan-200">
          {pct}%
          {running && (
            <button className="text-slate-400 hover:text-rose-300" title="Cancelar" onClick={() => api.cancel(job.id)}>
              <X className="h-4 w-4" />
            </button>
          )}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-800/80">
        <div className={`h-full rounded-full bg-gradient-to-r from-cyan-400 to-fuchsia-500 transition-all ${running ? 'shadow-[0_0_12px_rgba(34,211,238,.8)]' : ''}`}
          style={{ width: `${pct}%` }} />
      </div>
      {job.status === 'error' && (
        <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap rounded-lg bg-rose-950/40 p-3 text-xs text-rose-200">{job.error}</pre>
      )}
    </div>
  )
}

export function ErrorNote({ error }: { error: string | null }) {
  if (!error) return null
  return <div className="mt-3 rounded-xl border border-rose-500/30 bg-rose-950/40 px-4 py-3 text-sm text-rose-200">{error}</div>
}

export function DownloadLink({ href, children }: { href: string; children: ReactNode }) {
  return <a className="btn btn-ghost" href={href} download>{children}</a>
}
