import type { Word } from './captions'

export type ModelSize = 'tiny' | 'base' | 'small'

/** Transcreve no aparelho. onProgress recebe (etapa, 0..1). */
export function transcribe(pcm: Float32Array, model: ModelSize, onProgress: (stage: 'model' | 'transcribe', v: number) => void): Promise<Word[]> {
  return new Promise((resolve, reject) => {
    const w = new Worker(new URL('./whisper.worker.ts', import.meta.url), { type: 'module' })
    w.onmessage = (e) => {
      const m = e.data
      if (m.type === 'progress') onProgress(m.stage, m.value)
      else if (m.type === 'done') { w.terminate(); resolve(m.words) }
      else if (m.type === 'error') { w.terminate(); reject(new Error(m.error)) }
    }
    w.onerror = (e) => { w.terminate(); reject(new Error(e.message || 'Falha ao transcrever')) }
    w.postMessage({ audio: pcm, model, language: 'portuguese' })
  })
}
