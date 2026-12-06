FROM mwader/static-ffmpeg:9.1 AS ffmpeg

FROM python:3.11.18-slim-trixie AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       gcc libc6-dev libenet-dev \
    && rm -rf /var/lib/apt/lists/*

RUN pip wheel \
    --no-cache-dir \
    --wheel-dir /wheels \
    twofish==0.3.0

COPY app/victure_enet.c /tmp/victure_enet.c
RUN gcc -O2 -Wall -Wextra -fPIC -shared -o /tmp/libvicture_enet.so /tmp/victure_enet.c -lenet

FROM python:3.11.18-slim-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends libenet7 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY --from=ffmpeg /ffmpeg /usr/local/bin/ffmpeg
COPY --from=ffmpeg /ffprobe /usr/local/bin/ffprobe

COPY --from=builder /wheels /wheels

RUN pip install \
    --no-cache-dir \
    --no-index \
    --find-links=/wheels \
    twofish==0.3.0 \
    && rm -rf /wheels \
    && python -c "from twofish import Twofish"

WORKDIR /app

COPY app/ /app/
COPY --from=builder /tmp/libvicture_enet.so /app/libvicture_enet.so

RUN mkdir -p /app/private

EXPOSE 8765

CMD ["python", "-u", "victure_stream_local.py"]
