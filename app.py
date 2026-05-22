from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.adjustment_reader import AdjustmentReader
from modules.adjustment_reader import normalize_adjustment_action
from modules.breakeven_engine import BreakevenEngine
from modules.config_manager import ConfigManager
from modules.execution_engine import ExecutionEngine
from modules.journal_engine import JournalEngine
from modules.mt5_connector import MT5Connector
from modules.partial_close_engine import PartialCloseEngine
from modules.position_manager import PositionManager
from modules.risk_manager import RiskManager
from modules.signal_reader import SignalReader
from modules.telegram_engine import TelegramEngine
from modules.trailing_engine import TrailingEngine
from modules.windows_service import disable_startup, enable_startup


st.set_page_config(page_title="SonEXEC", page_icon="SE", layout="wide")

ACTION_LABELS = {
    "HOLD_POSITION": "Giữ lệnh",
    "ADJUST_TRAILING": "Siết trailing stop",
    "MOVE_TO_BREAKEVEN": "Dời stop loss về hòa vốn",
    "PARTIAL_CLOSE": "Chốt lời một phần",
    "CLOSE_POSITION": "Đóng lệnh",
    "LOCK_PROFIT": "Khóa lợi nhuận",
    "DISABLE_NEW_ENTRY": "Không mở thêm lệnh mới",
}


def vi_action(action: str | None) -> str:
    normalized = normalize_adjustment_action(action)[0]
    return ACTION_LABELS.get(normalized, normalized)


def path_in_project(relative: str) -> Path:
    return ROOT / relative


@st.cache_resource
def get_mt5() -> MT5Connector:
    return MT5Connector()


def init_state() -> None:
    if "config_manager" not in st.session_state:
        st.session_state.config_manager = ConfigManager(path_in_project("config.json"))
    if "config" not in st.session_state:
        st.session_state.config = st.session_state.config_manager.load()
    if "journal" not in st.session_state:
        st.session_state.journal = JournalEngine(
            path_in_project("data/trade_journal.csv"),
            path_in_project("data/sonexec.db"),
            path_in_project("shared/bot_log.json"),
        )
    if "trailing_engine" not in st.session_state:
        st.session_state.trailing_engine = None
    if "last_position_automation_run" not in st.session_state:
        st.session_state.last_position_automation_run = 0.0
    if "position_automation_log_keys" not in st.session_state:
        st.session_state.position_automation_log_keys = {}


def build_engines() -> dict[str, Any]:
    config = st.session_state.config
    ConfigManager.ensure_shared_files(config["shared_folder"])
    local_shared = path_in_project("shared")
    ConfigManager.ensure_shared_files(local_shared)
    mt5 = get_mt5()
    init_result = mt5.initialize()
    journal = st.session_state.journal
    risk = RiskManager(config, local_shared / "risk_status.json")
    telegram = TelegramEngine(config.get("telegram_enabled", False))
    execution = ExecutionEngine(mt5, risk, journal, telegram, config)
    if st.session_state.trailing_engine is None:
        st.session_state.trailing_engine = TrailingEngine(mt5, config, journal)
    trailing = st.session_state.trailing_engine
    trailing.config = config
    return {
        "mt5": mt5,
        "init_result": init_result,
        "journal": journal,
        "risk": risk,
        "telegram": telegram,
        "execution": execution,
        "position": PositionManager(mt5, config["shared_folder"]),
        "signal_reader": SignalReader(config["shared_folder"]),
        "adjustment_reader": AdjustmentReader(config["shared_folder"]),
        "trailing": trailing,
        "breakeven": BreakevenEngine(mt5, config, journal),
        "partial": PartialCloseEngine(mt5, config, journal),
    }


def save_config(config: dict[str, Any]) -> None:
    st.session_state.config = config
    st.session_state.config_manager.save(config)
    st.success("Đã lưu cài đặt.")


