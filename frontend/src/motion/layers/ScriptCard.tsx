import type { ScriptCardLayer } from '../types'
import { clamp, pop, speechProgress } from '../sync'
import type { Ctx } from './ctx'

/** Card de roteiro (skeleton UI): linhas simuladas acendem conforme a fala avanca. */
export function ScriptCard({ layer, ctx }: { layer: ScriptCardLayer; ctx: Ctx }) {
  const sc = ctx.content.script
  const real = sc?.lines?.length ? sc.lines : null
  const n = real ? real.length : layer.lines ?? 8
  const x = layer.x ?? 90, y = layer.y ?? 170, w = layer.w ?? 900, h = layer.h ?? 660
  const accent = layer.accent ?? '#22d3ee'
  const p = ctx.words.length ? speechProgress(ctx.words, ctx.t) : clamp(ctx.t / ctx.duration)
  const a = pop(ctx.t / 0.5)
  const widths = Array.from({ length: n }, (_, i) => 0.55 + ((i * 37) % 40) / 100)
  return (
    <div style={{ position: 'absolute', left: x, top: y, width: w, height: h, borderRadius: 30, padding: 44,
      background: layer.bg ?? 'rgba(10,12,20,.92)', border: '1.5px solid rgba(255,255,255,.12)',
      boxShadow: `0 30px 80px -30px rgba(0,0,0,.9), inset 0 1px 0 rgba(255,255,255,.06)`,
      transform: `scale(${0.92 + 0.08 * a})`, opacity: clamp(ctx.t / 0.3) }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 34 }}>
        {['#f87171', '#fbbf24', '#34d399'].map((c) => <span key={c} style={{ width: 18, height: 18, borderRadius: 9, background: c, opacity: 0.85 }} />)}
        <span style={{ marginLeft: 16, fontFamily: 'Montserrat Black', fontSize: 30, letterSpacing: 6, color: '#94a3b8' }}>{sc?.title ?? layer.title ?? 'ROTEIRO'}</span>
        <span style={{ marginLeft: 'auto', fontFamily: 'Montserrat', fontWeight: 800, fontSize: 26, color: accent }}>{Math.round(p * 100)}%</span>
      </div>
      <div style={{ display: 'grid', gap: (h - 190) / n - 26 > 10 ? (h - 190) / n - 26 : 14 }}>
        {widths.map((wd, i) => {
          // com roteiro: a linha acende quando aquela frase comeca a ser dita
          const fill = real && sc?.times?.[i] !== undefined
            ? clamp((ctx.t - sc.times[i]) / Math.max(0.6, ((sc.times[i + 1] ?? ctx.duration) - sc.times[i]) * 0.8))
            : clamp(p * n - i)
          if (real) {
            const on = fill > 0
            return (
              <div key={i} style={{ position: 'relative', fontFamily: 'Montserrat', fontWeight: 800, fontSize: Math.min(40, (h - 190) / n - 10),
                lineHeight: 1.15, color: on ? '#fff' : 'rgba(255,255,255,.18)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                <span style={{ position: 'absolute', left: 0, bottom: -4, height: 4, width: `${fill * 100}%`, background: accent,
                  borderRadius: 2, boxShadow: fill < 1 ? `0 0 12px ${accent}` : undefined }} />
                {real[i]}
              </div>
            )
          }
          return (
            <div key={i} style={{ position: 'relative', height: 26, width: `${wd * 100}%`, borderRadius: 13, background: 'rgba(255,255,255,.07)', overflow: 'hidden' }}>
              <div style={{ position: 'absolute', inset: 0, width: `${fill * 100}%`, borderRadius: 13, background: accent,
                boxShadow: fill > 0 && fill < 1 ? `0 0 18px ${accent}` : undefined, opacity: fill >= 1 ? 0.55 : 1 }} />
            </div>
          )
        })}
      </div>
    </div>
  )
}
