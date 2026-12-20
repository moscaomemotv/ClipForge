import { continueRender, delayRender, staticFile } from 'remotion'

/** Carrega as fontes do ClipForge dentro do render do Remotion (no preview o index.css ja carrega). */
const FONTS: [string, string, string?][] = [
  ['Montserrat', 'Montserrat-Bold.ttf', '700'], ['Montserrat', 'Montserrat-ExtraBold.ttf', '800'],
  ['Montserrat Black', 'Montserrat-Black.ttf'], ['Montserrat ExtraBold', 'Montserrat-ExtraBold.ttf'],
  ['Anton', 'Anton-Regular.ttf'], ['Bebas Neue', 'BebasNeue-Regular.ttf'], ['Poppins', 'Poppins-Bold.ttf', '700'],
  ['Instrument Serif', 'InstrumentSerif-Italic.ttf'],
  ['Luckiest Guy', 'LuckiestGuy-Regular.ttf'], ['Bangers', 'Bangers-Regular.ttf'], ['Russo One', 'RussoOne-Regular.ttf'],
  ['Permanent Marker', 'PermanentMarker-Regular.ttf'], ['Pacifico', 'Pacifico-Regular.ttf'], ['Archivo Black', 'ArchivoBlack-Regular.ttf'],
]

export function loadFonts() {
  const handle = delayRender('fontes')
  Promise.all(FONTS.map(([family, file, weight]) => {
    const style = file.includes('Italic') ? 'italic' : 'normal'
    const f = new FontFace(family, `url(${staticFile(`fonts/${file}`)})`, { weight: weight ?? '400', style })
    return f.load().then((ff) => document.fonts.add(ff)).catch(() => {})
  })).finally(() => continueRender(handle))
}
