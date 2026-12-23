import json
from pathlib import Path

FILE = Path.home() / ".config" / "benchcraft" / "settings.json"


def load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def save(values):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(values))
