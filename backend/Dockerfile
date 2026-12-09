FROM python:3.11-slim

WORKDIR /app

ENV PYTHONPATH=/app

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 flowhub \
    && useradd --system --uid 10001 --gid flowhub --home-dir /home/flowhub --create-home flowhub \
    && mkdir -p /data/renders /data/models /home/flowhub/.cache/huggingface \
    && chown -R flowhub:flowhub /app /data /home/flowhub

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=flowhub:flowhub . .

USER flowhub

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
