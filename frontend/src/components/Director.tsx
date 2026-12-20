import { useState } from 'react'
import { Clapperboard, Eye, EyeOff, RefreshCw, Wand2 } from 'lucide-react'
import { api, fmtTime } from '../lib/api'
import type { SceneType } from '../motion/types'

export type Intensity = 'off' | 'sutil' | 'equilibrada' | 'dinamica'
export const INTENSITY_KEY = 'clipforge.director'

/** Linha da lista resumida (scene_planner.summary). */
export type SceneSummary = { id: string; type: SceneType; name: string; start: number; end: number; what: string; enabled: boolean; reason?: string }
/** O que volta para o backend ao refazer: remover (enabled false) ou trocar o tipo. */
export type SceneEdit = { id: string; type: SceneType; enabled: boolean; start: number; end: number }

export const SCENE_TYPES: { id: SceneType; name: string; color: string }[] = [
  { id: 'hook', name: 'Gancho', color: 'text-fuchsia-300' },
  { id: 'list', name: 'Lista / checklist', color: 'text-cyan-300' },
  { id: 'compare', name: 'Comparação', color: 'text-amber-300' },
  { id: 'negation', name: 'Risco (negação)', color: 'text-rose-300' },
  { id: 'keyword', name: 'Termo-chave', color: 'text-emerald-300' },
  { id: 'image', name: 'Imagem (B-roll)', color: 'text-sky-300' },
  { id: 'clean', name: 'Câmera limpa', color: 'text-slate-400' },
]

const LEVELS: { id: Intensity; name: string; hint: string }[] = [
  { id: 'off', name: 'Desligada', hint: 'Só o estilo do template, igual antes.' },
  { id: 'sutil', name: 'Sutil', hint: 'Poucas cenas: gancho, listas e comparações fortes. Zoom leve.' },
  { id: 'equilibrada', name: 'Equilibrada', hint: 'Gancho, listas, comparações, riscos e números importantes.' },
  { id: 'dinamica', name: 'Dinâmica', hint: 'Bem editado: mais termos-chave, punch-ins, SFX e B-roll da pasta local.' },
]

/** Seletor "Intensidade da edição automática" (Sutil / Equilibrada / Dinâmica). */
export function IntensityPicker({ value, onChange }: { value: Intensity; onChange: (v: Intensity) => void }) {
  const cur = LEVELS.find((l) => l.id === value) ?? LEVELS[2]
  return (
    <div className="rounded-2xl border border-white/5 bg-slate-900/40 p-3">
      <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Wand2 className="h-4 w-4 text-cyan-300" />Intensidade da edição automática
      </div>
      <div className="grid grid-cols-4 gap-1 rounded-xl bg-slate-950/60 p-1">
        {LEVELS.map((l) => (
          <button key={l.id} onClick={() => onChange(l.id)}
            className={`rounded-lg px-2 py-1.5 text-xs font-semibold transition ${value === l.id ? 'bg-cyan-400 text-slate-950' : 'text-slate-300 hover:bg-white/5'}`}>
            {l.name}
          </button>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-400">
        {cur.hint}{value !== 'off' && ' O template escolhido vira o tema (cores, fontes, fundo, legenda e sons); o Diretor decide as cenas pela fala.'}
      </p>
    </div>
  )
}

export const edits = (scenes: SceneSummary[]): SceneEdit[] =>
  scenes.map((s) => ({ id: s.id, type: s.type, enabled: s.enabled, start: s.start, end: s.end }))

/**
 * Lista resumida das cenas que o Diretor planejou: tempo, tipo e o que aparece.
 * Dá para esconder (remover) ou trocar o tipo de cada cena e "Replanejar" antes de refazer o render.
 */
export function SceneList({ scenes, onChange, plan }: {
  scenes: SceneSummary[] | null; onChange: (s: SceneSummary[]) => void
  plan?: { media_id: string; start: number; end: number; template?: string; style?: unknown; intensity: Intensity; title?: string }
}) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const replan = async (keep: boolean) => {
    if (!plan || plan.intensity === 'off') return
    setBusy(true); setErr(null)
    try {
      const r = await api.planScenes({ ...plan, scenes: keep && scenes ? edits(scenes) : undefined })
      onChange(r.scenes)
    } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  if (!scenes?.length && !plan) return null
  const active = scenes?.filter((s) => s.enabled && s.type !== 'clean').length ?? 0
  return (
    <details className="mt-3 rounded-xl bg-slate-900/50 p-2 text-xs" open={!!scenes?.length && scenes.length <= 8}>
      <summary className="flex cursor-pointer items-center gap-2 text-slate-300">
        <Clapperboard className="h-3.5 w-3.5 text-cyan-300" />Cenas do Diretor ({active} ativas)
      </summary>
      <div className="mt-2 grid gap-1.5">
        {(scenes ?? []).map((s, i) => {
          const tp = SCENE_TYPES.find((x) => x.id === s.type)
          const set = (patch: Partial<SceneSummary>) => onChange(scenes!.map((x, k) => (k === i ? { ...x, ...patch } : x)))
          return (
            <div key={s.id} className={`flex items-start gap-2 rounded-lg px-1.5 py-1 ${s.enabled ? 'bg-white/[.03]' : 'opacity-45'}`}>
              <span className="w-[74px] shrink-0 pt-1 font-mono text-cyan-200">{fmtTime(s.start)}–{fmtTime(s.end)}</span>
              <div className="min-w-0 flex-1">
                <select className={`w-full rounded-md border border-white/10 bg-slate-950/70 px-1 py-0.5 text-xs font-semibold ${tp?.color ?? ''}`}
                  value={s.type} onChange={(e) => set({ type: e.target.value as SceneType, what: '(refaz o conteúdo ao renderizar)' })}>
                  {SCENE_TYPES.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                </select>
                {s.what && <p className="mt-0.5 line-clamp-2 text-slate-300" title={s.reason}>{s.what}</p>}
              </div>
              <button className="mt-0.5 rounded p-1 text-slate-400 hover:bg-white/10 hover:text-white" title={s.enabled ? 'Remover esta cena' : 'Voltar esta cena'}
                onClick={() => set({ enabled: !s.enabled })}>
                {s.enabled ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
              </button>
            </div>
          )
        })}
        {!scenes?.length && <p className="text-slate-500">Nenhuma cena planejada ainda.</p>}
        {plan && plan.intensity !== 'off' && (
          <div className="mt-1 flex flex-wrap gap-2">
            <button className="btn btn-ghost !px-2 !py-1 text-xs" disabled={busy} onClick={() => replan(false)}
              title="Planeja de novo para o início/fim e a intensidade atuais (sem renderizar)">
              <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} />Replanejar
            </button>
            <span className="self-center text-slate-500">Edite e clique em Refazer para renderizar.</span>
          </div>
        )}
        {err && <p className="text-rose-300">{err}</p>}
      </div>
    </details>
  )
}
