import type { NeonIconsLayer } from '../types'
import { clamp, pop } from '../sync'
import { ICONS } from './icons'
import { glowFilter, type Ctx } from './ctx'

/** Um icone neon por vez, com entrada pop e pulso de brilho. "cycle" acende os numeros 1-4 em sequencia. */
export function NeonIcons({ layer, ctx }: { layer: NeonIconsLayer; ctx: Ctx }) {
  const icons = layer.icons?.length ? layer.icons : ['brain', 'cycle', 'arrow', 'bolt'] as const
  let every = layer.every ?? 2.6
  const start = layer.start ?? 0.6
  const tl = ctx.content.icons
  let name = icons[0]
  let local = 0
  if (tl?.length) {
    // icone do tema que esta sendo falado (roteiro)
    let k = -1
    for (let i = 0; i < tl.length; i++) if (tl[i].t <= ctx.t) k = i
    if (k < 0) return null
    name = tl[k].icon
    local = ctx.t - tl[k].t
    every = Math.max(1, (tl[k + 1]?.t ?? ctx.duration + 0.3) - tl[k].t)
  } else {
    if (ctx.t < start) return null
    name = icons[Math.floor((ctx.t - start) / every) % icons.length]
    local = (ctx.t - start) % every
  }
  const size = layer.size ?? 240
  const color = layer.color ?? '#c4b5fd'
  const glow = layer.glow ?? '#7c3aed'
  const scale = pop(local / 0.45) * (local > every - 0.25 ? clamp((every - local) / 0.25) : 1)
  const pulse = 1 + 0.6 * (0.5 + 0.5 * Math.sin(ctx.t * 5))
  const draw = clamp(local / 0.7)
  return (
    <div style={{ position: 'absolute', left: (layer.x ?? 540) - size / 2, top: layer.y ?? 560, width: size, height: size,
      transform: `scale(${scale})`, filter: glowFilter(glow, pulse) }}>
      <svg viewBox="0 0 100 100" width={size} height={size} fill="none" stroke={color} strokeWidth={3.2} strokeLinecap="round" strokeLinejoin="round">
        {ICONS[name].map((d, i) => <path key={i} d={d} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />)}
        {name === 'cycle' && [[20, 30], [42, 30], [58, 70], [80, 70]].map(([x, y], i) => {
          const on = local > 0.5 + i * ((every - 0.8) / 4)
          return (
            <g key={i}>
              <circle cx={x} cy={y + (y < 50 ? -6 : 6)} r={7} fill={on ? color : 'none'} stroke={color} strokeWidth={2} />
              <text x={x} y={y + (y < 50 ? -3 : 9)} textAnchor="middle" fontSize={9} fontFamily="Montserrat Black"
                fill={on ? '#0b0614' : color} stroke="none">{i + 1}</text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
