# Biblioteca de B-roll (imagens e vídeos pela fala)

Quando a opção **Imagens e efeitos pela fala** está ligada (Auto-Editor ou Estúdio YouTube, e sempre
no estilo **Marketing / Vendas**), o ClipForge transcreve o vídeo e, no segundo exato em que você fala
de um tema, coloca uma imagem/vídeo desta pasta, um motion e o efeito sonoro do tema.

Coloque aqui fotos (`.jpg .png .webp`) e vídeos curtos (`.mp4 .mov .webm`). O ClipForge acha o
arquivo pelo **nome da pasta** e pelo **nome do arquivo**, então use nomes descritivos:

```
assets/broll/
  dinheiro/notas-de-cem.jpg
  crescimento/grafico-vendas-subindo.mp4
  cliente/clientes-felizes-loja.jpg
  digital/celular-instagram.mp4
  problema/pessoa-estressada.jpg
  celular-app.mp4            <- também vale sem pasta, pelo nome
```

Pastas de tema reconhecidas: `dinheiro`, `crescimento`, `tempo`, `urgencia`, `problema`, `solucao`,
`cliente`, `digital`, `oferta`, `garantia`, `sucesso`, `aprender`, `negocio`, `presente`, `cta`.
Uma palavra falada que bate com o nome do arquivo (ex.: "academia" -> `academia-treino.mp4`) tem prioridade.

Sem arquivo para o tema:
- com **Buscar imagens grátis na internet** ligado, usa Openverse (fotos Creative Commons, sem chave)
  ou, se você colocar `CLIPFORGE_PEXELS_API_KEY=...` no `.env` (chave grátis em pexels.com/api), vídeos e fotos do Pexels.
  Os downloads ficam em `data/broll_cache` e são reaproveitados;
- senão, gera um **cartão animado** (ícone + palavra ou valor, ex.: `R$ 97`, `50%`, `LINK DA BIO`).

Os arquivos desta pasta não vão para o GitHub (estão no .gitignore).
