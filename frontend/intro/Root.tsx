import { Composition } from 'remotion'
import { CENAS } from './roteiro'
import { FPS, Tutorial, duracaoCena, type TutorialProps } from './Tutorial'
import { loadFonts } from '../src/motion/fonts'

loadFonts()

const padrao: TutorialProps = { duracoes: {}, falas: {} }

export function Root() {
  return (
    <Composition id="Tutorial" component={Tutorial} width={1920} height={1080} fps={FPS} durationInFrames={FPS * 60}
      defaultProps={padrao}
      calculateMetadata={({ props }) => ({ durationInFrames: CENAS.reduce((a, c) => a + duracaoCena(c.id, props.duracoes), 0) })} />
  )
}
