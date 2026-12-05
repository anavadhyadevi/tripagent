"""Append-only JSONL trace logger with truncated, hashed message content."""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
from typing import Any

_SECRET = re.compile(r"(?i)(sk-ant-[A-Za-z0-9_-]+|sk-[A-Za-z0-9_-]{12,}|ANTHROPIC_API_KEY\s*[:=]\s*\S+)")


def _safe(value: Any) -> Any:
    if isinstance(value, str):
        return _SECRET.sub("[REDACTED]", value)
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items() if "api_key" not in str(k).casefold() and "secret" not in str(k).casefold()}
    if isinstance(value, (list, tuple)):
        return [_safe(v) for v in value]
    if hasattr(value, "model_dump"):
        return _safe(value.model_dump(mode="json"))
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


class StepLogger:
    """Write one sanitized JSON event per line to a run-specific file."""
    def __init__(self, run_id: str, log_dir: str = "logs") -> None:
        self.run_id = run_id
        self.path = Path(log_dir) / f"{run_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, step: int, role: str, *, message: str = "", tool_name: str | None = None, tool_args: dict | None = None, result: Any = None, duration_ms: int = 0, tokens_in: int = 0, tokens_out: int = 0, permission: Any = None) -> None:
        safe_message = _safe(message)
        row = {"run_id":self.run_id,"step":step,"timestamp":datetime.now(timezone.utc).isoformat(),"role":role,"message":safe_message[:500],"message_sha256":hashlib.sha256(str(safe_message).encode()).hexdigest(),"tool_name":tool_name,"tool_arguments":_safe(tool_args or {}),"result":_safe(result),"duration_ms":duration_ms,"tokens_in":tokens_in,"tokens_out":tokens_out,"permission":_safe(permission)}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    @staticmethod
    def render(path: str | Path) -> list[str]:
        """Render a JSONL file as concise step trace lines."""
        result = []
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            result.append(f"#{row['step']} {row['role']}" + (f" · {row['tool_name']}" if row.get("tool_name") else "") + (f" · {str(row.get('message',''))[:120]}" if row.get("message") else ""))
        return result
