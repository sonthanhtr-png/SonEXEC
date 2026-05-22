from __future__ import annotations

import os
import sys
from pathlib import Path


def startup_shortcut_path(app_name: str = "SonEXEC") -> Path:
    startup = Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    return startup / f"{app_name}.bat"


def enable_startup(project_dir: str | Path) -> tuple[bool, str]:
    path = startup_shortcut_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    command = f'cd /d "{Path(project_dir).resolve()}"\n"{sys.executable}" -m streamlit run app.py\n'
    path.write_text(command, encoding="utf-8")
    return True, f"Đã tạo file khởi động cùng Windows: {path}"


def disable_startup() -> tuple[bool, str]:
    path = startup_shortcut_path()
    if path.exists():
        path.unlink()
        return True, "Đã tắt tự khởi động cùng Windows."
    return True, "Chưa có cấu hình tự khởi động."
