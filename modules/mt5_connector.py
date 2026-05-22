from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

try:
    import MetaTrader5 as mt5
except ImportError:  # pragma: no cover
    mt5 = None


@dataclass
class MT5Result:
    ok: bool
    message: str
    data: Any = None


class MT5Connector:
    def __init__(self) -> None:
        self.connected = False

    def initialize(self) -> MT5Result:
        if mt5 is None:
            return MT5Result(False, "Chưa cài thư viện MetaTrader5. Vui lòng chạy pip install -r requirements.txt.")
        if not mt5.initialize():
            self.connected = False
            return MT5Result(False, "Chưa kết nối được MT5. Vui lòng mở MT5 và đăng nhập tài khoản.")
        self.connected = True
        return MT5Result(True, "Đã kết nối MT5.")

    def shutdown(self) -> None:
        if mt5 is not None:
            mt5.shutdown()
        self.connected = False

    def last_error_message(self) -> str:
        if mt5 is None:
            return "Không có thư viện MetaTrader5."
        code, message = mt5.last_error()
        return f"Lỗi MT5 {code}: {message}"

    def account_info(self) -> dict[str, Any]:
        if not self.connected:
            self.initialize()
        if mt5 is None:
            return {}
        info = mt5.account_info()
        if info is None:
            return {}
        data = info._asdict()
        balance = float(data.get("balance", 0) or 0)
        equity = float(data.get("equity", 0) or 0)
        data["drawdown_percent"] = round(((balance - equity) / balance) * 100, 2) if balance > 0 and equity < balance else 0.0
        return data

    def symbol_info(self, symbol: str) -> dict[str, Any]:
        if mt5 is None:
            return {}
        info = mt5.symbol_info(symbol)
        return info._asdict() if info else {}

    def tick(self, symbol: str) -> dict[str, Any]:
        if not self.connected:
            self.initialize()
        if mt5 is None:
            return {}
        if not mt5.symbol_select(symbol, True):
            return {}
        tick = mt5.symbol_info_tick(symbol)
        return tick._asdict() if tick else {}

    def bid_ask(self, symbol: str) -> tuple[float | None, float | None]:
        tick = self.tick(symbol)
        return tick.get("bid"), tick.get("ask")

    def spread_points(self, symbol: str) -> float:
        info = self.symbol_info(symbol)
        tick = self.tick(symbol)
        point = float(info.get("point", 0) or 0)
        if point <= 0 or not tick:
            return 0.0
        return round((float(tick.get("ask", 0)) - float(tick.get("bid", 0))) / point, 1)

    def positions(self, symbol: str | None = None) -> list[dict[str, Any]]:
        if not self.connected:
            self.initialize()
        if mt5 is None:
            return []
        raw = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
        if raw is None:
            return []
        positions = []
        for pos in raw:
            item = pos._asdict()
            item["type_name"] = "BUY" if item.get("type") == mt5.POSITION_TYPE_BUY else "SELL"
            timestamp = item.get("time")
            item["open_time"] = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S") if timestamp else ""
            positions.append(item)
        return positions

    def order_send(self, symbol: str, order_type: str, lot: float, sl: float | None, tp: float | None, comment: str, magic: int) -> MT5Result:
        if not self.connected:
            init = self.initialize()
            if not init.ok:
                return init
        if mt5 is None:
            return MT5Result(False, "Không thể gửi lệnh vì thiếu thư viện MetaTrader5.")
        tick = self.tick(symbol)
        if not tick:
            return MT5Result(False, f"Không lấy được giá {symbol}.")
        order_type = order_type.upper()
        price = tick["ask"] if order_type == "BUY" else tick["bid"]
        mt5_type = mt5.ORDER_TYPE_BUY if order_type == "BUY" else mt5.ORDER_TYPE_SELL
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": float(lot),
            "type": mt5_type,
            "price": price,
            "sl": float(sl or 0),
            "tp": float(tp or 0),
            "deviation": 30,
            "magic": int(magic),
            "comment": comment[:31],
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None:
            return MT5Result(False, f"Gửi lệnh thất bại. {self.last_error_message()}")
        data = result._asdict()
        if data.get("retcode") != mt5.TRADE_RETCODE_DONE:
            return MT5Result(False, f"MT5 từ chối lệnh: {data.get('comment', '')} ({data.get('retcode')}).", data)
        return MT5Result(True, f"Đã mở lệnh {order_type} {symbol} lot {lot}.", data)

    def close_position(self, ticket: int, volume: float | None = None) -> MT5Result:
        pos = next((p for p in self.positions() if int(p["ticket"]) == int(ticket)), None)
        if not pos:
            return MT5Result(False, f"Không tìm thấy lệnh #{ticket}.")
        symbol = pos["symbol"]
        tick = self.tick(symbol)
        if not tick or mt5 is None:
            return MT5Result(False, "Không lấy được giá để đóng lệnh.")
        is_buy = pos["type_name"] == "BUY"
        close_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
        price = tick["bid"] if is_buy else tick["ask"]
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "position": int(ticket),
            "symbol": symbol,
            "volume": float(volume or pos["volume"]),
            "type": close_type,
            "price": price,
            "deviation": 30,
            "magic": int(pos.get("magic", 0)),
            "comment": "SonEXEC close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None:
            return MT5Result(False, f"Đóng lệnh thất bại. {self.last_error_message()}")
        data = result._asdict()
        if data.get("retcode") != mt5.TRADE_RETCODE_DONE:
            return MT5Result(False, f"MT5 từ chối đóng lệnh: {data.get('comment', '')} ({data.get('retcode')}).", data)
        return MT5Result(True, f"Đã đóng lệnh #{ticket}.", data)

    def modify_position(self, ticket: int, sl: float | None = None, tp: float | None = None) -> MT5Result:
        pos = next((p for p in self.positions() if int(p["ticket"]) == int(ticket)), None)
        if not pos:
            return MT5Result(False, f"Không tìm thấy lệnh #{ticket}.")
        if mt5 is None:
            return MT5Result(False, "Không thể sửa lệnh vì thiếu thư viện MetaTrader5.")
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": int(ticket),
            "symbol": pos["symbol"],
            "sl": float(sl if sl is not None else pos.get("sl", 0) or 0),
            "tp": float(tp if tp is not None else pos.get("tp", 0) or 0),
            "magic": int(pos.get("magic", 0)),
            "comment": "SonEXEC modify",
        }
        result = mt5.order_send(request)
        if result is None:
            return MT5Result(False, f"Sửa SL/TP thất bại. {self.last_error_message()}")
        data = result._asdict()
        if data.get("retcode") != mt5.TRADE_RETCODE_DONE:
            return MT5Result(False, f"MT5 từ chối sửa SL/TP: {data.get('comment', '')} ({data.get('retcode')}).", data)
        return MT5Result(True, f"Đã sửa SL/TP cho lệnh #{ticket}.", data)

    def close_partial(self, ticket: int, percent: float) -> MT5Result:
        pos = next((p for p in self.positions() if int(p["ticket"]) == int(ticket)), None)
        if not pos:
            return MT5Result(False, f"Không tìm thấy lệnh #{ticket}.")
        volume = round(float(pos["volume"]) * float(percent) / 100, 2)
        if volume <= 0:
            return MT5Result(False, "Khối lượng đóng một phần không hợp lệ.")
        return self.close_position(ticket, volume)