def metric_grid(account: dict[str, Any], summary: dict[str, Any], spread: float, config: dict[str, Any], signal: dict[str, Any]) -> None:
    cols = st.columns(5)
    cols[0].metric("Balance", f"{account.get('balance', 0):,.2f}")
    cols[1].metric("Equity", f"{account.get('equity', 0):,.2f}")
    cols[2].metric("Drawdown", f"{account.get('drawdown_percent', 0):.2f}%")
    cols[3].metric("Lệnh mở", summary["count"])
    cols[4].metric("Spread", spread)
    cols = st.columns(5)
    cols[0].metric("Tổng lot BUY", summary["total_buy_lot"])
    cols[1].metric("Tổng lot SELL", summary["total_sell_lot"])
    cols[2].metric("Floating P/L", summary["floating_profit"])
    cols[3].metric("Chế độ", config["trade_mode"])
    cols[4].metric("SonFED confidence", signal.get("confidence", 0))


def render_overview(engines: dict[str, Any]) -> None:
    config = st.session_state.config
    account = engines["mt5"].account_info()
    summary = engines["position"].summary(config["symbol"])
    spread = engines["mt5"].spread_points(config["symbol"])
    signal = engines["signal_reader"].read()
    st.subheader("Tổng quan tài khoản và SonFED")
    if engines["init_result"].ok:
        st.success(engines["init_result"].message)
    else:
        st.error(engines["init_result"].message)
    metric_grid(account, summary, spread, config, signal)
    left, right = st.columns(2)
    with left:
        st.write("Tín hiệu mới nhất từ SonFED")
        st.json(signal)
    with right:
        st.write("Tóm tắt rủi ro")
        ok, reasons = engines["risk"].validate_new_order(
            config["symbol"],
            config["default_lot"],
            signal.get("stop_loss"),
            account,
            summary["positions"],
            spread,
            signal,
        )
        engines["risk"].write_status(not ok, reasons)
        if ok:
            st.success("Điều kiện an toàn hiện tại đạt.")
        else:
            st.warning("Chưa đạt điều kiện an toàn:\n\n" + "\n".join(f"- {reason}" for reason in reasons))


def render_manual_controls(engines: dict[str, Any]) -> None:
    config = st.session_state.config
    st.subheader("Điều khiển lệnh thủ công")
    with st.form("manual_order"):
        col1, col2, col3 = st.columns(3)
        symbol = col1.text_input("Symbol", value=config["symbol"])
        lot = col2.number_input("Lot thủ công", min_value=0.01, max_value=float(config["max_lot_per_trade"]), value=float(config["default_lot"]), step=0.01)
        magic = col3.number_input("Magic Number", value=int(config["magic_number"]), step=1)
        col1, col2, col3 = st.columns(3)
        sl = col1.number_input("Stop Loss", value=0.0, step=0.1)
        tp = col2.number_input("Take Profit", value=0.0, step=0.1)
        comment = col3.text_input("Comment", value="SonEXEC manual")
        buy, sell = st.columns(2)
        buy_submit = buy.form_submit_button("Mở BUY", use_container_width=True)
        sell_submit = sell.form_submit_button("Mở SELL", use_container_width=True)
    if buy_submit or sell_submit:
        result = engines["execution"].open_manual_order(
            symbol,
            "BUY" if buy_submit else "SELL",
            lot,
            sl or None,
            tp or None,
            comment,
            int(magic),
        )
        (st.success if result.ok else st.error)(result.message)

    col1, col2, col3, col4 = st.columns(4)
    if col1.button("Đóng toàn bộ BUY", use_container_width=True):
        result = engines["execution"].close_by_type("BUY", config["symbol"])
        st.info(result.message)
    if col2.button("Đóng toàn bộ SELL", use_container_width=True):
        result = engines["execution"].close_by_type("SELL", config["symbol"])
        st.info(result.message)
    if col3.button("Đóng tất cả lệnh", use_container_width=True):
        result = engines["execution"].close_all(config["symbol"])
        st.info(result.message)
    if col4.button("Dời tất cả SL về hòa vốn", use_container_width=True):
        messages = []
        for pos in engines["mt5"].positions(config["symbol"]):
            _, message = engines["breakeven"].move_to_breakeven(int(pos["ticket"]))
            messages.append(message)
        st.info("\n".join(messages) if messages else "Không có lệnh để dời SL.")

    enabled = st.toggle("Bật trailing cho tất cả lệnh", value=bool(config.get("trailing_enabled", False)))
    if st.button("Áp dụng trạng thái trailing cho tất cả lệnh"):
        engines["trailing"].set_all(config["symbol"], enabled)
        st.success("Đã cập nhật trạng thái trailing cho tất cả lệnh đang mở.")


