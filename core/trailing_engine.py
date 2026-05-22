from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class TrailingDecision:
    mode: str
    new_sl: float | None
    reason: str
    atr_multiplier: float | None = None
    partial_close_percent: int = 0
    move_to_break_even: bool = False


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def calculate_fixed_trailing(position: dict[str, Any], current_price: float, distance_points: float) -> float:
    side = str(position.get("type_name", position.get("type", ""))).upper()
    return round(current_price - distance_points, 3) if side == "BUY" else round(current_price + distance_points, 3)


def calculate_atr_trailing(position: dict[str, Any], current_price: float, atr: float, multiplier: float = 1.5) -> float:
    side = str(position.get("type_name", position.get("type", ""))).upper()
    distance = max(float(atr) * float(multiplier), 0)
    return round(current_price - distance, 3) if side == "BUY" else round(current_price + distance, 3)


def calculate_ema_trailing(position: dict[str, Any], ema20: float, buffer_points: float = 0.0) -> float:
    side = str(position.get("type_name", position.get("type", ""))).upper()
    return round(float(ema20) - buffer_points, 3) if side == "BUY" else round(float(ema20) + buffer_points, 3)


def calculate_structure_trailing(position: dict[str, Any], swing_high: float | None, swing_low: float | None, buffer_points: float = 0.0) -> float | None:
    side = str(position.get("type_name", position.get("type", ""))).upper()
    if side == "BUY" and swing_low is not None:
        return round(float(swing_low) - buffer_points, 3)
    if side == "SELL" and swing_high is not None:
        return round(float(swing_high) + buffer_points, 3)
    return None


def calculate_break_even(position: dict[str, Any], buffer_points: float = 0.0) -> float:
    side = str(position.get("type_name", position.get("type", ""))).upper()
    entry = _num(position.get("price_open", position.get("entry")))
    return round(entry + buffer_points, 3) if side == "BUY" else round(entry - buffer_points, 3)


def select_ai_adaptive_trailing(context: dict[str, Any]) -> dict[str, Any]:
    volatility_score = int(context.get("volatility_score", 0) or 0)
    regime = str(context.get("market_regime", ""))
    trend_valid = bool(context.get("trend_still_valid", False))
    if volatility_score >= 75:
        return {"mode": "atr", "atr_multiplier": 1.2, "partial_close_percent": 30, "reason": "Volatility cao, trailing chặt để bảo toàn vốn."}
    if trend_valid or "Strong Trend" in regime:
        return {"mode": "atr", "atr_multiplier": 2.0, "partial_close_percent": 0, "reason": "Trend lớn còn hiệu lực, trailing rộng để giữ vị thế."}
    return {"mode": "atr", "atr_multiplier": 1.5, "partial_close_percent": 0, "reason": "Điều kiện trung tính, dùng ATR trailing tiêu chuẩn."}


def build_trailing_decision(position: dict[str, Any], market: dict[str, Any], mode: str = "atr") -> TrailingDecision:
    current_price = _num(market.get("current_price"))
    atr = _num(market.get("atr"), 0.0)
    if mode == "fixed":
        distance = _num(market.get("distance_points"), 5.0)
        return TrailingDecision("fixed", calculate_fixed_trailing(position, current_price, distance), "Trailing cố định theo points.")
    if mode == "ema":
        return TrailingDecision("ema", calculate_ema_trailing(position, _num(market.get("ema20")), _num(market.get("buffer_points"))), "SL bám EMA20.")
    if mode == "structure":
        sl = calculate_structure_trailing(position, market.get("swing_high"), market.get("swing_low"), _num(market.get("buffer_points")))
        return TrailingDecision("structure", sl, "SL bám swing high/swing low gần nhất.")
    if mode == "break_even":
        return TrailingDecision("break_even", calculate_break_even(position, _num(market.get("buffer_points"))), "Dời SL về hòa vốn.", move_to_break_even=True)
    if mode == "ai_adaptive":
        adaptive = select_ai_adaptive_trailing(market)
        sl = calculate_atr_trailing(position, current_price, atr, adaptive["atr_multiplier"])
        return TrailingDecision("ai_adaptive", sl, adaptive["reason"], adaptive["atr_multiplier"], adaptive["partial_close_percent"])
    multiplier = _num(market.get("atr_multiplier"), 1.5)
    return TrailingDecision("atr", calculate_atr_trailing(position, current_price, atr, multiplier), "ATR trailing thích nghi theo volatility.", multiplier)
