# Vídeo tutorial do ClipForge

Vídeo de ~2 min que ensina cada módulo. Ele abre sozinho na primeira entrada (depois do login) e fica no botão
**Tutorial** do menu. O MP4 pronto fica em `frontend/public/tutorial/` (com `capitulos.json` para o player).

Feito com o mesmo motor Remotion do app, efeitos sonoros do próprio ClipForge (`assets/sfx`, gerados por
`backend/app/core/sfx.py`) e trilha sintetizada (`gerar_trilha.py`). Locução com voz neural natural (Francisca, edge-tts, grátis).

## Arquivos

- `roteiro.json`: a fala de cada cena (é o texto da locução e da legenda animada).
- `roteiro.ts`: título, emoji, cor e destaques de cada cena. As caixas são em pixels da captura 1600x900.
- `Tutorial.tsx`: animação (câmera que dá zoom nos destaques, balões com emoji, legenda palavra por palavra, sons).
- `capturar.cjs`: tira as capturas reais das telas (motor rodando em 127.0.0.1:8000, Playwright instalado).

## Refazer o vídeo

```bash
# 1. capturas das telas (com o motor aberto)
node frontend/intro/capturar.cjs
# 2. locução: voz neural gratuita da Microsoft (pip install edge-tts, precisa de internet)
#    para cada cena de roteiro.json gere frontend/intro/public/voz/<id>.wav (48 kHz, sem silêncio no fim)
edge-tts --voice pt-BR-FranciscaNeural --rate +8% --text "fala" --write-media voz.mp3
ffmpeg -i voz.mp3 -af "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,loudnorm=I=-16:TP=-1.5" -ar 48000 -ac 2 <id>.wav
# 3. trilha de fundo
python frontend/intro/gerar_trilha.py frontend/intro/public/trilha.wav 125
# 4. render (copia fontes, logo e efeitos sonoros sozinho)
cd frontend && node scripts/render-tutorial.mjs
# conferir só alguns quadros: node scripts/render-tutorial.mjs --stills 60,600,1200 pasta
```

A duração de cada cena acompanha a duração da fala, então dá para trocar o texto sem mexer no código.
