#!/usr/bin/env bash
# Write the OpenMinion config for this project, pointing at local Ollama.
# Requires: ollama installed and `ollama pull llama3.2:1b` done.
# Safe to re-run: it rewrites .openminion/agents.json each time.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="${HERE}/.openminion/agents.json"
MODEL="${MODEL:-llama3.2:1b}"

if ! command -v ollama >/dev/null 2>&1; then
  echo "ollama not found. Install it first: https://ollama.com" >&2
  exit 1
fi

mkdir -p "$(dirname "${CONFIG}")"
"${HERE}/.venv/bin/openminion" --config "${CONFIG}" setup \
  --provider ollama \
  --model "${MODEL}" \
  --no-chat

echo "Wrote ${CONFIG} (model: ${MODEL})"
echo "Check the model is available: ollama list"
