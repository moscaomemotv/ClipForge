// Renderiza a camada de motion graphics (PNG com transparencia, 1 por frame) para o FFmpeg compor.
// Uso: node scripts/render-motion.mjs <props.json> <pasta-de-saida>
// O backend chama isto quando o template tem "layers". Na 1a vez o Remotion baixa o Chrome headless.
import { bundle } from '@remotion/bundler'
import { renderFrames, selectComposition, ensureBrowser } from '@remotion/renderer'
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync, readdirSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import os from 'node:os'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..')
const [propsFile, outDir] = process.argv.slice(2)
const prepare = propsFile === '--prepare'   // instalar.ps1: baixa o Chrome e monta o bundle antes do 1o uso
if (!prepare && (!propsFile || !outDir)) { console.error('uso: render-motion.mjs props.json pasta | --prepare'); process.exit(2) }

// bundle em cache: so refaz quando algum arquivo de src/motion muda
function srcHash(dir) {
  const h = createHash('sha1')
  const walk = (d) => readdirSync(d, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name)).forEach((e) => {
    const p = join(d, e.name)
    if (e.isDirectory()) walk(p); else h.update(p + statSync(p).mtimeMs)
  })
  walk(dir)
  return h.digest('hex').slice(0, 12)
}
const cacheRoot = process.env.CLIPFORGE_MOTION_CACHE || join(root, 'node_modules', '.cache', 'clipforge-motion')
const bundleDir = join(cacheRoot, srcHash(join(root, 'src', 'motion')))
const log = (m) => console.log(`[motion] ${m}`)

const browserExecutable = process.env.CLIPFORGE_CHROME || null
if (!browserExecutable) await ensureBrowser()
let serveUrl = bundleDir
if (!existsSync(join(bundleDir, 'index.html'))) {
  log('preparando o motor (1a vez demora ~20 s)...')
  serveUrl = await bundle({ entryPoint: join(root, 'src', 'motion', 'index.ts'), outDir: bundleDir, publicDir: join(root, 'public') })
}
if (prepare) { log('motor pronto'); process.exit(0) }
const props = JSON.parse(readFileSync(propsFile, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const composition = await selectComposition({ serveUrl, id: 'Overlay', inputProps: props, browserExecutable })
const total = composition.durationInFrames
let lastPct = -1
await renderFrames({
  composition, serveUrl, inputProps: props, outputDir: outDir, imageFormat: 'png', browserExecutable,
  concurrency: Math.max(1, Math.floor((Number(process.env.CLIPFORGE_CPUS) || os.cpus().length) / 2)),
  imageSequencePattern: 'f_[frame].[ext]',
  onStart: () => log(`frames: ${total}`),
  onFrameUpdate: (done) => {
    const pct = Math.floor((done / total) * 100)
    if (pct !== lastPct && pct % 5 === 0) { lastPct = pct; console.log(`PROGRESS ${done / total}`) }
  },
})
const first = readdirSync(outDir).find((f) => /^f_\d+\.png$/.test(f))
const digits = first ? first.match(/\d+/)[0].length : 1
writeFileSync(join(outDir, 'done.json'), JSON.stringify({ frames: total, fps: composition.fps, pattern: `f_%0${digits}d.png` }))
log('ok')
