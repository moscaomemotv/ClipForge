"""Motor do ClipForge na Modal (nuvem com US$ 30 de credito gratis por mes).

Publicado pelo GitHub Actions (.github/workflows/nuvem.yml) a cada merge no main. O site da Vercel
repassa /api, /auth, /accounts e /files para ca (vercel.json), entao quem usa so ve o link da Vercel.

- Liga sozinho no primeiro acesso e desliga depois de 5 min parado: parado nao gasta credito.
- Um container so (SQLite + fila), com ate 8 nucleos. A Modal cobra o que for usado de fato.
- Videos, legendas, contas e banco ficam no volume "clipforge-data".
"""
import os
import subprocess
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
CORES = 8

app = modal.App("clipforge")
volume = modal.Volume.from_name("clipforge-data", create_if_missing=True)

# dentro do container o Dockerfile nao existe mais; so quem publica precisa dele
image = (modal.Image.from_dockerfile(ROOT / "Dockerfile", context_dir=ROOT)
         if modal.is_local() else modal.Image.debian_slim())

ENV = {
    "CLIPFORGE_PUBLIC_URL": "https://clip-forge-rose.vercel.app",
    "CLIPFORGE_SUPABASE_URL": "https://bttoirfzknegonvzxxtg.supabase.co",
    # chave publishable: publica por design (quem protege os dados e o RLS)
    "CLIPFORGE_SUPABASE_ANON_KEY": "sb_publishable_IdRCTjUKER5YYltyOYQH7A_n_OPqnb9",
    # SHA-256 do e-mail do dono: so essa conta entra e gasta o credito
    "CLIPFORGE_ADMIN_EMAILS_SHA256": "1e6d6619caba4b7946ac7e6b84a80209969f9d37e4aa1dee1a608b042d831afe",
    "CLIPFORGE_CPUS": str(CORES),
}


@app.function(
    image=image,
    volumes={"/data": volume},
    env=ENV,
    cpu=(1.0, float(CORES)),
    memory=(2048, 14336),
    timeout=24 * 3600,
    scaledown_window=300,
    max_containers=1,
)
@modal.concurrent(max_inputs=200)
@modal.web_server(8000, startup_timeout=180, label="clipforge")
def motor():
    # a fila chama este endereco enquanto trabalha, para a Modal nao desligar no meio de um render
    env = {**os.environ, "CLIPFORGE_SELF_URL": motor.get_web_url() or ""}
    subprocess.Popen(["/app/backend/.venv/bin/python", "-m", "app.main"], cwd="/app/backend", env=env)
