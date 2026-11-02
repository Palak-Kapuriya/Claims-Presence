#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export CLAIMS_EXTRACTOR=deterministic CLAIMS_ENABLE_LIVE_EXTRACTION=false
export POLICY_ANALYSIS_MODE=deterministic POLICY_ENABLE_LIVE_ANALYSIS=false
# Local/CI hosts must provision Python dependencies and authorized caches beforehand.
# No installation, downloads, live provider calls or implicit baseline changes.
timeout 600 .venv/bin/python -m evaluations.unified.runner "$@"
