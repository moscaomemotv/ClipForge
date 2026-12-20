import type { NeonTitleLayer } from '../types'
import { clamp, pop } from '../sync'
import type { Ctx } from './ctx'

/** Titulo misturando sans bold branca + serifada italica com glow. */
export function NeonTitle({ layer, ctx }: { layer: NeonTitleLayer; ctx: Ctx }) {
  const start = layer.start ?? 0.1
  const end = layer.duration ? start + layer.duration : ctx.duration + 1
  if (ctx.t < start || ctx.t > end) return null
  const raw = (ctx.content.title || (layer.text && layer.text !== 'auto' ? layer.text : ctx.title) || '').trim()
  const words = raw.replace(/[.!?]+$/, '').split(/\s+/).filter(Boolean).slice(0, 9)
  if (!words.length) return null
  const nSerif = Math.min(words.length - 1, Math.max(1, layer.serifWords ?? (words.length > 4 ? 2 : 1)))
  const sans = words.slice(0, words.length - nSerif)
  const serif = words.slice(words.length - nSerif)
  const size = layer.size ?? 84
  const glow = layer.glow ?? '#8b5cf6'
  const k = ctx.t - start
  const out = layer.duration ? clamp((end - ctx.t) / 0.3) : 1
  return (
    <div style={{ position: 'absolute', left: 60, right: 60, top: layer.y ?? 150, textAlign: 'center', lineHeight: 1.08, opacity: out }}>
      <span style={{
        display: 'inline-block', fontFamily: 'Montserrat Black', fontSize: size, color: layer.sansColor ?? '#fff',
        letterSpacing: -1, transform: `translateY(${(1 - pop(k / 0.45)) * 40}px)`, opacity: clamp(k / 0.25),
        textShadow: '0 6px 24px rgba(0,0,0,.6)',
      }}>{sans.join(' ')}</span>
      <span style={{
        display: 'inline-block', fontFamily: 'Instrument Serif', fontStyle: 'italic', fontSize: size * 1.18,
        color: layer.serifColor ?? '#ddd6fe', marginLeft: size * 0.25, opacity: clamp((k - 0.25) / 0.3),
        transform: `scale(${0.85 + 0.15 * pop((k - 0.25) / 0.5)})`,
        textShadow: `0 0 18px ${glow}, 0 0 42px ${glow}, 0 0 80px ${glow}`,
      }}>{serif.join(' ')}</span>
    </div>
  )
}
