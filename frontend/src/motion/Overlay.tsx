import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion'
import type { Layer, OverlayProps } from './types'
import type { Ctx } from './layers/ctx'
import { DarkGrid } from './layers/DarkGrid'
import { NeonTitle } from './layers/NeonTitle'
import { NeonIcons } from './layers/NeonIcons'
import { LineChart } from './layers/LineChart'
import { SplitCompare } from './layers/SplitCompare'
import { NumberedList } from './layers/NumberedList'
import { ScriptCard } from './layers/ScriptCard'
import { Director } from './director/Director'

/** Camada de motion graphics (fundo transparente). O FFmpeg poe o video no slot e esta camada por cima. */
export function Overlay(props: OverlayProps) {
  const frame = useCurrentFrame()
  const { fps } = useVideoConfig()
  const ctx: Ctx = { t: frame / fps, words: props.words ?? [], duration: props.duration, title: props.title ?? '',
    content: props.content ?? {}, slot: props.slot }
  return (
    <AbsoluteFill style={{ backgroundColor: 'transparent', overflow: 'hidden' }}>
      {(props.layers ?? []).map((l, i) => <LayerView key={i} layer={l} ctx={ctx} />)}
      {props.timeline ? <Director timeline={props.timeline} t={ctx.t} /> : null}
    </AbsoluteFill>
  )
}

function LayerView({ layer, ctx }: { layer: Layer; ctx: Ctx }) {
  switch (layer.type) {
    case 'darkGrid': return <DarkGrid layer={layer} ctx={ctx} />
    case 'neonTitle': return <NeonTitle layer={layer} ctx={ctx} />
    case 'neonIcons': return <NeonIcons layer={layer} ctx={ctx} />
    case 'lineChart': return <LineChart layer={layer} ctx={ctx} />
    case 'splitCompare': return <SplitCompare layer={layer} ctx={ctx} />
    case 'numberedList': return <NumberedList layer={layer} ctx={ctx} />
    case 'scriptCard': return <ScriptCard layer={layer} ctx={ctx} />
    default: return null
  }
}

/** Nomes das camadas para a interface. */
export const LAYER_NAMES: Record<Layer['type'], string> = {
  darkGrid: 'Fundo grid escuro', neonTitle: 'Título sans + serifada', neonIcons: 'Ícones neon',
  lineChart: 'Gráfico de linha', splitCompare: 'Comparação lado a lado', numberedList: 'Lista numerada',
  scriptCard: 'Card de roteiro',
}
