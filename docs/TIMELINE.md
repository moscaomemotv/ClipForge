# Diretor de Edição automático: `timeline.json` e `scene_planner`

O template da galeria virou **tema visual** (Design System). Quem decide **o que** aparece e **quando** é o
Diretor de Edição (`backend/app/core/scene_planner.py`), que lê a fala (texto + tempo de cada palavra) e
devolve uma linha do tempo de cenas: o `timeline.json`. O render só executa a timeline.

```
Whisper / edge-tts ──► palavras {w,s,e} ──► scene_planner.plan() ──► timeline.json ──► render
                                   ▲                    ▲                                 │
                 energia da fala ──┘   theme.from_template(template) (cores, fontes,      ├─ Remotion: cenas (frontend/src/motion/director)
                                                       fundo, legenda, pacote de SFX)    ├─ FFmpeg: zoom (zoompan) e SFX (adelay+amix)
                                                                                          └─ ASS: legenda dinâmica do tema
```

## Arquivos

| Arquivo | O que faz |
|---|---|
| `backend/app/core/theme.py` | `from_template(template) -> theme`: paleta, fontes (sans + serifada + display), fundo (`grid-dark`, `grid-light`, `neon`, `clean`, `glass`), legenda e pacote de SFX. Um bloco `"theme"` no JSON do template sobrescreve o que foi derivado. |
| `backend/app/core/scene_planner.py` | `plan()`, `build()`, `validate()`, `apply_edits()`, `zoom_events()`, `sfx_events()`, `for_render()`, `summary()`. |
| `backend/app/modules/clips/pipeline.py` | Cortes: com `director` ligado, planeja, salva `corte_XX.timeline.json`, renderiza as cenas, zoom e SFX da timeline. |
| `backend/app/main.py` | `POST /api/director/plan` (planeja sem renderizar), `GET /api/director/options`; `director` em `/api/clips/run` e `/api/clips/render`. |
| `frontend/src/motion/director/Director.tsx` | Componentes Remotion de cada cena, vestidos com o tema. Mesmo código no preview e no render. |
| `frontend/src/components/Director.tsx` | Seletor de intensidade e lista de cenas editável (remover / trocar tipo / replanejar). |
| `backend/app/core/sfx.py` | Som novo `pen` (caneta riscando). |

## API Python (contrato estável, versão 1)

```python
from app.core import scene_planner, theme, templates

th = theme.from_template(templates.get("dark-grid-neon"))
tl = scene_planner.plan(
    words,                 # [{"w": "Primeiro,", "s": 7.82, "e": 8.30}, ...] tempos relativos ao início do vídeo
    duration,              # segundos
    "equilibrada",         # "sutil" | "equilibrada" | "dinamica"
    theme=th,              # dict de theme.from_template (None = tema padrão)
    title="",              # título do gancho (vazio = gerado pela fala)
    mode="video",          # "video" (cenas pontuais, resto limpo) | "script" (Texto para Vídeo: cobre tudo com cenas de 3-6 s)
    energy=None,           # (valores_rms, hop_s, offset_s) opcional: prefere momentos de fala mais forte
    fmt=(1080, 1920),      # (w, h) — 16:9 = (1920, 1080)
)
tl = scene_planner.apply_edits(tl, [{"id": "s3", "type": "keyword", "enabled": True, "start": 15.8, "end": 21.2}], words)
scene_planner.validate(tl)        # corrige uma timeline vinda de fora (UI, arquivo, outro módulo)
scene_planner.zoom_events(tl)     # eventos no formato de modules/clips/effects.zoom_filter
scene_planner.sfx_events(tl)      # [{"t", "sound", "vol"}] para mixar com adelay/amix
scene_planner.for_render(tl)      # versão enxuta para o Remotion (props.timeline)
scene_planner.build("compare", words, 10.0, 15.0, th)   # monta uma cena de um tipo para um trecho
```

As palavras do **edge-tts** (`WordBoundary`: `offset`/`duration` em 100 ns) viram `{"w": text, "s": offset/1e7, "e": (offset+duration)/1e7}`.

## Schema do `timeline.json`

