#!/usr/bin/env python3
"""Small JSON-lines SQLite tool for local MCP-style use."""
import json
import sqlite3
import sys


def handle(request):
    params = request.get("params", {})
    db_path = params.get("database", "red_paradox.db")
    method = request.get("method")
    if method == "query":
        sql = params["sql"]
        with sqlite3.connect(db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(sql).fetchall()
            return [dict(row) for row in rows]
    raise ValueError("unknown method")


def main():
    for line in sys.stdin:
        try:
            response = {"ok": True, "result": handle(json.loads(line))}
        except Exception as exc:
            response = {"ok": False, "error": str(exc)}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
