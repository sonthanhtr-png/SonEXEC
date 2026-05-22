from __future__ import annotations

from typing import Any


class BreakevenEngine:
    def __init__(self, mt5: Any, config: dict[str, Any], journal: Any) -> None:
        self.mt5 = mt5
        self.config = config
        self.journal = journal

    def move_to_breakeven(self, ticket: int, buffer: float | None = None):
        pos = next((p for p in self.mt5.positions() if int(p["ticket"]) == int(ticket)), None)
        if not pos:
            return False, f"Không tìm thấy lệnh #{ticket}."
        buffer = float(self.config.get("breakeven_buffer", 0) if buffer is None else buffer)
        entry = float(pos.get("price_open", 0))
        if pos.get("type_name") == "BUY":
            sl = entry + buffer
        else:
            sl = entry - buffer
        result = self.mt5.modify_position(ticket, sl=sl, tp=pos.get("tp"))
        self.journal.log_event(result.message, "info" if result.ok else "error")
        return result.ok, result.message

    def auto_apply(self, symbol: str) -> list[str]:
        if not self.config.get("breakeven_enabled"):
            return []
        messages = []
        trigger = float(self.config.get("breakeven_trigger", 8))
        bid, ask = self.mt5.bid_ask(symbol)
        for pos in self.mt5.positions(symbol):
            entry = float(pos.get("price_open", 0))
            current = bid if pos.get("type_name") == "BUY" else ask
            if current is None:
                continue
            profit_distance = (current - entry) if pos.get("type_name") == "BUY" else (entry - current)
            if profit_distance >= trigger:
                ok, message = self.move_to_breakeven(int(pos["ticket"]))
                messages.append(message)
        return messages
