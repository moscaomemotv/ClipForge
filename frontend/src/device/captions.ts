// Legendas desenhadas em canvas (mesmas regras dos estilos do motor do PC).
export type Word = { w: string; s: number; e: number; emph?: boolean }
export type Block = { s: number; e: number; words: Word[] }
export type Style = {
  preset: string; font: string; size: number; bold: boolean; uppercase: boolean; primary: string; highlight: string
  outline_color: string; outline: number; shadow: number; box: boolean; box_color: string; box_opacity: number
  position: 'bottom' | 'middle' | 'top'; margin_v: number; margin_h: number
  animation: 'none' | 'fade' | 'pop' | 'highlight' | 'karaoke' | 'word'; words_per_block: number; max_chars: number
}

const DEFAULT: Style = {
  preset: 'viral', font: 'Montserrat', size: 78, bold: true, uppercase: true, primary: '#FFFFFF', highlight: '#FFE600',
  outline_color: '#000000', outline: 6, shadow: 2, box: false, box_color: '#000000', box_opacity: 0.6,
  position: 'bottom', margin_v: 22, margin_h: 8, animation: 'highlight', words_per_block: 3, max_chars: 22,
}
export const PRESETS: Record<string, Partial<Style> & { label: string }> = {
  viral: { label: 'Viral (pop amarelo)', animation: 'pop', font: 'Montserrat Black', size: 92, highlight: '#FFE600', words_per_block: 3, max_chars: 20, outline: 7 },
  karaoke: { label: 'Karaokê', animation: 'karaoke', font: 'Montserrat', size: 70, uppercase: false, highlight: '#00E5FF', words_per_block: 6, max_chars: 30, outline: 5 },
  highlight: { label: 'Destaque verde', animation: 'highlight', font: 'Anton', size: 84, bold: false, highlight: '#39FF14', words_per_block: 3, max_chars: 20 },
  word: { label: 'Uma palavra', animation: 'word', font: 'Bebas Neue', size: 120, bold: false, highlight: '#FFFFFF', words_per_block: 1, max_chars: 14, position: 'middle', margin_v: 0, outline: 8 },
  minimal: { label: 'Minimalista', animation: 'fade', font: 'Poppins', size: 56, uppercase: false, outline: 0, shadow: 0, box: true, box_opacity: 0.55, words_per_block: 8, max_chars: 34, margin_v: 14 },
}
export function styleFor(preset: string): Style {
  const { label: _l, ...p } = PRESETS[preset] ?? PRESETS.viral
  return { ...DEFAULT, ...p, preset }
}

export function buildBlocks(words: Word[], perBlock: number, maxChars: number, maxGap = 0.6, maxDur = 3.5): Block[] {
  const blocks: Block[] = []
  let cur: Word[] = []
  const flush = () => { if (cur.length) { blocks.push({ s: cur[0].s, e: cur[cur.length - 1].e, words: cur }); cur = [] } }
  for (const w of words) {
    if (cur.length) {
      const len = cur.reduce((n, x) => n + x.w.length + 1, 0) + w.w.length
      if (cur.length >= perBlock || len > maxChars || w.s - cur[cur.length - 1].e > maxGap || w.e - cur[0].s > maxDur) flush()
    }
    cur.push(w)
    if (/[.!?…]$/.test(w.w) || (/[,;:]$/.test(w.w) && cur.length >= 2)) flush()
  }
  flush()
  for (let i = 0; i + 1 < blocks.length; i++) {
    const gap = blocks[i + 1].s - blocks[i].e
    if (gap > 0 && gap < 0.25) blocks[i].e = blocks[i + 1].s
  }
  return blocks
}

/** Recorta e desloca as palavras para o trecho [start, end) de um corte. */
export function wordsInRange(words: Word[], start: number, end: number): Word[] {
  return words.filter((w) => w.e > start && w.s < end).map((w) => ({ ...w, s: Math.max(0, w.s - start), e: Math.max(0, w.e - start) }))
}

export async function loadFonts(style: Style) {
  const weight = style.bold ? 800 : 400
  await Promise.all([document.fonts.load(`${weight} 64px "${style.font}"`), document.fonts.load(`64px "${style.font}"`)]).catch(() => {})
}

