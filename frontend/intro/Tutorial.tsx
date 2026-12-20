import type { CSSProperties, ReactNode } from 'react'
import { AbsoluteFill, Audio, Easing, Img, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion'
import { CENAS, RESUMO, type Box, type Cena } from './roteiro'

export const FPS = 30
export const VOZ_INICIO = 0.35 // s de respiro antes da fala em cada cena
export const SOBRA = 0.75 // s depois da fala
export type TutorialProps = { duracoes: Record<string, number>; falas: Record<string, string> }

export function duracaoCena(id: string, duracoes: Record<string, number>) {
  return Math.ceil((VOZ_INICIO + (duracoes[id] ?? 5) + SOBRA) * FPS)
}

const W = 1920
const FW = 1360 // moldura da captura
const FH = 765
const FX = (W - FW) / 2
const FY = 150
const K = FW / 1600
const FONT = '"Poppins", "Montserrat", system-ui, sans-serif'
const HUD = '"Bebas Neue", "Anton", sans-serif'
const EMOJI = '"Noto Color Emoji", "Apple Color Emoji", "Segoe UI Emoji", sans-serif'

export function Tutorial({ duracoes, falas }: TutorialProps) {
  let from = 0
  const trechos = CENAS.map((c) => {
    const d = duracaoCena(c.id, duracoes)
    const t = { cena: c, from, d }
    from += d
    return t
  })
  const total = from
  const falando = (f: number) => trechos.some((t) => f >= t.from + VOZ_INICIO * FPS && f < t.from + (VOZ_INICIO + (duracoes[t.cena.id] ?? 0)) * FPS)
  return (
    <AbsoluteFill style={{ background: '#050816', fontFamily: FONT, color: 'white' }}>
      <Fundo />
      <Audio src={staticFile('trilha.wav')} volume={(f) => {
        const base = falando(f) ? 0.07 : 0.2
        return base * interpolate(f, [total - 45, total], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
      }} />
      {trechos.map(({ cena, from, d }, i) => (
        <Sequence key={cena.id} from={from} durationInFrames={d}>
          <CenaView cena={cena} d={d} fala={falas[cena.id] ?? ''} dvoz={duracoes[cena.id] ?? 0} indice={i} />
          <Sequence from={Math.round(VOZ_INICIO * FPS)}><Audio src={staticFile(`voz/${cena.id}.wav`)} volume={1} /></Sequence>
          {i > 0 && <Audio src={staticFile('sfx/whoosh.wav')} volume={0.35} />}
        </Sequence>
      ))}
      <Progresso trechos={trechos} />
    </AbsoluteFill>
  )
}

function Fundo() {
  const f = useCurrentFrame()
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{
        backgroundImage: 'linear-gradient(rgba(34,211,238,.07) 1px, transparent 1px), linear-gradient(90deg, rgba(34,211,238,.07) 1px, transparent 1px)',
        backgroundSize: '64px 64px', backgroundPosition: `0 ${f * 0.6}px`,
      }} />
      <div style={{ position: 'absolute', width: 900, height: 900, borderRadius: '50%', left: -300 + Math.sin(f / 90) * 80, top: -380,
        background: 'radial-gradient(circle, rgba(34,211,238,.22), transparent 65%)' }} />
      <div style={{ position: 'absolute', width: 1000, height: 1000, borderRadius: '50%', right: -360, bottom: -460 + Math.cos(f / 80) * 60,
        background: 'radial-gradient(circle, rgba(217,70,239,.2), transparent 65%)' }} />
    </AbsoluteFill>
  )
}

