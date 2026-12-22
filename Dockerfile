# ClipForge na nuvem: motor completo (API, FFmpeg, Whisper, vozes, clonagem e Remotion) em Linux, so CPU.
# Usado pela Modal (cloud/modal_app.py), mas roda em qualquer servidor com Docker:
#   docker build -t clipforge . && docker run -p 8000:8000 -v clipforge:/data --env-file nuvem.env clipforge
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy

# as bibliotecas lib* sao as que o Chrome headless do Remotion precisa
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl xz-utils unzip git ffmpeg python3 python3-pip python3-venv \
      libnss3 libdbus-1-3 libatk1.0-0t64 libatk-bridge2.0-0t64 libasound2t64 libxrandr2 libxkbcommon0 \
      libxfixes3 libxcomposite1 libxdamage1 libgbm1 libcups2t64 libpango-1.0-0 libcairo2 fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/* /usr/lib/python3*/EXTERNALLY-MANAGED \
    && pip install --no-cache-dir uv

RUN curl -fsSL https://nodejs.org/dist/v22.24.0/node-v22.24.0-linux-x64.tar.xz | tar -xJ -C /usr/local --strip-components=1

# Chrome headless fixo (o mesmo que o Remotion usa), para nao baixar nada na hora do render
RUN curl -fsSL -o /tmp/chrome.zip https://storage.googleapis.com/chrome-for-testing-public/158.0.8127.2/linux64/chrome-headless-shell-linux64.zip \
    && unzip -q /tmp/chrome.zip -d /opt && rm /tmp/chrome.zip
ENV CLIPFORGE_CHROME=/opt/chrome-headless-shell-linux64/chrome-headless-shell

WORKDIR /app

# clonagem de voz: PyTorch so de CPU (o do PyPI no Linux traz ~5 GB de CUDA que aqui nao servem)
COPY engines /app/engines
ARG WITH_CLONE=1
RUN if [ "$WITH_CLONE" = "1" ]; then \
      uv venv --python 3.12 engines/clone/.venv \
      && uv pip install --no-cache --python engines/clone/.venv/bin/python --torch-backend cpu "chatterbox-tts==0.1.7" "setuptools<81" ; fi

COPY backend/pyproject.toml backend/uv.lock /app/backend/
RUN cd backend && uv sync --frozen --no-dev --no-cache --python 3.12

COPY frontend/package.json frontend/package-lock.json /app/frontend/
RUN cd frontend && npm ci --no-audit --no-fund

# modelos que o app usa sempre: ficam na imagem, nao baixam a cada vez que a nuvem liga
ENV CLIPFORGE_MODELS_DIR=/app/models HF_HUB_DISABLE_XET=1
COPY backend/app /app/backend/app
RUN cd backend && CLIPFORGE_DATA_DIR=/tmp/build .venv/bin/python -c "\
from app.core.transcribe import load_model; load_model('small'); \
from app.modules.voice.engines import PIPER_VOICES, piper_download; [piper_download(v) for v in PIPER_VOICES]" \
    && rm -rf /tmp/build
RUN if [ "$WITH_CLONE" = "1" ]; then \
      printf '{"op":"load"}\n{"op":"quit"}\n' | HF_HOME=/app/models/hf engines/clone/.venv/bin/python -u engines/clone/clone_worker.py | tee /tmp/clone.log \
      && grep -q '"ok": true' /tmp/clone.log && [ "$(grep -c '"ok": false' /tmp/clone.log)" = "0" ] ; fi

COPY assets /app/assets
COPY templates /app/templates
COPY frontend /app/frontend
# horario fixo: o cache do Remotion depende dele, entao o bundle montado aqui vale em todo render
RUN cd frontend && node scripts/copy-fonts.mjs && find src/motion -exec touch -d @1700000000 {} + && node scripts/render-motion.mjs --prepare

# o site em si fica na Vercel; aqui so a API
ENV CLIPFORGE_CLOUD=1 CLIPFORGE_DATA_DIR=/data CLIPFORGE_HOST=0.0.0.0 CLIPFORGE_PORT=8000 CLIPFORGE_LLM=off \
    CLIPFORGE_VIDEO_ENCODER=libx264
WORKDIR /app/backend
EXPOSE 8000
CMD [".venv/bin/python", "-m", "app.main"]
