from __future__ import annotations

from typing import Any


class PartialCloseEngine:
    def __init__(self, mt5: Any, config: dict[str, Any], journal: Any) -> None:
        self.mt5 = mt5
        self.config = config
        self.journal = journal

    def close_percent(self, ticket: int, percent: float):
        if percent <= 0 or percent > 100:
            return False, "Tỷ lệ đóng một phần phải nằm trong khoảng 1-100%."
        result = self.mt5.close_partial(ticket, percent)
        self.journal.log_event(result.message, "info" if result.ok else "error")
        return result.ok, result.message

    def auto_apply_tp_levels(self, symbol: str) -> list[str]:
        if not self.config.get("partial_close_enabled"):
            return []
        messages = []
        bid, ask = self.mt5.bid_ask(symbol)
        levels = [
            (float(self.config.get("tp1_distance", 10)), float(self.config.get("tp1_close_percent", 30))),
            (float(self.config.get("tp2_distance", 20)), float(self.config.get("tp2_close_percent", 30))),
        ]
        for pos in self.mt5.positions(symbol):
            current = bid if pos.get("type_name") == "BUY" else ask
            if current is None:
                continue
            entry = float(pos.get("price_open", 0))
            profit_distance = (current - entry) if pos.get("type_name") == "BUY" else (entry - current)
            for distance, percent in levels:
                if profit_distance >= distance:
                    ok, message = self.close_percent(int(pos["ticket"]), percent)
                    messages.append(message)
                    break
        return messages
