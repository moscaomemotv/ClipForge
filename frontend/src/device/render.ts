// Renderiza um corte no proprio aparelho: recorta o trecho, enquadra em 9:16 e queima a legenda.
// Usa WebCodecs (Mediabunny): o celular codifica com o hardware dele, bem mais rapido que FFmpeg em WebAssembly.
import {
  ALL_FORMATS, BlobSource, BufferTarget, canEncodeAudio, canEncodeVideo, Conversion, Input, Mp4OutputFormat, Output, Quality,
  type VideoSample,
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
