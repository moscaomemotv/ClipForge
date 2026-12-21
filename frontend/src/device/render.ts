// Renderiza um corte no proprio aparelho: recorta o trecho, enquadra em 9:16 e queima a legenda.
// Usa WebCodecs (Mediabunny): o celular codifica com o hardware dele, bem mais rapido que FFmpeg em WebAssembly.
import {
  ALL_FORMATS, BlobSource, BufferTarget, canEncodeAudio, canEncodeVideo, Conversion, Input, Mp4OutputFormat, Output, Quality,
  AudioBufferSink, AudioBufferSource, CanvasSource, VideoSampleSink, type VideoSample,
} from 'mediabunny'
import { buildBlocks, drawCaption, loadFonts, wordsInRange, type Style, type Word } from './captions'

export type Frame = 'vertical' | 'vertical-fit' | 'original'

export async function probe(file: Blob) {
  const input = new Input({ source: new BlobSource(file), formats: ALL_FORMATS })
  const v = await input.getPrimaryVideoTrack()
  const duration = await input.computeDuration()
  const out = { duration, width: v ? await v.getDisplayWidth() : 0, height: v ? await v.getDisplayHeight() : 0 }
  input.dispose?.()
  return out
}

export async function renderClip(file: Blob, opts: {
  start: number; end: number; words: Word[]; style: Style | null; frame: Frame; onProgress?: (v: number) => void
}): Promise<Blob> {
  const input = new Input({ source: new BlobSource(file), formats: ALL_FORMATS })
  const track = await input.getPrimaryVideoTrack()
  if (!track) throw new Error('Esse arquivo não tem vídeo.')
  const srcW = await track.getDisplayWidth(), srcH = await track.getDisplayHeight()
  const vertical = opts.frame !== 'original'
  // saida: 1080x1920 no vertical; no original mantem o tamanho (limitado a 1080 no lado menor)
  const k = vertical ? 1 : Math.min(1, 1080 / Math.min(srcW, srcH))
  const W = vertical ? 1080 : even(srcW * k), H = vertical ? 1920 : even(srcH * k)

  const style = opts.style
  const blocks = style ? buildBlocks(wordsInRange(opts.words, opts.start, opts.end), style.words_per_block, style.max_chars) : []
  if (style) await loadFonts(style)

  const canvas = new OffscreenCanvas(W, H)
  const ctx = canvas.getContext('2d')!
  // enquadramento central (o rosto costuma estar no meio); "fit" mostra o video inteiro com fundo desfocado
  const cover = Math.max(W / srcW, H / srcH), contain = Math.min(W / srcW, H / srcH)
  const t0 = opts.start

  const videoCodec = (await canEncodeVideo('avc', { width: W, height: H })) ? 'avc' : 'vp9'
  const audioCodec = (await canEncodeAudio('aac')) ? 'aac' : 'opus'

  const output = new Output({ format: new Mp4OutputFormat({ fastStart: 'in-memory' }), target: new BufferTarget() })
  const conv = await Conversion.init({
    input, output, tracks: 'primary',
    trim: { start: opts.start, end: opts.end },
    video: {
      codec: videoCodec, quality: new Quality('high'), processedWidth: W, processedHeight: H, forceTranscode: true,
      process: (sample: VideoSample) => {
        const t = sample.timestamp >= t0 - 0.05 ? sample.timestamp - t0 : sample.timestamp // tempo dentro do corte
        ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H)
        if (opts.frame === 'vertical-fit') {
          ctx.save(); ctx.filter = 'blur(40px) brightness(0.55)'
          sample.draw(ctx, (W - srcW * cover) / 2, (H - srcH * cover) / 2, srcW * cover, srcH * cover); ctx.restore()
          sample.draw(ctx, (W - srcW * contain) / 2, (H - srcH * contain) / 2, srcW * contain, srcH * contain)
        } else if (vertical) {
          sample.draw(ctx, (W - srcW * cover) / 2, (H - srcH * cover) / 2, srcW * cover, srcH * cover)
        } else {
          sample.draw(ctx, 0, 0, W, H)
        }
        if (style) drawCaption(ctx, blocks, t, style, W, H)
        return canvas
      },
    },
    audio: { codec: audioCodec, quality: new Quality('high') },
  } as any)
  if (!conv.isValid) throw new Error('Este navegador não consegue gerar o vídeo: ' + conv.discardedTracks.map((d) => d.reason).join(', '))
  conv.onProgress = (p) => opts.onProgress?.(p)
  await conv.execute()
  const buf = (output.target as BufferTarget).buffer!
  return new Blob([buf], { type: 'video/mp4' })
}

const even = (n: number) => Math.max(2, Math.round(n / 2) * 2)

export type Segment = { start: number; end: number }

/** Junta varios trechos do video num so (ex.: tirar os silencios), com legenda e enquadramento.
 *  As palavras chegam no tempo do video original e sao remapeadas para o tempo do video final. */
