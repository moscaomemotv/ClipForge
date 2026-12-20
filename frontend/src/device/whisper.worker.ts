// Transcricao no proprio aparelho (Whisper via transformers.js). Roda num Web Worker para nao travar a tela.
// WebGPU quando o navegador tem; senao WebAssembly. O modelo e baixado uma vez e fica no cache do navegador.
import { pipeline, env } from '@huggingface/transformers'

env.allowLocalModels = false
// arquivos do onnxruntime servidos pelo proprio app (public/ort), nao por CDN
{
  const ua = navigator.userAgent
  const safari = /safari/i.test(ua) && !/chrome|crios|android/i.test(ua)
  const ver = Number((ua.match(/version\/(\d+)/i) ?? [])[1] ?? 99)
  const suffix = safari && ver < 26 && !(navigator as any).gpu ? '' : '.asyncify'
  const wasm = (env.backends.onnx as any).wasm
  if (wasm) wasm.wasmPaths = { mjs: `/ort/ort-wasm-simd-threaded${suffix}.mjs`, wasm: `/ort/ort-wasm-simd-threaded${suffix}.wasm` }
}

type Msg = { audio: Float32Array; model: 'tiny' | 'base' | 'small'; language: string }

let current: { key: string; asr: any } | null = null

async function getAsr(model: Msg['model'], post: (m: any) => void) {
  const id = `onnx-community/whisper-${model}_timestamped`
  const gpu = !!(navigator as any).gpu && !!(await (navigator as any).gpu.requestAdapter().catch(() => null))
  const key = `${id}|${gpu}`
  if (current?.key === key) return current.asr
  const files = new Map<string, number>()
  const asr = await pipeline('automatic-speech-recognition', id, {
    device: gpu ? 'webgpu' : 'wasm',
    dtype: gpu ? { encoder_model: 'fp32', decoder_model_merged: 'q4' } : 'q8',
    progress_callback: (p: any) => {
      if (p.status === 'progress' && p.total) {
        files.set(p.file, p.loaded / p.total)
        const v = [...files.values()]
        post({ type: 'progress', stage: 'model', value: v.reduce((a, b) => a + b, 0) / v.length })
      }
    },
  } as any)
  current = { key, asr }
  return asr
}

self.onmessage = async (e: MessageEvent<Msg>) => {
  const post = (m: any) => (self as any).postMessage(m)
  try {
    const { audio, model, language } = e.data
    const asr = await getAsr(model, post)
    post({ type: 'progress', stage: 'transcribe', value: 0 })
    const out = await asr(audio, {
      language, task: 'transcribe', return_timestamps: 'word', chunk_length_s: 30, stride_length_s: 5,
    })
    // o Whisper as vezes parte uma palavra ("Bem" + "-vindo"): junta pedacos que nao comecam com espaco
    const words: { w: string; s: number; e: number }[] = []
    for (const c of out.chunks ?? []) {
      const raw = String(c.text)
      const s0 = c.timestamp[0] ?? 0, e0 = c.timestamp[1] ?? s0 + 0.3
      if (!raw.trim()) continue
      if (words.length && !/^\s/.test(raw)) { const last = words[words.length - 1]; last.w += raw.trim(); last.e = e0 }
      else words.push({ w: raw.trim(), s: s0, e: e0 })
    }
    post({ type: 'done', words })
  } catch (err: any) {
    post({ type: 'error', error: String(err?.message ?? err) })
  }
}
