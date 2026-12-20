import { useEffect, useRef, useState } from 'react'
import { CirclePlay, X } from 'lucide-react'

/** Video tutorial (feito com Remotion em frontend/intro, renderizado em public/tutorial). */
const VIDEO = '/tutorial/clipforge-tutorial.mp4'
type Capitulo = { id: string; titulo: string; inicio: number }

const chave = (userId?: string) => `cf_tutorial_visto:${userId ?? 'local'}`
export const tutorialVisto = (userId?: string) => { try { return !!localStorage.getItem(chave(userId)) } catch { return true } }
const marcarVisto = (userId?: string) => { try { localStorage.setItem(chave(userId), new Date().toISOString()) } catch { /* modo privado */ } }

export function TutorialButton({ onClick, compact }: { onClick: () => void; compact?: boolean }) {
  return (
    <button onClick={onClick} title="Assistir ao tutorial"
      className={compact ? 'flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-400/10 px-3 py-1.5 text-xs font-semibold text-cyan-100 hover:bg-cyan-400/20'
        : 'flex items-center justify-center gap-2 rounded-xl border border-cyan-400/25 bg-cyan-400/10 px-3 py-2 text-sm font-semibold text-cyan-100 transition hover:bg-cyan-400/20 lg:justify-start'}>
      <CirclePlay className="h-4 w-4 shrink-0" /><span className={compact ? '' : 'hidden lg:inline'}>Tutorial</span>
    </button>
  )
}

export function TutorialModal({ userId, onClose, primeiraVez }: { userId?: string; onClose: () => void; primeiraVez?: boolean }) {
  const ref = useRef<HTMLVideoElement>(null)
  const [caps, setCaps] = useState<Capitulo[]>([])
  const [t, setT] = useState(0)
  useEffect(() => {
    fetch('/tutorial/capitulos.json').then((r) => r.json()).then((j) => setCaps(j.capitulos ?? [])).catch(() => {})
  }, [])
  const fechar = () => { marcarVisto(userId); onClose() }
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') fechar() }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  })
  const atual = caps.reduce((a, c, i) => (t >= c.inicio ? i : a), 0)
  const ir = (s: number) => { const v = ref.current; if (v) { v.currentTime = s; v.play().catch(() => {}) } }
  return (
    <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-black/75 p-3 backdrop-blur-sm" onClick={fechar}>
      <div className="glass w-full max-w-6xl p-4 md:p-5" onClick={(e) => e.stopPropagation()}>
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            <p className="label">{primeiraVez ? 'Boas-vindas' : 'Ajuda'}</p>
            <h2 className="font-hud text-2xl tracking-wider md:text-3xl">{primeiraVez ? 'Primeira vez aqui? Veja como usar em 2 minutos' : 'Tutorial do ClipForge'}</h2>
          </div>
          <button className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white" title="Fechar" onClick={fechar}><X className="h-6 w-6" /></button>
        </div>
        <div className="grid gap-4 lg:grid-cols-[1fr_230px]">
          <video ref={ref} src={VIDEO} controls autoPlay playsInline preload="auto" onTimeUpdate={(e) => setT(e.currentTarget.currentTime)}
            className="aspect-video w-full rounded-xl border border-cyan-400/20 bg-black" />
          <div className="grid max-h-[60vh] content-start gap-1 overflow-y-auto">
            <p className="label mb-1">Capítulos</p>
            {caps.map((c, i) => (
              <button key={c.id} onClick={() => ir(c.inicio)}
                className={`flex items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm transition ${i === atual ? 'bg-cyan-400/15 text-cyan-100' : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'}`}>
                <span className="w-10 shrink-0 font-mono text-xs text-slate-500">{Math.floor(c.inicio / 60)}:{String(Math.floor(c.inicio % 60)).padStart(2, '0')}</span>
                {c.titulo}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>Você pode rever este vídeo quando quiser no botão Tutorial do menu.</span>
          <button className="btn btn-ghost" onClick={fechar}>{primeiraVez ? 'Pular e começar' : 'Fechar'}</button>
        </div>
      </div>
    </div>
  )
}