function Progresso({ trechos }: { trechos: { cena: Cena; from: number; d: number }[] }) {
  const f = useCurrentFrame()
  const partes = trechos.filter((t) => t.cena.passo)
  return (
    <div style={{ position: 'absolute', left: FX, right: FX, top: 22, display: 'flex', gap: 8 }}>
      {partes.map((t) => {
        const p = interpolate(f, [t.from, t.from + t.d], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
        return (
          <div key={t.cena.id} style={{ flex: 1, height: 6, borderRadius: 3, background: 'rgba(255,255,255,.1)', overflow: 'hidden' }}>
            <div style={{ width: `${p * 100}%`, height: '100%', background: t.cena.cor, boxShadow: `0 0 12px ${t.cena.cor}` }} />
          </div>
        )
      })}
    </div>
  )
}

function CenaView({ cena, d, fala, dvoz, indice }: { cena: Cena; d: number; fala: string; dvoz: number; indice: number }) {
  if (cena.id === 'intro') return <><Abertura d={d} /><Legenda texto={fala} dvoz={dvoz} /></>
  if (cena.id === 'final') return <><Final d={d} /><Legenda texto={fala} dvoz={dvoz} /></>
  return (
    <AbsoluteFill>
      <Cabecalho cena={cena} indice={indice} />
      <Moldura cena={cena} d={d} />
      {cena.id === 'areas' && <CardsAreas d={d} />}
      {cena.id === 'painel' && <Terminal d={d} />}
      {cena.id === 'legendas' && <CelularLegenda d={d} />}
      <Rotulos cena={cena} d={d} />
      <Legenda texto={fala} dvoz={dvoz} />
      {cena.focos.map((fo, i) => (
        <Sequence key={i} from={Math.round(fo.at * d)} durationInFrames={20}>
          <Audio src={staticFile('sfx/pop.wav')} volume={0.45} />
        </Sequence>
      ))}
    </AbsoluteFill>
  )
}

function Cabecalho({ cena }: { cena: Cena; indice: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  const s = spring({ frame: f, fps, config: { damping: 14 } })
  return (
    <div style={{ position: 'absolute', left: FX, top: 48, display: 'flex', alignItems: 'center', gap: 22,
      transform: `translateX(${(1 - s) * -60}px)`, opacity: s }}>
      <span style={{ fontSize: 64, fontFamily: EMOJI, transform: `scale(${0.6 + s * 0.4}) rotate(${(1 - s) * -30}deg)` }}>{cena.emoji}</span>
      <div>
        {cena.passo && <div style={{ fontFamily: HUD, fontSize: 26, letterSpacing: 6, color: cena.cor, lineHeight: 1 }}>{cena.passo}</div>}
        <div style={{ fontFamily: HUD, fontSize: 64, letterSpacing: 3, lineHeight: 1, textShadow: `0 0 28px ${cena.cor}66` }}>{cena.titulo}</div>
      </div>
    </div>
  )
}

type Cam = { x: number; y: number; z: number }
const VISAO: Cam = { x: 800, y: 450, z: 1 }
function camDe(box?: Box): Cam {
  if (!box) return VISAO
  const [x, y, w, h] = box
  const z = Math.max(1, Math.min(2.1, (0.82 * 1600) / w, (0.7 * 900) / h))
  return { x: x + w / 2, y: y + h / 2, z }
}
const ease = Easing.bezier(0.65, 0, 0.35, 1)

function Moldura({ cena, d }: { cena: Cena; d: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  const entrada = spring({ frame: f, fps, config: { damping: 16, mass: 0.8 } })
  // camera: vai de foco em foco com easing
  let cam = VISAO
  let atual = -1
  cena.focos.forEach((fo, i) => { if (f >= fo.at * d) atual = i })
  if (atual >= 0) {
    const prev = atual > 0 ? camDe(cena.focos[atual - 1].box) : VISAO
    const alvo = camDe(cena.focos[atual].box)
    const p = ease(Math.min(1, (f - cena.focos[atual].at * d) / 18))
    cam = { x: prev.x + (alvo.x - prev.x) * p, y: prev.y + (alvo.y - prev.y) * p, z: prev.z + (alvo.z - prev.z) * p }
  }
  const tx = Math.min(0, Math.max(FW - FW * cam.z, FW / 2 - cam.x * K * cam.z))
  const ty = Math.min(0, Math.max(FH - FH * cam.z, FH / 2 - cam.y * K * cam.z))
  // telas da cena (troca com fade quando o foco muda de tela)
  const telas: { tela: string; from: number }[] = []
  let ultima = cena.tela ?? ''
  telas.push({ tela: ultima, from: 0 })
  cena.focos.forEach((fo) => { if (fo.tela && fo.tela !== ultima) { telas.push({ tela: fo.tela, from: fo.at * d }); ultima = fo.tela } })
  const foco = atual >= 0 ? cena.focos[atual] : undefined
  const brilho = foco?.box ? interpolate(f - foco.at * d, [8, 20], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) : 0
  return (
    <div style={{
      position: 'absolute', left: FX, top: FY, width: FW, height: FH, borderRadius: 22, overflow: 'hidden',
      border: '1px solid rgba(103,232,249,.35)', boxShadow: `0 30px 90px rgba(0,0,0,.6), 0 0 60px ${cena.cor}33`,
      background: '#070b1c', opacity: entrada,
      transform: `perspective(1800px) rotateX(${(1 - entrada) * 18}deg) translateY(${(1 - entrada) * 120}px) scale(${0.9 + entrada * 0.1})`,
    }}>
      <div style={{ position: 'absolute', inset: 0, transformOrigin: '0 0', transform: `translate(${tx}px, ${ty}px) scale(${cam.z})` }}>
        {telas.map((t, i) => {
          const op = i === 0 ? 1 : interpolate(f, [t.from, t.from + 9], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
          return <Img key={t.tela} src={staticFile(`telas/${t.tela}.png`)} style={{ position: 'absolute', inset: 0, width: FW, height: FH, opacity: op }} />
        })}
        {foco?.box && (
          <div style={{
            position: 'absolute', left: foco.box[0] * K - 6, top: foco.box[1] * K - 6, width: foco.box[2] * K + 12, height: foco.box[3] * K + 12,
            borderRadius: 16, border: `${3 / cam.z}px solid ${cena.cor}`,
            boxShadow: `0 0 0 4000px rgba(3,6,20,${0.55 * brilho}), 0 0 ${30 / cam.z}px ${cena.cor}`, opacity: brilho,
          }} />
        )}
      </div>
    </div>
  )
}

function Rotulos({ cena, d }: { cena: Cena; d: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  return (
    <>
      {cena.focos.map((fo, i) => {
        const ini = Math.round(fo.at * d)
        const fim = i + 1 < cena.focos.length ? Math.round(cena.focos[i + 1].at * d) : d
        if (f < ini || f >= fim) return null
        const s = spring({ frame: f - ini - 6, fps, config: { damping: 11, stiffness: 160 } })
        const saida = interpolate(f, [fim - 6, fim], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
        return (
          <div key={i} style={{ position: 'absolute', left: 0, right: 0, top: fo.alto ? FY + 40 : FY + FH - 120, display: 'flex', justifyContent: 'center', opacity: saida }}>
            <div style={{
              display: 'flex', alignItems: 'center', gap: 18, padding: '16px 34px 16px 22px', borderRadius: 999,
              background: 'rgba(8,12,30,.92)', border: `2px solid ${cena.cor}`, boxShadow: `0 0 40px ${cena.cor}88, 0 20px 50px rgba(0,0,0,.6)`,
              transform: `scale(${s}) translateY(${(1 - s) * 40}px)`,
            }}>
              <span style={{ fontFamily: EMOJI, fontSize: 52, transform: `rotate(${Math.sin((f - ini) / 6) * 8}deg)` }}>{fo.emoji}</span>
              <span style={{ fontSize: 40, fontWeight: 700 }}>{fo.rotulo}</span>
            </div>
          </div>
        )
      })}
    </>
  )
}

/** Legenda da narracao: palavras acendem conforme a fala (tempo proporcional ao tamanho da palavra). */
function Legenda({ texto, dvoz }: { texto: string; dvoz: number }) {
  const f = useCurrentFrame()
  const t = f / FPS - VOZ_INICIO
  const palavras = texto.replace(/ ponto bat/g, '.bat').split(' ')
  const pesos = palavras.map((p) => p.replace(/[^\p{L}\p{N}]/gu, '').length + 2 + (/[.,:!?]$/.test(p) ? 4 : 0))
  const soma = pesos.reduce((a, b) => a + b, 0)
  let acc = 0
  const inicio = palavras.map((_, i) => { const v = (acc / soma) * dvoz * 0.97; acc += pesos[i]; return v })
  // mostra uma frase por vez (corta em . ! ?)
  const frases: number[][] = [[]]
  palavras.forEach((p, i) => { frases[frases.length - 1].push(i); if (/[.!?]$/.test(p) && i < palavras.length - 1) frases.push([]) })
  const frase = frases.find((fr) => t < inicio[fr[fr.length - 1]] + 0.6) ?? frases[frases.length - 1]
  const op = interpolate(t, [-0.2, 0.05], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
  return (
    <div style={{ position: 'absolute', left: 120, right: 120, bottom: 34, display: 'flex', justifyContent: 'center', opacity: op }}>
      <div style={{ maxWidth: 1600, textAlign: 'center', fontSize: 40, fontWeight: 700, lineHeight: 1.25, textShadow: '0 3px 10px #000' }}>
        {frase.map((i) => {
          const on = t >= inicio[i]
          return <span key={i} style={{ color: on ? '#fff' : 'rgba(255,255,255,.35)', transition: 'none' }}>
            {palavras[i]}{' '}</span>
        })}
      </div>
    </div>
  )
}

function Abertura({ d }: { d: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  const logo = spring({ frame: f - 8, fps, config: { damping: 9, stiffness: 110 } })
  const titulo = spring({ frame: f - 22, fps, config: { damping: 14 } })
  const sub = spring({ frame: f - 40, fps, config: { damping: 14 } })
  const emojis = ['✂️', '💬', '🪄', '🎬', '📲', '🔥', '🚀', '✨']
  return (
    <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center' }}>
      <Audio src={staticFile('sfx/riser.wav')} volume={0.3} />
      <Sequence from={8}><Audio src={staticFile('sfx/boom.wav')} volume={0.55} /></Sequence>
      <Sequence from={40}><Audio src={staticFile('sfx/ding.wav')} volume={0.3} /></Sequence>
      {emojis.map((e, i) => {
        const a = (i / emojis.length) * Math.PI * 2 + f / 70
        const s = spring({ frame: f - 30 - i * 4, fps, config: { damping: 12 } })
        return <span key={i} style={{ position: 'absolute', fontFamily: EMOJI, fontSize: 70, left: 960 + Math.cos(a) * 820 * s - 35, top: 470 + Math.sin(a) * 420 * s - 40, opacity: s * 0.9 }}>{e}</span>
      })}
      <Img src={staticFile('logo.svg')} style={{ width: 230, height: 230, transform: `scale(${logo}) rotate(${(1 - logo) * -90}deg)`, filter: 'drop-shadow(0 0 40px rgba(34,211,238,.7))' }} />
      <div style={{ fontFamily: HUD, fontSize: 150, letterSpacing: 18, lineHeight: 1, marginTop: 20, opacity: titulo,
        transform: `translateY(${(1 - titulo) * 50}px)`, background: 'linear-gradient(90deg,#67e8f9,#e879f9)', WebkitBackgroundClip: 'text', color: 'transparent' }}>CLIPFORGE</div>
      <div style={{ fontSize: 44, fontWeight: 600, marginTop: 6, opacity: sub, transform: `translateY(${(1 - sub) * 30}px)` }}>
        Tutorial rápido <span style={{ fontFamily: EMOJI }}>👋</span> cada módulo em 1 minuto e meio
      </div>
      <div style={{ position: 'absolute', inset: 0, background: '#fff', opacity: interpolate(f, [8, 9, 16], [0, 0.35, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) }} />
      <div style={{ position: 'absolute', inset: 0, opacity: interpolate(f, [d - 8, d], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }), background: '#050816' }} />
    </AbsoluteFill>
  )
}

function Final({ d }: { d: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  const passo = Math.round((d - 70) / (RESUMO.length + 1))
  const fim = spring({ frame: f - (d - 75), fps, config: { damping: 12 } })
  return (
    <AbsoluteFill style={{ alignItems: 'center' }}>
      <div style={{ fontFamily: HUD, fontSize: 90, letterSpacing: 6, marginTop: 110, opacity: spring({ frame: f, fps }) }}>
        RESUMINDO <span style={{ fontFamily: EMOJI, fontSize: 70 }}>🏁</span>
      </div>
      <div style={{ display: 'flex', gap: 26, marginTop: 60, alignItems: 'center' }}>
        {RESUMO.map(([e, t], i) => {
          const s = spring({ frame: f - 10 - i * passo * 0.55, fps, config: { damping: 10, stiffness: 140 } })
          return (
            <Card key={i} style={{ transform: `scale(${s}) translateY(${(1 - s) * 60}px)`, opacity: Math.min(1, s * 1.5) }}>
              <Sequence from={Math.round(10 + i * passo * 0.55)} durationInFrames={40}><Audio src={staticFile('sfx/pop.wav')} volume={0.5} /></Sequence>
              <div style={{ fontFamily: HUD, fontSize: 30, color: '#67e8f9', letterSpacing: 4 }}>{i + 1}</div>
              <div style={{ fontFamily: EMOJI, fontSize: 84 }}>{e}</div>
              <div style={{ fontSize: 32, fontWeight: 700, marginTop: 8 }}>{t}</div>
            </Card>
          )
        })}
      </div>
      <Sequence from={d - 75}><Audio src={staticFile('sfx/ding.wav')} volume={0.4} /></Sequence>
      <div style={{ marginTop: 70, display: 'flex', alignItems: 'center', gap: 24, opacity: fim, transform: `scale(${0.8 + fim * 0.2})` }}>
        <Img src={staticFile('logo.svg')} style={{ width: 96, height: 96 }} />
        <div>
          <div style={{ fontFamily: HUD, fontSize: 72, letterSpacing: 4, lineHeight: 1 }}>AGORA É COM VOCÊ! <span style={{ fontFamily: EMOJI, fontSize: 56 }}>🚀</span></div>
          <div style={{ fontSize: 26, color: '#94a3b8' }}>Reveja este vídeo quando quiser no botão Tutorial do menu</div>
        </div>
      </div>
    </AbsoluteFill>
  )
}

function Card({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <div style={{
      width: 250, padding: '26px 18px', borderRadius: 26, textAlign: 'center',
      background: 'linear-gradient(160deg, rgba(34,211,238,.14), rgba(217,70,239,.1))', border: '1px solid rgba(103,232,249,.4)',
      boxShadow: '0 20px 60px rgba(0,0,0,.5)', ...style,
    }}>{children}</div>
  )
}

function CardsAreas({ d }: { d: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  const areas: [string, string, string, string][] = [
    ['🎬', 'YouTube', 'Vídeo longo, Shorts, capas e canal', '#f87171'],
    ['📲', 'Redes Sociais', 'Instagram, TikTok, Facebook e Kwai', '#e879f9'],
    ['🛠️', 'Ferramentas', 'Cortes, Legendas, Auto-Editor e mais', '#22d3ee'],
  ]
  const ini = 6
  const fim = Math.round(0.6 * d)
  if (f > fim) return null
  const sai = interpolate(f, [fim - 8, fim], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
  return (
    <AbsoluteFill style={{ opacity: sai }}>
    <div style={{ position: 'absolute', left: FX, top: FY, width: FW, height: FH, borderRadius: 22, background: 'rgba(3,6,20,.6)' }} />
    <div style={{ position: 'absolute', left: FX + 270, top: FY + 130, display: 'grid', gap: 22 }}>
      {areas.map(([e, t, s, c], i) => {
        const k = spring({ frame: f - ini - i * 9, fps, config: { damping: 12 } })
        return (
          <div key={t} style={{ display: 'flex', alignItems: 'center', gap: 26, width: 820, padding: '22px 30px', borderRadius: 24,
            background: 'rgba(8,12,30,.94)', border: `2px solid ${c}`, boxShadow: `0 0 40px ${c}55`, opacity: k, transform: `translateX(${(1 - k) * 200}px)` }}>
            <Sequence from={ini + i * 9} durationInFrames={20}><Audio src={staticFile('sfx/swipe.wav')} volume={0.3} /></Sequence>
            <span style={{ fontFamily: EMOJI, fontSize: 70 }}>{e}</span>
            <div>
              <div style={{ fontFamily: HUD, fontSize: 56, letterSpacing: 3, lineHeight: 1, color: c }}>{t}</div>
              <div style={{ fontSize: 28, color: '#cbd5e1' }}>{s}</div>
            </div>
          </div>
        )
      })}
    </div>
    </AbsoluteFill>
  )
}

function Terminal({ d }: { d: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  const fim = Math.round(0.36 * d)
  const k = spring({ frame: f - 6, fps, config: { damping: 13 } }) * interpolate(f, [fim - 8, fim], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
  if (f > fim) return null
  const cmd = 'scripts\\iniciar.bat'
  const n = Math.floor(interpolate(f, [14, 40], [0, cmd.length], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }))
  return (
    <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center' }}>
      <div style={{ position: 'absolute', inset: 0, background: 'rgba(3,6,20,.6)', opacity: k }} />
      <div style={{ width: 900, borderRadius: 20, overflow: 'hidden', border: '1px solid rgba(52,211,153,.5)', boxShadow: '0 0 60px rgba(52,211,153,.35)',
        background: '#0a0f1f', transform: `scale(${0.85 + k * 0.15})`, opacity: k }}>
        <div style={{ display: 'flex', gap: 10, padding: '14px 18px', background: 'rgba(255,255,255,.06)' }}>
          {['#f87171', '#facc15', '#34d399'].map((c) => <span key={c} style={{ width: 16, height: 16, borderRadius: 8, background: c }} />)}
          <span style={{ marginLeft: 12, fontSize: 22, color: '#94a3b8' }}>Documentos\ClipForge</span>
        </div>
        <div style={{ padding: '30px 34px', fontFamily: 'monospace', fontSize: 40 }}>
          <span style={{ fontFamily: EMOJI }}>📂</span> <span style={{ color: '#34d399' }}>{cmd.slice(0, n)}</span>
          <span style={{ opacity: Math.floor(f / 8) % 2 ? 1 : 0 }}>▌</span>
          {f > 46 && <div style={{ fontSize: 30, color: '#94a3b8', marginTop: 14 }}>Motor ligado em 127.0.0.1:8000 <span style={{ fontFamily: EMOJI }}>✅</span></div>}
        </div>
      </div>
      <Sequence from={14} durationInFrames={30}><Audio src={staticFile('sfx/click.wav')} volume={0.4} /></Sequence>
      <Sequence from={46} durationInFrames={40}><Audio src={staticFile('sfx/ding.wav')} volume={0.3} /></Sequence>
    </AbsoluteFill>
  )
}

function CelularLegenda({ d }: { d: number }) {
  const f = useCurrentFrame()
  const { fps } = useVideoConfig()
  const ini = Math.round(0.4 * d)
  if (f < ini) return null
  const k = spring({ frame: f - ini, fps, config: { damping: 13 } })
  const palavras = ['VOCÊ', 'PRECISA', 'VER', 'ISSO']
  const ativa = Math.floor((f - ini - 10) / 9) % (palavras.length + 3)
  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', inset: 0, background: 'rgba(3,6,20,.55)', opacity: k }} />
      <div style={{ position: 'absolute', left: 960 - 190, top: FY + 10, width: 380, height: 600, borderRadius: 48, border: '6px solid #1e293b',
        background: 'linear-gradient(180deg,#1e1b4b,#0f172a 60%,#111827)', boxShadow: '0 0 70px rgba(250,204,21,.35)',
        transform: `translateY(${(1 - k) * 300}px) rotate(${(1 - k) * 8}deg)`, overflow: 'hidden' }}>
        <div style={{ position: 'absolute', left: 0, right: 0, top: 150, textAlign: 'center', fontFamily: EMOJI, fontSize: 120 }}>🎙️</div>
        <div style={{ position: 'absolute', left: 20, right: 20, bottom: 150, textAlign: 'center', fontFamily: '"Montserrat Black", sans-serif', fontSize: 46, lineHeight: 1.15, textShadow: '0 4px 0 #000, 0 0 10px #000' }}>
          {palavras.map((p, i) => (
            <span key={p} style={{ color: i === ativa ? '#FFE600' : '#fff', display: 'inline-block', transform: `scale(${i === ativa ? 1.15 : 1})`, margin: '0 6px' }}>{p}</span>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  )
}
