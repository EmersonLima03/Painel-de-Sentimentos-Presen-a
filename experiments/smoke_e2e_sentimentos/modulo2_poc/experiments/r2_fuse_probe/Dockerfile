# syntax=docker/dockerfile:1
# POC ISOLADO — R2 FUSE probe (NÃO é o enrollment M2).
# Baseado em: https://developers.cloudflare.com/containers/examples/r2-fuse-mount/
# Adapter oficial documentado: tigrisfs

FROM python:3.12-slim-bookworm

USER root

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    fuse \
    bash \
    procps \
    && rm -rf /var/lib/apt/lists/*

# tigrisfs (S3-compatible / R2) — padrão da doc Cloudflare Containers
RUN ARCH=$(uname -m) && \
    if [ "$ARCH" = "x86_64" ]; then ARCH="amd64"; fi && \
    if [ "$ARCH" = "aarch64" ]; then ARCH="arm64"; fi && \
    VERSION=$(curl -s https://api.github.com/repos/tigrisdata/tigrisfs/releases/latest | grep -o '"tag_name": "[^"]*' | cut -d'"' -f4) && \
    curl -L "https://github.com/tigrisdata/tigrisfs/releases/download/${VERSION}/tigrisfs_${VERSION#v}_linux_${ARCH}.tar.gz" -o /tmp/tigrisfs.tar.gz && \
    tar -xzf /tmp/tigrisfs.tar.gz -C /usr/local/bin/ && \
    rm /tmp/tigrisfs.tar.gz && \
    chmod +x /usr/local/bin/tigrisfs

RUN pip install --no-cache-dir numpy pillow

WORKDIR /probe
COPY probe_run.py /probe/probe_run.py
COPY startup.sh /probe/startup.sh
RUN chmod +x /probe/startup.sh

# Mount point estilo M2: dados sob /m2/results via FUSE em /mnt/r2
RUN mkdir -p /mnt/r2 /m2/results

EXPOSE 8099

CMD ["/probe/startup.sh"]
