FROM node:24-bookworm-slim AS js-runtime

FROM python:3.11-slim-bookworm AS builder
ARG KARAOKE_EXTRAS=cpu,asr

RUN if [ "$KARAOKE_EXTRAS" != dev ]; then \
        apt-get update \
        && apt-get install -y --no-install-recommends build-essential git \
        && rm -rf /var/lib/apt/lists/*; \
    fi
WORKDIR /src
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"

COPY docker/constraints-cpu.txt /tmp/constraints.txt
COPY backend/README.md backend/pyproject.toml ./
COPY backend/karaoke ./karaoke
RUN if [ "$KARAOKE_EXTRAS" = dev ]; then \
        pip install --no-cache-dir '.[dev]'; \
    else \
        pip install --no-cache-dir --constraint /tmp/constraints.txt \
            --extra-index-url https://download.pytorch.org/whl/cpu ".[$KARAOKE_EXTRAS]"; \
    fi

FROM python:3.11-slim-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg fontconfig fonts-noto-core libgomp1 libstdc++6 \
    && install -d /opt/karaoke/fonts \
    && cp /usr/share/fonts/truetype/noto/NotoSans-Regular.ttf /opt/karaoke/fonts/ \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 karaoke \
    && install -d -o karaoke -g karaoke /data/jobs /data/models

COPY --from=builder /opt/venv /opt/venv
COPY --from=js-runtime /usr/local/bin/node /usr/local/bin/node
COPY LICENSE THIRD_PARTY_LICENSES.md /opt/karaoke/
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    KARAOKE_JOBS_DIR=/data/jobs \
    KARAOKE_MODELS_DIR=/data/models \
    KARAOKE_FONTS_DIR=/opt/karaoke/fonts
USER karaoke
WORKDIR /opt/karaoke
EXPOSE 8000
CMD ["karaoke", "serve"]
