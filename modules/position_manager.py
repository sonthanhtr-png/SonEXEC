from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


class PositionManager:
    def __init__(self, mt5: Any, shared_folder: str | Path) -> None:
        self.mt5 = mt5
        self.shared_folder = Path(shared_folder)

    def summary(self, symbol: str) -> dict[str, Any]:
        positions = self.mt5.positions(symbol)
        buy = [p for p in positions if p.get("type_name") == "BUY"]
        sell = [p for p in positions if p.get("type_name") == "SELL"]
        total_profit = sum(float(p.get("profit", 0) or 0) for p in positions)
        total_buy_lot = sum(float(p.get("volume", 0) or 0) for p in buy)
        total_sell_lot = sum(float(p.get("volume", 0) or 0) for p in sell)
        avg_buy = self._avg_entry(buy)
        avg_sell = self._avg_entry(sell)
        return {
            "positions": positions,
            "count": len(positions),
            "total_buy_lot": round(total_buy_lot, 2),
            "total_sell_lot": round(total_sell_lot, 2),
            "floating_profit": round(total_profit, 2),
            "avg_buy_entry": avg_buy,
            "avg_sell_entry": avg_sell,
        }

    @staticmethod
    def _avg_entry(positions: list[dict[str, Any]]) -> float:
        total_lot = sum(float(p.get("volume", 0) or 0) for p in positions)
        if total_lot <= 0:
            return 0.0
        weighted = sum(float(p.get("price_open", 0) or 0) * float(p.get("volume", 0) or 0) for p in positions)
        return round(weighted / total_lot, 3)

    def write_trade_status(self, symbol: str, trailing_state: dict[int, dict[str, Any]] | None = None) -> Path:
        trailing_state = trailing_state or {}
        account = self.mt5.account_info()
        positions = []
        for pos in self.mt5.positions(symbol):
            ticket = int(pos["ticket"])
            trail = trailing_state.get(ticket, {})
            positions.append(
                {
                    "ticket": ticket,
                    "symbol": pos.get("symbol"),
                    "type": pos.get("type_name"),
                    "lot": pos.get("volume"),
                    "entry": pos.get("price_open"),
                    "current_price": pos.get("price_current"),
                    "sl": pos.get("sl"),
                    "tp": pos.get("tp"),
                    "profit": pos.get("profit"),
                    "open_time": pos.get("open_time", ""),
                    "magic": pos.get("magic"),
                    "trailing_enabled": trail.get("enabled", False),
                    "trailing_mode": trail.get("mode", ""),
                    "trailing_distance": trail.get("distance", 0),
                }
            )
        data = {
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "account": {
                "balance": account.get("balance", 0),
                "equity": account.get("equity", 0),
                "drawdown_percent": account.get("drawdown_percent", 0),
                "free_margin": account.get("margin_free", account.get("free_margin", 0)),
            },
            "positions": positions,
        }
        path = self.shared_folder / "trade_status.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
