#!/bin/bash
# Startup do probe R2 FUSE — padrão Cloudflare (tigrisfs + endpoint R2).
# NÃO imprime secrets.
set -euo pipefail

: "${R2_ACCOUNT_ID:?R2_ACCOUNT_ID obrigatorio}"
: "${R2_BUCKET_NAME:?R2_BUCKET_NAME obrigatorio}"
: "${AWS_ACCESS_KEY_ID:?AWS_ACCESS_KEY_ID obrigatorio}"
: "${AWS_SECRET_ACCESS_KEY:?AWS_SECRET_ACCESS_KEY obrigatorio}"

MODE="${PROBE_MODE:-serve}"
MOUNT_POINT="/mnt/r2"
RESULTS_LINK="/m2/results"

mkdir -p "$MOUNT_POINT"

R2_ENDPOINT="https://${R2_ACCOUNT_ID}.r2.cloudflarestorage.com"

echo "[probe] mounting bucket=${R2_BUCKET_NAME} endpoint_host=${R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
MOUNT_START=$(date +%s%3N)
/usr/local/bin/tigrisfs --endpoint "${R2_ENDPOINT}" -f "${R2_BUCKET_NAME}" "${MOUNT_POINT}" &
TIGRIFS_PID=$!

# Aguardar mount ficar utilizável
for i in $(seq 1 30); do
  if mountpoint -q "${MOUNT_POINT}" 2>/dev/null || [ -d "${MOUNT_POINT}" ]; then
    if touch "${MOUNT_POINT}/.probe_mount_check" 2>/dev/null; then
      rm -f "${MOUNT_POINT}/.probe_mount_check" 2>/dev/null || true
      break
    fi
  fi
  sleep 1
done
MOUNT_END=$(date +%s%3N)
echo "[probe] mount_wait_ms=$((MOUNT_END - MOUNT_START)) tigrisfs_pid=${TIGRIFS_PID}"

# Expor caminho canônico /m2/results apontando para prefixo no bucket
mkdir -p "${MOUNT_POINT}/r2_fuse_probe"
# Se /m2/results for bind/symlink para o mount
rm -rf /m2/results 2>/dev/null || true
ln -sfn "${MOUNT_POINT}" /m2/results

export PROBE_ROOT="/m2/results/r2_fuse_probe"
mkdir -p "${PROBE_ROOT}"

if [ "$MODE" = "once" ] || [ "$MODE" = "verify" ]; then
  python /probe/probe_run.py --mode "$MODE" --root "${PROBE_ROOT}"
  exit $?
fi

# Modo serve: HTTP mínimo para acionar fases do probe via Worker
python /probe/probe_run.py --mode serve --root "${PROBE_ROOT}" --port 8099
