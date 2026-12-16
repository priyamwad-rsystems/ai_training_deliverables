"""Append-only tool trace and a one-page HTML view of it."""

from __future__ import annotations

import html
import json
import time
from pathlib import Path

from memory_bot.config import DATA_DIR

TRACE_PATH = DATA_DIR / "tool_trace.jsonl"
VIEW_PATH = Path(__file__).resolve().parents[2] / "tool_trace.html"


def record(
    tool: str,
    inputs: dict,
    output: object,
    latency_ms: float,
    ok: bool,
    error: str | None = None,
    attempt: int = 1,
) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    row = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tool": tool,
        "inputs": inputs,
        "output": _shrink(output),
        "latency_ms": round(latency_ms, 1),
        "ok": ok,
        "error": error,
        "attempt": attempt,
    }
    with TRACE_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def load() -> list[dict]:
    if not TRACE_PATH.is_file():
        return []
    return [json.loads(line) for line in TRACE_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_view(path: Path = VIEW_PATH) -> Path:
    rows = load()
    body = []
    for row in rows:
        status = "ok" if row["ok"] else "fail"
        body.append(
            "<tr>"
            f"<td>{html.escape(row['ts'])}</td>"
            f"<td>{html.escape(row['tool'])}</td>"
            f"<td class='{status}'>{status}</td>"
            f"<td>{row['attempt']}</td>"
            f"<td>{row['latency_ms']}</td>"
            f"<td><pre>{html.escape(json.dumps(row['inputs'], indent=2))}</pre></td>"
            f"<td><pre>{html.escape(json.dumps(row['output'], indent=2)[:1500])}</pre></td>"
            f"<td>{html.escape(row.get('error') or '')}</td>"
            "</tr>"
        )
    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Tool trace</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 16px; }}
  table {{ border-collapse: collapse; width: 100%; }}
  td, th {{ border: 1px solid #ccc; padding: 6px; vertical-align: top; font-size: 13px; }}
  pre {{ margin: 0; white-space: pre-wrap; }}
  .ok {{ color: #064; }}
  .fail {{ color: #900; }}
</style>
</head>
<body>
<h1>Tool trace</h1>
<p>{len(rows)} calls from {html.escape(str(TRACE_PATH))}.</p>
<table>
<thead><tr><th>Time</th><th>Tool</th><th>Status</th><th>Attempt</th><th>ms</th><th>Inputs</th><th>Output</th><th>Error</th></tr></thead>
<tbody>
{''.join(body)}
</tbody>
</table>
</body>
</html>
"""
    path.write_text(document, encoding="utf-8")
    return path


def _shrink(value: object) -> object:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, list) and value and hasattr(value[0], "model_dump"):
        return [item.model_dump() for item in value]
    return value
