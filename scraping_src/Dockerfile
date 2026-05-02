FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Tokyo \
    SCRAPING_VENV_DIR=/opt/scraping/.venv \
    SCRAPING_DATA_DIR=/app/scraping_data

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        ca-certificates \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

COPY requirements.txt ./

RUN python3 -m venv "${SCRAPING_VENV_DIR}" \
    && "${SCRAPING_VENV_DIR}/bin/pip" install --upgrade pip setuptools wheel \
    && "${SCRAPING_VENV_DIR}/bin/pip" install -r requirements.txt \
    && sha256sum requirements.txt | awk '{print $1}' > "${SCRAPING_VENV_DIR}/.requirements.sha256"

ENV PATH="/opt/scraping/.venv/bin:${PATH}"

COPY . .

RUN mkdir -p "${SCRAPING_DATA_DIR}"

CMD ["bash", "run.sh"]