export async function renderSegments(file: Blob, segs: Segment[], opts: {
  words: Word[]; style: Style | null; frame: Frame; onProgress?: (v: number) => void
}): Promise<Blob> {
  const input = new Input({ source: new BlobSource(file), formats: ALL_FORMATS })
  const track = await input.getPrimaryVideoTrack()
  if (!track) throw new Error('Esse arquivo não tem vídeo.')
  const aTrack = await input.getPrimaryAudioTrack()
  const srcW = await track.getDisplayWidth(), srcH = await track.getDisplayHeight()
  const vertical = opts.frame !== 'original'
  const k = vertical ? 1 : Math.min(1, 1080 / Math.min(srcW, srcH))
  const W = vertical ? 1080 : even(srcW * k), H = vertical ? 1920 : even(srcH * k)

  const words = remapWords(opts.words, segs)
  const style = opts.style
  const blocks = style ? buildBlocks(words, style.words_per_block, style.max_chars) : []
  if (style) await loadFonts(style)

  const canvas = new OffscreenCanvas(W, H)
  const ctx = canvas.getContext('2d')!
  const cover = Math.max(W / srcW, H / srcH), contain = Math.min(W / srcW, H / srcH)
  const draw = (s: VideoSample, t: number) => {
    ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H)
    if (opts.frame === 'vertical-fit') {
      ctx.save(); ctx.filter = 'blur(40px) brightness(0.55)'
      s.draw(ctx, (W - srcW * cover) / 2, (H - srcH * cover) / 2, srcW * cover, srcH * cover); ctx.restore()
      s.draw(ctx, (W - srcW * contain) / 2, (H - srcH * contain) / 2, srcW * contain, srcH * contain)
    } else if (vertical) s.draw(ctx, (W - srcW * cover) / 2, (H - srcH * cover) / 2, srcW * cover, srcH * cover)
    else s.draw(ctx, 0, 0, W, H)
    if (style) drawCaption(ctx, blocks, t, style, W, H)
  }

  const videoCodec = (await canEncodeVideo('avc', { width: W, height: H })) ? 'avc' : 'vp9'
  const audioCodec = (await canEncodeAudio('aac')) ? 'aac' : 'opus'
  const output = new Output({ format: new Mp4OutputFormat({ fastStart: 'in-memory' }), target: new BufferTarget() })
  const vOut = new CanvasSource(canvas, { codec: videoCodec, bitrate: new Quality('high') } as any)
  output.addVideoTrack(vOut, { frameRate: 30 })
  const aOut = aTrack && (await aTrack.canDecode()) ? new AudioBufferSource({ codec: audioCodec, bitrate: new Quality('high') } as any) : null
  if (aOut) output.addAudioTrack(aOut)
  await output.start()

  const total = segs.reduce((n, s) => n + s.end - s.start, 0) || 1
  // video: quadros de cada trecho, com o tempo "colado" ao fim do trecho anterior
  const vSink = new VideoSampleSink(track)
  let offset = 0, last = -1
  for (const seg of segs) {
    for await (const s of vSink.samples(seg.start, seg.end)) {
      const t = offset + Math.max(0, s.timestamp - seg.start)
      const end = Math.min(offset + (seg.end - seg.start), offset + Math.max(0, s.timestamp + s.duration - seg.start))
      if (t > last + 1e-4 && end > t) {
        draw(s, t)
        await vOut.add(t, end - t)
        last = t
        opts.onProgress?.(Math.min(0.99, t / total))
      }
      s.close()
    }
    offset += seg.end - seg.start
  }
  // audio: recorta cada buffer no limite exato do trecho, com fade curto nas emendas (sem estalo)
  if (aOut && aTrack) {
    const aSink = new AudioBufferSink(aTrack)
    for (const seg of segs) {
      const parts: AudioBuffer[] = []
      for await (const { buffer, timestamp } of aSink.buffers(seg.start, seg.end)) {
        const sr = buffer.sampleRate
        const a = Math.max(0, Math.round((seg.start - timestamp) * sr))
        const b = Math.min(buffer.length, Math.round((seg.end - timestamp) * sr))
        if (b > a) parts.push(slice(buffer, a, b))
      }
      if (parts.length) await aOut.add(fade(concat(parts)))
    }
  }
  await output.finalize()
  input.dispose?.()
  opts.onProgress?.(1)
  return new Blob([(output.target as BufferTarget).buffer!], { type: 'video/mp4' })
}

/** Passa as palavras para o tempo do video final (so as que caem dentro de algum trecho). */
export function remapWords(words: Word[], segs: Segment[]): Word[] {
  const out: Word[] = []
  let offset = 0
  for (const seg of segs) {
    for (const w of words) {
      const mid = (w.s + w.e) / 2
      if (mid >= seg.start && mid < seg.end) {
        out.push({ ...w, s: offset + Math.max(0, w.s - seg.start), e: offset + Math.min(seg.end, w.e) - seg.start })
      }
    }
    offset += seg.end - seg.start
  }
  return out
}

function slice(buf: AudioBuffer, a: number, b: number) {
  const out = new AudioBuffer({ length: b - a, numberOfChannels: buf.numberOfChannels, sampleRate: buf.sampleRate })
  for (let c = 0; c < buf.numberOfChannels; c++) out.copyToChannel(buf.getChannelData(c).subarray(a, b), c)
  return out
}
function concat(parts: AudioBuffer[]) {
  if (parts.length === 1) return parts[0]
  const ch = parts[0].numberOfChannels, sr = parts[0].sampleRate
  const out = new AudioBuffer({ length: parts.reduce((n, p) => n + p.length, 0), numberOfChannels: ch, sampleRate: sr })
  let at = 0
  for (const p of parts) {
    for (let c = 0; c < ch; c++) out.copyToChannel(p.getChannelData(Math.min(c, p.numberOfChannels - 1)), c, at)
    at += p.length
  }
  return out
}
function fade(buf: AudioBuffer, sec = 0.01) {
  const n = Math.min(Math.floor(buf.sampleRate * sec), Math.floor(buf.length / 2))
  for (let c = 0; c < buf.numberOfChannels; c++) {
    const d = buf.getChannelData(c)
    for (let i = 0; i < n; i++) { const g = i / n; d[i] *= g; d[d.length - 1 - i] *= g }
  }
  return buf
}
