"""Thư mục dữ liệu của ứng dụng (giọng đã lưu, cấu hình, cache mô hình)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    """%APPDATA%/NamVoiceStudio trên Windows, ~/.namvoicestudio nơi khác.

    Đặt biến môi trường NAMVOICE_HOME để đổi chỗ (dùng cho bản portable / test).
    """
    env = os.environ.get("NAMVOICE_HOME")
    if env:
        p = Path(env)
    elif sys.platform == "win32" and os.environ.get("APPDATA"):
        p = Path(os.environ["APPDATA"]) / "NamVoiceStudio"
    else:
        p = Path.home() / ".namvoicestudio"
    p.mkdir(parents=True, exist_ok=True)
    return p


def voices_dir() -> Path:
    p = data_dir() / "voices"
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_output_dir() -> Path:
    p = Path.home() / "Documents" / "NamVoiceStudio"
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        p = data_dir() / "output"
        p.mkdir(parents=True, exist_ok=True)
    return p


def setup_model_cache() -> None:
    """Cho mô hình Hugging Face tải về nằm trong thư mục dữ liệu của app (nếu chưa đặt)."""
    os.environ.setdefault("HF_HOME", str(data_dir() / "models"))
