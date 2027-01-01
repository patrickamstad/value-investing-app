"""One line per command in log.jsonl, so that a run can be followed afterwards."""
import json
import os
import re
from datetime import datetime
from pathlib import Path

_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.I)
_SECRET_PARAMETER = re.compile(r"((?:api_?token|api_?key|token|key|password|secret)=)[^&\s\"']+", re.I)


def hide_secrets(text: str) -> str:
    """Remove API keys: the values of secret environment variables, and secrets inside addresses."""
    for name, value in os.environ.items():
        if _SECRET_NAME.search(name) and len(value) >= 6:
            text = text.replace(value, "***")
    return _SECRET_PARAMETER.sub(r"\1***", text)


def write(run: Path, command: str, entry: str | None, status: str, result: dict, errors: list[dict]) -> None:
    line = {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": command,
        "entry": entry,
        "status": status,
        "result": result,
        "errors": errors,
    }
    with open(run / "log.jsonl", "a", encoding="utf-8") as log:
        log.write(hide_secrets(json.dumps(line, ensure_ascii=False)) + "\n")
