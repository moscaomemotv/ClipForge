import type { ChartBlock, LineChartLayer } from '../types'
import { clamp, easeOut } from '../sync'
import type { Ctx } from './ctx'

const DEFAULT_BLOCKS: ChartBlock[] = [
  { label: 'Sem estratégia', color: '#f87171', points: [0.1, 0.18, 0.15, 0.25, 0.22, 0.3, 0.28] },
  { label: 'Com o método', color: '#34d399', points: [0.1, 0.22, 0.35, 0.5, 0.64, 0.8, 0.95] },
]

/** Blocos empilhados com curvas sendo desenhadas (stroke-dashoffset) ate a linha pontilhada de META. */
export function LineChart({ layer, ctx }: { layer: LineChartLayer; ctx: Ctx }) {
  const chart = ctx.content.chart
  const blocks = chart?.blocks?.length ? chart.blocks : layer.blocks?.length ? layer.blocks : DEFAULT_BLOCKS
  const goalLabel = chart?.goalLabel ?? layer.goalLabel ?? 'META'
  const x = layer.x ?? 70, y = layer.y ?? 130, w = layer.w ?? 940, h = layer.h ?? 720
  const gap = 28
  const bh = (h - gap * (blocks.length - 1)) / blocks.length
  const goal = layer.goal ?? 0.8
  const start = layer.start ?? 0.5, draw = layer.draw ?? 2.4, stagger = layer.stagger ?? 0.9
  return (
    <div style={{ position: 'absolute', left: x, top: y, width: w, height: h }}>
      {blocks.map((b, i) => {
        const t0 = chart?.starts?.[i] ?? start + i * stagger
        const k = easeOut((ctx.t - t0) / draw)
        const appear = clamp((ctx.t - t0 + 0.4) / 0.4)
        const pad = 36, iw = w - pad * 2, ih = bh - 110
        const pts = b.points.map((v, j) => [pad + (iw * j) / (b.points.length - 1), 80 + ih * (1 - v)] as const)
        const d = pts.map(([px, py], j) => {
          if (!j) return `M ${px} ${py}`
          const [qx, qy] = pts[j - 1]
          const cx = (qx + px) / 2
          return `C ${cx} ${qy} ${cx} ${py} ${px} ${py}`
        }).join(' ')
        const gy = 80 + ih * (1 - goal)
        const reached = Math.max(...b.points) >= goal
        const last = pts[pts.length - 1]
        return (
          <div key={i} style={{ position: 'absolute', left: 0, top: i * (bh + gap), width: w, height: bh, opacity: appear,
            transform: `translateY(${(1 - appear) * 30}px)`, borderRadius: 28, background: 'rgba(12,12,22,.82)',
            border: '1.5px solid rgba(255,255,255,.1)', boxShadow: '0 20px 60px -20px rgba(0,0,0,.8)' }}>
            <div style={{ position: 'absolute', left: pad, top: 24, fontFamily: 'Montserrat Black', fontSize: 38, color: '#fff' }}>
              <span style={{ display: 'inline-block', width: 18, height: 18, borderRadius: 9, background: b.color, marginRight: 14, boxShadow: `0 0 16px ${b.color}` }} />
              {b.label}
            </div>
            <svg width={w} height={bh} style={{ position: 'absolute', inset: 0 }}>
              <line x1={pad} x2={w - pad} y1={gy} y2={gy} stroke="#fff" strokeOpacity={0.55} strokeWidth={3} strokeDasharray="14 12" />
              <text x={w - pad} y={gy - 14} textAnchor="end" fill="#fff" fillOpacity={0.8} fontFamily="Montserrat Black" fontSize={26} letterSpacing={4}>{goalLabel}</text>
              <path d={d} fill="none" stroke={b.color} strokeWidth={9} strokeLinecap="round" pathLength={1}
                strokeDasharray={1} strokeDashoffset={1 - k} style={{ filter: `drop-shadow(0 0 10px ${b.color})` }} />
              {k > 0.98 && <circle cx={last[0]} cy={last[1]} r={14} fill={b.color} style={{ filter: `drop-shadow(0 0 12px ${b.color})` }} />}
              {k > 0.98 && reached && (
                <text x={last[0] - 26} y={last[1] - 26} textAnchor="end" fill={b.color} fontFamily="Montserrat Black" fontSize={34}>✓ META</text>
              )}
            </svg>
          </div>
        )
      })}
    </div>
  )
}
