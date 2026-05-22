from __future__ import annotations

from datetime import datetime
from typing import Any

from modules.mt5_connector import MT5Connector, MT5Result
from modules.risk_manager import RiskManager
from modules.signal_reader import SignalReader
from modules.telegram_engine import TelegramEngine


class ExecutionEngine:
    def __init__(self, mt5: MT5Connector, risk: RiskManager, journal: Any, telegram: TelegramEngine, config: dict[str, Any]) -> None:
        self.mt5 = mt5
        self.risk = risk
        self.journal = journal
        self.telegram = telegram
        self.config = config
        self.last_order_time: datetime | None = None

    def _anti_spam_ok(self) -> tuple[bool, str]:
        if not self.last_order_time:
            return True, ""
        elapsed = (datetime.now() - self.last_order_time).total_seconds()
        wait = int(self.config.get("min_seconds_between_orders", 30))
        if elapsed < wait:
            return False, f"Chống spam lệnh: cần chờ thêm {int(wait - elapsed)} giây."
        return True, ""

    def _policy_position_ok(self, symbol: str, action: str, lot: float, policy: dict[str, Any]) -> tuple[bool, str]:
        if action not in {"BUY", "SELL"}:
            return True, ""
        positions = [p for p in self.mt5.positions(symbol) if p.get("type_name") == action]
        count = len(positions)
        current_volume = sum(float(p.get("volume", 0) or 0) for p in positions)
        if action == "BUY":
            max_orders = int(policy.get("max_buy_orders", self.config.get("max_open_trades", 3)) or 0)
            max_volume = float(policy.get("max_buy_volume", self.config.get("max_total_lot", 0.3)) or 0)
        else:
            max_orders = int(policy.get("max_sell_orders", self.config.get("max_open_trades", 3)) or 0)
            max_volume = float(policy.get("max_sell_volume", self.config.get("max_total_lot", 0.3)) or 0)
        if max_orders >= 0 and count >= max_orders:
            return False, f"Không mở thêm {action}: đã đạt số lệnh tối đa theo policy SonFED ({max_orders})."
        if max_volume > 0 and current_volume + lot > max_volume + 1e-9:
            return False, f"Không mở thêm {action}: tổng khối lượng sẽ vượt policy SonFED ({max_volume} lot)."
        return True, ""

    def open_manual_order(self, symbol: str, order_type: str, lot: float, sl: float | None, tp: float | None, comment: str, magic: int) -> MT5Result:
        lot = min(float(lot), float(self.config["max_lot_per_trade"]))
        account = self.mt5.account_info()
        positions = self.mt5.positions(symbol)
        spread = self.mt5.spread_points(symbol)
        ok, reasons = self.risk.validate_new_order(symbol, lot, sl, account, positions, spread)
        if not ok:
            message = "Không mở lệnh thủ công vì: " + "; ".join(reasons)
            self.journal.log_event(message, "warning")
            return MT5Result(False, message)
        anti_ok, anti_reason = self._anti_spam_ok()
        if not anti_ok:
            self.journal.log_event(anti_reason, "warning")
            return MT5Result(False, anti_reason)
        result = self.mt5.order_send(symbol, order_type, lot, sl, tp, comment, magic)
        self.journal.log_event(result.message, "info" if result.ok else "error", result.data if isinstance(result.data, dict) else None)
        if result.ok:
            self.last_order_time = datetime.now()
            self.telegram.send(f"SonEXEC Update\n\n{result.message}")
        return result

    def process_signal(self, signal: dict[str, Any]) -> MT5Result:
        action = signal.get("action", "WAIT")
        if action == "WAIT":
            message = "Bỏ qua tín hiệu WAIT từ SonFED."
            self.journal.log_event(message)
            return MT5Result(False, message)
        if self.config.get("trade_mode") != "Tự động hoàn toàn":
            message = "Không tự vào lệnh vì chế độ giao dịch chưa phải Tự động hoàn toàn."
            self.journal.log_event(message)
            return MT5Result(False, message)
        if not signal.get("allow_auto_trade", False):
            message = "Không tự vào lệnh vì SonFED đặt allow_auto_trade = false."
            self.journal.log_event(message)
            return MT5Result(False, message)
        confidence = float(signal.get("confidence", 0) or 0)
        if confidence < float(self.config["confidence_threshold"]):
            message = "Không tự vào lệnh vì confidence thấp hơn ngưỡng người dùng đặt."
            self.journal.log_event(message)
            return MT5Result(False, message)
        age = SignalReader.age_seconds(signal)
        if age is None or age > float(self.config["signal_max_age_seconds"]):
            message = "Không tự vào lệnh vì tín hiệu quá cũ hoặc thiếu thời gian."
            self.journal.log_event(message)
            return MT5Result(False, message)
        symbol = self.config["symbol"]
        policy = signal.get("policy", {}) if isinstance(signal.get("policy"), dict) else {}
        if action in {"BUY", "SELL"}:
            bid, ask = self.mt5.bid_ask(symbol)
            entry = ask if action == "BUY" else bid
            sl = signal.get("stop_loss")
            lot = float(signal.get("lot") or policy.get("default_lot") or self.config["default_lot"])
            if self.config.get("lot_mode") == "Lot theo % rủi ro" and entry:
                lot = self.risk.calculate_lot_by_risk(self.mt5.account_info(), float(entry), sl)
            if self.config.get("lot_mode") == "Lot theo SonFED":
                lot = min(lot, float(self.config["max_lot_per_trade"]))
            policy_ok, policy_reason = self._policy_position_ok(symbol, action, lot, policy)
            if not policy_ok:
                self.journal.log_event(policy_reason, "warning")
                return MT5Result(False, policy_reason)
            return self.open_manual_order(symbol, action, lot, sl, signal.get("take_profit"), "SonFED auto", int(self.config["magic_number"]))
        if action == "CLOSE_BUY":
            return self.close_by_type("BUY", symbol)
        if action == "CLOSE_SELL":
            return self.close_by_type("SELL", symbol)
        return MT5Result(False, f"Action {action} chưa được tự động thực thi.")

    def close_by_type(self, order_type: str, symbol: str) -> MT5Result:
        positions = [p for p in self.mt5.positions(symbol) if p.get("type_name") == order_type]
        if not positions:
            return MT5Result(False, f"Không có lệnh {order_type} để đóng.")
        messages = []
        ok_all = True
        for pos in positions:
            result = self.mt5.close_position(int(pos["ticket"]))
            messages.append(result.message)
            ok_all = ok_all and result.ok
            self.journal.log_event(result.message, "info" if result.ok else "error")
        return MT5Result(ok_all, "\n".join(messages))

    def close_all(self, symbol: str | None = None) -> MT5Result:
        positions = self.mt5.positions(symbol)
        if not positions:
            return MT5Result(False, "Không có lệnh đang mở.")
        messages = []
        ok_all = True
        for pos in positions:
            result = self.mt5.close_position(int(pos["ticket"]))
            messages.append(result.message)
            ok_all = ok_all and result.ok
            self.journal.log_event(result.message, "info" if result.ok else "error")
        return MT5Result(ok_all, "\n".join(messages))
