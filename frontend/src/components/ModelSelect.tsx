import type { Presets } from '../lib/api'

const LABELS: Record<string, string> = {
  parakeet: 'Parakeet (recomendado)', small: 'Whisper small', medium: 'Whisper medium', 'large-v3-turbo': 'Whisper turbo',
  'large-v3': 'Whisper large-v3', base: 'Whisper base', tiny: 'Whisper tiny',
}

/** Modelo a enviar: o escolhido na tela ou o padrao do motor (um motor antigo so conhece o Whisper). */
export const speechModel = (chosen: string, presets: Presets | null) => chosen || presets?.default_model || 'small'

export function ModelSelect({ value, onChange, presets, className = 'field' }: {
  value: string; onChange: (m: string) => void; presets: Presets | null; className?: string
}) {
  return (
    <select className={className} value={speechModel(value, presets)} onChange={(e) => onChange(e.target.value)}
      title="Modelo que transcreve a fala">
      {(presets?.whisper_models ?? ['small']).map((m) => <option key={m} value={m}>{LABELS[m] ?? m}</option>)}
    </select>
  )
}
