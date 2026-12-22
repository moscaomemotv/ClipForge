# ClipForge

Plataforma local-first de pós-produção de vídeo para Windows. Tudo roda no seu PC com FFmpeg, Parakeet/faster-whisper e OpenCV, sem API paga.

| Módulo | O que faz |
| --- | --- |
| **Cortes Automáticos** | Link do YouTube ou vídeo longo → transcrição por palavra → nota de "potencial viral" → cortes 9:16 seguindo o rosto (ou split de podcast), com **galeria de templates visuais** (legenda + punch-in, flash, barra de progresso e gancho no topo, com preview ao vivo) e áudio em -14 LUFS. |
| **Legendagem** | Transcrição PT-BR por palavra, editor visual (texto, destaque, fonte, cor, pop/karaokê, posição segura) e exportação MP4 legendado, .SRT, .VTT e .ASS. |
| **Editar meu vídeo** | Três níveis (Simples, Dinâmico, Completo) e extras liga/desliga: legendas, zooms, efeitos sonoros, figuras do que é dito e trilha. Corta silêncios, hesitações e gaguejos com micro-fades, corrige só o que está fora da faixa boa de exposição/contraste/balanço de branco/saturação, aplica LUT, zooms nos jump cuts e em frases de ênfase, nitidez, título animado e master de áudio (passa-alta, redução de ruído, EQ vocal, compressor, de-esser, loudnorm -14 LUFS em 2 passes). |

### Motion graphics, marcas e revisão (v0.4)

- **Galeria de templates** (aba Cortes): 28 estilos prontos em `templates/*.json`, separados por nicho (Jogos, Vlog, Comida, Aventura, Podcast, Fitness, Humor, Esportes, Beleza, Tech, Música, Motivacional, Educação, Negócios, Notícias), preview 9:16 ao vivo e ajustes rápidos. Os templates da categoria *Motion* (Dark Grid Neon, Gráfico de Metas, Split Duplo + Lista, Roteiro / Wireframe) usam o motor **Remotion**: os mesmos componentes React aparecem no preview e são renderizados como camada transparente que o FFmpeg compõe sobre o vídeo (o encoder AMD continua sendo usado).
- **Zona segura**: no preview, guias das áreas cobertas pelos botões do Reels, TikTok e Shorts, com aviso se a legenda ou o gancho ficarem embaixo delas.
- **Perfis de Marca** (menu Marcas): cores, fonte, logo como marca d'água e volume (LUFS) por canal/cliente, aplicados em 1 clique na galeria.
- **Revisão rápida** (botão Revisar em cada corte): checklist automático pré-post (1080x1920, FPS, -14 LUFS, pico, tela preta no início/fim, silêncio no começo) e comparação de áudio Original x Masterizado.

O Remotion é gratuito para uso individual e empresas de até 3 pessoas (licença em remotion.dev/license). Na primeira vez ele baixa um Chrome headless (~100 MB); o `instalar.bat` já faz isso.

### Áreas YouTube e Redes Sociais + login (v0.5)

O app agora tem 3 áreas no menu: **YouTube**, **Redes Sociais** e **Ferramentas** (os módulos de antes).

| Área | O que tem |
| --- | --- |
| **YouTube > Estúdio** | Vídeo longo editado no **estilo** do conteúdo (Vlog, Podcast, Tutorial, Gaming, Documentário, Motivacional, Humor ou Automático, que detecta pela fala): cortes de silêncio, cor/LUT, zooms, **melhoria de voz** (natural, estúdio, rádio, clara, grave), **efeitos sonoros** encaixados nos zooms e cortes, **trilha com ducking** (abaixa quando você fala), **narração com voz de IA** opcional, título animado, **3 thumbnails virais**, sugestões de título e **descrição com capítulos**. Publica direto no canal, com agendamento. |
| **YouTube > Shorts** | Cortes verticais do vídeo longo com título `#Shorts`, prontos para publicar no canal. |
| **YouTube > Thumbnails** | Escolhe os quadros com rosto mais nítido e monta 3 layouts 1280×720 (rosto + texto gigante + seta, faixa amarela, selo com número). Com o pacote opcional `rembg` (`cd backend && uv pip install "rembg[cpu]"`) a pessoa é recortada com contorno branco. |
| **YouTube > Canal** | Vincula o canal (OAuth do Google). |
| **Redes Sociais** | Uma página para cada rede (Instagram, TikTok, Facebook, Kwai) com o vínculo da conta e a geração de vídeos só daquela rede, mais "Todas as redes" para gerar o pacote completo. Vincula Instagram e TikTok (Facebook usa a mesma conexão da Meta; Kwai é exportação manual) e gera um **pacote de cortes por rede**: duração dentro do limite de cada uma, legenda do post no tamanho certo, hashtags e chamada. Publica Reels no Instagram e vídeos no TikTok. |

