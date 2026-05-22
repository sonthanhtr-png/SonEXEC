from __future__ import annotations

import csv
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


JOURNAL_FIELDS = [
    "open_time",
    "close_time",
    "symbol",
    "type",
    "lot",
    "entry",
    "exit",
    "sl",
    "tp",
    "profit",
    "reason",
    "sonfed_confidence",
    "strategy",
    "trailing_mode",
    "result",
]


def setup_logger(log_path: str | Path = "logs/sonexec.log") -> logging.Logger:
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("SonEXEC")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    return logger


class JournalEngine:
    def __init__(
        self,
        csv_path: str | Path = "data/trade_journal.csv",
        db_path: str | Path = "data/sonexec.db",
        bot_log_path: str | Path = "shared/bot_log.json",
    ) -> None:
        self.csv_path = Path(csv_path)
        self.db_path = Path(db_path)
        self.bot_log_path = Path(bot_log_path)
        self.logger = setup_logger()
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.bot_log_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_csv()
        self._init_db()

    def _init_csv(self) -> None:
        if not self.csv_path.exists():
            with self.csv_path.open("w", newline="", encoding="utf-8") as file:
                csv.DictWriter(file, fieldnames=JOURNAL_FIELDS).writeheader()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trade_journal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    open_time TEXT,
                    close_time TEXT,
                    symbol TEXT,
                    type TEXT,
                    lot REAL,
                    entry REAL,
                    exit REAL,
                    sl REAL,
                    tp REAL,
                    profit REAL,
                    reason TEXT,
                    sonfed_confidence REAL,
                    strategy TEXT,
                    trailing_mode TEXT,
                    result TEXT
                )
                """
            )
            conn.commit()

    def log_event(self, message: str, level: str = "info", extra: dict[str, Any] | None = None) -> None:
        text = message if not extra else f"{message} | {json.dumps(extra, ensure_ascii=False)}"
        getattr(self.logger, level, self.logger.info)(text)
        entries: list[dict[str, Any]] = []
        if self.bot_log_path.exists():
            try:
                entries = json.loads(self.bot_log_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                entries = []
        entries.append({"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "level": level, "message": message, "extra": extra or {}})
        self.bot_log_path.write_text(json.dumps(entries[-500:], ensure_ascii=False, indent=2), encoding="utf-8")

    def add_trade(self, row: dict[str, Any]) -> None:
        clean = {field: row.get(field, "") for field in JOURNAL_FIELDS}
        with self.csv_path.open("a", newline="", encoding="utf-8") as file:
            csv.DictWriter(file, fieldnames=JOURNAL_FIELDS).writerow(clean)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO trade_journal
                (open_time, close_time, symbol, type, lot, entry, exit, sl, tp, profit, reason,
                 sonfed_confidence, strategy, trailing_mode, result)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                tuple(clean[field] for field in JOURNAL_FIELDS),
            )
            conn.commit()

    def dataframe(self) -> pd.DataFrame:
        if not self.csv_path.exists():
            return pd.DataFrame(columns=JOURNAL_FIELDS)
        return pd.read_csv(self.csv_path)

    def metrics(self) -> dict[str, Any]:
        df = self.dataframe()
        if df.empty or "profit" not in df:
            return {"total_trades": 0, "winrate": 0.0, "profit_factor": 0.0, "max_drawdown": 0.0}
        profits = pd.to_numeric(df["profit"], errors="coerce").fillna(0)
        wins = profits[profits > 0]
        losses = profits[profits < 0]
        equity = profits.cumsum()
        drawdown = equity.cummax() - equity
        return {
            "total_trades": int(len(df)),
            "winrate": round(float((profits > 0).mean() * 100), 2) if len(df) else 0.0,
            "profit_factor": round(float(wins.sum() / abs(losses.sum())), 2) if abs(losses.sum()) > 0 else 0.0,
            "max_drawdown": round(float(drawdown.max()), 2) if not drawdown.empty else 0.0,
        }
