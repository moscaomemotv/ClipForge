import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, ClipboardCheck, Headphones, Loader2, X, XCircle } from 'lucide-react'
import { engine } from '../lib/api'

type Check = { id: string; label: string; status: 'ok' | 'warn' | 'fail'; detail: string }
type QC = { checks: Check[]; passed: boolean; original_audio?: string | null }

/** Revisao Rapida: checklist automatico pre-post + comparacao de audio Original x Masterizado. */
export function QualityReview({ video, mediaId, start, end, lufs = -14, onClose }: {
  video: string; mediaId: string; start: number; end: number; lufs?: number; onClose: () => void
}) {
  const [qc, setQc] = useState<QC | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [ab, setAb] = useState<'master' | 'orig'>('master')
  const vid = useRef<HTMLVideoElement>(null)
  const aud = useRef<HTMLAudioElement>(null)

  useEffect(() => {
    const path = video.replace(/^https?:\/\/[^/]+/, '').split('?')[0]
    fetch(engine('/api/qc'), { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ video: path, media_id: mediaId, start, end, lufs }) })
      .then(async (r) => { if (!r.ok) throw new Error((await r.json()).detail); return r.json() })
      .then(setQc).catch((e) => setErr(e.message))
  }, [video, mediaId, start, end, lufs])

  // A/B: o video toca sempre; o audio original fica sincronizado e so um dos dois fica audivel
  useEffect(() => {
    const v = vid.current, a = aud.current
    if (!v || !a) return
    v.muted = ab === 'orig'
    a.muted = ab === 'master'
    const sync = () => { if (Math.abs(a.currentTime - v.currentTime) > 0.15) a.currentTime = v.currentTime }
    const play = () => { sync(); a.play().catch(() => {}) }
    const pause = () => a.pause()
    v.addEventListener('play', play); v.addEventListener('pause', pause); v.addEventListener('seeked', sync); v.addEventListener('timeupdate', sync)
    return () => { v.removeEventListener('play', play); v.removeEventListener('pause', pause); v.removeEventListener('seeked', sync); v.removeEventListener('timeupdate', sync) }
  }, [ab, qc?.original_audio])

  const icon = (s: Check['status']) => s === 'ok' ? <CheckCircle2 className="h-4 w-4 text-emerald-400" />
    : s === 'warn' ? <AlertTriangle className="h-4 w-4 text-amber-300" /> : <XCircle className="h-4 w-4 text-rose-400" />

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className="glass glass-hud grid max-h-[92vh] w-full max-w-3xl gap-5 overflow-auto p-5 md:grid-cols-[240px_1fr]" onClick={(e) => e.stopPropagation()}>
        <div className="grid content-start gap-3">
          <video ref={vid} src={video} controls className="aspect-[9/16] w-full rounded-xl bg-black object-contain" />
          {qc?.original_audio && <audio ref={aud} src={qc.original_audio} preload="auto" />}
          {qc?.original_audio && (
            <div className="grid gap-1.5">
              <span className="label flex items-center gap-1.5"><Headphones className="h-3.5 w-3.5" />Comparar áudio</span>
              <div className="grid grid-cols-2 gap-1.5">
                {(['orig', 'master'] as const).map((k) => (
                  <button key={k} onClick={() => setAb(k)} className={`rounded-lg border px-2 py-1.5 text-xs font-semibold ${ab === k ? 'border-cyan-300 bg-cyan-400/15 text-cyan-100' : 'border-slate-600/60 text-slate-300'}`}>
                    {k === 'orig' ? 'Original' : 'Masterizado'}
                  </button>
                ))}
              </div>
              <p className="text-[11px] text-slate-500">Dê play e alterne: o vídeo segue tocando e só o áudio troca.</p>
            </div>
          )}
        </div>
        <div className="grid content-start gap-3">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 font-hud text-xl tracking-wider text-cyan-200"><ClipboardCheck className="h-5 w-5" />Revisão rápida</h3>
            <button className="text-slate-400 hover:text-white" onClick={onClose}><X className="h-5 w-5" /></button>
          </div>
          {!qc && !err && <p className="flex items-center gap-2 text-sm text-slate-400"><Loader2 className="h-4 w-4 animate-spin" />Analisando vídeo e áudio...</p>}
          {err && <p className="text-sm text-rose-300">{err}</p>}
          {qc && (
            <>
              <p className={`rounded-xl px-3 py-2 text-sm font-semibold ${qc.passed ? 'bg-emerald-500/10 text-emerald-200' : 'bg-rose-500/10 text-rose-200'}`}>
                {qc.passed ? 'Pronto para postar.' : 'Tem item para corrigir antes de postar.'}
              </p>
              <ul className="grid gap-1.5">
                {qc.checks.map((c) => (
                  <li key={c.id} className="flex items-start gap-2.5 rounded-lg bg-white/[.03] px-3 py-2 text-sm">
                    <span className="mt-0.5">{icon(c.status)}</span>
                    <span className="flex-1">{c.label}</span>
                    <span className="text-xs text-slate-400">{c.detail}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
