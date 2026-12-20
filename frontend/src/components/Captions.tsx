import { useEffect, useState, type RefObject } from 'react'
import type { Block, Presets, Style } from '../lib/api'
import { Field, Range, Toggle } from './ui'

export function resolveStyle(style: Style, presets: Presets | null): Style {
  if (!presets) return style
  const p = presets.presets[style.preset] ?? {}
  const clean = Object.fromEntries(Object.entries(style).filter(([, v]) => v !== null && v !== undefined))
  return { ...presets.default_style, ...p, ...clean }
}

/** Preview em HTML da legenda por cima do <video>, imitando o ASS gerado no backend. */
export function CaptionOverlay({ videoRef, blocks, style, videoW, videoH }: {
  videoRef: RefObject<HTMLVideoElement | null>; blocks: Block[]; style: Style; videoW: number; videoH: number
}) {
  const [t, setT] = useState(0)
  const [box, setBox] = useState({ w: 0, h: 0, x: 0, y: 0 })

  useEffect(() => {
    let raf = 0
    const tick = () => {
      const v = videoRef.current
      if (v) {
        setT(v.currentTime)
        const r = v.getBoundingClientRect()
        const scale = Math.min(r.width / videoW, r.height / videoH)
        const w = videoW * scale, h = videoH * scale
        setBox((b) => (Math.abs(b.w - w) > 0.5 || Math.abs(b.h - h) > 0.5
          ? { w, h, x: (r.width - w) / 2, y: (r.height - h) / 2 } : b))
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [videoRef, videoW, videoH])

  const block = blocks.find((b) => t >= b.s && t < b.e)
  if (!block || !box.w) return null
  const k = box.h / videoH
  const scale = (Math.min(videoW, videoH) / 1080) * k
  return (
    <div className="pointer-events-none absolute" style={{ left: box.x, top: box.y, width: box.w, height: box.h }}>
      <CaptionText block={block} t={t} style={style} scale={scale} />
    </div>
  )
}

/** Desenha um bloco de legenda no tempo t (mesmas regras do ASS). scale = px de tela por px de video 1080. */
export function CaptionText({ block, t, style, scale, blockKey }: {
  block: { s: number; e: number; words: { w: string; s: number; e: number; emph?: boolean }[] }
  t: number; style: Style; scale: number; blockKey?: string | number
}) {
  const size = style.size * scale
  const outline = style.outline * scale
  const glow = (style.glow ?? 0) * scale
  const anim = style.animation
  let words = block.words
  let activeIdx = -1
  block.words.forEach((w, i) => { if (t >= w.s) activeIdx = i })
  if (anim === 'word') words = activeIdx >= 0 ? [block.words[activeIdx]] : []

  const pos = style.position
  const posStyle: React.CSSProperties =
    pos === 'top' ? { top: `${style.margin_v}%` }
      : pos === 'middle' ? { top: '50%', transform: 'translateY(-50%)' }
        : { bottom: `${style.margin_v}%` }
  const shadows: string[] = []
  if (glow > 0) shadows.push(`0 0 ${glow * 1.5}px ${style.outline_color}`, `0 0 ${glow * 3}px ${style.outline_color}`)
  if (style.shadow) shadows.push(`${style.shadow * scale}px ${style.shadow * scale}px 0 rgba(0,0,0,.6)`)
  const enter = anim === 'pop' ? 'cf-pop .18s ease-out' : anim === 'fade' ? 'cf-fade .12s ease-out' : undefined

  return (
    <div className="absolute left-0 right-0 flex justify-center" style={{ ...posStyle, padding: `0 ${style.margin_h}%` }}>
      <div key={blockKey ?? block.s} style={{
        fontFamily: `"${style.font}"`, fontSize: size, fontWeight: style.bold ? 800 : 400, lineHeight: 1.15,
        textAlign: 'center', textTransform: style.uppercase ? 'uppercase' : 'none', color: style.primary,
        WebkitTextStroke: style.box || !outline ? undefined : `${outline * 2}px ${style.outline_color}`,
        paintOrder: 'stroke fill',
        textShadow: shadows.length ? shadows.join(',') : undefined,
        background: style.box ? hexA(style.box_color, style.box_opacity) : undefined,
        padding: style.box ? `${size * 0.15}px ${size * 0.35}px` : undefined, borderRadius: style.box ? size * 0.2 : 0,
        maxWidth: '100%', animation: enter,
      }}>
        {words.map((w, i) => {
          const realIdx = anim === 'word' ? activeIdx : i
          const active = realIdx === activeIdx
          let color: string | undefined
          if (anim === 'karaoke') color = t >= w.s ? style.highlight : style.primary
          else if ((anim === 'highlight' || anim === 'pop') && active) color = style.highlight
          if (w.emph) color = style.highlight
          const pop = anim === 'pop' && active
          return (
            <span key={anim === 'word' ? `w${activeIdx}` : i} style={{ color, display: 'inline-block',
              transform: pop ? 'scale(1.12)' : undefined, transition: 'transform .08s, color .06s',
              animation: anim === 'word' ? 'cf-word .15s ease-out' : undefined,
              margin: `0 ${size * 0.16}px` }}>{w.w}</span>
          )
        })}
      </div>
    </div>
  )
}

export function hexA(hex: string, a: number) {
  const h = hex.replace('#', '')
  const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`
}

export function StylePanel({ style, presets, onChange }: {
  style: Style; presets: Presets | null; onChange: (s: Style) => void
}) {
  const set = (k: string, v: any) => onChange({ ...style, [k]: v })
  if (!presets) return null
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-2">
        {Object.keys(presets.presets).map((p) => (
          <button key={p} onClick={() => onChange({ ...presets.default_style, ...presets.presets[p], preset: p })}
            className={`rounded-lg border px-3 py-1.5 text-xs font-semibold uppercase tracking-wider transition
              ${style.preset === p ? 'border-cyan-300 bg-cyan-400/15 text-cyan-100' : 'border-slate-600/60 text-slate-300 hover:border-slate-400'}`}>
            {p}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Fonte">
          <select className="field" value={style.font} onChange={(e) => set('font', e.target.value)}>
            {presets.fonts.map((f) => <option key={f}>{f}</option>)}
          </select>
        </Field>
        <Field label="Animação">
          <select className="field" value={style.animation} onChange={(e) => set('animation', e.target.value)}>
            <option value="pop">Pop (palavra ativa cresce)</option>
            <option value="highlight">Destaque da palavra</option>
            <option value="karaoke">Karaokê</option>
            <option value="word">Uma palavra por vez</option>
            <option value="fade">Fade</option>
            <option value="none">Estática</option>
          </select>
        </Field>
        <Field label="Cor do texto"><input type="color" className="field h-10 p-1" value={style.primary} onChange={(e) => set('primary', e.target.value)} /></Field>
        <Field label="Cor de destaque"><input type="color" className="field h-10 p-1" value={style.highlight} onChange={(e) => set('highlight', e.target.value)} /></Field>
        <Field label="Contorno"><input type="color" className="field h-10 p-1" value={style.outline_color} onChange={(e) => set('outline_color', e.target.value)} /></Field>
        <Field label="Posição">
          <select className="field" value={style.position} onChange={(e) => set('position', e.target.value)}>
            <option value="bottom">Inferior (zona segura)</option>
            <option value="middle">Centro</option>
            <option value="top">Superior</option>
          </select>
        </Field>
      </div>
      <Range label="Tamanho" value={style.size} min={30} max={160} onChange={(v) => set('size', v)} />
      <Range label="Margem vertical" value={style.margin_v} min={0} max={45} unit="%" onChange={(v) => set('margin_v', v)} />
      <Range label="Espessura do contorno" value={style.outline} min={0} max={14} onChange={(v) => set('outline', v)} />
      <Range label="Palavras por bloco" value={style.words_per_block} min={1} max={10} onChange={(v) => set('words_per_block', v)} />
      <div className="grid grid-cols-2">
        <Toggle label="CAIXA ALTA" checked={!!style.uppercase} onChange={(v) => set('uppercase', v)} />
        <Toggle label="Negrito" checked={!!style.bold} onChange={(v) => set('bold', v)} />
        <Toggle label="Caixa de fundo" checked={!!style.box} onChange={(v) => set('box', v)} />
        <Toggle label="Sombra" checked={!!style.shadow} onChange={(v) => set('shadow', v ? 2 : 0)} />
      </div>
    </div>
  )
}
