FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core bubblewrap ca-certificates \
    && chmod u-s,g-s /usr/bin/bwrap \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
COPY requirements-semantic-memory.txt /app/requirements-semantic-memory.txt
ARG INSTALL_LOCAL_SEMANTIC_MEMORY=0
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && useradd --create-home --uid 10001 dragonzpyder
RUN if [ "$INSTALL_LOCAL_SEMANTIC_MEMORY" = "1" ]; then pip install --no-cache-dir -r /app/requirements-semantic-memory.txt; fi
RUN python -m venv --copies /opt/dz-mcp-sdk2 \
    && /opt/dz-mcp-sdk2/bin/pip install --no-cache-dir "mcp==2.3.0" "jsonschema>=4.22,<5" "httpx>=0.27,<1" "cryptography>=44,<50" \
    && chmod -R a+rX,go-w /opt/dz-mcp-sdk2
COPY . /app
RUN chown -R dragonzpyder:dragonzpyder /app
USER dragonzpyder
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
