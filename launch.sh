#!/usr/bin/env sh
set -eu

export RED_PARADOX_HOST="${RED_PARADOX_HOST:-0.0.0.0}"
export RED_PARADOX_PORT="${RED_PARADOX_PORT:-8765}"
export OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3.5:4b}"

exec python3 red_paradox/peer_node.py
