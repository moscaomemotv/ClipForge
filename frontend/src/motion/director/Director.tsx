import type { CSSProperties, ReactNode } from 'react'
import { Img } from 'remotion'
import type { CompareSide, Scene, Theme, Timeline } from '../types'
import { ICONS } from '../layers/icons'
import { clamp, easeOut, pop } from '../sync'

/**
 * Diretor de Edicao: desenha as cenas da timeline.json (core/scene_planner.py) por cima do video,
 * vestidas com as cores e fontes do tema (core/theme.py). O mesmo componente serve ao preview
 * (@remotion/player) e ao render (PNG transparente que o FFmpeg compoe).
 * Area das cenas: y 180..900 (fora da UI do TikTok/Reels no topo e longe da legenda embaixo).
 */
export function Director({ timeline, t }: { timeline: Timeline; t: number }) {
  const th = timeline.theme
  return (
    <>
      {timeline.scenes.filter((s) => s.enabled !== false && t >= s.start - 0.05 && t <= s.end + 0.35).map((s) => (
        <SceneView key={s.id} scene={s} theme={th} t={t} />
      ))}
    </>
  )
}

function SceneView({ scene, theme, t }: { scene: Scene; theme: Theme; t: number }) {
  const inK = easeOut((t - scene.start) / 0.35)
  const outK = clamp((scene.end + 0.3 - t) / 0.3)
  const a = Math.min(inK, outK)
  const p = { scene, theme, t, a }
  switch (scene.type) {
    case 'hook': return <HookScene {...p} />
    case 'list': return <ListScene {...p} />
    case 'compare': return <CompareScene {...p} />
    case 'negation': return <NegationScene {...p} />
    case 'keyword': return <KeywordScene {...p} />
    case 'image': return <ImageScene {...p} />
    default: return null
  }
}

type P = { scene: Scene; theme: Theme; t: number; a: number }

/* ------------------------------------------------------------------ base visual do tema */

