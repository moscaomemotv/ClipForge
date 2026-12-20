// Renderiza o video tutorial (frontend/intro) para public/tutorial/clipforge-tutorial.mp4 + capitulos.json.
// Antes: intro/public/voz/*.wav (locucao), intro/public/telas/*.png (node intro/capturar.cjs) e intro/public/trilha.wav.
// Uso: node scripts/render-tutorial.mjs
import { bundle } from '@remotion/bundler'
import { renderMedia, renderStill, selectComposition, ensureBrowser } from '@remotion/renderer'
import { cpSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import os from 'node:os'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const intro = join(root, 'intro')
const pub = join(intro, 'public')
cpSync(join(root, 'public', 'fonts'), join(pub, 'fonts'), { recursive: true })
cpSync(join(root, 'public', 'logo.svg'), join(pub, 'logo.svg'))
cpSync(join(root, '..', 'assets', 'sfx'), join(pub, 'sfx'), { recursive: true })

// duracao de cada fala direto do cabecalho WAV
function wavSeconds(file) {
  const b = readFileSync(file)
  let off = 12, byteRate = 0
  while (off < b.length) {
    const id = b.toString('ascii', off, off + 4), size = b.readUInt32LE(off + 4)
    if (id === 'fmt ') byteRate = b.readUInt32LE(off + 16)
    if (id === 'data') return size / byteRate
    off += 8 + size + (size % 2)
  }
  throw new Error('wav invalido: ' + file)
}
const roteiro = JSON.parse(readFileSync(join(intro, 'roteiro.json'), 'utf-8'))
const duracoes = {}, falas = {}
for (const s of roteiro) { duracoes[s.id] = wavSeconds(join(pub, 'voz', `${s.id}.wav`)); falas[s.id] = s.fala }
const inputProps = { duracoes, falas }

const browserExecutable = process.env.CLIPFORGE_CHROME || null
if (!browserExecutable) await ensureBrowser()
console.log('[tutorial] montando...')
const serveUrl = await bundle({ entryPoint: join(intro, 'index.ts'), publicDir: pub })
const composition = await selectComposition({ serveUrl, id: 'Tutorial', inputProps, browserExecutable })
// --stills 30,300,900 [pasta]: so tira quadros para conferir o visual
const si = process.argv.indexOf('--stills')
if (si > 0) {
  const pasta = process.argv[si + 2] || os.tmpdir()
  for (const fr of process.argv[si + 1].split(',').map(Number)) {
    await renderStill({ composition, serveUrl, inputProps, browserExecutable, frame: fr, output: join(pasta, `still_${fr}.png`) })
  }
  console.log('[tutorial] quadros em', pasta, '| total', composition.durationInFrames)
  process.exit(0)
}
const outDir = join(root, 'public', 'tutorial')
mkdirSync(outDir, { recursive: true })
let last = -1
await renderMedia({
  composition, serveUrl, inputProps, browserExecutable, codec: 'h264', crf: 28, audioBitrate: '160k',
  x264Preset: 'slow', pixelFormat: 'yuv420p',
  concurrency: Math.max(1, os.cpus().length), outputLocation: join(outDir, 'clipforge-tutorial.mp4'),
  onProgress: ({ progress }) => { const p = Math.floor(progress * 20); if (p !== last) { last = p; console.log(`[tutorial] ${p * 5}%`) } },
})
// capitulos para o player do app
const { FPS, VOZ_INICIO, SOBRA } = { FPS: 30, VOZ_INICIO: 0.35, SOBRA: 0.75 }
const nomes = { intro: 'Boas-vindas', areas: 'As 3 áreas', painel: 'Ligar o motor', cortes: 'Cortes', templates: 'Templates',
  legendas: 'Legendas', autoedit: 'Auto-Editor', youtube: 'YouTube: Estúdio', shorts: 'Shorts, Thumbnails e Canal',
  redes: 'Redes Sociais', extras: 'Marcas, Fila e Nuvem', final: 'Resumo' }
let t = 0
const capitulos = roteiro.map((s) => {
  const c = { id: s.id, titulo: nomes[s.id] ?? s.id, inicio: Math.round(t / FPS * 10) / 10 }
  t += Math.ceil((VOZ_INICIO + duracoes[s.id] + SOBRA) * FPS)
  return c
})
writeFileSync(join(outDir, 'capitulos.json'), JSON.stringify({ duracao: Math.round(t / FPS), capitulos }, null, 2))
console.log('[tutorial] ok')
