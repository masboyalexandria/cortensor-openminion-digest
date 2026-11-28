#!/usr/bin/env bash
# Write the OpenMinion config for this project, pointing at local Ollama.
# Requires: ollama installed and `ollama pull llama3.2:1b` done.
# Safe to re-run: it rewrites .openminion/agents.json each time.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="${HERE}/.openminion/agents.json"
MODEL="${MODEL:-qwen2.5:1.5b}"

if ! command -v ollama >/dev/null 2>&1; then
  # Persistent install location (survives VM restarts; /usr/local does not).
  if [ -x "$HOME/.local/ollama/bin/ollama" ]; then
    export PATH="$HOME/.local/bin:$HOME/.local/ollama/bin:$PATH"
  else
    echo "ollama not found. Install it first: https://ollama.com" >&2
    exit 1
  fi
fi

mkdir -p "$(dirname "${CONFIG}")"
"${HERE}/.venv/bin/openminion" --config "${CONFIG}" setup \
  --provider ollama \
  --model "${MODEL}" \
  --no-chat

# Local CPU inference is slow: the default 60s provider timeout cancels
# long decide-phase requests. Raise it for the ollama provider.
"${HERE}/.venv/bin/python" - "${CONFIG}" <<'PYEOF'
import json, sys
path = sys.argv[1]
with open(path) as fh:
    cfg = json.load(fh)
cfg.setdefault("providers", {}).setdefault("ollama", {})["timeout_seconds"] = 600
# Keep the SDK default sampling (0.2): temperature 0 made the small model
# loop greedily on long generations.
cfg["providers"]["ollama"]["temperature"] = 0.2
with open(path, "w") as fh:
    json.dump(cfg, fh, indent=2)
print(f"Patched {path}: providers.ollama.timeout_seconds=600, temperature=0.2")
PYEOF

echo "Wrote ${CONFIG} (model: ${MODEL})"
echo "Check the model is available: ollama list"
