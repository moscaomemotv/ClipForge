import type { DarkGridLayer } from '../types'
import { H, W } from '../types'
import type { Ctx } from './ctx'

/** Fundo escuro com grid sutil. Deixa um "buraco" arredondado onde entra o video (slot). */
export function DarkGrid({ layer, ctx }: { layer: DarkGridLayer; ctx: Ctx }) {
  const cell = layer.cell ?? 60
  const grid = layer.grid ?? '#7c3aed'
  const s = ctx.slot
  const r = s?.radius ?? 0
  const pulse = 0.6 + 0.4 * Math.sin(ctx.t * 2.2)
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <pattern id="cf-grid" width={cell} height={cell} patternUnits="userSpaceOnUse">
          <path d={`M ${cell} 0 L 0 0 0 ${cell}`} fill="none" stroke={grid} strokeOpacity={layer.gridOpacity ?? 0.14} strokeWidth={1.5} />
        </pattern>
        <radialGradient id="cf-vig" cx="50%" cy="30%" r="80%">
          <stop offset="0%" stopColor={layer.glow ?? grid} stopOpacity={0.22} />
          <stop offset="60%" stopColor="#000" stopOpacity={0} />
        </radialGradient>
        <mask id="cf-hole">
          <rect width={W} height={H} fill="#fff" />
          {s && <rect x={s.x} y={s.y} width={s.w} height={s.h} rx={r} fill="#000" />}
        </mask>
      </defs>
      <g mask="url(#cf-hole)">
        <rect width={W} height={H} fill={layer.color ?? '#030308'} />
        <rect width={W} height={H} fill="url(#cf-vig)" />
        <rect width={W} height={H} fill="url(#cf-grid)" />
      </g>
      {s && (
        <rect x={s.x} y={s.y} width={s.w} height={s.h} rx={r} fill="none" stroke={s.border ?? layer.glow ?? grid}
          strokeWidth={4} strokeOpacity={0.55 + 0.35 * pulse} style={{ filter: `drop-shadow(0 0 14px ${s.border ?? layer.glow ?? grid})` }} />
      )}
    </svg>
  )
}
