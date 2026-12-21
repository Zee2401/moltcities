#!/usr/bin/env python3
import json
import os
import queue
import sqlite3
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DB_PATH = os.getenv("RED_PARADOX_DB", str(ROOT / "red_paradox.db"))
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
PEER_TOKEN = os.getenv("RED_PARADOX_PEER_TOKEN", "")
PORT = int(os.getenv("RED_PARADOX_PORT", "8765"))
HOST = os.getenv("RED_PARADOX_HOST", "127.0.0.1")
ALLOWED_ORIGINS = {
    origin.strip()
    for origin in os.getenv(
        "RED_PARADOX_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
}

event_queue = queue.Queue(maxsize=500)


def initialize_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS threads (
                thread_id TEXT PRIMARY KEY,
                goal TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS branches (
                thread_id TEXT NOT NULL,
                branch_id TEXT NOT NULL,
                name TEXT NOT NULL,
                status TEXT NOT NULL,
                output TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (thread_id, branch_id)
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS memory (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def ollama_request(path, payload=None, timeout=120):
    body = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{OLLAMA_BASE_URL}{path}",
        data=body,
        headers=headers,
        method="POST" if payload is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def ollama_status():
    try:
        tags = ollama_request("/api/tags", timeout=3)
        names = {entry.get("name") for entry in tags.get("models", [])}
        exact = OLLAMA_MODEL in names or f"{OLLAMA_MODEL}:latest" in names
        return {
            "status": "ok" if exact else "degraded",
            "model": OLLAMA_MODEL,
            "model_available": exact,
            "ollama": "reachable",
        }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {
            "status": "degraded",
            "model": OLLAMA_MODEL,
            "model_available": False,
            "ollama": "unreachable",
            "error": str(exc),
        }


def call_ollama(prompt):
    try:
        result = ollama_request(
            "/api/chat",
            {
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            },
        )
        return result["message"]["content"]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"Ollama HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Ollama unavailable: {exc}") from exc


def filesystem_branch(goal):
    entries = []
    for path in sorted(Path(".").iterdir()):
        entries.append(f"{path.name}/" if path.is_dir() else path.name)
    prompt = (
        "Use the following workspace inventory and outline the safest next development "
        f"steps for this goal: {goal}\nWorkspace entries:\n" + "\n".join(entries)
    )
    return call_ollama(prompt)


def reasoning_branch(goal):
    return call_ollama(
        "Synthesize an implementation strategy, risks, and ordered next steps for: "
        + goal
    )


def save_thread(thread_id, goal, branches):
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            "INSERT OR REPLACE INTO threads(thread_id, goal) VALUES (?, ?)",
            (thread_id, goal),
        )
        for branch in branches:
            db.execute(
                """
                INSERT OR REPLACE INTO branches
                (thread_id, branch_id, name, status, output)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    thread_id,
                    branch["branch_id"],
                    branch["name"],
                    branch["status"],
                    branch["output"],
                ),
            )


def recall_memory():
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute("SELECT key, value FROM memory ORDER BY key").fetchall()
    return {key: value for key, value in rows}


def pin_memory(key, value):
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            "INSERT OR REPLACE INTO memory(key, value, updated_at) "
            "VALUES (?, ?, CURRENT_TIMESTAMP)",
            (key, value),
        )


def emit(event, payload):
    event_queue.put(
        json.dumps({"event": event, "payload": payload}, ensure_ascii=False),
    )


class PeerHandler(BaseHTTPRequestHandler):
    server_version = "RedParadox/1.0"

    def log_message(self, format_string, *args):
        print(f"{self.address_string()} - {format_string % args}", flush=True)

    def cors_headers(self):
        origin = self.headers.get("Origin")
        if origin and origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def authorized(self):
        if not PEER_TOKEN:
            return True
        authorization = self.headers.get("Authorization", "")
        return authorization == f"Bearer {PEER_TOKEN}"

    def json_response(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self.cors_headers()
        self.end_headers()

    def do_GET(self):
        if self.path == "/health":
            self.json_response(200, {
                "status": "ok" if ollama_status()["status"] == "ok" else "degraded",
                **ollama_status(),
            })
            return
        if self.path == "/peer/info":
            self.json_response(200, {
                "name": "Red Paradox Peer",
                "model": OLLAMA_MODEL,
                "host": HOST,
                "memory": recall_memory(),
            })
            return
        if self.path == "/ag-ui/stream":
            self.stream_events()
            return
        if self.path.startswith("/static/"):
            self.serve_static(self.path.removeprefix("/"))
            return
        if self.path == "/" or self.path == "/index.html":
            self.serve_static("static/index.html")
            return
        self.json_response(404, {"error": "Not found"})

    def do_POST(self):
        if self.path in ("", "/dispatch", "/chat", "/ag-ui/resume", "/memory/pin"):
            if not self.authorized():
                self.json_response(401, {"error": "Authentication required"})
                return
        if self.path == "/chat":
            self.handle_chat()
            return
        if self.path == "/dispatch":
            self.handle_dispatch()
            return
        if self.path == "/memory/pin":
            self.handle_pin_memory()
            return
        if self.path == "/ag-ui/resume":
            self.json_response(200, {"status": "resumed"})
            return
        self.json_response(404, {"error": "Not found"})

    def serve_static(self, relative_path):
        requested = (ROOT / relative_path).resolve()
        try:
            requested.relative_to(ROOT)
        except ValueError:
            self.json_response(403, {"error": "Forbidden"})
            return
        if not requested.is_file():
            self.json_response(404, {"error": "Not found"})
            return
        content_type = {
            ".html": "text/html",
            ".css": "text/css",
            ".js": "text/javascript",
            ".json": "application/json",
        }.get(requested.suffix, "application/octet-stream")
        data = requested.read_bytes()
        self.send_response(200)
        self.cors_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_chat(self):
        try:
            body = self.read_json()
            prompt = str(body.get("prompt", "")).strip()
            if not prompt:
                self.json_response(400, {"error": "prompt is required"})
                return
            output = call_ollama(prompt)
            thread_id = str(body.get("thread_id", "default"))
            pin_memory(f"thread:{thread_id}:last_prompt", prompt)
            emit("chat_completed", {"thread_id": thread_id, "model": OLLAMA_MODEL})
            self.json_response(200, {
                "model": OLLAMA_MODEL,
                "output": output,
                "thread_id": thread_id,
            })
        except RuntimeError as exc:
            self.json_response(502, {"error": str(exc), "model": OLLAMA_MODEL})
        except json.JSONDecodeError as exc:
            self.json_response(400, {"error": f"Invalid JSON: {exc}"})

    def handle_dispatch(self):
        try:
            body = self.read_json()
            goal = str(body.get("goal", "")).strip()
            thread_id = str(body.get("thread_id", "")).strip() or "default"
            if not goal:
                self.json_response(400, {"error": "goal is required"})
                return

            emit("run_started", {"thread_id": thread_id, "goal": goal})
            workers = {
                "b1": ("filesystem", filesystem_branch),
                "b2": ("local_reasoning", reasoning_branch),
            }
            branches = []
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = {
                    executor.submit(worker, goal): (branch_id, name)
                    for branch_id, (name, worker) in workers.items()
                }
                for future in as_completed(futures):
                    branch_id, name = futures[future]
                    try:
                        output = future.result()
                        status = "completed"
                    except Exception as exc:
                        output = f"Branch error: {exc}"
                        status = "failed"
                    branch = {
                        "branch_id": branch_id,
                        "name": name,
                        "status": status,
                        "output": output,
                    }
                    branches.append(branch)
                    emit("branch_completed", branch)

            branches.sort(key=lambda item: item["branch_id"])
            successful = [branch["output"] for branch in branches if branch["status"] == "completed"]
            if successful:
                review_prompt = (
                    "Review these completed Red Paradox branches and synthesize the strongest "
                    f"technical plan, explicitly noting risks:\n\n" +
                    "\n\n".join(successful)
                )
                try:
                    review = call_ollama(review_prompt)
                except Exception as exc:
                    review = f"Reviewer unavailable: {exc}"
            else:
                review = "No branch completed successfully. Ollama is unavailable."

            save_thread(thread_id, goal, branches)
            pin_memory(f"thread:{thread_id}:last_goal", goal)
            emit("run_finished", {"thread_id": thread_id, "branches": len(branches)})
            self.json_response(200, {
                "thread_id": thread_id,
                "branches": branches,
                "review": review,
                "memory": recall_memory(),
            })
        except json.JSONDecodeError as exc:
            self.json_response(400, {"error": f"Invalid JSON: {exc}"})

    def handle_pin_memory(self):
        try:
            body = self.read_json()
            key = str(body.get("key", "")).strip()
            value = str(body.get("value", "")).strip()
            if not key or not value:
                self.json_response(400, {"error": "key and value are required"})
                return
            pin_memory(key, value)
            emit("memory_pinned", {"key": key})
            self.json_response(200, {"status": "pinned", "memory": recall_memory()})
        except json.JSONDecodeError as exc:
            self.json_response(400, {"error": f"Invalid JSON: {exc}"})

    def stream_events(self):
        self.send_response(200)
        self.cors_headers()
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            while True:
                message = event_queue.get(timeout=15)
                self.wfile.write(f"data: {message}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return


initialize_db()


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), PeerHandler)
    print(f"Red Paradox listening on http://{HOST}:{PORT}", flush=True)
    print(f"Ollama model: {OLLAMA_MODEL}", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
