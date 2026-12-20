import type { NumberedListLayer } from '../types'
import { autoItems, clamp, itemTimes, pop } from '../sync'
import type { Ctx } from './ctx'

/** Lista 1., 2., 3. que aparece quando cada item e falado. */
export function NumberedList({ layer, ctx }: { layer: NumberedListLayer; ctx: Ctx }) {
  const count = layer.count ?? 3
  const items = ctx.content.list?.filter(Boolean).length ? ctx.content.list!.filter(Boolean)
    : Array.isArray(layer.items) && layer.items.length ? layer.items : autoItems(ctx.words, count)
  const given = ctx.content.listTimes
  const auto = itemTimes(items, ctx.words, ctx.duration)
  // tempos exatos do roteiro (quando o item e falado); sem eles, procura na fala
  const times = items.map((_, i) => (typeof given?.[i] === 'number' ? (given[i] as number) : auto[i]))
  if (!times.length || ctx.t < Math.min(...times)) return null   // painel so aparece com o 1o item
  const size = layer.size ?? 50
  const accent = layer.accent ?? '#22d3ee'
  return (
    <div style={{ position: 'absolute', left: layer.x ?? 50, top: layer.y ?? 1020, width: layer.w ?? 620, display: 'grid', gap: size * 0.45,
      padding: layer.panel === false ? 0 : 30, borderRadius: 28, background: layer.panel === false ? undefined : 'linear-gradient(90deg, rgba(0,0,0,.75), rgba(0,0,0,0))' }}>
      {items.map((it, i) => {
        const k = ctx.t - times[i]
        if (k < 0) return null
        const a = pop(k / 0.4)
        const current = i === items.length - 1 || ctx.t < times[i + 1]
        return (
          <div key={i} style={{ display: 'flex', alignItems: 'center', gap: size * 0.4, transform: `translateX(${(1 - a) * -60}px)`, opacity: clamp(k / 0.2) }}>
            <span style={{ fontFamily: 'Montserrat Black', fontSize: size * 1.3, color: accent, minWidth: size * 1.1,
              textShadow: current ? `0 0 20px ${accent}` : undefined }}>{i + 1}.</span>
            <span style={{ fontFamily: 'Montserrat', fontWeight: 800, fontSize: size, color: layer.color ?? '#fff', lineHeight: 1.1,
              textShadow: '0 4px 18px rgba(0,0,0,.8)', opacity: current ? 1 : 0.75 }}>{it}</span>
          </div>
        )
      })}
    </div>
  )
}
