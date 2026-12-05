FROM python:3.11-slim

LABEL org.opencontainers.image.title="LOCI Proxy"
LABEL org.opencontainers.image.description="FastAPI/uvicorn Glassbox bridge for LOCI Memory Engine"
LABEL org.opencontainers.image.source="https://github.com/arko-sanyal-loci/LOCI-MemoryEngine"
LABEL org.opencontainers.image.vendor="Billo Tech"
LABEL org.opencontainers.image.version="0.3.1"

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install deps first (layer cache)
COPY loci_proxy/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy proxy package
COPY loci_proxy/ ./loci_proxy/
COPY loci_engine/ ./loci_engine/

# Non-root user
RUN useradd -r -u 1001 -g root loci && \
    chown -R loci:root /app
USER 1001

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
ENV PORT=9443

EXPOSE 9443

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:${PORT}/health || exit 1

CMD ["sh", "-c", "uvicorn loci_proxy.proxy:app --host 0.0.0.0 --port ${PORT} --workers 2 --no-access-log"]
