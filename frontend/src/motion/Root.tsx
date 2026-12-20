import { Composition } from 'remotion'
import { Overlay } from './Overlay'
import { loadFonts } from './fonts'
import { FPS, H, W, type OverlayProps } from './types'

loadFonts()

const demo: OverlayProps = { layers: [{ type: 'darkGrid' }, { type: 'neonTitle', text: 'Como o cérebro aprende rápido' }],
  slot: { x: 60, y: 1000, w: 960, h: 820, radius: 48 }, words: [], duration: 6, title: 'Demo' }

export function Root() {
  return (
    <Composition id="Overlay" component={Overlay} width={W} height={H} fps={FPS} durationInFrames={FPS * 6}
      defaultProps={demo}
      calculateMetadata={({ props }) => ({ durationInFrames: Math.max(1, Math.ceil((props.duration || 6) * FPS)) })} />
  )
}
