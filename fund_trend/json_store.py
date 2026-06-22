from __future__ import annotations

import json
import shutil
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_json(path: str | Path, default: Any) -> Any:
    json_path = Path(path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    if not json_path.exists():
        save_json(json_path, default)
        return deepcopy(default)

    try:
        with json_path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError:
        backup_path = json_path.with_name(f"{json_path.name}.bad-{datetime.now().strftime('%Y%m%d%H%M%S')}")
        shutil.move(str(json_path), str(backup_path))
        save_json(json_path, default)
        return deepcopy(default)


def save_json(path: str | Path, data: Any) -> None:
    json_path = Path(path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with json_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
