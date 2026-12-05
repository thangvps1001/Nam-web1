"""Đọc / ghi file phụ đề SRT."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

_TIME = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
_TAGS = re.compile(r"</?(?:i|b|u|font)[^>]*>|\{\\[^}]*\}", re.IGNORECASE)


@dataclass
class Cue:
    index: int
    start: float          # giây
    end: float            # giây
    text: str
    voice: Optional[str] = None   # None = dùng giọng mặc định
    extra: dict = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


def _ms(h, m, s, ms) -> float:
    ms = (ms + "00")[:3]
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def read_text_file(path: str | Path) -> str:
    """Đọc file văn bản, thử UTF-8 (có/không BOM), UTF-16 rồi cp1258."""
    raw = Path(path).read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1258", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_srt(content: str) -> List[Cue]:
    """Phân tích nội dung SRT thành danh sách Cue (bỏ thẻ định dạng <i>, {\\an8}…)."""
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    cues: List[Cue] = []
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = [l for l in block.split("\n") if l.strip() != ""]
        if not lines:
            continue
        t_idx = next((i for i, l in enumerate(lines) if _TIME.search(l)), None)
        if t_idx is None:
            continue
        m = _TIME.search(lines[t_idx])
        start = _ms(*m.groups()[:4])
        end = _ms(*m.groups()[4:])
        text = " ".join(_TAGS.sub("", l).strip() for l in lines[t_idx + 1:]).strip()
        if not text:
            continue
        cues.append(Cue(index=len(cues) + 1, start=start, end=max(end, start), text=text))
    cues.sort(key=lambda c: c.start)
    for i, c in enumerate(cues, 1):
        c.index = i
    return cues


def load_srt(path: str | Path) -> List[Cue]:
    return parse_srt(read_text_file(path))


def fmt_time(t: float) -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(cues: List[Cue]) -> str:
    return "\n".join(
        f"{i}\n{fmt_time(c.start)} --> {fmt_time(c.end)}\n{c.text}\n" for i, c in enumerate(cues, 1)
    )