Efeitos sonoros: 15 sons próprios são gerados na 1ª execução em `assets/sfx` (sem direitos autorais). Coloque seus `.wav/.mp3` lá e eles aparecem. Trilhas: o app cria quatro na 1ª execução (suspense, calmo, inspirador, energia). As suas têm prioridade: coloque músicas **livres de direitos** em `assets/music/<clima>` (`alegre`, `lofi`, `energia`, `cinematico`, `epico`, `humor`) ou direto em `assets/music`.

#### Login e proteção dos dados

- Login com **Google**, **Apple**, **telefone (SMS)**, **código por e-mail** ou com uma rede social (**Instagram/Facebook** pela conta Meta, **TikTok** e **X**), pelo Supabase Auth. Entrar com uma rede só cria a conta no ClipForge; publicar nela exige vincular na área Redes Sociais. O Kwai não oferece login para outros apps.
- Todo o login passa pelo motor no seu PC. O navegador recebe só um **cookie httpOnly** com um id aleatório: o JavaScript da página não consegue ler, e no banco local fica apenas o hash dele.
- Tokens do Supabase, Google/YouTube, Meta e TikTok ficam **criptografados** (Fernet/AES) em `data/clipforge.db`, com a chave em `data/.secret_key` ou `CLIPFORGE_SECRET_KEY`. Nenhum segredo vai para o frontend ou para o GitHub.
- **Conta administradora**: o(s) e-mail(s) em `CLIPFORGE_ADMIN_EMAILS` viram admin (tudo liberado + página Admin em Ferramentas, com quem entrou no PC e botão para derrubar sessões). O backend só dá o papel quando o e-mail vem **verificado** pelo provedor; os demais entram como usuário comum (limites ajustáveis em `ROLE_FEATURES`, `backend/app/auth.py`).
- No Supabase, as tabelas usam **RLS**: cada conta só lê e altera os próprios dados.
- O motor recusa POST/PUT/DELETE vindos de outros sites (proteção CSRF) e só aceita a interface publicada do projeto `clip-forge` na Vercel (antes aceitava qualquer `*.vercel.app`).
- Sendo honesto: nada que aparece na tela fica invisível ao "Inspecionar" do navegador (o que você vê, o DevTools também vê). A proteção real é que **nenhum token ou chave secreta chega ao navegador**, então não há o que roubar inspecionando a página.

#### Configurar (o que só você pode fazer)

1. Copie `.env.example` para `.env` na pasta do ClipForge. As 2 linhas do Supabase já vêm preenchidas e ligam o login.
2. **Supabase** (Authentication):
   - URL Configuration > Redirect URLs: adicione `http://127.0.0.1:8000/auth/callback` (e `http://192.168.*.*:8000/auth/callback` para o celular).
   - Sign In / Providers > **Google**: cole o Client ID/Secret de um OAuth do Google (pode ser o mesmo projeto do YouTube) e, no Google, autorize o retorno `https://bttoirfzknegonvzxxtg.supabase.co/auth/v1/callback`.
   - **Apple**: precisa da conta Apple Developer (US$ 99/ano): Services ID, Team ID, Key ID e a chave .p8.
   - **Phone**: escolha um provedor de SMS (Twilio, MessageBird, Vonage ou Textlocal) e cole as credenciais.
   - **Facebook** (vale para quem usa Instagram) e **X / Twitter (OAuth 2.0)**: providers nativos; cole App ID/Secret (Meta) e Client ID/Secret (X) e cadastre o retorno `https://bttoirfzknegonvzxxtg.supabase.co/auth/v1/callback` nos apps.
   - **TikTok**: Sign In / Providers > New Provider > Manual configuration, identificador `custom:tiktok`, authorize `https://www.tiktok.com/v2/auth/authorize/`, token `https://open.tiktokapis.com/v2/oauth/token/`, userinfo `https://open.tiktokapis.com/v2/user/info/?fields=open_id,display_name,avatar_url`, escopo `user.info.basic`. O TikTok usa nomes de parâmetro próprios (`client_key`), então pode exigir ajuste; se não funcionar, o login por TikTok fica apagado e o vínculo para publicar continua funcionando.
   - **E-mail com código**: em Email Templates > Magic Link, inclua `{{ .Token }}` no texto para o código de 6 dígitos aparecer no e-mail.
   **Atalho (v0.6):** em YouTube > Canal ou na página de cada rede, clique em **Conectar conta**. Na primeira vez abre um assistente com os links do painel de cada plataforma, o endereço de retorno com botão copiar e os campos para colar as chaves. Elas ficam cifradas no banco local (`data/`), só a conta admin pode cadastrar, e o `.env` tem prioridade. Depois disso o botão abre a janela de autorização e a conta aparece vinculada ao voltar.
