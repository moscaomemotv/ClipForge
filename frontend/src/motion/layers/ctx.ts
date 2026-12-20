import type { MotionContent, MWord, Slot } from '../types'

export type Ctx = { t: number; words: MWord[]; duration: number; title: string; content: MotionContent; slot?: Slot | null }
export const glowFilter = (c: string, k = 1) => `drop-shadow(0 0 ${6 * k}px ${c}) drop-shadow(0 0 ${18 * k}px ${c})`