```jsonc
{
  "version": 1,
  "source": "video",                 // "video" (cortes/auto-editor) | "script" (Texto para Vídeo)
  "duration": 35.45, "fps": 30, "format": {"w": 1080, "h": 1920},
  "intensity": "equilibrada",        // sutil | equilibrada | dinamica
  "title": "",
  "theme": {
    "id": "dark-grid-neon", "name": "Dark Grid Neon",
    "palette": {"accent": "#8B5CF6", "accent2": "#C4B5FD", "text": "#FFFFFF", "muted": "#94A3B8", "bg": "#0B0F19",
                "surface": "#111827", "good": "#34D399", "bad": "#F87171", "on_accent": "#FFFFFF"},
    "fonts": {"sans": "Montserrat Black", "display": "Montserrat Black", "serif": "Instrument Serif", "bold": true, "uppercase": true},
    "background": "grid-dark",       // grid-dark | grid-light | neon | clean | glass
    "radius": 22,
    "caption": { /* estilo de legenda do template */ },
    "sfx_pack": "neon"               // padrao | suave | impacto | neon | gamer (theme.SFX_PACKS)
  },
  "scenes": [
    {
      "id": "s1", "type": "hook", "start": 0.0, "end": 2.85,
      "text": "Você está perdendo dinheiro no Instagram",   // o que é falado no trecho
      "keyword": "DINHEIRO",
      "data": {"title": "Você está perdendo dinheiro no Instagram", "kicker": "DINHEIRO", "serif_words": 2},
      "zoom": "light",               // none | light | punch
      "focus": 0.0,                  // momento-chave (alvo do punch-in)
      "sfx": [{"t": 0.05, "sound": "riser", "vol": 0.43}],
      "enabled": true,
      "reason": "Gancho: primeiros segundos"
    },
    {"id": "s2", "type": "list", "start": 7.92, "end": 15.08, "zoom": "none",
     "data": {"style": "numbered", "heading": "", "items": [{"text": "Poste todo dia", "t": 8.32}, {"text": "Use legendas grandes", "t": 10.35}]},
     "sfx": [{"t": 8.32, "sound": "click", "vol": 0.38}]},
    {"id": "s3", "type": "compare", "start": 15.88, "end": 21.27, "zoom": "none",
     "data": {"left": {"label": "Antes", "stat": "200", "sub": "seguidores", "t": 15.88},
              "right": {"label": "Depois", "stat": "50K", "sub": "seguidores", "t": 17.8, "count_at": 19.2}, "vs": "VS"}},
    {"id": "s4", "type": "negation", "start": 22.07, "end": 25.36, "zoom": "punch",
     "data": {"lead": "Não faça", "strike": "dancinha sem estratégia", "t": 22.47}, "sfx": [{"t": 22.47, "sound": "pen", "vol": 0.42}]},
    {"id": "s5", "type": "keyword", "start": 26.97, "end": 29.12, "zoom": "punch",
     "data": {"label": "SEGREDO", "sub": "", "kind": "concept", "icon": "bolt", "topic": "solucao",
              "broll": {"query": "idea lightbulb success", "image": null}}},
    // só em source "script": trecho sem efeito vira imagem com Ken Burns
    {"id": "s6", "type": "image", "start": 2.8, "end": 5.1, "zoom": "none",
     "data": {"keyword": "CONSTÂNCIA", "topic": "", "query": "constância", "image": null, "kenburns": "in", "caption": "Existem 3 coisas que mudam"}}
  ]
}
```

Os trechos **sem cena** ficam limpos (só a legenda dinâmica). `type: "clean"` existe para a interface
marcar explicitamente um trecho como limpo. `data.image` / `data.broll.image` aceitam `/files/...`,
`http(s)://` ou `data:`; o render embute imagens locais.

## Regras do Diretor (PT-BR, locais, sem API)

| Cena | Dispara com | Visual | Zoom | SFX |
|---|---|---|---|---|
| `hook` | sempre, 0 a 4 s (encurta se uma lista começa antes) | pílula com a palavra forte + título sans/serifada no topo | leve | `whoosh` (ou o do pacote) |
| `list` | "primeiro/segundo/terceiro", "passo 1", "dica dois", "3 coisas/dicas/erros…" + itens | lista numerada (ordinais) ou checklist que marca item por item no segundo falado | — | `pop` por item |
| `compare` | "vs", "versus", "melhor/pior (do) que", "em vez de", "enquanto", "antes … depois/hoje/agora" | 2 cards (lado ruim ✕ / lado bom ✓), VS no meio, números contando | — | `swipe` + `ding`/`cash` |
| `negation` | "não faça", "nunca", "esqueça", "pare de", "chega de", "evite", "mito", "sem X" (não no Sutil) | texto com risco de caneta animado | punch | `pen` |
| `keyword` | números com unidade (R$, %, mil, seguidores, quilos…) e temas de `broll.TOPICS`; nota = prioridade + número + ênfase (! ?) + energia | ícone neon / card flutuante; no Dinâmico usa foto da pasta `assets/broll` | punch | `pop`/`ding`/`cash` |
| (resto) | — | câmera limpa, só legenda | — | — |

Seleção: candidatos por prioridade (`hook` > `list` > `compare` > `negation` > `keyword`), sem
sobreposição, com respiro entre cenas e limite de cenas por minuto. Uma cena que encosta em outra é
aparada se o momento-chave (item, lado direito, risco) continuar dentro.

| Intensidade | Respiro | Cenas/min | Nota mín. termo-chave | Zoom | SFX | B-roll |
|---|---|---|---|---|---|---|
| Sutil | 4 s | 5 | 5.0 (só números fortes) | ×0.6 (punch vira leve) | baixo | não |
| Equilibrada | 0.8 s | 10 | 3.5 | ×1.0 | médio | não |
| Dinâmica | 0.5 s | 18 | 2.0 | ×1.3 | alto | pasta local |

## Lista editável antes do render

`POST /api/director/plan` `{media_id, start, end, template, style, intensity, title, scenes?}` devolve
`{timeline, scenes}` sem renderizar. A interface mostra `scenes` (tempo, tipo, o que aparece) e manda de volta
`director: {intensity, scenes: [{id, type, enabled, start, end}]}` em `/api/clips/render`. Cena com
`enabled: false` sai (visual, zoom e som); trocar o `type` remonta o conteúdo daquele trecho pela fala.
