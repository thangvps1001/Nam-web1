"""Cấu hình người dùng (lưu JSON trong thư mục dữ liệu)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .paths import data_dir, default_output_dir


@dataclass
class AppConfig:
    device: str = "auto"            # auto | cuda | cpu
    cpu_precision: str = "fp32"     # fp32 | int8 (CPU)
    output_dir: str = field(default_factory=lambda: str(default_output_dir()))
    out_format: str = "wav"
    default_voice: str = ""
    temperature: float = 0.8
    top_k: int = 25
    top_p: float = 0.95
    speed: float = 1.0
    watermark: bool = True
    srt_timeline_match: bool = True
    srt_max_speed: float = 1.6
    srt_per_cue_files: bool = False
    api_port: int = 27526
    api_token: str = ""
    api_autostart: bool = False

    @staticmethod
    def path() -> Path:
        return data_dir() / "config.json"

    @classmethod
    def load(cls) -> "AppConfig":
        try:
            raw = json.loads(cls.path().read_text("utf-8"))
            names = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in raw.items() if k in names})
        except Exception:
            return cls()

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), "utf-8")
