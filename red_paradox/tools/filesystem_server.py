#!/usr/bin/env python3
"""Small JSON-lines filesystem tool for local MCP-style use."""
import json
import sys
from pathlib import Path


def handle(request):
    method = request.get("method")
    params = request.get("params", {})
    if method == "list_files":
        path = Path(params.get("path", ".")).resolve()
        if not path.is_dir():
            raise ValueError("path is not a directory")
        return [{"path": str(p), "is_dir": p.is_dir()} for p in sorted(path.iterdir())]
    if method == "read_file":
        path = Path(params["path"]).resolve()
        return {"content": path.read_text(encoding="utf-8")}
    raise ValueError("unknown method")


def main():
    for line in sys.stdin:
        try:
            result = handle(json.loads(line))
            response = {"ok": True, "result": result}
        except Exception as exc:
            response = {"ok": False, "error": str(exc)}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
