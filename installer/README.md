# Instalador do Windows

Gera um único `ClipForge-Instalador-<versão>.exe`, que instala só para o usuário atual (sem senha de administrador), com atalhos no Menu Iniciar e na área de trabalho.

## Gerar

Precisa de `uv`, Node.js, git e Inno Setup 6 (`winget install JRSoftware.InnoSetup`).

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1 -Version 0.6.0
```

O resultado fica em `installer\build\out` (mude com `-OutDir`). `-SkipStage` reaproveita o pacote já montado e troca só o app de bandeja.

## O que vai dentro

- Python 3.11 próprio com as dependências do `uv.lock`, FFmpeg/FFprobe, Node.js, a interface já compilada e o motor dos templates animados. Nada disso precisa estar instalado no PC.
- Só entram arquivos do repositório. O `.env`, a pasta `data/` e as músicas locais ficam de fora, e o `CLIPFORGE_ADMIN_EMAILS` do `.env.example` sai vazio.
- Os modelos de fala (Parakeet e o Whisper de reserva) e o Chrome dos templates animados são baixados na 1ª abertura (cerca de 1,2 GB), em segundo plano.

## Como o app funciona

`desktop\clipforge_desktop.py` fica na bandeja (perto do relógio), inicia o motor sem janela preta e abre a interface em janela própria, no navegador padrão (Chrome, Edge ou Brave). O menu do ícone tem o **Modo celular**, o link para o celular, as pastas de dados e de registros e **Sair**.

| Pasta | Conteúdo |
| --- | --- |
| `%LOCALAPPDATA%\Programs\ClipForge` | programa (trocado a cada atualização) |
| `%LOCALAPPDATA%\ClipForge` | vídeos, modelos, `.env` e registros (continuam aí depois de atualizar ou desinstalar) |

A porta é a 8000. Se ela estiver ocupada, o app usa a primeira livre de 8010 a 8019. Nesse caso o login por e-mail só funciona se `http://127.0.0.1:<porta>/auth/callback` também estiver nas Redirect URLs do Supabase.

## Avisos

- O `.exe` não é assinado: o SmartScreen mostra "O Windows protegeu o computador". É preciso clicar em **Mais informações > Executar assim mesmo**. Tirar o aviso exige um certificado de assinatura de código (pago).
- Na 1ª vez que o Modo celular é ligado, o Windows pergunta sobre o firewall: marque só **Redes privadas**.
- O FFmpeg incluído é GPL (a licença acompanha o programa em `bin\`). O Remotion é gratuito para uso individual e empresas de até 3 pessoas; acima disso exige licença (remotion.dev/license).
