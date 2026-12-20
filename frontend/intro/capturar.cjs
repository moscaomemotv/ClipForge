// Tira as capturas de tela usadas no tutorial. Precisa do motor rodando em 127.0.0.1:8000 e do Playwright.
// Uso: node intro/capturar.cjs
const { chromium } = require('playwright')
const path = require('node:path')
const out = path.join(__dirname, 'public', 'telas')
const pages = ['youtube', 'shorts', 'thumbs', 'channel', 'social', 'instagram', 'home', 'clips', 'captions', 'autoedit', 'brands', 'queue', 'cloud']
;(async () => {
  const b = await chromium.launch()
  const p = await b.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2 })
  for (const id of pages) {
    await p.goto('http://127.0.0.1:8000/#' + id)
    await p.reload()
    await p.waitForTimeout(1500)
    if (id === 'clips') await p.fill('input[placeholder*="youtube"]', 'https://www.youtube.com/watch?v=meu-podcast').catch(() => {})
    await p.mouse.move(1599, 899)
    await p.screenshot({ path: path.join(out, `${id}.png`) })
    if (id === 'clips') { // galeria de templates
      await p.evaluate(() => window.scrollTo(0, 380))
      await p.waitForTimeout(800)
      await p.screenshot({ path: path.join(out, 'templates.png') })
    }
  }
  await b.close()
})()