3. **YouTube**: no Google Cloud Console, ative a YouTube Data API v3, crie um ID OAuth "Aplicativo da Web" com o redirect `http://127.0.0.1:8000/accounts/callback/google` e cole no `.env`. Enquanto o app do Google não passar pela verificação, os vídeos enviados pela API ficam **privados** e a cota é de ~6 uploads por dia.
4. **Instagram**: conta Profissional (Criador ou Empresa) ligada a uma Página do Facebook + app na Meta for Developers com Facebook Login for Business e as permissões `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`. Redirect: `http://127.0.0.1:8000/accounts/callback/meta`. Para outras pessoas usarem, a Meta exige revisão do app.
5. **TikTok**: app no TikTok for Developers com Login Kit + Content Posting API, redirect `http://127.0.0.1:8000/accounts/callback/tiktok`. Sem a auditoria do TikTok, os posts saem como "Somente eu" (ou vão para a caixa de entrada do app como rascunho).
6. Reinicie o `iniciar.bat`. Em YouTube > Canal e em Redes Sociais, clique em **Vincular** e aceite na tela do Google/Meta/TikTok.

No site da Vercel o login é na nuvem, com senha ou link por e-mail. O app instalado no PC abre o mesmo site com `?pc=1` e usa o motor local; nesse modo a sessão fica no PC.

### Imagens, motions e efeitos sonoros pela fala (v0.6)

Para vídeo de marketing (e qualquer vídeo com fala): ligue **Imagens e efeitos pela fala** no Auto-Editor ou no Estúdio YouTube, ou escolha o estilo **Marketing / Vendas** (o Automático detecta sozinho pela fala). O ClipForge transcreve a fala, divide em frases e procura 16 temas (dinheiro, valores como `R$ 97` e `50%`, oferta, urgência, problema, solução, crescimento, tempo, garantia, clientes, digital, sucesso, aprendizado, negócio, presente e chamada para ação como "link na bio"). No segundo exato da palavra entram:

- **imagem**: da sua biblioteca em `assets/broll` (pastas/nomes por tema, veja `assets/broll/README.md`), da busca grátis opcional (Openverse sem chave, ou Pexels com chave grátis em `CLIPFORGE_PEXELS_API_KEY`) ou um **cartão animado** gerado (ícone + palavra/valor no estilo HUD). Fotos em tela cheia com Ken Burns, vídeos b-roll, ou janela/cartão para o rosto continuar aparecendo;
- **motion**: punch-in de zoom na ênfase e tremida curta em problema/urgência;
- **efeito sonoro do tema**: 5 sons novos gerados localmente (`cash` caixa registradora, `tick` relógio, `alarm`, `notify` notificação, `sparkle`) além dos de antes.

O resultado mostra a linha do tempo do que foi escolhido (tempo, frase, tema, origem da imagem e som). Tudo roda no PC; a internet só é usada se você ligar a busca.

