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
    "PARTIAL_CLOSE",
    "REDUCE_POSITION",
    "CLOSE_POSITION",
    "DISABLE_NEW_ENTRY",
    "ENABLE_TRAILING",
    "DISABLE_TRAILING",
    "HEDGE_POSITION",
    "TIGHTEN_TRAILING",
    "HOLD_WITH_ATR_TRAILING",
    "MOVE_TO_BREAK_EVEN",
    "LOCK_PROFIT",
}

ACTION_ALIASES = {
    "TIGHTEN_TRAILING": "ADJUST_TRAILING",
    "HOLD_WITH_ATR_TRAILING": "HOLD_POSITION",
    "MOVE_TO_BREAK_EVEN": "MOVE_TO_BREAKEVEN",
    "MOVE_TO_BREAKEVEN": "MOVE_TO_BREAKEVEN",
    "REDUCE_POSITION": "PARTIAL_CLOSE",
    "PARTIAL_CLOSE": "PARTIAL_CLOSE",
    "CLOSE_POSITION": "CLOSE_POSITION",
    "HOLD_POSITION": "HOLD_POSITION",
    "DISABLE_NEW_ENTRY": "DISABLE_NEW_ENTRY",
    "LOCK_PROFIT": "LOCK_PROFIT",
}


def normalize_adjustment_action(action: str | None) -> tuple[str, str | None]:
    raw = str(action or "HOLD_POSITION").strip()
    normalized = raw.upper().replace("-", "_").replace(" ", "_")
    normalized = ACTION_ALIASES.get(normalized, normalized)
    if normalized in VALID_ADJUSTMENTS:
        return normalized, None
    warning = f"Action adjustment không hợp lệ: {raw}. SonEXEC giữ lệnh và không áp dụng tự động."
    return "HOLD_POSITION", warning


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
            action, warning = normalize_adjustment_action(item.get("action", "HOLD_POSITION"))
            item["action"] = action
            if warning:
                item["reader_warning"] = warning
            valid.append(item)
        return valid
