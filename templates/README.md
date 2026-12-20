# Templates visuais do ClipForge

Cada arquivo `.json` desta pasta vira um card na **Galeria de Templates** (aba Cortes).
Arquivos que começam com `_` são ignorados. Não precisa reiniciar o motor: a galeria relê a pasta
toda vez que a página abre. Os templates também entram no build da interface, então a galeria funciona
mesmo com o motor desligado (só o render precisa dele).

## Formato

```jsonc
{
  "id": "hormozi-impacto",          // nome do arquivo, minúsculo-com-hífen
  "name": "Hormozi / Impacto",      // nome no card
  "niche": "Negócios",              // filtro da galeria: Jogos, Vlog, Comida, Aventura, Podcast, Fitness, Humor...
  "category": "Impacto",            // estilo (informativo)
  "description": "Uma frase sobre o estilo.",
  "tags": ["pop", "punch-in"],      // até 3 aparecem no card
  "accent": "#FFE600",              // cor da borda/brilho do card
  "reframe": "auto",                // auto | center | fit | split
  "sample": "",                     // opcional: frase do preview
  "reference": { "source": "print/vídeo de origem", "notes": "o que foi copiado" },  // opcional

  "caption": {                      // mesmas chaves do estilo de legenda (backend/app/core/subtitles.py)
    "font": "Montserrat Black",     // Montserrat | Montserrat ExtraBold | Montserrat Black | Anton | Bebas Neue | Poppins | Instrument Serif
                                    // Luckiest Guy | Bangers | Russo One | Permanent Marker | Pacifico | Archivo Black
                                    // (fontes só com peso normal: use "bold": false)
    "size": 96,                     // px num vídeo 1080 de largura
    "bold": true, "uppercase": true,
    "primary": "#FFFFFF",           // cor do texto
    "highlight": "#FFE600",         // cor da palavra ativa / ênfase
    "outline_color": "#000000", "outline": 8, "shadow": 4,
    "glow": 0,                      // brilho neon (desfoque do contorno), 0 a 16
    "box": false, "box_color": "#000000", "box_opacity": 0.6,
    "position": "bottom",           // bottom | middle | top
    "margin_v": 28, "margin_h": 7,  // % da altura / largura
    "animation": "pop",             // pop | highlight | karaoke | word | fade | none
    "words_per_block": 3, "max_chars": 18
  },

  "motion": {
    "zoom": { "mode": "punch", "intensity": 1.0, "interval": 3.0 },
    //  punch = punch-in de +10% nas palavras com ! ? e a cada "interval" s
    //  pulse = batida curta de +5%;  push = aproximação lenta durante o corte todo;
    //  drift = zoom que "respira" (entra e sai devagar, período = 2x interval);  none
    //  todas as rampas têm easing (sem tranco) e zooms muito próximos são unidos
    "transition": { "type": "flash", "intensity": 0.5 },     // flash = brilho rápido que apaga suave; glow = mais leve e longo; none
    "progress_bar": { "enabled": true, "color": "#FFE600", "height": 14, "position": "bottom" },
    "hook": {                                                 // título/gancho nos primeiros segundos
      "enabled": true, "text": "auto",                        // "auto" = título que o ClipForge gera para o corte
      "duration": 3.0, "style": "box",                        // box (tarja) | plain | glow (neon)
      "bg": "#FFE600", "color": "#000000",
      "font": "Montserrat Black", "size": 62,
      "position_v": 10, "uppercase": true                     // % a partir do topo
    }
  }
}
```

### Camadas de motion graphics (Remotion)

Templates podem ter `layers` (animações em React renderizadas pelo Remotion como camada transparente) e
`layout.video` (o retângulo onde o vídeo do apresentador entra; sem isso o vídeo ocupa a tela toda).
Coordenadas no canvas 1080x1920. O Remotion desenha o fundo com um "buraco" arredondado no slot e o
FFmpeg põe o vídeo por baixo.

```jsonc
"layout": { "video": { "x": 60, "y": 1030, "w": 960, "h": 800, "radius": 48, "border": "#8B5CF6" } },
"layers": [
  { "type": "darkGrid", "grid": "#7C3AED", "gridOpacity": 0.16, "cell": 60 },
  { "type": "neonTitle", "text": "auto", "y": 140, "size": 78, "serifWords": 2, "glow": "#8B5CF6" },
  { "type": "neonIcons", "icons": ["brain", "cycle", "arrow", "bolt"], "y": 450, "size": 300, "every": 2.8 },
  { "type": "lineChart", "y": 90, "h": 880, "goal": 0.8, "blocks": [{ "label": "Com o método", "color": "#34D399", "points": [0.1, 0.5, 0.9] }] },
  { "type": "splitCompare", "y": 0, "h": 960, "items": [{ "label": "Antes", "stat": "1.2K", "sub": "views" }, { "label": "Depois", "stat": "487K", "sub": "views" }] },
  { "type": "numberedList", "x": 30, "y": 1050, "items": "auto", "count": 3 },
  { "type": "scriptCard", "x": 90, "y": 150, "w": 900, "h": 640, "lines": 8 }
]
```

Ícones disponíveis: `brain`, `cycle` (infinito com 1 a 4), `arrow`, `bolt`, `target`, `check`, `star`, `money`, `eye`, `rocket`.
Os componentes ficam em `frontend/src/motion/layers/`; para um tipo novo, crie o componente, registre em
`Overlay.tsx` e adicione o nome em `LAYER_TYPES` (`backend/app/core/templates.py`).
Título, lista e números/prints de cada corte são editados na aba **Conteúdo** da galeria.

Valores fora do intervalo são corrigidos ao carregar (por exemplo intensidade do zoom fica entre 0 e 2).

### Tema visual do Diretor de Edição

Com a **Intensidade da edição automática** ligada (padrão nos Cortes), o template vira só o tema: cores,
fontes, fundo dos cards, legenda e pacote de sons. As cenas vêm da fala (ver `docs/TIMELINE.md`).
O tema é derivado sozinho (accent, caption, camadas, tags), mas dá para fixar qualquer parte:

```jsonc
"theme": {
  "palette": { "accent": "#8B5CF6", "accent2": "#C4B5FD", "good": "#34D399", "bad": "#F87171" },
  "fonts": { "sans": "Montserrat Black", "serif": "Instrument Serif", "display": "Anton" },
  "background": "grid-dark",   // grid-dark | grid-light | neon | clean | glass
  "sfx_pack": "neon"           // padrao | suave | impacto | neon | gamer
}
```

## Clonar o estilo de um vídeo de referência

1. Arraste o vídeo em cima de `scripts\referencia.bat` (ou rode
   `uv run python -m app.tools.referencia video.mp4` dentro de `backend`).
2. Ele cria `data\referencias\<nome>\` com `folha.jpg` (todos os frames numa imagem), `frame_*.jpg`,
   `cena_*.jpg` (trocas de cena) e `info.json` (ritmo médio de cortes).
3. Mande a `folha.jpg` e 2 ou 3 frames (ou prints do Reels/TikTok) para o Claude. Ele lê
   tipografia, cores, posição da legenda, tarja do gancho, barra e ritmo de zoom e devolve um
   `.json` novo para esta pasta.

Também dá para ajustar um template na própria galeria e clicar em **Salvar** (grava aqui como
"Meus templates") ou em **JSON** (copia o arquivo para colar/enviar).