export function rgba(hex: string, alpha: number) {
  const h = hex.replace('#', '')
  const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${alpha})`
}

const isLight = (th: Theme) => th.background === 'grid-light'

/** Fundo dos cards conforme o tema: grid escuro, grid claro, neon, clean ou vidro. */
export function panelStyle(th: Theme, accent = th.palette.accent): CSSProperties {
  const c = th.palette
  const grid = (col: string, op: number, cell = 48): CSSProperties => ({
    backgroundImage: `linear-gradient(${rgba(col, op)} 1.5px, transparent 1.5px), linear-gradient(90deg, ${rgba(col, op)} 1.5px, transparent 1.5px)`,
    backgroundSize: `${cell}px ${cell}px`,
  })
  const base: CSSProperties = { borderRadius: th.radius, overflow: 'hidden', position: 'relative' }
  switch (th.background) {
    case 'grid-dark':
      return { ...base, backgroundColor: rgba(c.bg, 0.9), ...grid(accent, 0.14), border: `2px solid ${rgba(accent, 0.55)}`,
        boxShadow: `0 0 40px ${rgba(accent, 0.35)}, 0 24px 60px rgba(0,0,0,.55)` }
    case 'grid-light':
      return { ...base, backgroundColor: rgba('#F8FAFC', 0.96), ...grid('#0F172A', 0.07), border: '2px solid rgba(15,23,42,.12)',
        boxShadow: '0 24px 60px rgba(0,0,0,.35)' }
    case 'neon':
      return { ...base, backgroundColor: 'rgba(5,6,15,.86)', border: `3px solid ${accent}`,
        boxShadow: `0 0 24px ${accent}, 0 0 70px ${rgba(accent, 0.45)}, inset 0 0 30px ${rgba(accent, 0.25)}` }
    case 'clean':
      return { ...base, backgroundColor: 'rgba(12,15,24,.78)', boxShadow: '0 20px 50px rgba(0,0,0,.45)' }
    default:
      return { ...base, background: `linear-gradient(160deg, ${rgba(c.surface, 0.82)}, ${rgba(c.bg, 0.72)})`,
        border: '2px solid rgba(255,255,255,.14)', boxShadow: `0 24px 60px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.12)` }
  }
}

const textColor = (th: Theme) => (isLight(th) ? '#0B0F19' : th.palette.text)
const glow = (th: Theme, c: string) => (th.background === 'neon' || th.background === 'grid-dark' ? `0 0 18px ${rgba(c, 0.8)}` : '0 4px 18px rgba(0,0,0,.6)')
const up = (th: Theme, s: string) => (th.fonts.uppercase ? s.toUpperCase() : s)

function Icon({ name, size, color, k = 1 }: { name: string; size: number; color: string; k?: number }) {
  const paths = ICONS[name as keyof typeof ICONS] ?? ICONS.star
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" style={{ overflow: 'visible', filter: `drop-shadow(0 0 10px ${color})` }}>
      {paths.map((d, i) => (
        <path key={i} d={d} fill="none" stroke={color} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round"
          pathLength={1} strokeDasharray={1} strokeDashoffset={1 - clamp(k)} />
      ))}
    </svg>
  )
}

/** Numero que conta de 0 ate o valor ("487K", "R$ 10K", "50%"). Texto sem numero fica igual. */
function countUp(stat: string, k: number) {
  const m = stat.match(/(\d+(?:[.,]\d+)?)/)
  if (!m || k >= 1) return stat
  const v = parseFloat(m[1].replace(',', '.'))
  const cur = v * easeOut(k)
  const txt = Number.isInteger(v) ? String(Math.round(cur)) : cur.toFixed(1).replace('.', ',')
  return stat.replace(m[1], txt)
}

function Box({ x, y, w, children, style }: { x: number; y: number; w: number; children: ReactNode; style?: CSSProperties }) {
  return <div style={{ position: 'absolute', left: x, top: y, width: w, ...style }}>{children}</div>
}

/* ------------------------------------------------------------------ cenas */

function HookScene({ scene, theme, t, a }: P) {
  const c = theme.palette
  const title = up(theme, scene.data.title ?? '')
  const words = title.split(/\s+/).filter(Boolean)
  const serifN = Math.min(scene.data.serif_words ?? 1, Math.max(0, words.length - 1))
  const sans = words.slice(0, words.length - serifN).join(' ')
  const serif = words.slice(words.length - serifN).join(' ').toLowerCase()
  const k = pop((t - scene.start) / 0.5)
  const size = title.length > 34 ? 66 : title.length > 22 ? 76 : 88
  return (
    <Box x={70} y={190} w={940} style={{ opacity: a, transform: `translateY(${(1 - k) * -40}px) scale(${0.92 + 0.08 * k})`, textAlign: 'center' }}>
      {scene.data.kicker ? (
        <div style={{ display: 'inline-block', padding: '10px 26px', borderRadius: 999, background: c.accent, color: c.on_accent,
          fontFamily: theme.fonts.sans, fontWeight: 800, fontSize: 34, letterSpacing: 2, marginBottom: 22,
          boxShadow: `0 0 30px ${rgba(c.accent, 0.6)}` }}>{scene.data.kicker.toUpperCase()}</div>
      ) : null}
      <div style={{ ...panelStyle(theme), padding: '34px 40px' }}>
        <span style={{ fontFamily: theme.fonts.display, fontWeight: 900, fontSize: size, lineHeight: 1.05, color: textColor(theme), textShadow: glow(theme, c.accent) }}>{sans} </span>
        {serif ? <span style={{ fontFamily: theme.fonts.serif, fontStyle: 'italic', fontSize: size * 1.08, lineHeight: 1.05, color: c.accent2,
          textShadow: glow(theme, c.accent2) }}>{serif}</span> : null}
      </div>
    </Box>
  )
}

function ListScene({ scene, theme, t, a }: P) {
  const c = theme.palette
  const items = scene.data.items ?? []
  const check = scene.data.style === 'checklist'
  const fs = items.length > 4 ? 44 : 52
  return (
    <Box x={60} y={210} w={960} style={{ opacity: a, transform: `translateY(${(1 - a) * -30}px)` }}>
      <div style={{ ...panelStyle(theme), padding: '34px 40px', display: 'grid', gap: 22 }}>
        {scene.data.heading ? <div style={{ fontFamily: theme.fonts.display, fontSize: 46, color: c.accent, letterSpacing: 2, textShadow: glow(theme, c.accent) }}>{scene.data.heading}</div> : null}
        {items.map((it, i) => {
          const k = t - it.t
          const said = k >= 0
          if (!check && !said) return null
          const e = pop(k / 0.4)
          const current = said && (i === items.length - 1 || t < items[i + 1].t)
          return (
            <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 26, opacity: said ? 1 : 0.35,
              transform: said ? `translateX(${(1 - e) * -50}px)` : undefined }}>
              {check ? (
                <svg width={64} height={64} viewBox="0 0 64 64" style={{ flexShrink: 0 }}>
                  <rect x={4} y={4} width={56} height={56} rx={14} fill={said ? c.accent : 'transparent'} stroke={said ? c.accent : rgba(textColor(theme), 0.4)} strokeWidth={4} />
                  {said && <path d="M17 33l10 10 21-22" fill="none" stroke={c.on_accent} strokeWidth={7} strokeLinecap="round" strokeLinejoin="round"
                    pathLength={1} strokeDasharray={1} strokeDashoffset={1 - clamp(k / 0.3)} />}
                </svg>
              ) : (
                <div style={{ width: 70, height: 70, flexShrink: 0, borderRadius: 999, background: current ? c.accent : rgba(c.accent, 0.25),
                  color: current ? c.on_accent : c.accent, display: 'grid', placeItems: 'center', fontFamily: theme.fonts.display, fontSize: 40,
                  boxShadow: current ? `0 0 26px ${rgba(c.accent, 0.7)}` : undefined }}>{i + 1}</div>
              )}
              {said ? (
                <span style={{ fontFamily: theme.fonts.sans, fontWeight: 800, fontSize: fs, lineHeight: 1.1, color: textColor(theme),
                  opacity: current || check ? 1 : 0.7 }}>{up(theme, it.text)}</span>
              ) : (
                <div style={{ height: 26, width: `${55 + ((i * 17) % 30)}%`, borderRadius: 13, background: rgba(textColor(theme), 0.18) }} />
              )}
            </div>
          )
        })}
      </div>
    </Box>
  )
}

function SideCard({ side, good, theme, t, x }: { side: CompareSide; good: boolean; theme: Theme; t: number; x: number }) {
  const c = theme.palette
  const k = t - side.t
  if (k < 0) return null
  const e = pop(k / 0.45)
  const col = good ? c.good : c.bad
  const tone = good ? c.accent : c.muted
  const stat = countUp(side.stat, k / 0.7)
  return (
    <div style={{ position: 'absolute', left: x, top: 0, width: 440, height: 560, transform: `translateX(${(1 - e) * (good ? 80 : -80)}px) scale(${0.9 + 0.1 * e})`,
      opacity: clamp(k / 0.2) }}>
      <div style={{ ...panelStyle(theme, good ? c.accent : c.muted), height: '100%', padding: 34, display: 'flex', flexDirection: 'column', alignItems: 'center',
        justifyContent: 'center', gap: 18, textAlign: 'center', filter: good ? undefined : 'saturate(.55)' }}>
        <div style={{ width: 96, height: 96, borderRadius: 999, background: rgba(col, 0.18), border: `4px solid ${col}`, display: 'grid', placeItems: 'center' }}>
          <svg width={50} height={50} viewBox="0 0 50 50">{good
            ? <path d="M12 26l9 9 17-19" fill="none" stroke={col} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" />
            : <path d="M14 14l22 22M36 14L14 36" fill="none" stroke={col} strokeWidth={6} strokeLinecap="round" />}</svg>
        </div>
        <div style={{ fontFamily: theme.fonts.sans, fontWeight: 800, fontSize: 40, lineHeight: 1.1, color: good ? textColor(theme) : rgba(textColor(theme), 0.75) }}>{up(theme, side.label)}</div>
        {side.stat ? <div style={{ fontFamily: theme.fonts.display, fontSize: side.stat.length > 7 ? 70 : 96, lineHeight: 1, color: tone, textShadow: good ? glow(theme, tone) : undefined }}>{stat}</div> : null}
        {side.sub ? <div style={{ fontFamily: theme.fonts.sans, fontWeight: 700, fontSize: 32, color: rgba(textColor(theme), 0.7) }}>{side.sub}</div> : null}
      </div>
    </div>
  )
}

function CompareScene({ scene, theme, t, a }: P) {
  const { left, right } = scene.data
  if (!left || !right) return null
  const c = theme.palette
  const vsK = pop((t - right.t + 0.15) / 0.4)
  return (
    <Box x={60} y={240} w={960} style={{ height: 560, opacity: a }}>
      <SideCard side={left} good={false} theme={theme} t={t} x={0} />
      <SideCard side={right} good theme={theme} t={t} x={520} />
      {t >= left.t ? (
        <div style={{ position: 'absolute', left: 480 - 56, top: 280 - 56, width: 112, height: 112, borderRadius: 999, background: c.accent, color: c.on_accent,
          display: 'grid', placeItems: 'center', fontFamily: theme.fonts.display, fontSize: 44, transform: `scale(${t >= right.t - 0.15 ? 0.6 + 0.4 * vsK : 0.6})`,
          boxShadow: `0 0 34px ${rgba(c.accent, 0.8)}`, zIndex: 2 }}>{scene.data.vs ?? 'VS'}</div>
      ) : null}
    </Box>
  )
}

function NegationScene({ scene, theme, t, a }: P) {
  const c = theme.palette
  const ts = scene.data.t ?? scene.start + 0.3
  const k = clamp((t - ts) / 0.35)
  const shake = t >= ts && t < ts + 0.25 ? Math.sin((t - ts) * 80) * 4 : 0
  const strike = up(theme, scene.data.strike ?? '')
  const fs = Math.min(92, Math.floor(1300 / Math.max(1, strike.length)))
  return (
    <Box x={60} y={300} w={960} style={{ opacity: a, transform: `scale(${0.94 + 0.06 * a}) translateX(${shake}px)`, textAlign: 'center' }}>
      <div style={{ ...panelStyle(theme, c.bad), padding: '36px 40px' }}>
        {scene.data.lead ? <div style={{ fontFamily: theme.fonts.sans, fontWeight: 800, fontSize: 46, color: c.bad, letterSpacing: 1, marginBottom: 14 }}>{up(theme, scene.data.lead)}</div> : null}
        <div style={{ position: 'relative', display: 'inline-block' }}>
          <span style={{ fontFamily: theme.fonts.display, fontSize: fs, lineHeight: 1.05, whiteSpace: 'nowrap', color: textColor(theme), opacity: 1 - 0.35 * k }}>{strike}</span>
          {/* risco de caneta: tracado irregular que cruza a palavra */}
          <svg viewBox="0 0 100 20" preserveAspectRatio="none" style={{ position: 'absolute', left: '-4%', top: '38%', width: '108%', height: fs * 0.42, overflow: 'visible' }}>
            <path d="M0 12 C 20 6, 35 15, 52 9 S 85 13, 100 7" fill="none" stroke={c.bad} strokeWidth={10} strokeLinecap="round"
              vectorEffect="non-scaling-stroke" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - k}
              style={{ filter: `drop-shadow(0 0 8px ${rgba(c.bad, 0.8)})` }} />
          </svg>
        </div>
      </div>
    </Box>
  )
}

function KeywordScene({ scene, theme, t, a }: P) {
  const c = theme.palette
  const d = scene.data
  const k = pop((t - (scene.focus ?? scene.start)) / 0.45)
  const float = Math.sin(t * 2.2) * 6
  const img = d.broll?.image
  if (img) {
    const z = 1.04 + 0.08 * clamp((t - scene.start) / Math.max(0.5, scene.end - scene.start))
    return (
      <Box x={140} y={230} w={800} style={{ opacity: a, transform: `translateY(${float}px) scale(${0.85 + 0.15 * k})` }}>
        <div style={{ ...panelStyle(theme), height: 520, padding: 0 }}>
          <Img src={img} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${z})` }} />
        </div>
        <div style={{ position: 'absolute', left: '50%', bottom: -34, transform: 'translateX(-50%)', padding: '12px 30px', borderRadius: 999,
          background: c.accent, color: c.on_accent, fontFamily: theme.fonts.display, fontSize: 46, whiteSpace: 'nowrap' }}>{d.label}</div>
      </Box>
    )
  }
  const number = d.kind === 'number'
  return (
    <Box x={190} y={250} w={700} style={{ opacity: a, transform: `translateY(${float}px) scale(${0.8 + 0.2 * k})`, textAlign: 'center' }}>
      <div style={{ ...panelStyle(theme), padding: '36px 30px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14 }}>
        <div style={{ width: 170, height: 170, borderRadius: 999, display: 'grid', placeItems: 'center', background: rgba(c.accent, 0.14),
          border: `3px solid ${rgba(c.accent, 0.7)}`, boxShadow: `0 0 40px ${rgba(c.accent, 0.45)}` }}>
          <Icon name={d.icon ?? 'star'} size={110} color={c.accent2} k={(t - scene.start) / 0.6} />
        </div>
        <div style={{ fontFamily: theme.fonts.display, fontSize: number ? 110 : 76, lineHeight: 1, color: number ? c.accent : textColor(theme),
          textShadow: glow(theme, c.accent) }}>{number ? countUp(d.label ?? '', (t - (scene.focus ?? scene.start)) / 0.6) : up(theme, d.label ?? '')}</div>
        {d.sub ? <div style={{ fontFamily: theme.fonts.sans, fontWeight: 700, fontSize: 36, color: rgba(textColor(theme), 0.75) }}>{d.sub}</div> : null}
      </div>
    </Box>
  )
}

/** Cena de imagem em tela cheia com Ken Burns (modulo Texto para Video). Sem imagem: cartao do tema. */
function ImageScene({ scene, theme, t, a }: P) {
  const c = theme.palette
  const d = scene.data
  const u = clamp((t - scene.start) / Math.max(0.5, scene.end - scene.start))
  const kb = d.kenburns ?? 'in'
  const scale = kb === 'out' ? 1.16 - 0.12 * u : 1.04 + 0.12 * u
  const tx = kb === 'left' ? 40 - 80 * u : kb === 'right' ? -40 + 80 * u : 0
  const src = d.image ?? d.broll?.image ?? null
  return (
    <div style={{ position: 'absolute', inset: 0, opacity: a, overflow: 'hidden', background: c.bg }}>
      {src ? (
        <Img src={src} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${scale}) translateX(${tx}px)` }} />
      ) : (
        <div style={{ ...panelStyle(theme), position: 'absolute', inset: 0, borderRadius: 0, display: 'grid', placeItems: 'center' }}>
          <div style={{ textAlign: 'center', transform: `scale(${scale})` }}>
            <Icon name={d.icon ?? 'star'} size={260} color={c.accent} k={u * 3} />
            <div style={{ marginTop: 30, fontFamily: theme.fonts.display, fontSize: 96, color: textColor(theme), textShadow: glow(theme, c.accent) }}>{up(theme, d.keyword ?? '')}</div>
          </div>
        </div>
      )}
      <div style={{ position: 'absolute', inset: 0, background: 'linear-gradient(180deg, rgba(0,0,0,.25), transparent 30%, transparent 60%, rgba(0,0,0,.55))' }} />
    </div>
  )
}