/** Desenha a legenda do instante t (segundos) no canvas de W x H. */
export function drawCaption(ctx: CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D, blocks: Block[], t: number, st: Style, W: number, H: number) {
  const block = blocks.find((b) => t >= b.s && t < b.e)
  if (!block) return
  const scale = Math.min(W, H) / 1080
  let words = block.words
  let active = -1
  block.words.forEach((w, i) => { if (t >= w.s) active = i })
  if (st.animation === 'word') { if (active < 0) return; words = [block.words[active]]; active = 0 }

  // animacao de entrada
  const since = t - block.s
  let k = 1, alpha = 1
  if (st.animation === 'pop') k = since < 0.18 ? 0.75 + 0.25 * easeOut(since / 0.18) + 0.08 * Math.sin(Math.PI * Math.min(1, since / 0.18)) : 1
  if (st.animation === 'fade') alpha = Math.min(1, since / 0.12)

  const size = st.size * scale * k
  ctx.save()
  ctx.globalAlpha = alpha
  ctx.font = `${st.bold ? 800 : 400} ${size}px "${st.font}"`
  ctx.textBaseline = 'alphabetic'
  ctx.lineJoin = 'round'
  const text = (w: Word) => (st.uppercase ? w.w.toUpperCase() : w.w)
  const space = ctx.measureText(' ').width
  const maxW = W * (1 - (2 * st.margin_h) / 100)

  // quebra em linhas
  const lines: { w: Word; i: number; width: number }[][] = [[]]
  let lw = 0
  words.forEach((w, i) => {
    const width = ctx.measureText(text(w)).width
    if (lines[lines.length - 1].length && lw + space + width > maxW) { lines.push([]); lw = 0 }
    lines[lines.length - 1].push({ w, i, width })
    lw += (lw ? space : 0) + width
  })
  const lineH = size * 1.15
  const totalH = lineH * lines.length
  const yTop = st.position === 'top' ? H * st.margin_v / 100
    : st.position === 'middle' ? (H - totalH) / 2
      : H - H * st.margin_v / 100 - totalH

  lines.forEach((line, li) => {
    const width = line.reduce((n, x) => n + x.width, 0) + space * (line.length - 1)
    let x = (W - width) / 2
    const y = yTop + lineH * (li + 1) - size * 0.22
    if (st.box) {
      ctx.fillStyle = hexA(st.box_color, st.box_opacity)
      const pad = size * 0.25
      roundRect(ctx, x - pad, y - size * 0.95, width + 2 * pad, lineH + pad * 0.6, size * 0.2)
    }
    for (const it of line) {
      const isActive = it.i === active
      const color = st.animation === 'karaoke' ? (it.i <= active ? st.highlight : st.primary)
        : (st.animation === 'highlight' || st.animation === 'pop') && isActive ? st.highlight
          : it.w.emph ? st.highlight : st.primary
      if (st.shadow) { ctx.fillStyle = 'rgba(0,0,0,.6)'; ctx.fillText(text(it.w), x + st.shadow * scale, y + st.shadow * scale) }
      if (st.outline && !st.box) {
        ctx.strokeStyle = st.outline_color; ctx.lineWidth = st.outline * 2 * scale
        ctx.strokeText(text(it.w), x, y)
      }
      ctx.fillStyle = color
      ctx.fillText(text(it.w), x, y)
      x += it.width + space
    }
  })
  ctx.restore()
}

const easeOut = (x: number) => 1 - (1 - x) ** 3
function hexA(hex: string, a: number) {
  const n = parseInt(hex.replace('#', ''), 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`
}
function roundRect(ctx: any, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); ctx.fill()
}

/** Legenda em .srt (abre no CapCut, Premiere, YouTube...). */
export function toSrt(words: Word[], perBlock = 7, maxChars = 42): string {
  const ts = (t: number) => {
    const ms = Math.max(0, Math.round(t * 1000))
    const p = (n: number, l = 2) => String(n).padStart(l, '0')
    return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`
  }
  return buildBlocks(words, perBlock, maxChars, 0.8, 5)
    .map((b, i) => `${i + 1}\n${ts(b.s)} --> ${ts(b.e)}\n${b.words.map((w) => w.w).join(' ').trim()}\n`).join('\n')
}
