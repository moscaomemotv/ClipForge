# Arquitetura do ClipForge

Local-first: tudo roda no PC (Windows, GPU AMD). A interface pode estar na Vercel, mas o processamento é sempre o motor local em `127.0.0.1:8000`.

```
frontend/ (React + Vite)                 backend/ (FastAPI + fila própria em SQLite)
  pages/            telas do menu          app/main.py        rotas /api
  components/       TemplateStudio,        app/worker.py      fila de jobs (thread) -> Fila na UI
                    QualityReview...       app/core/          blocos reutilizáveis
  motion/           composições Remotion     ffmpeg, transcribe (faster-whisper), subtitles (ASS/SRT/VTT),
    Overlay.tsx     (preview via              templates, motion_engine (ponte Node/Remotion), brands, qc
    layers/*.tsx     @remotion/player)     app/modules/       um pacote por módulo
  scripts/render-motion.mjs  <-- chamado     clips/ (highlights, reframe, effects, pipeline)
                                 pelo         autoedit/ (silence, color, motion, pipeline), captions.py
                                 backend    app/tools/         utilitários de linha de comando (referencia.py)
templates/*.json   estilos da galeria (legenda + motions + layers + slot do vídeo)
assets/fonts       fontes OFL usadas pelo libass e pelo Remotion
data/              mídia, saídas, brands.json, assets/ (logos, prints)   (fora do git)
```

## Fluxo de render de um corte

1. `clips/pipeline.render_clip`: recorte/reframe (rosto via OpenCV) para o tamanho do slot do template.
2. Zoom (punch-in/pulso/push) só no vídeo; `pad` coloca o vídeo no slot do canvas 1080x1920.
3. Se o template tem `layers`: `core/motion_engine` chama `node frontend/scripts/render-motion.mjs`, que gera PNGs transparentes; o FFmpeg faz `overlay`.
4. Flash, barra de progresso, marca d'água da marca, legenda + gancho (ASS) e `loudnorm` no LUFS da marca.
5. Um único encode final (h264_amf quando disponível).

O preview usa as mesmas regras: `lib/templates.ts` espelha `effects.py` (tempos de zoom) e o `Player` do Remotion desenha as mesmas camadas.

## Onde entra cada fase do roteiro

| Item | Onde encaixa |
| --- | --- |
| Rabiscos (círculo/strikethrough), checklist com check verde, cards Antes x Depois, badges pop, tipografia cinética, recorte de fundo | Novos componentes em `frontend/src/motion/layers/` + tipo em `LAYER_TYPES`. Recorte de fundo (rembg/MediaPipe) vira um passo em `core/` que gera um vídeo com alfa para o slot. |
| **Redes Sociais** (OAuth YouTube/Instagram/TikTok, capas, agendamento) | `backend/app/modules/social/` (oauth.py, youtube.py, instagram.py, tiktok.py, covers.py, scheduler.py) + tabela `posts` no SQLite e tokens criptografados localmente (Supabase opcional). Agendamento usa a mesma fila do `worker.py`. Variáveis em `.env` (documentar em `.env.example`). |
| SFX automático | `assets/sfx/` + `core/sfx.py`: cada camada já sabe seus tempos (entradas de itens, punch-ins); o pipeline gera `adelay`+`amix`. |
| Auto-ducking | `core/audio_chain.py`: trilha com `sidechaincompress` usando a voz como sidechain. |
| Fila em lote | Já existe (`worker.py` + página Fila); falta só o envio de vários vídeos de uma vez. |
| B-roll e ícones | `data/broll/` indexado por palavras; busca Pexels/Pixabay opcional com chave no `.env`; entra como camada (`brollCard`). |
| Hook Score | `core/qc.py` já mede silêncio no início; somar atraso da 1ª palavra (transcrição) e presença de título no 1º segundo. |