def positions_dataframe(positions: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for p in positions:
        rows.append(
            {
                "Ticket": p.get("ticket"),
                "Symbol": p.get("symbol"),
                "Loại": p.get("type_name"),
                "Lot": p.get("volume"),
                "Entry": p.get("price_open"),
                "Giá hiện tại": p.get("price_current"),
                "SL": p.get("sl"),
                "TP": p.get("tp"),
                "Lãi/lỗ": p.get("profit"),
                "Thời gian mở": p.get("open_time"),
                "Magic": p.get("magic"),
            }
        )
    return pd.DataFrame(rows)


def render_positions(engines: dict[str, Any]) -> None:
    config = st.session_state.config
    positions = engines["mt5"].positions(config["symbol"])
    st.subheader("Lệnh đang mở")
    st.dataframe(positions_dataframe(positions), use_container_width=True, hide_index=True)
    for pos in positions:
        ticket = int(pos["ticket"])
        with st.expander(f"Lệnh #{ticket} - {pos.get('type_name')} {pos.get('symbol')} lot {pos.get('volume')}"):
            col1, col2, col3, col4 = st.columns(4)
            if col1.button("Đóng lệnh", key=f"close_{ticket}"):
                result = engines["mt5"].close_position(ticket)
                st.info(result.message)
            if col2.button("Đóng 50%", key=f"half_{ticket}"):
                ok, message = engines["partial"].close_percent(ticket, 50)
                (st.success if ok else st.error)(message)
            if col3.button("Dời SL hòa vốn", key=f"be_{ticket}"):
                ok, message = engines["breakeven"].move_to_breakeven(ticket)
                (st.success if ok else st.error)(message)
            current_enabled = engines["trailing"].state.get(ticket, {}).get("enabled", False)
            new_enabled = col4.toggle("Trailing", value=current_enabled, key=f"trail_{ticket}")
            engines["trailing"].set_enabled(ticket, new_enabled)
            col1, col2, col3 = st.columns(3)
            new_sl = col1.number_input("Chỉnh SL", value=float(pos.get("sl", 0) or 0), step=0.1, key=f"sl_{ticket}")
            new_tp = col2.number_input("Chỉnh TP", value=float(pos.get("tp", 0) or 0), step=0.1, key=f"tp_{ticket}")
            if col3.button("Lưu SL/TP", key=f"save_{ticket}"):
                result = engines["mt5"].modify_position(ticket, sl=new_sl or None, tp=new_tp or None)
                (st.success if result.ok else st.error)(result.message)
            if st.button("Gửi trạng thái lệnh sang SonFED", key=f"status_{ticket}"):
                path = engines["position"].write_trade_status(config["symbol"], engines["trailing"].state)
                st.success(f"Đã ghi trạng thái lệnh vào {path}")


def render_trailing(engines: dict[str, Any]) -> None:
    config = st.session_state.config
    st.subheader("Dời SL theo giá")
    col1, col2, col3, col4 = st.columns(4)
    config["trailing_enabled"] = col1.toggle("Bật dời SL theo giá mặc định", value=bool(config.get("trailing_enabled")), help="Khi bật, SonEXEC có thể tự kéo stop loss theo hướng có lợi.")
    config["trailing_mode"] = col2.selectbox("Cách dời SL", ["fixed", "ATR", "structure", "SonFED"], index=["fixed", "ATR", "structure", "SonFED"].index(config.get("trailing_mode", "fixed")), help="ATR thường phù hợp XAUUSD vì tự nới/chặt theo biến động thị trường.")
    config["trailing_start"] = col3.number_input("Bắt đầu dời SL khi lời", value=float(config.get("trailing_start", 10)), step=0.5, help="Lệnh phải lời ít nhất mức này thì SonEXEC mới bắt đầu kéo SL.")
    config["trailing_distance"] = col4.number_input("Khoảng cách SL theo giá", value=float(config.get("trailing_distance", 5)), step=0.5, help="Khoảng cách giữa giá hiện tại và stop loss mới.")
    col1, col2 = st.columns(2)
    config["trailing_step"] = col1.number_input("Mỗi lần dời tối thiểu", value=float(config.get("trailing_step", 1)), step=0.1)
    config["atr_multiplier"] = col2.number_input("Độ rộng theo ATR", value=float(config.get("atr_multiplier", 1.5)), step=0.1, help="Số càng lớn thì stop loss càng rộng, ít bị quét hơn nhưng bảo vệ lợi nhuận chậm hơn.")
    if st.button("Lưu cấu hình dời SL"):
        save_config(config)
    if st.button("Chạy dời SL ngay"):
        messages = engines["trailing"].apply_all(config["symbol"])
        st.info("\n".join(messages) if messages else "Chưa có stop loss nào cần cập nhật.")

    st.divider()
    st.subheader("Automation quản lý lệnh")
    col1, col2, col3 = st.columns(3)
    config["position_management_enabled"] = col1.toggle(
        "Bật tự động quản lý lệnh",
        value=bool(config.get("position_management_enabled", False)),
    )
    config["position_management_interval_seconds"] = col2.number_input(
        "Chu kỳ kiểm tra lệnh (giây)",
        min_value=3,
        max_value=300,
        value=int(config.get("position_management_interval_seconds", 10)),
        step=1,
    )
    config["allow_position_management"] = col3.toggle(
        "Cho phép quản lý lệnh đang mở",
        value=bool(config.get("allow_position_management", False)),
        help="Tính năng này không mở lệnh mới. Nó chỉ dời stop loss, khóa lợi nhuận, trailing stop hoặc chốt lời một phần cho lệnh đang mở.",
    )
    if st.button("Chạy automation 1 lần"):
        st.info("\n".join(run_position_automation(engines)))

    if config.get("position_management_enabled", False):
        interval = int(config.get("position_management_interval_seconds", 10))
        now = time.time()
        if now - float(st.session_state.last_position_automation_run) >= interval:
            st.session_state.last_position_automation_run = now
            st.info("\n".join(run_position_automation(engines)))
        components.html(
            f"<script>setTimeout(() => window.parent.location.reload(), {interval * 1000});</script>",
            height=0,
        )


def render_risk(engines: dict[str, Any]) -> None:
    config = st.session_state.config
    st.subheader("Quản lý rủi ro")
    col1, col2, col3 = st.columns(3)
    config["max_lot_per_trade"] = col1.number_input("Lot tối đa mỗi lệnh", value=float(config["max_lot_per_trade"]), min_value=0.01, step=0.01, help="Giới hạn khối lượng cho một lệnh để tránh rủi ro quá lớn.")
    config["max_total_lot"] = col2.number_input("Tổng lot tối đa", value=float(config["max_total_lot"]), min_value=0.01, step=0.01, help="Tổng khối lượng tất cả lệnh đang mở không được vượt mức này.")
    config["max_open_trades"] = col3.number_input("Số lệnh mở tối đa", value=int(config["max_open_trades"]), min_value=1, step=1)
    col1, col2, col3 = st.columns(3)
    config["max_drawdown_percent"] = col1.number_input("Lỗ tối đa tài khoản (%)", value=float(config["max_drawdown_percent"]), step=0.5)
    config["max_daily_drawdown_percent"] = col2.number_input("Lỗ tối đa trong ngày (%)", value=float(config["max_daily_drawdown_percent"]), step=0.5)
    config["max_spread_points"] = col3.number_input("Spread tối đa (points)", value=float(config["max_spread_points"]), step=10.0, help="Spread cao làm lệnh bất lợi ngay khi vừa vào.")
    col1, col2, col3 = st.columns(3)
    config["trade_locked"] = col1.toggle("Khóa giao dịch", value=bool(config["trade_locked"]))
    config["news_protection_enabled"] = col2.toggle("Khóa trước/sau tin", value=bool(config["news_protection_enabled"]))
    config["hedge_enabled"] = col3.toggle("Cho phép hedge", value=bool(config["hedge_enabled"]), help="Chỉ bật nếu bạn hiểu rõ cách khóa lệnh hai chiều.")
    if st.button("Lưu quản lý rủi ro"):
        save_config(config)


def render_signal(engines: dict[str, Any]) -> None:
    config = st.session_state.config
    signal = engines["signal_reader"].read()
    st.subheader("Tín hiệu từ SonFED")
    st.json(signal)
    action = signal.get("action")
    if action in {"BUY", "SELL"} and config["trade_mode"] == "Bán tự động":
        if st.button("Chấp nhận lệnh từ SonFED"):
            original_mode = config["trade_mode"]
            config["trade_mode"] = "Tự động hoàn toàn"
            result = engines["execution"].process_signal(signal)
            config["trade_mode"] = original_mode
            (st.success if result.ok else st.error)(result.message)
    if st.button("Xử lý tín hiệu theo chế độ hiện tại"):
        result = engines["execution"].process_signal(signal)
        (st.success if result.ok else st.warning)(result.message)


def apply_adjustment(engines: dict[str, Any], item: dict[str, Any]) -> str:
    mt5 = engines["mt5"]
    ticket = int(item.get("ticket", 0))
    action = normalize_adjustment_action(item.get("action"))[0]
    if action == "ADJUST_SL":
        return mt5.modify_position(ticket, sl=item.get("new_sl")).message
    if action == "ADJUST_TP":
        return mt5.modify_position(ticket, tp=item.get("new_tp")).message
    if action == "MOVE_TO_BREAKEVEN":
        return engines["breakeven"].move_to_breakeven(ticket)[1]
    if action == "PARTIAL_CLOSE":
        percent = item.get("partial_close_percent", item.get("reduce_percent", 50))
        return engines["partial"].close_percent(ticket, float(percent or 50))[1]
    if action == "CLOSE_POSITION":
        return mt5.close_position(ticket).message
    if action in {"ENABLE_TRAILING", "ADJUST_TRAILING"}:
        return engines["trailing"].apply_sonfed_adjustment(item)
    if action == "DISABLE_TRAILING":
        engines["trailing"].set_enabled(ticket, False)
        return f"Đã tắt trailing cho lệnh #{ticket}."
    if action == "LOCK_PROFIT":
        return engines["breakeven"].move_to_breakeven(ticket)[1]
    if action == "HEDGE_POSITION":
        return "SonEXEC chỉ hedge khi người dùng bật hedge và xác nhận thủ công."
    return "Không có hành động cần áp dụng."


def _automation_log_once(engines: dict[str, Any], key: str, message: str, level: str = "info", ttl: int = 30) -> None:
    now = time.time()
    keys = st.session_state.position_automation_log_keys
    keys.update({k: v for k, v in keys.items() if now - float(v) <= ttl})
    if key in keys:
        return
    keys[key] = now
    engines["journal"].log_event(message, level)


def run_position_automation(engines: dict[str, Any]) -> list[str]:
    config = st.session_state.config
    if not config.get("allow_position_management", False) and config.get("trade_mode") != "Tự động hoàn toàn":
        message = "Automation quản lý lệnh bị chặn: Auto Trade tắt và chưa bật Cho phép quản lý lệnh đang mở."
        engines["journal"].log_event(message, "warning")
        return [message]

    symbol = config["symbol"]
    messages: list[str] = []
    positions = engines["mt5"].positions(symbol)
    if not positions:
        return ["Không có lệnh đang mở để quản lý."]

    adjustments = engines["adjustment_reader"].read()
    for item in adjustments:
        action = item.get("action", "HOLD_POSITION")
        if action in {"HOLD_POSITION", "DISABLE_NEW_ENTRY"}:
            continue
        message = apply_adjustment(engines, item)
        messages.append(message)
        key = f"{item.get('ticket')}|{action}|{item.get('new_sl')}|{int(time.time() // 30)}"
        _automation_log_once(engines, key, message, "info")

    for message in engines["breakeven"].auto_apply(symbol):
        messages.append(message)
        _automation_log_once(engines, f"breakeven|{message}|{int(time.time() // 30)}", message, "info")

    for message in engines["partial"].auto_apply_tp_levels(symbol):
        messages.append(message)
        _automation_log_once(engines, f"partial|{message}|{int(time.time() // 30)}", message, "info")

    for message in engines["trailing"].apply_all(symbol):
        messages.append(message)
        _automation_log_once(engines, f"trailing|{message}|{int(time.time() // 30)}", message, "info")

    engines["position"].write_trade_status(symbol, engines["trailing"].state)
    return messages or ["Automation đã kiểm tra xong, chưa có thay đổi cần áp dụng."]


def render_adjustments(engines: dict[str, Any]) -> None:
    config = st.session_state.config
    adjustments = engines["adjustment_reader"].read()
    st.subheader("Đề xuất điều chỉnh từ SonFED")
    if not adjustments:
        st.info("Chưa có đề xuất điều chỉnh.")
        return
    for idx, item in enumerate(adjustments):
        confidence = item.get("ai_confidence", item.get("confidence", 0))
        with st.expander(f"{vi_action(item.get('action'))} cho lệnh #{item.get('ticket')} - độ tin cậy AI {confidence}%"):
            st.json(item)
            if item.get("reader_warning"):
                st.warning(item["reader_warning"])
            confidence_ok = float(confidence or 0) >= float(config["confidence_threshold"])
            if config["adjustment_mode"] == "Chỉ gợi ý":
                st.info("Đang ở chế độ Chỉ gợi ý, SonEXEC không tự chỉnh lệnh.")
            elif config["adjustment_mode"] == "Hỏi xác nhận":
                if st.button("Áp dụng đề xuất", key=f"apply_adj_{idx}"):
                    st.info(apply_adjustment(engines, item))
            elif config["adjustment_mode"] == "Tự động áp dụng":
                if confidence_ok:
                    st.info(apply_adjustment(engines, item))
                else:
                    st.warning("Không áp dụng vì độ tin cậy AI thấp hơn ngưỡng.")


def render_journal(engines: dict[str, Any]) -> None:
    journal = engines["journal"]
    st.subheader("Nhật ký giao dịch")
    metrics = journal.metrics()
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Tổng số lệnh", metrics["total_trades"])
    col2.metric("Winrate", f"{metrics['winrate']}%")
    col3.metric("Profit factor", metrics["profit_factor"])
    col4.metric("Max drawdown", metrics["max_drawdown"])
    df = journal.dataframe()
    st.dataframe(df, use_container_width=True, hide_index=True)
    if not df.empty and "strategy" in df:
        st.write("Hiệu quả theo chiến lược")
        st.dataframe(df.groupby("strategy", dropna=False)["profit"].sum().reset_index(), use_container_width=True, hide_index=True)


def render_settings() -> None:
    config = st.session_state.config
    st.subheader("Cài đặt")
    col1, col2 = st.columns(2)
    config["shared_folder"] = col1.text_input("Shared folder path", value=config["shared_folder"])
    config["symbol"] = col2.text_input("Symbol", value=config["symbol"])
    col1, col2, col3 = st.columns(3)
    config["magic_number"] = col1.number_input("Magic number", value=int(config["magic_number"]), step=1)
    config["trade_mode"] = col2.selectbox("Chế độ giao dịch", ["Chỉ cảnh báo", "Bán tự động", "Tự động hoàn toàn"], index=["Chỉ cảnh báo", "Bán tự động", "Tự động hoàn toàn"].index(config["trade_mode"]))
    config["adjustment_mode"] = col3.selectbox("Chế độ áp dụng đề xuất SonFED", ["Chỉ gợi ý", "Hỏi xác nhận", "Tự động áp dụng"], index=["Chỉ gợi ý", "Hỏi xác nhận", "Tự động áp dụng"].index(config["adjustment_mode"]))
    col1, col2, col3 = st.columns(3)
    config["lot_mode"] = col1.selectbox("Lot mode", ["Lot thủ công", "Lot theo % rủi ro", "Lot theo SonFED"], index=["Lot thủ công", "Lot theo % rủi ro", "Lot theo SonFED"].index(config["lot_mode"]))
    config["default_lot"] = col2.number_input("Lot mặc định", value=float(config["default_lot"]), min_value=0.01, step=0.01)
    config["risk_percent"] = col3.number_input("Risk %", value=float(config["risk_percent"]), min_value=0.1, step=0.1)
    col1, col2, col3 = st.columns(3)
    config["confidence_threshold"] = col1.number_input("Độ tin cậy AI tối thiểu", value=int(config["confidence_threshold"]), min_value=0, max_value=100, step=1, help="SonEXEC chỉ xử lý tín hiệu khi AI đủ tự tin. Người mới nên dùng 70 trở lên.")
    config["signal_max_age_seconds"] = col2.number_input("Tín hiệu còn hiệu lực trong bao lâu (giây)", value=int(config["signal_max_age_seconds"]), min_value=1, step=1)
    config["min_seconds_between_orders"] = col3.number_input("Chống spam lệnh (giây)", value=int(config["min_seconds_between_orders"]), min_value=0, step=1)
    col1, col2, col3 = st.columns(3)
    config["require_stop_loss"] = col1.toggle("Luôn yêu cầu stop loss", value=bool(config["require_stop_loss"]))
    config["telegram_enabled"] = col2.toggle("Bật Telegram", value=bool(config["telegram_enabled"]))
    config["run_in_background"] = col3.toggle("Chạy nền", value=bool(config["run_in_background"]))
    config["auto_start_windows"] = st.toggle("Tự khởi động cùng Windows", value=bool(config["auto_start_windows"]))
    col1, col2, col3 = st.columns(3)
    if col1.button("Lưu cài đặt"):
        save_config(config)
    if col2.button("Bật startup Windows"):
        ok, msg = enable_startup(ROOT)
        st.success(msg) if ok else st.error(msg)
    if col3.button("Tắt startup Windows"):
        ok, msg = disable_startup()
        st.success(msg) if ok else st.error(msg)


def main() -> None:
    init_state()
    engines = build_engines()
    st.title("SonEXEC")
    st.caption("App nội bộ thực thi và quản lý lệnh XAU/USD trên MT5")
    tabs = st.tabs(
        [
            "Tổng quan",
            "Điều khiển lệnh",
            "Lệnh đang mở",
            "Trailing Stop",
            "Risk Manager",
            "Tín hiệu từ SonFED",
            "Đề xuất điều chỉnh từ SonFED",
            "Nhật ký giao dịch",
            "Cài đặt",
        ]
    )
    with tabs[0]:
        render_overview(engines)
    with tabs[1]:
        render_manual_controls(engines)
    with tabs[2]:
        render_positions(engines)
    with tabs[3]:
        render_trailing(engines)
    with tabs[4]:
        render_risk(engines)
    with tabs[5]:
        render_signal(engines)
    with tabs[6]:
        render_adjustments(engines)
    with tabs[7]:
        render_journal(engines)
    with tabs[8]:
        render_settings()


if __name__ == "__main__":
    main()