Arquitetura e próximos módulos (Redes Sociais, SFX, auto-ducking, B-roll, Hook Score): [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

### Texto para Vídeo: roteiro → vídeo completo (v0.7)

Em **Criar > Texto para vídeo**: escreva só a ideia, cole o texto do ChatGPT como veio (títulos, "Cena 1", "Narrador:", tabelas, emojis e hashtags não são narrados) ou envie a sua narração. Escolha o tipo (canal dark, curiosidades, história, educativo, motivacional, vendas) e clique em **Criar vídeo**. **Ver as cenas antes** abre o storyboard para ajustar.

**IA local e grátis (`backend/app/core/local_ai.py`)**: roda na CPU, sem chave e sem conta. É baixada do Hugging Face só no primeiro uso, com versão fixa e SHA-256 conferido.

| Uso | Modelo | Download | Licença |
|---|---|---|---|
| Roteiro e ideia de cada figura | Qwen3 4B Instruct (int8, CTranslate2) | 4 GB | Apache 2.0 |
| Figuras | SD-Turbo (onnxruntime) | 5 GB | Stability AI Community License: uso comercial grátis até US$ 1 milhão de receita por ano, com cadastro em stability.ai/community-license. Powered by Stability AI |

Precisa de 8 GB de memória. Em computador menor, ou com `CLIPFORGE_LOCAL_AI=off`, as figuras vêm de bancos de foto grátis e de cartões. `CLIPFORGE_LOCAL_AI_DIR` muda a pasta dos modelos. Roteiro escrito por IA pode trazer fato errado: confira antes de publicar.

1. **Narração**: vozes do `edge-tts` (grátis, PT-BR masculinas e femininas) com velocidade e tom. O próprio serviço devolve o **tempo exato de cada palavra**, então legenda, imagens e efeitos ficam sincronizados sem rodar o Whisper. Também funcionam as vozes locais (Piper) e a sua voz clonada (área Voz). Ou envie o **seu próprio áudio** (o Whisper transcreve e divide pela fala).
2. **Cenas de 3 a 6 s**: o roteiro é dividido em cenas (usa o Diretor de Edição `core/scene_planner.py` quando ele existe; senão, regras locais com o mesmo `timeline.json`). Cada cena ganha palavra-chave, tipo (gancho, lista numerada, comparação, negação com risco, número grande ou só imagem) e uma imagem: **pasta local** (`assets/broll`, `data/t2v_midias` ou `CLIPFORGE_T2V_MEDIA_DIR`), **Pexels** (`CLIPFORGE_PEXELS_API_KEY`), **Pixabay** (`CLIPFORGE_PIXABAY_API_KEY`), **Openverse** (sem chave), **ícone do tema** (offline) ou **IA de imagem** (conector `CLIPFORGE_IMAGE_AI`, veja `backend/app/modules/text2video/ai_image.py`: Stable Diffusion local A1111/Forge, qualquer API HTTP ou um módulo Python seu).
3. **Storyboard**: cards de cada cena com a imagem animada, o texto, a palavra-chave, o tipo, o movimento (Ken Burns) e a transição. Dá para trocar a imagem (busca, upload, ícone, IA), editar o texto (só a fala daquela cena é refeita), reordenar, apagar e criar cenas.
4. **Gerar vídeo**: Ken Burns em todas as imagens, transições suaves, legenda dinâmica do template, elementos por cima (pílula do gancho, lista marcando item por item, comparação, texto riscado), efeitos sonoros e trilha de `assets/music` com **auto-ducking**. Sai com capa/thumbnail, texto do post e `timeline.json`, com botões de **Revisão rápida** e publicação nas **Redes Sociais**.

### Área Voz: trocar a voz da IA, clonar a sua voz e texto em voz (v0.6)

Nova área **Voz** no menu, com 3 páginas:

| Página | O que faz |
| --- | --- |
| **Vozes da IA** | Escolhe a voz **padrão** de toda narração gerada por IA (Estúdio do YouTube e Texto em voz), com prévia de áudio, velocidade, tom e emoção. |
| **Clonar voz** | Grava 10 a 20 s pelo microfone (ou envia um áudio/vídeo) e cria uma voz clonada que pode virar a padrão dos próximos vídeos. Exige declarar que a voz é sua ou que você tem autorização de quem gravou. |
| **Texto em voz** | Texto livre ou **roteiro** (`[pausa 2]`, `Nome: fala` com uma voz por personagem, `[voz: ...]`). Baixa MP3/WAV ou aplica num vídeo (narrar por cima com o som original abaixando, ou substituir o áudio). |

Motores (todos gratuitos):

- **Piper** (local, offline, CPU): vozes Faber, Cadu, Jeff e Edresson em PT-BR. Cada voz baixa ~60 MB no 1º uso para `models/piper`; depois gera em ~1 s.
- **Edge** (online, sem chave): Francisca, Thalita, Antônio e Macério. Precisa de internet só na hora de gerar (o texto vai para o serviço da Microsoft).
- **Chatterbox Multilingual** (Resemble AI, licença MIT) para a **clonagem**, 100% local na CPU (funciona com GPU AMD). É opcional e fica num ambiente Python separado (`engines/clone`) para não pesar o app: o botão "Instalar motor de clonagem" baixa ~1,5 GB (PyTorch CPU) e o 1º uso baixa o modelo (~3 GB) para `models/hf`. Depois funciona offline. Num PC de 4 núcleos, 8 s de fala levaram ~35 s (mais ~20 s para carregar o modelo na 1ª vez de cada sessão).

Segurança e privacidade da voz clonada:

- A amostra fica onde o motor roda (`data/voices/<usuário>`: no seu PC ou no seu volume da Modal), nunca sai por `/files`, e cada usuário só vê as próprias vozes.
- A confirmação (tipo, nome do dono da voz, texto declarado, data/hora, IP, impressão digital SHA-256 da amostra) fica no `meta.json` da voz e num livro de registro que só cresce (`data/voices/consentimentos.jsonl`). Apagar a voz apaga a amostra, mas não o registro.
- Todo áudio gerado (e o vídeo, quando aplicado) leva nos metadados `comment=Voz sintética gerada por IA (ClipForge)`, `synthetic_voice=true` e `ai_generated=true`; a voz clonada também recebe a marca-d'água inaudível Perth do Chatterbox.

## Instalar (uma vez)

1. Dê dois cliques em `scripts\instalar.bat`.
2. Ele instala via winget o que faltar (uv, Node.js LTS e FFmpeg), cria o ambiente Python 3.11, compila a interface e baixa os modelos de fala: Parakeet (~660 MB) e o Whisper `small` de reserva (~480 MB).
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

## Editar no próprio aparelho (celular ou PC, sem o motor)

A tela **Ferramentas → No aparelho** faz cortes virais e legendas dentro do navegador, sem depender do PC ligado:
- Escolha um vídeo da galeria, o estilo da legenda e o formato (9:16 centralizado, 9:16 com fundo desfocado ou original).
- A fala é reconhecida pelo Whisper no próprio aparelho (WebGPU quando existe; senão WebAssembly). O modelo é baixado uma vez (40 a 250 MB) e fica guardado.
- O vídeo é gerado com o codificador do próprio aparelho (WebCodecs) e fica em **Salvos neste aparelho**. **Salvar** abre o menu do celular para mandar para a galeria.
- Funciona no Chrome (Android/PC) e no Safari do iPhone com iOS 17 ou mais novo. Melhor para vídeos de até ~15 minutos; vídeo longo ou link do YouTube continuam pelo PC.

## Usar pelo celular (Wi-Fi de casa)

1. No PC, abra `scripts\iniciar-celular.bat` (em vez do `iniciar.bat`).
2. Na primeira vez o Windows pergunta se o Python pode usar a rede: marque **Redes privadas** e clique em **Permitir**.
3. No Painel do ClipForge aparece um **QR code**. Aponte a câmera do celular (no mesmo Wi-Fi) e pronto.
   Também dá para abrir `http://IP-DO-PC:8000` e digitar o código de 6 letras.

O celular envia o vídeo, escolhe as opções e baixa os cortes; o processamento acontece no PC.
Só aparelhos com o código entram (fica salvo em `data\codigo_celular.txt`; apague o arquivo para gerar outro).
O site da Vercel no celular não consegue falar com o motor do PC, então use o link do QR code.

## Versão online (tudo pelo link da Vercel)

Abra **https://clip-forge-rose.vercel.app** em qualquer aparelho. O PC não precisa estar ligado.

| Onde | O que roda |
| --- | --- |
| Vercel | A interface. Repassa `/api`, `/auth`, `/accounts` e `/files` para a nuvem (`vercel.json`) |
| Modal | O motor completo: FFmpeg, Whisper, vozes, clonagem e Remotion (`Dockerfile` e `cloud/modal_app.py`) |
| Supabase | Contas e histórico |

- **Custo:** a Modal dá US$ 30 de crédito por mês. O motor desliga depois de 5 minutos parado e liga sozinho no próximo acesso (até um minuto). Deixe o *Workspace budget* em US$ 30 para nunca ser cobrado.
- **Quem entra:** só a conta do dono (`CLIPFORGE_ADMIN_EMAILS_SHA256`) e os e-mails de `CLIPFORGE_ALLOWED_EMAILS`, em `cloud/modal_app.py`. Os outros visitantes usam o editor do navegador, sem conta.
- **Publicar:** o GitHub Actions (`.github/workflows/nuvem.yml`) publica a cada merge no `main`. Precisa dos segredos `MODAL_TOKEN_ID` e `MODAL_TOKEN_SECRET`.
- **Endereço do motor:** `https://<workspace>--clipforge.modal.run`. Se o workspace da Modal não for `moscaomemotv`, troque nos dois `vercel.json`.
- **Supabase:** adicione `https://clip-forge-rose.vercel.app/**` em *Authentication > URL Configuration > Redirect URLs*.
- **Link do YouTube:** o YouTube costuma bloquear downloads feitos por servidores. Quando isso acontecer, envie o arquivo do vídeo.
- **Outro servidor:** o mesmo `Dockerfile` roda em qualquer máquina com Docker. As variáveis obrigatórias são as de `cloud/modal_app.py`.

## Desempenho em PC com GPU AMD

- A fala é transcrita pelo **Parakeet TDT 0.6b v3** na CPU (não precisa de placa NVIDIA). O Whisper continua disponível na tela e assume sozinho quando você preenche o **Vocabulário**, quando o idioma não é europeu ou se o Parakeet falhar.
- Créditos dos modelos: [Parakeet TDT 0.6b v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), da NVIDIA (CC-BY-4.0), convertido para ONNX por [istupakov](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx); [YuNet](https://huggingface.co/opencv/face_detection_yunet), do OpenCV Zoo (MIT).
- O render de vídeo usa a GPU AMD pelo encoder **h264_amf** do FFmpeg (detectado automaticamente; cai para libx264 se não houver).
- Tudo é configurável por variáveis de ambiente, por exemplo `set CLIPFORGE_SPEECH_MODEL=medium` antes de `iniciar.bat`. Veja `backend/app/config.py`.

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
├─ models\                  modelos de fala e voz
└─ scripts\                 instalar, iniciar, dev, testar, transcrever
```

## Como cada pipeline funciona

**Cortes:** yt-dlp → WAV 16 kHz → Parakeet ou Whisper (tempo por palavra, VAD) → frases → janelas de 15–90 s pontuadas por gancho nos 3 primeiros segundos, palavras de impacto, energia do áudio, ritmo de fala e ideia completa → seleção sem sobreposição → rastreamento de rosto (YuNet no OpenCV) suavizado com mediana + zona morta + filtro exponencial → `sendcmd` move o `crop` → `ass` + `loudnorm` num único passe.

**Diretor de Edição automático (Cortes):** depois do Whisper, `core/scene_planner.py` lê o texto e a energia da fala e monta um `timeline.json` com cenas variadas (gancho 0–4 s, lista/checklist no segundo em que cada item é falado, comparação, risco animado em "não faça/esqueça", números e termos-chave com ícone/B-roll e punch-in; o resto fica limpo). O card da galeria vira só o tema (cores, fontes, fundo, legenda, sons). Intensidade Sutil / Equilibrada / Dinâmica e lista de cenas editável em cada corte. Detalhes em [docs/TIMELINE.md](docs/TIMELINE.md).

**Legendagem:** transcrição → blocos (palavras por bloco, máx. de caracteres, pausas e pontuação) → editor no navegador com preview em tempo real → `.ass` com `\kf` (karaokê), escala animada (pop) ou cor por palavra (destaque) → `ffmpeg -vf ass` com as fontes de `assets\fonts`.

**Auto-Editor:** transcrição + energia (RMS em dB com limiar automático pelo ruído de fundo) → trechos mantidos alinhados à grade de frames (nunca corta palavra) → áudio cortado em numpy com fades de 12 ms → `select` no vídeo → cor (`colorchannelmixer` + `eq` + `lut3d`) → `zoompan` com zooms planejados → `unsharp` + `vignette` → título/legendas `.ass` → cadeia de áudio + `loudnorm` medido → MP4.

## Próximos passos sugeridos

- LLM local opcional (Ollama) para reavaliar os melhores cortes e sugerir títulos.
- Trilha de fundo com ducking automático (`sidechaincompress`).
- Detector de rosto YuNet/MediaPipe no lugar do Haar para ângulos de perfil.
