#!/usr/bin/env bash
# ==============================================================================
# startup.sh — Rented GPU Pod Entrypoint Script
#
# STATUS: UNTESTED_LOCALLY
#
# Reason: The development environment is a Windows host without a native Linux
# container or bash-driven GPU daemon environment.
#
# What remains unproven:
# 1. Automatic NVIDIA GPU device detection under rented host supervisor wrappers.
# 2. Linux environment variable injection from varying pod provider control planes.
# ==============================================================================

set -euo pipefail

echo "=== VP Remote-GPU Pod Service Starting ==="
echo "Date: $(date -u)"
echo "Host: $(hostname)"

# Verify GPU device availability if nvidia-smi exists
if command -v nvidia-smi &> /dev/null; then
    echo "NVIDIA GPU Detected:"
    nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader || true
else
    echo "WARNING: nvidia-smi not found. Running in CPU-only / simulated mode."
fi

# Ensure ephemeral scratch storage exists
export VP_POD_STORAGE="${VP_POD_STORAGE:-/tmp/vp_pod_jobs}"
mkdir -p "${VP_POD_STORAGE}"

# Launch Uvicorn server on port 8000
echo "Starting Uvicorn inference server on ${HOST:-127.0.0.1}:${PORT:-8000}..."
exec python3.12 -m uvicorn vp.remote_gpu.service:create_pod_app \
    --factory \
    --host "${HOST:-127.0.0.1}" \
    --port "${PORT:-8000}" \
    --workers 1 \
    --log-level info
