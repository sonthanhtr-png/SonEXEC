from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "shared_folder": r"C:\SonFED\shared",
    "symbol": "XAUUSD",
    "magic_number": 260522,
    "trade_mode": "Chỉ cảnh báo",
    "adjustment_mode": "Hỏi xác nhận",
    "lot_mode": "Lot thủ công",
    "default_lot": 0.01,
    "risk_percent": 1.0,
    "max_lot_per_trade": 0.1,
    "max_total_lot": 0.3,
    "max_open_trades": 3,
    "max_drawdown_percent": 10.0,
    "max_daily_drawdown_percent": 5.0,
    "max_spread_points": 500,
    "confidence_threshold": 70,
    "signal_max_age_seconds": 60,
    "min_seconds_between_orders": 30,
    "require_stop_loss": True,
    "news_protection_enabled": False,
    "trade_locked": False,
    "trailing_enabled": False,
    "trailing_mode": "fixed",
    "trailing_start": 10.0,
    "trailing_distance": 5.0,
    "trailing_step": 1.0,
    "atr_multiplier": 1.5,
    "breakeven_enabled": True,
    "breakeven_trigger": 8.0,
    "breakeven_buffer": 1.0,
    "partial_close_enabled": True,
    "position_management_enabled": False,
    "position_management_interval_seconds": 10,
    "allow_position_management": False,
    "tp1_distance": 10.0,
    "tp1_close_percent": 30,
    "tp2_distance": 20.0,
    "tp2_close_percent": 30,
    "hedge_enabled": False,
    "telegram_enabled": False,
    "auto_start_windows": False,
    "run_in_background": False,
}


class ConfigManager:
    def __init__(self, path: str | Path = "config.json") -> None:
        self.path = Path(path)

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            self.save(DEFAULT_CONFIG)
            return DEFAULT_CONFIG.copy()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        config = DEFAULT_CONFIG.copy()
        config.update(data)
        return config

    def save(self, config: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def ensure_shared_files(shared_folder: str | Path) -> None:
        folder = Path(shared_folder)
        folder.mkdir(parents=True, exist_ok=True)
        defaults: dict[str, Any] = {
            "signal.json": {
                "time": "",
                "symbol": "XAUUSD",
                "action": "WAIT",
                "confidence": 0,
                "allow_auto_trade": False,
                "reason": "Chưa có tín hiệu từ SonFED.",
            },
            "trade_status.json": {"updated_at": "", "account": {}, "positions": []},
            "trade_adjustment.json": {"adjustments": []},
            "risk_status.json": {"updated_at": "", "trade_locked": False, "reasons": []},
            "bot_log.json": [],
        }
        for filename, content in defaults.items():
            path = folder / filename
            if not path.exists():
                path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
