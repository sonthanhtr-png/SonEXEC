from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


class RiskManager:
    def __init__(self, config: dict[str, Any], status_path: str | Path = "shared/risk_status.json") -> None:
        self.config = config
        self.status_path = Path(status_path)

    @staticmethod
    def drawdown_percent(account: dict[str, Any]) -> float:
        balance = float(account.get("balance", 0) or 0)
        equity = float(account.get("equity", 0) or 0)
        return round(((balance - equity) / balance) * 100, 2) if balance > 0 and equity < balance else 0.0

    def calculate_lot_by_risk(self, account: dict[str, Any], entry: float, sl: float | None) -> float:
        if not sl:
            return float(self.config["default_lot"])
        equity = float(account.get("equity") or account.get("balance") or 0)
        risk_money = equity * float(self.config["risk_percent"]) / 100
        distance = abs(float(entry) - float(sl))
        if distance <= 0:
            return float(self.config["default_lot"])
        raw_lot = risk_money / (distance * 100)
        return round(max(0.01, min(raw_lot, float(self.config["max_lot_per_trade"]))), 2)

    def validate_new_order(
        self,
        symbol: str,
        lot: float,
        sl: float | None,
        account: dict[str, Any],
        positions: list[dict[str, Any]],
        spread: float,
        signal: dict[str, Any] | None = None,
    ) -> tuple[bool, list[str]]:
        reasons: list[str] = []
        if self.config.get("trade_locked"):
            reasons.append("Người dùng đang khóa giao dịch.")
        if self.config.get("news_protection_enabled"):
            reasons.append("News protection đang bật, không tự vào lệnh.")
        if self.config.get("require_stop_loss") and not sl:
            reasons.append("Cài đặt yêu cầu luôn có Stop Loss.")
        if float(lot) > float(self.config["max_lot_per_trade"]):
            reasons.append("Lot vượt max lot mỗi lệnh do người dùng đặt.")
        total_lot = sum(float(p.get("volume", 0) or 0) for p in positions)
        if total_lot + float(lot) > float(self.config["max_total_lot"]):
            reasons.append("Tổng lot sau khi vào lệnh sẽ vượt giới hạn.")
        if len(positions) >= int(self.config["max_open_trades"]):
            reasons.append("Số lệnh đang mở đã đạt giới hạn max trades.")
        if float(spread) > float(self.config["max_spread_points"]):
            reasons.append("Spread hiện tại cao hơn ngưỡng cho phép.")
        if self.drawdown_percent(account) > float(self.config["max_drawdown_percent"]):
            reasons.append("Drawdown hiện tại vượt ngưỡng cho phép.")
        if signal:
            if signal.get("symbol") and signal.get("symbol") != symbol:
                reasons.append("Symbol tín hiệu không khớp với cài đặt.")
            if str(signal.get("risk_level", "")).lower() == "cao":
                reasons.append("SonFED đánh giá risk_level là Cao.")
        free_margin = float(account.get("margin_free", account.get("free_margin", 0)) or 0)
        if free_margin <= 0 and account:
            reasons.append("Free margin không đủ hoặc không đọc được.")
        return len(reasons) == 0, reasons

    def write_status(self, locked: bool, reasons: list[str]) -> None:
        self.status_path.parent.mkdir(parents=True, exist_ok=True)
        self.status_path.write_text(
            json.dumps(
                {
                    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "trade_locked": bool(locked),
                    "reasons": reasons,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
