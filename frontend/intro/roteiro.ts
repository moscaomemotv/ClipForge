// Cenas do tutorial. As coordenadas dos destaques (box) sao em pixels da captura 1600x900 (capturar.cjs).
export type Box = [number, number, number, number]
export type Foco = { at: number; box?: Box; tela?: string; rotulo: string; emoji: string; alto?: boolean }
export type Cena = {
  id: string
  passo?: string
  titulo: string
  emoji: string
  cor: string
  tela?: string
  focos: Foco[]
}

export const CENAS: Cena[] = [
  { id: 'intro', titulo: 'Bem-vindo', emoji: '👋', cor: '#22d3ee', focos: [] },
  {
    id: 'areas', passo: 'O MAPA', titulo: 'Três áreas', emoji: '🧭', cor: '#22d3ee', tela: 'home',
    focos: [{ at: 0.6, box: [24, 132, 208, 118], rotulo: 'Troque de área aqui', emoji: '👈' }],
  },
  {
    id: 'painel', passo: 'PASSO 1', titulo: 'Ligue o motor', emoji: '⚡', cor: '#34d399', tela: 'home',
    focos: [
      { at: 0.38, box: [256, 295, 320, 186], rotulo: 'Tudo verde = pronto', emoji: '✅' },
      { at: 0.72, box: [256, 93, 1328, 182], rotulo: '100% no seu PC, grátis', emoji: '💻' },
    ],
  },
  {
    id: 'cortes', passo: 'PASSO 2', titulo: 'Cortes automáticos', emoji: '✂️', cor: '#22d3ee', tela: 'clips',
    focos: [
      { at: 0.08, box: [266, 146, 1306, 130], rotulo: 'Cole o link ou envie o vídeo', emoji: '🔗' },
      { at: 0.55, box: [266, 278, 1306, 62], rotulo: 'Quantos cortes e qual duração', emoji: '🎚️' },
    ],
  },
  {
    id: 'templates', passo: 'PASSO 2', titulo: 'Escolha o visual', emoji: '🎨', cor: '#a78bfa', tela: 'templates',
    focos: [
      { at: 0.05, box: [277, 170, 314, 211], rotulo: 'Um template por nicho', emoji: '🎨' },
      { at: 0.42, box: [1262, 150, 310, 525], rotulo: 'Prévia ao vivo no celular', emoji: '📱' },
      { at: 0.78, rotulo: 'Clique em Gerar e pronto', emoji: '⚡' },
    ],
  },
  {
    id: 'legendas', passo: 'PASSO 3', titulo: 'Legendas PT-BR', emoji: '💬', cor: '#facc15', tela: 'captions',
    focos: [
      { at: 0.06, box: [256, 93, 1328, 246], rotulo: 'Envie o vídeo', emoji: '⬆️' },
      { at: 0.4, rotulo: 'Palavra por palavra', emoji: '🇧🇷' },
      { at: 0.78, rotulo: 'Exporte MP4, SRT ou ASS', emoji: '📤' },
    ],
  },
  {
    id: 'autoedit', passo: 'PASSO 4', titulo: 'Auto-Editor', emoji: '🪄', cor: '#f472b6', tela: 'autoedit',
    focos: [
      { at: 0.05, box: [256, 359, 429, 353], rotulo: 'Corta os silêncios', emoji: '🔇' },
      { at: 0.24, box: [705, 359, 429, 353], rotulo: 'Corrige a cor', emoji: '🎨' },
      { at: 0.4, box: [1155, 359, 429, 353], rotulo: 'Zooms automáticos', emoji: '🔍' },
      { at: 0.56, box: [256, 732, 429, 168], rotulo: 'Áudio no volume certo', emoji: '🎧', alto: true },
    ],
  },
  {
    id: 'youtube', passo: 'YOUTUBE', titulo: 'Estúdio', emoji: '🎬', cor: '#f87171', tela: 'youtube',
    focos: [
      { at: 0.1, box: [256, 93, 1328, 246], rotulo: 'Seu vídeo longo', emoji: '🎬' },
      { at: 0.5, box: [256, 359, 1328, 306], rotulo: 'Estilo ou Automático', emoji: '✨' },
    ],
  },
  {
    id: 'shorts', passo: 'YOUTUBE', titulo: 'Shorts, capas e canal', emoji: '📺', cor: '#f87171', tela: 'shorts',
    focos: [
      { at: 0.04, tela: 'shorts', box: [256, 93, 1328, 299], rotulo: 'Shorts verticais 9:16', emoji: '📱' },
      { at: 0.4, tela: 'thumbs', box: [256, 93, 1328, 298], rotulo: '3 thumbnails prontas', emoji: '🖼️' },
      { at: 0.7, tela: 'channel', box: [256, 93, 1328, 160], rotulo: 'Conecte o seu canal', emoji: '🔗' },
    ],
  },
  {
    id: 'redes', passo: 'REDES SOCIAIS', titulo: 'Uma página por rede', emoji: '📲', cor: '#e879f9', tela: 'social',
    focos: [
      { at: 0.05, box: [22, 262, 212, 266], rotulo: 'Instagram, TikTok, Facebook e Kwai', emoji: '📲' },
      { at: 0.52, tela: 'instagram', box: [256, 203, 1328, 160], rotulo: 'Conecte a sua conta', emoji: '🔗' },
      { at: 0.72, tela: 'instagram', box: [256, 383, 1328, 299], rotulo: 'Gere no formato certo', emoji: '🚀' },
    ],
  },
  {
    id: 'extras', passo: 'FERRAMENTAS', titulo: 'Marcas, Fila e Nuvem', emoji: '🧰', cor: '#22d3ee', tela: 'brands',
    focos: [
      { at: 0.04, tela: 'brands', box: [256, 93, 888, 168], rotulo: 'Suas cores e seu logo', emoji: '🏷️' },
      { at: 0.4, tela: 'queue', box: [256, 93, 1328, 106], rotulo: 'Acompanhe o progresso', emoji: '⏳' },
      { at: 0.68, tela: 'cloud', box: [256, 93, 1328, 107], rotulo: 'Histórico na nuvem', emoji: '☁️' },
    ],
  },
  { id: 'final', titulo: 'Resumindo', emoji: '🏁', cor: '#22d3ee', focos: [] },
]

export const RESUMO: [string, string][] = [
  ['🧭', 'Escolha a área'], ['⬆️', 'Envie o vídeo'], ['🎚️', 'Ajuste'], ['⚡', 'Gere'], ['🚀', 'Publique'],
]
