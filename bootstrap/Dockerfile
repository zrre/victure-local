FROM python:3.11.18-slim-trixie AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir twofish==0.3.0

FROM python:3.11.18-slim-trixie

COPY --from=builder /opt/venv /opt/venv

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY --from=bridge_source --chmod=644 victure_crypto.py victure_rpc.py ./

COPY --chmod=644 victure_getsrv.py victure_global.py health.py start.sh ./

RUN mkdir -p /app/private \
    && chmod 755 /app/start.sh

CMD ["/bin/bash", "/app/start.sh"]
