from __future__ import annotations

from typing import Any


class TrailingEngine:
    def __init__(self, mt5: Any, config: dict[str, Any], journal: Any) -> None:
        self.mt5 = mt5
        self.config = config
        self.journal = journal
        self.state: dict[int, dict[str, Any]] = {}

    def set_enabled(self, ticket: int, enabled: bool, mode: str | None = None) -> None:
        current = self.state.get(ticket, {})
        current["enabled"] = enabled
        current["mode"] = mode or current.get("mode") or self.config.get("trailing_mode", "fixed")
        current["distance"] = float(self.config.get("trailing_distance", 5))
        self.state[ticket] = current

    def set_all(self, symbol: str, enabled: bool) -> None:
        for pos in self.mt5.positions(symbol):
            self.set_enabled(int(pos["ticket"]), enabled)

    def apply_fixed(self, pos: dict[str, Any]) -> str | None:
        ticket = int(pos["ticket"])
        state = self.state.get(ticket, {})
        if not state.get("enabled", self.config.get("trailing_enabled", False)):
            return None
        bid, ask = self.mt5.bid_ask(pos["symbol"])
        current = bid if pos.get("type_name") == "BUY" else ask
        if current is None:
            return None
        entry = float(pos.get("price_open", 0))
        start = float(self.config.get("trailing_start", 10))
        distance = float(state.get("distance", self.config.get("trailing_distance", 5)))
        step = float(self.config.get("trailing_step", 1))
        old_sl = float(pos.get("sl", 0) or 0)
        if pos.get("type_name") == "BUY":
            if current - entry < start:
                return None
            new_sl = round(current - distance, 3)
            if old_sl and new_sl <= old_sl + step:
                return None
        else:
            if entry - current < start:
                return None
            new_sl = round(current + distance, 3)
            if old_sl and new_sl >= old_sl - step:
                return None
        result = self.mt5.modify_position(ticket, sl=new_sl, tp=pos.get("tp"))
        self.journal.log_event(result.message, "info" if result.ok else "error")
        return result.message

    def apply_all(self, symbol: str) -> list[str]:
        messages = []
        for pos in self.mt5.positions(symbol):
            msg = self.apply_fixed(pos)
            if msg:
                messages.append(msg)
        return messages

    def apply_sonfed_adjustment(self, adjustment: dict[str, Any]) -> str:
        ticket = int(adjustment["ticket"])
        mode = adjustment.get("new_trailing_mode") or adjustment.get("new_sl_mode") or "SonFED"
        self.set_enabled(ticket, True, mode)
        if "trailing_distance" in adjustment:
            self.state[ticket]["distance"] = float(adjustment["trailing_distance"])
        new_sl = adjustment.get("new_sl")
        if new_sl:
            pos = next((p for p in self.mt5.positions() if int(p["ticket"]) == ticket), None)
            result = self.mt5.modify_position(ticket, sl=float(new_sl), tp=pos.get("tp") if pos else None)
            old_sl = pos.get("sl") if pos else None
            self.journal.log_event(
                "SonEXEC áp dụng trailing từ SonFED.",
                "info" if result.ok else "error",
                {
                    "ticket": ticket,
                    "symbol": adjustment.get("symbol"),
                    "action": adjustment.get("action"),
                    "old_sl": old_sl,
                    "new_sl": new_sl,
                    "reason": adjustment.get("reason", ""),
                    "status": "success" if result.ok else "fail",
                },
            )
            return result.message
        return f"Đã bật trailing theo đề xuất SonFED cho lệnh #{ticket}."
