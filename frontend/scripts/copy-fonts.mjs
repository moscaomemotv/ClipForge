// Copia as fontes de ../assets/fonts para public/fonts (o site na Vercel precisa delas no preview).
import { cpSync, existsSync, mkdirSync } from 'node:fs'
const src = new URL('../../assets/fonts/', import.meta.url)
const dst = new URL('../public/fonts/', import.meta.url)
if (existsSync(src)) {
  mkdirSync(dst, { recursive: true })
  cpSync(src, dst, { recursive: true })
  console.log('fontes copiadas para public/fonts')
}

// Motor do Whisper no aparelho (onnxruntime-web): servido pelo proprio app, sem depender de CDN externo.
const ort = new URL('../node_modules/onnxruntime-web/dist/', import.meta.url)
const ortDst = new URL('../public/ort/', import.meta.url)
if (existsSync(ort)) {
  mkdirSync(ortDst, { recursive: true })
  for (const f of ['ort-wasm-simd-threaded.asyncify.mjs', 'ort-wasm-simd-threaded.asyncify.wasm', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm']) {
    cpSync(new URL(f, ort), new URL(f, ortDst))
  }
  console.log('onnxruntime copiado para public/ort')
}
