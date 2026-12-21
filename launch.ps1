$env:RED_PARADOX_HOST = "0.0.0.0"
$env:RED_PARADOX_PORT = "8765"
if (-not $env:OLLAMA_MODEL) { $env:OLLAMA_MODEL = "qwen3.5:4b" }
python .\red_paradox\peer_node.py
