/** Tipos do motor de motion graphics (Remotion). Os mesmos props servem ao preview e ao render. */

export const FPS = 30
export const W = 1080
export const H = 1920

export type MWord = { w: string; s: number; e: number; emph?: boolean }
export type Slot = { x: number; y: number; w: number; h: number; radius?: number; border?: string }

export type DarkGridLayer = { type: 'darkGrid'; color?: string; grid?: string; gridOpacity?: number; cell?: number; glow?: string }
export type NeonTitleLayer = {
  type: 'neonTitle'; text?: string; serifWords?: number; y?: number; size?: number
  sansColor?: string; serifColor?: string; glow?: string; start?: number; duration?: number | null
}
export type NeonIconsLayer = {
  type: 'neonIcons'; icons?: IconName[]; x?: number; y?: number; size?: number; color?: string; glow?: string
  every?: number; start?: number
}
export type ChartBlock = { label: string; color: string; points: number[] }
export type LineChartLayer = {
  type: 'lineChart'; x?: number; y?: number; w?: number; h?: number; blocks?: ChartBlock[]
  goal?: number; goalLabel?: string; start?: number; draw?: number; stagger?: number; color?: string
}
export type CompareItem = { label: string; stat: string; sub?: string; color?: string; image?: string | null }
export type SplitCompareLayer = { type: 'splitCompare'; y?: number; h?: number; items?: CompareItem[]; start?: number; bg?: string }
export type NumberedListLayer = {
  type: 'numberedList'; x?: number; y?: number; w?: number; items?: string[] | 'auto'; count?: number
  size?: number; color?: string; accent?: string; panel?: boolean
}
export type ScriptCardLayer = {
  type: 'scriptCard'; x?: number; y?: number; w?: number; h?: number; lines?: number; title?: string
  accent?: string; bg?: string
}

export type Layer = DarkGridLayer | NeonTitleLayer | NeonIconsLayer | LineChartLayer | SplitCompareLayer
  | NumberedListLayer | ScriptCardLayer

export type IconName = 'brain' | 'cycle' | 'arrow' | 'bolt' | 'target' | 'check' | 'star' | 'money' | 'eye' | 'rocket'

/** Texto/imagens de cada corte (preenchidos na aba Conteúdo); sobrescrevem os padrões das camadas. */
export type MotionContent = {
  title?: string; list?: string[]; stats?: { label?: string; stat?: string; sub?: string; image?: string | null; at?: number; countAt?: number }[]
  /** Preenchidos pelo roteiro da fala (backend): segundo em que cada coisa e dita. */
  listTimes?: (number | null)[]
  script?: { title?: string; lines?: string[]; times?: number[] }
  icons?: { icon: IconName; t: number }[]
  chart?: { blocks?: ChartBlock[]; goalLabel?: string; starts?: number[] }
}

/* ---------- Diretor de Edicao (timeline.json, ver docs/TIMELINE.md) ---------- */
export type ThemeBackground = 'grid-dark' | 'grid-light' | 'neon' | 'clean' | 'glass'
export type Theme = {
  id: string; name: string
  palette: { accent: string; accent2: string; text: string; muted: string; bg: string; surface: string; good: string; bad: string; on_accent: string }
  fonts: { sans: string; display: string; serif: string; bold: boolean; uppercase: boolean }
  background: ThemeBackground; radius: number; sfx_pack: string; caption?: Record<string, unknown>
}
export type SceneType = 'hook' | 'list' | 'compare' | 'negation' | 'keyword' | 'image' | 'clean'
export type SceneSfx = { t: number; sound: string; vol: number }
export type CompareSide = { label: string; stat: string; sub: string; t: number; count_at?: number }
export type Scene = {
  id: string; type: SceneType; start: number; end: number; text?: string; keyword: string; focus?: number
  zoom: 'none' | 'light' | 'punch'; sfx: SceneSfx[]; enabled: boolean; reason?: string
  data: {
    // hook
    title?: string; kicker?: string; serif_words?: number
    // list
    style?: 'numbered' | 'checklist'; heading?: string; items?: { text: string; t: number }[]
    // compare
    left?: CompareSide; right?: CompareSide; vs?: string
    // negation
    lead?: string; strike?: string; t?: number
    // keyword
    label?: string; sub?: string; kind?: 'number' | 'concept'; icon?: IconName; topic?: string
    broll?: { query: string; image: string | null }
    // image (Texto para Video)
    keyword?: string; query?: string; image?: string | null; kenburns?: 'in' | 'out' | 'left' | 'right'; caption?: string
  }
}
export type Timeline = {
  version: number; source: 'video' | 'script'; duration: number; fps: number; format: { w: number; h: number }
  intensity: 'sutil' | 'equilibrada' | 'dinamica'; title: string; theme: Theme; scenes: Scene[]
}

export type OverlayProps = {
  /** Quando presente, o Diretor desenha as cenas (as camadas fixas do template sao ignoradas). */
  timeline?: Timeline | null
  layers: Layer[]
  slot?: Slot | null
  words: MWord[]
  duration: number
  title: string
  content?: MotionContent
}
