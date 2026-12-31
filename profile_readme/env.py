"""Load simple KEY=value pairs from a local .env file without overriding env."""

import os
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """Load KEY=value lines from *path* into os.environ.

    Existing environment variables take precedence. Blank lines, comments, and
    malformed lines are ignored. Optional surrounding single/double quotes are
    stripped from values.
    """
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
