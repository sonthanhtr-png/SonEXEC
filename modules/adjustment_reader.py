from __future__ import annotations

import json
from pathlib import Path
from typing import Any


VALID_ADJUSTMENTS = {
    "HOLD_POSITION",
    "ADJUST_SL",
    "ADJUST_TP",
    "ADJUST_TRAILING",
    "MOVE_TO_BREAKEVEN",
    "REDUCE_POSITION",
    "CLOSE_POSITION",
    "DISABLE_NEW_ENTRY",
    "ENABLE_TRAILING",
    "DISABLE_TRAILING",
    "HEDGE_POSITION",
}


class AdjustmentReader:
    def __init__(self, shared_folder: str | Path) -> None:
        self.path = Path(shared_folder) / "trade_adjustment.json"

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        adjustments = data.get("adjustments", [])
        valid = []
        for item in adjustments if isinstance(adjustments, list) else []:
            action = str(item.get("action", "HOLD_POSITION")).upper()
            if action in VALID_ADJUSTMENTS:
                item["action"] = action
                valid.append(item)
        return valid
