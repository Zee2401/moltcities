# Red Paradox Peer Node

Red Paradox is an Ollama-backed concurrent peer control plane that can run alongside MoltCities.

## Start

From the repository root:

```bash
./launch.sh
```

Windows:

```powershell
.\launch.ps1
```

Open `http://localhost:8765`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama API |
| `OLLAMA_MODEL` | `qwen3.5:4b` | Model used for all branches |
| `RED_PARADOX_HOST` | `127.0.0.1` | Direct Python binding |
| `RED_PARADOX_PORT` | `8765` | HTTP port |
| `RED_PARADOX_DB` | `red_paradox/red_paradox.db` | SQLite state |
| `RED_PARADOX_PEER_TOKEN` | empty | Optional bearer token |
| `RED_PARADOX_ALLOWED_ORIGINS` | localhost Vite origins | Browser CORS allowlist |

Set a peer token for any non-loopback deployment:

```bash
export RED_PARADOX_PEER_TOKEN="a-random-long-secret"
```

## API

- `GET /health` validates the Ollama connection and model availability
- `GET /peer/info` returns peer and memory metadata
- `POST /chat` runs one model prompt
- `POST /dispatch` runs filesystem and reasoning branches concurrently
- `GET /ag-ui/stream` streams execution events with Server-Sent Events
- `POST /memory/pin` stores a shared memory value

All mutating endpoints require `Authorization: Bearer <token>` when `RED_PARADOX_PEER_TOKEN` is set.
