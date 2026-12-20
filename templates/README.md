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
  "category": "Impacto",            // filtro da galeria
  "description": "Uma frase sobre o estilo.",
  "tags": ["pop", "punch-in"],      // até 3 aparecem no card
  "accent": "#FFE600",              // cor da borda/brilho do card
  "reframe": "auto",                // auto | center | fit | split
  "sample": "",                     // opcional: frase do preview
  "reference": { "source": "print/vídeo de origem", "notes": "o que foi copiado" },  // opcional

  "caption": {                      // mesmas chaves do estilo de legenda (backend/app/core/subtitles.py)
    "font": "Montserrat Black",     // Montserrat | Montserrat ExtraBold | Montserrat Black | Anton | Bebas Neue | Poppins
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
    //  punch = punch-in de +12% nas palavras com ! ? e a cada "interval" s
    //  pulse = batida curta de +6%;  push = aproximação lenta durante o corte todo;  none
    "transition": { "type": "flash", "intensity": 0.5 },     // flash branco no início de cada punch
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

Valores fora do intervalo são corrigidos ao carregar (por exemplo intensidade do zoom fica entre 0 e 2).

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
