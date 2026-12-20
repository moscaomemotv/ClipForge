# ClipForge

Plataforma local-first de pós-produção de vídeo para Windows. Tudo roda no seu PC com FFmpeg, faster-whisper e OpenCV, sem API paga.

| Módulo | O que faz |
| --- | --- |
| **Cortes Automáticos** | Link do YouTube ou vídeo longo → transcrição por palavra → nota de "potencial viral" → cortes 9:16 seguindo o rosto (ou split de podcast), com **galeria de templates visuais** (legenda + punch-in, flash, barra de progresso e gancho no topo, com preview ao vivo) e áudio em -14 LUFS. |
| **Legendagem** | Transcrição PT-BR por palavra, editor visual (texto, destaque, fonte, cor, pop/karaokê, posição segura) e exportação MP4 legendado, .SRT, .VTT e .ASS. |
| **Auto-Editor** | Corta silêncios com micro-fades, corrige exposição/contraste/balanço de branco/saturação, aplica LUT, zooms nos jump cuts e em frases de ênfase, vinheta, nitidez, título animado e master de áudio (passa-alta, redução de ruído, EQ vocal, compressor, de-esser, loudnorm -14 LUFS em 2 passes). |

### Motion graphics, marcas e revisão (v0.4)

- **Galeria de templates** (aba Cortes): 28 estilos prontos em `templates/*.json`, separados por nicho (Jogos, Vlog, Comida, Aventura, Podcast, Fitness, Humor, Esportes, Beleza, Tech, Música, Motivacional, Educação, Negócios, Notícias), preview 9:16 ao vivo e ajustes rápidos. Os templates da categoria *Motion* (Dark Grid Neon, Gráfico de Metas, Split Duplo + Lista, Roteiro / Wireframe) usam o motor **Remotion**: os mesmos componentes React aparecem no preview e são renderizados como camada transparente que o FFmpeg compõe sobre o vídeo (o encoder AMD continua sendo usado).
- **Zona segura**: no preview, guias das áreas cobertas pelos botões do Reels, TikTok e Shorts, com aviso se a legenda ou o gancho ficarem embaixo delas.
- **Perfis de Marca** (menu Marcas): cores, fonte, logo como marca d'água e volume (LUFS) por canal/cliente, aplicados em 1 clique na galeria.
- **Revisão rápida** (botão Revisar em cada corte): checklist automático pré-post (1080x1920, FPS, -14 LUFS, pico, tela preta no início/fim, silêncio no começo) e comparação de áudio Original x Masterizado.

O Remotion é gratuito para uso individual e empresas de até 3 pessoas (licença em remotion.dev/license). Na primeira vez ele baixa um Chrome headless (~100 MB); o `instalar.bat` já faz isso.

