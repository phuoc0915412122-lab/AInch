"""UTF-8 preset storage with ten historical snapshots."""
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PRESETS = ROOT / "presets"
HISTORY = PRESETS / "history"


def _slug(name):
    value = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip()).strip("-_").lower()
    if not value:
        raise ValueError("Tên preset không hợp lệ")
    return value[:60]


def list_presets():
    PRESETS.mkdir(parents=True, exist_ok=True)
    return sorted(path.stem for path in PRESETS.glob("*.json"))


def load_preset(name):
    with (PRESETS / (_slug(name) + ".json")).open(encoding="utf-8") as stream:
        return json.load(stream)


def save_preset(data, name=None):
    PRESETS.mkdir(parents=True, exist_ok=True)
    HISTORY.mkdir(parents=True, exist_ok=True)
    slug = _slug(name or data.get("name", "preset"))
    path = PRESETS / (slug + ".json")
    old = None
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            old = json.load(stream)
    saved = dict(data)
    saved["name"] = slug
    if old is None:
        saved["version"] = max(1, int(saved.get("version", 1)))
    elif any(old.get(k) != saved.get(k) for k in ("model", "system", "examples", "options", "filters")):
        snapshot = dict(old)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        with (HISTORY / (slug + "-v" + str(old.get("version", 1)) + "-" + stamp + ".json")).open("w", encoding="utf-8") as stream:
            json.dump(snapshot, stream, ensure_ascii=False, indent=2)
        saved["version"] = int(old.get("version", 1)) + 1
    else:
        saved["version"] = int(old.get("version", 1))
    saved["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    with path.open("w", encoding="utf-8") as stream:
        json.dump(saved, stream, ensure_ascii=False, indent=2)
    versions = sorted(HISTORY.glob(slug + "-v*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in versions[10:]:
        stale.unlink()
    return saved


def delete_preset(name):
    (PRESETS / (_slug(name) + ".json")).unlink(missing_ok=True)
