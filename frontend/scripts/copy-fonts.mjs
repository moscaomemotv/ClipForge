// Copia as fontes de ../assets/fonts para public/fonts (o site na Vercel precisa delas no preview).
import { cpSync, existsSync, mkdirSync } from 'node:fs'
const src = new URL('../../assets/fonts/', import.meta.url)
const dst = new URL('../public/fonts/', import.meta.url)
if (existsSync(src)) {
  mkdirSync(dst, { recursive: true })
  cpSync(src, dst, { recursive: true })
  console.log('fontes copiadas para public/fonts')
}
