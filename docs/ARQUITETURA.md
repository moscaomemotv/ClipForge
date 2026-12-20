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

**Diretor de Edição (padrão nos Cortes):** com `director.intensity` = sutil/equilibrada/dinamica, o template vira só
o tema visual (`core/theme.py`) e `core/scene_planner.py` lê a fala e gera o `timeline.json` (gancho, lista,
comparação, risco, termo-chave). Aí o vídeo ocupa a tela toda, as camadas fixas do template saem, o Remotion
desenha as cenas (`frontend/src/motion/director`) e o zoom/SFX vêm da timeline. Contrato e regras em
[TIMELINE.md](TIMELINE.md).

O preview usa as mesmas regras: `lib/templates.ts` espelha `effects.py` (tempos de zoom) e o `Player` do Remotion desenha as mesmas camadas.

## Onde entra cada fase do roteiro

| Item | Onde encaixa |
| --- | --- |
| Rabiscos (círculo/strikethrough), checklist com check verde, cards Antes x Depois, badges pop, tipografia cinética, recorte de fundo | Novos componentes em `frontend/src/motion/layers/` + tipo em `LAYER_TYPES`. Recorte de fundo (rembg/MediaPipe) vira um passo em `core/` que gera um vídeo com alfa para o slot. |
| **Redes Sociais** (feito na v0.5) | `app/accounts.py` (OAuth Google/Meta/TikTok, tokens cifrados em `social_accounts`), `app/publish.py` (YouTube resumível + thumbnail + agendamento, Instagram Reels resumível, TikTok Direct Post/inbox), `modules/social/pipeline.py` (pacote de cortes por rede). Login em `app/auth.py` (Supabase Auth via backend, cookie httpOnly) e cofre em `app/security.py`. Pendente: Facebook Reels, fila de agendamento própria para Instagram/TikTok. |
| SFX automático (feito na v0.5 para a área YouTube) | `core/sfx.py` gera a biblioteca; `modules/youtube/pipeline.py` encaixa os sons nos zooms/cortes do Auto-Editor, mistura trilha com ducking (sidechaincompress) e narração. Pendente: usar nos Cortes/templates de motion. |
| Auto-ducking | `core/audio_chain.py`: trilha com `sidechaincompress` usando a voz como sidechain. |
| Fila em lote | Já existe (`worker.py` + página Fila); falta só o envio de vários vídeos de uma vez. |
| B-roll e ícones | `data/broll/` indexado por palavras; busca Pexels/Pixabay opcional com chave no `.env`; entra como camada (`brollCard`). |
| Hook Score | `core/qc.py` já mede silêncio no início; somar atraso da 1ª palavra (transcrição) e presença de título no 1º segundo. |
