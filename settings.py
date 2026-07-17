import json
from pathlib import Path

_SETTINGS_FILE = Path.home() / ".torrent-cli" / "settings.json"


def load() -> dict:
    if not _SETTINGS_FILE.exists():
        return {}
    try:
        return json.loads(_SETTINGS_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def save(key: str, value: str) -> None:
    data = load()
    data[key] = value
    _SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    _SETTINGS_FILE.write_text(json.dumps(data, indent=2))
