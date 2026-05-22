from __future__ import annotations

import os
from typing import Any

import requests
from dotenv import load_dotenv


class TelegramEngine:
    def __init__(self, enabled: bool = False) -> None:
        load_dotenv()
        self.enabled = enabled
        self.token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID", "")

    def send(self, message: str) -> tuple[bool, str]:
        if not self.enabled:
            return False, "Telegram đang tắt."
        if not self.token or not self.chat_id:
            return False, "Chưa cấu hình TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID."
        try:
            response = requests.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json={"chat_id": self.chat_id, "text": message},
                timeout=10,
            )
            if response.ok:
                return True, "Đã gửi Telegram."
            return False, f"Telegram lỗi: {response.text}"
        except requests.RequestException as exc:
            return False, f"Không gửi được Telegram: {exc}"

    @staticmethod
    def format_update(title: str, data: dict[str, Any]) -> str:
        lines = ["SonEXEC Update", "", title]
        for key, value in data.items():
            lines.append(f"{key}: {value}")
        return "\n".join(lines)
