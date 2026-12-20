import { Img } from 'remotion'
import type { CompareItem, SplitCompareLayer } from '../types'
import { clamp, pop } from '../sync'
import type { Ctx } from './ctx'

const DEFAULT_ITEMS: CompareItem[] = [
  { label: 'Vídeo comum', stat: '1.2K', sub: 'views', color: '#94a3b8' },
  { label: 'Com o método', stat: '487K', sub: 'views', color: '#22d3ee' },
]

/** Metade superior em 2 colunas: print/video lado a lado + numero grande embaixo. */
export function SplitCompare({ layer, ctx }: { layer: SplitCompareLayer; ctx: Ctx }) {
  const base = layer.items?.length ? layer.items : DEFAULT_ITEMS
  const items = base.slice(0, 2).map((it, i) => {
    const c = ctx.content.stats?.[i] ?? {}
    return { ...it, ...Object.fromEntries(Object.entries(c).filter(([, v]) => v !== undefined && v !== null && v !== '')) } as CompareItem & { at?: number; countAt?: number }
  })
  const y = layer.y ?? 0, h = layer.h ?? 960
  const start = layer.start ?? 0.2
  const colW = 1080 / 2
  return (
    <div style={{ position: 'absolute', left: 0, top: y, width: 1080, height: h, background: layer.bg ?? '#05060c' }}>
      {items.map((it, i) => {
        // com roteiro: cada lado entra quando e falado e o numero conta quando e dito
        const t0 = typeof it.at === 'number' ? it.at : start + i * 0.35
        const a = pop((ctx.t - t0) / 0.5)
        const c0 = typeof it.countAt === 'number' ? it.countAt : t0 + 0.4
        const n = clamp((ctx.t - c0) / 1.2)
        const stat = ctx.t < c0 && typeof it.countAt === 'number' ? '?' : countUp(it.stat, n)
        const statSize = Math.min(104, Math.floor((colW - 56) / Math.max(1, it.stat.length * 0.62)))
        const color = it.color ?? (i ? '#22d3ee' : '#94a3b8')
        return (
          <div key={i} style={{ position: 'absolute', left: i * colW + 28, top: 40, width: colW - 56, height: h - 70,
            transform: `scale(${0.9 + 0.1 * a})`, opacity: clamp(a) }}>
            <div style={{ fontFamily: 'Montserrat Black', fontSize: 34, color: '#fff', textAlign: 'center', marginBottom: 16 }}>{it.label}</div>
            <div style={{ height: h - 330, borderRadius: 26, overflow: 'hidden', border: `3px solid ${color}`,
              boxShadow: `0 0 40px -8px ${color}`, background: 'linear-gradient(160deg,#151826,#0a0b12)' }}>
              {it.image
                ? <Img src={it.image} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                : <Skeleton t={ctx.t - t0} color={color} />}
            </div>
            <div style={{ marginTop: 18, textAlign: 'center', fontFamily: 'Montserrat Black', fontSize: statSize, lineHeight: 1,
              height: 104, display: 'flex', alignItems: 'center', justifyContent: 'center',
              color, textShadow: `0 0 28px ${color}` }}>{stat}</div>
            {it.sub && <div style={{ textAlign: 'center', fontFamily: 'Montserrat', fontWeight: 800, fontSize: 30, color: '#cbd5e1', letterSpacing: 3 }}>{it.sub.toUpperCase()}</div>}
          </div>
        )
      })}
    </div>
  )
}

/** "487K" contando de 0 ate o valor. Texto sem numero aparece direto. */
export function countUp(stat: string, k: number) {
  const m = stat.match(/^([^\d]*)([\d.,]+)(.*)$/)
  if (!m || k >= 1) return stat
  const num = parseFloat(m[2].replace(',', '.'))
  if (!isFinite(num)) return stat
  const dec = (m[2].split(/[.,]/)[1] || '').length
  return `${m[1]}${(num * k).toFixed(dec)}${m[3]}`
}

function Skeleton({ t, color }: { t: number; color: string }) {
  return (
    <div style={{ padding: 26, display: 'grid', gap: 18 }}>
      <div style={{ height: 180, borderRadius: 16, background: 'rgba(255,255,255,.06)' }} />
      {[0.9, 0.7, 0.8, 0.5].map((wd, i) => (
        <div key={i} style={{ height: 22, width: `${wd * 100}%`, borderRadius: 11,
          background: clamp(t - 0.5 - i * 0.3) > 0 ? color : 'rgba(255,255,255,.08)', opacity: 0.8 }} />
      ))}
    </div>
  )
}