Arquitetura e próximos módulos (Redes Sociais, SFX, auto-ducking, B-roll, Hook Score): [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

## Instalar (uma vez)

1. Dê dois cliques em `scripts\instalar.bat`.
2. Ele instala via winget o que faltar (uv, Node.js LTS e FFmpeg), cria o ambiente Python 3.11, compila a interface e baixa o modelo Whisper `small` (~480 MB).
3. Se ele pedir, feche a janela e rode de novo (o Windows às vezes só enxerga programas novos numa janela nova).

## Usar

- `scripts\iniciar.bat` abre o ClipForge em http://127.0.0.1:8000.
- `scripts\transcrever.bat` (arraste um vídeo em cima) gera só a transcrição em JSON.
- `scripts\referencia.bat` (arraste um vídeo de referência) extrai frames e uma folha de contato para clonar o estilo num template novo. Veja [templates/README.md](templates/README.md).
- `scripts\testar.bat` roda os testes ponta a ponta com um vídeo sintético.
- `scripts\dev.bat` abre o modo desenvolvimento (API com auto-reload + Vite com hot reload).

## Novidades da v0.3

- **Fila**: tudo que o motor processou, com progresso, cancelar e reabrir resultados. O menu mostra quantos processamentos estão rodando e a aba do navegador mostra a porcentagem.
- **Baixar todos (.zip)**: todos os cortes (vídeos + .srt) de uma vez.
- **Post**: copia título + hashtags do corte, pronto para colar no TikTok/Reels/Shorts.
- **Aviso ao terminar**: som e notificação do Windows quando um processamento acaba (desligue o som com `localStorage.setItem('clipforge.sound','off')`).
- Os últimos cortes continuam na tela depois de recarregar a página.
- `iniciar.bat` recompila a interface sozinho, então atualizações entram ao abrir.

## Usar pelo celular (Wi-Fi de casa)

1. No PC, abra `scripts\iniciar-celular.bat` (em vez do `iniciar.bat`).
2. Na primeira vez o Windows pergunta se o Python pode usar a rede: marque **Redes privadas** e clique em **Permitir**.
3. No Painel do ClipForge aparece um **QR code**. Aponte a câmera do celular (no mesmo Wi-Fi) e pronto.
   Também dá para abrir `http://IP-DO-PC:8000` e digitar o código de 6 letras.

O celular envia o vídeo, escolhe as opções e baixa os cortes; o processamento acontece no PC.
Só aparelhos com o código entram (fica salvo em `data\codigo_celular.txt`; apague o arquivo para gerar outro).
O site da Vercel no celular não consegue falar com o motor do PC, então use o link do QR code.

## Versão online (Vercel + Supabase)

A interface também pode ser publicada na Vercel e usar o Supabase para login e histórico. O processamento continua no seu PC: a Vercel não roda FFmpeg nem Whisper (limites de tempo e tamanho das funções), então o site publicado conversa com o motor local em `http://127.0.0.1:8000`.

| Onde | O que roda |
| --- | --- |
| Vercel | Interface React (pasta `frontend`) |
| Supabase | Login por link no e-mail, tabela `renders` (histórico) e bucket privado `renders` (vídeos que você enviar) |
| Seu PC | FastAPI + FFmpeg + faster-whisper + OpenCV (`scripts\iniciar.bat`) |

Configuração:

1. **Supabase:** crie um projeto e rode `supabase/migrations/20261219000000_clipforge_init.sql` no SQL Editor. Em Authentication > URL Configuration, coloque a URL da Vercel em Site URL e Redirect URLs.
2. **Vercel:** importe o repositório, escolha `frontend` como Root Directory e crie as variáveis `VITE_ENGINE_URL=http://127.0.0.1:8000`, `VITE_SUPABASE_URL` e `VITE_SUPABASE_ANON_KEY`.
3. **Local:** copie `frontend/.env.example` para `frontend/.env` com as mesmas chaves do Supabase se quiser o histórico também em `127.0.0.1:8000`.

O motor aceita chamadas de qualquer `*.vercel.app` (ajuste com `CLIPFORGE_ALLOWED_ORIGINS` / `CLIPFORGE_ALLOWED_ORIGIN_REGEX`). No Chrome, na primeira vez, o site pede permissão para acessar a rede local: clique em Permitir.

## Desempenho em PC com GPU AMD

- O faster-whisper (CTranslate2) só acelera em GPU NVIDIA, então aqui ele roda na **CPU em int8**. O modelo `small` é o padrão; troque para `medium` na tela quando quiser mais precisão (é ~2–3× mais lento).
- O render de vídeo usa a GPU AMD pelo encoder **h264_amf** do FFmpeg (detectado automaticamente; cai para libx264 se não houver).
- Tudo é configurável por variáveis de ambiente, por exemplo `set CLIPFORGE_WHISPER_MODEL=medium` antes de `iniciar.bat`. Veja `backend/app/config.py`.

## Estrutura

```
ClipForge\
├─ backend\                 FastAPI + pipelines (Python 3.11, uv)
│  ├─ app\main.py           API, arquivos e interface compilada
│  ├─ app\worker.py         fila de jobs (1 por vez) com progresso no SQLite
│  ├─ app\core\             ffmpeg, transcribe, subtitles (ASS/SRT/VTT), audio_chain, luts, download (yt-dlp)
│  ├─ app\modules\captions.py
│  ├─ app\modules\clips\    highlights (nota viral), reframe (câmera virtual: plano fixo, movimentos suaves, corte nas trocas de cena), pipeline
│  ├─ app\modules\autoedit\ silence, color, motion, pipeline
│  └─ tests\                testes ponta a ponta
├─ frontend\                React + Vite + TypeScript + Tailwind (HUD dark/glass)
├─ assets\fonts\            Montserrat, Anton, Bebas Neue, Poppins (licença OFL)
├─ assets\luts\             LUTs .cube (geradas na 1ª execução; coloque as suas aqui)
├─ data\                    vídeos enviados, transcrições e saídas (criada sozinha)
├─ models\                  cache do Whisper
└─ scripts\                 instalar, iniciar, dev, testar, transcrever
```

## Como cada pipeline funciona

**Cortes:** yt-dlp → WAV 16 kHz → faster-whisper (`word_timestamps`, VAD) → frases → janelas de 15–90 s pontuadas por gancho nos 3 primeiros segundos, palavras de impacto, energia do áudio, ritmo de fala e ideia completa → seleção sem sobreposição → rastreamento de rosto (OpenCV) suavizado com mediana + zona morta + filtro exponencial → `sendcmd` move o `crop` → `ass` + `loudnorm` num único passe.

**Legendagem:** transcrição → blocos (palavras por bloco, máx. de caracteres, pausas e pontuação) → editor no navegador com preview em tempo real → `.ass` com `\kf` (karaokê), escala animada (pop) ou cor por palavra (destaque) → `ffmpeg -vf ass` com as fontes de `assets\fonts`.

**Auto-Editor:** transcrição + energia (RMS em dB com limiar automático pelo ruído de fundo) → trechos mantidos alinhados à grade de frames (nunca corta palavra) → áudio cortado em numpy com fades de 12 ms → `select` no vídeo → cor (`colorchannelmixer` + `eq` + `lut3d`) → `zoompan` com zooms planejados → `unsharp` + `vignette` → título/legendas `.ass` → cadeia de áudio + `loudnorm` medido → MP4.

## Próximos passos sugeridos

- LLM local opcional (Ollama) para reavaliar os melhores cortes e sugerir títulos.
- Trilha de fundo com ducking automático (`sidechaincompress`).
- Detector de rosto YuNet/MediaPipe no lugar do Haar para ângulos de perfil.
