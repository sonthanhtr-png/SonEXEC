from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


VALID_ACTIONS = {"BUY", "SELL", "WAIT", "CLOSE_BUY", "CLOSE_SELL", "REDUCE_POSITION"}


class SignalReader:
    def __init__(self, shared_folder: str | Path) -> None:
        self.path = Path(shared_folder) / "signal.json"

    def read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"action": "WAIT", "reason": "Chưa tìm thấy file signal.json.", "allow_auto_trade": False}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"action": "WAIT", "reason": "File signal.json lỗi định dạng JSON.", "allow_auto_trade": False}
        action = str(data.get("action", "WAIT")).upper()
        if action not in VALID_ACTIONS:
            data["action"] = "WAIT"
            data["reason"] = f"Action không hợp lệ: {action}."
        else:
            data["action"] = action
        return data

    @staticmethod
    def age_seconds(signal: dict[str, Any]) -> float | None:
        time_text = signal.get("time")
        if not time_text:
            return None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
            try:
                return (datetime.now() - datetime.strptime(time_text, fmt)).total_seconds()
            except ValueError:
                continue
        return None
