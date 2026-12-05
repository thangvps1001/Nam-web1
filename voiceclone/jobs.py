"""Chạy lô nhiều file SRT / TXT, mỗi file một giọng."""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from . import audio as A
from .engine import Cancelled, GenParams, SrtOptions, VoiceEngine
from .srt import load_srt, read_text_file


@dataclass
class BatchItem:
    path: Path
    voice: Optional[str] = None
    status: str = "Chờ"
    output: Optional[Path] = None
    seconds: float = 0.0
    error: str = ""

    @property
    def kind(self) -> str:
        return "SRT" if self.path.suffix.lower() == ".srt" else "TXT"


@dataclass
class BatchOptions:
    output_dir: Path
    fmt: str = "wav"
    default_voice: Optional[str] = None
    params: GenParams = field(default_factory=GenParams)
    srt: SrtOptions = field(default_factory=SrtOptions)
    write_report: bool = True


def output_path_for(item: BatchItem, opts: BatchOptions, taken: Optional[set] = None) -> Path:
    """Tên file đầu ra theo tên file gốc; thêm đuôi _srt/_txt/_2… nếu trùng trong cùng lô."""
    stem = item.path.stem
    out = Path(opts.output_dir) / f"{stem}.{opts.fmt}"
    if taken is None:
        return out
    if out in taken:
        out = Path(opts.output_dir) / f"{stem}_{item.kind.lower()}.{opts.fmt}"
    n = 2
    while out in taken:
        out = Path(opts.output_dir) / f"{stem}_{item.kind.lower()}_{n}.{opts.fmt}"
        n += 1
    taken.add(out)
    return out


def run_item(engine: VoiceEngine, item: BatchItem, opts: BatchOptions, progress=None, cancel=None,
             out: Optional[Path] = None) -> Path:
    voice = item.voice or opts.default_voice
    out = out or output_path_for(item, opts)
    if item.kind == "SRT":
        cues = load_srt(item.path)
        if not cues:
            raise ValueError("File SRT không có dòng phụ đề nào.")
        res = engine.synthesize_srt(cues, voice, opts.params, opts.srt, progress=progress, cancel=cancel)
        A.save_audio(res.audio, res.sample_rate, out, opts.fmt)
        if opts.srt.per_cue_files:
            d = out.with_suffix("")
            d.mkdir(parents=True, exist_ok=True)
            for c, w in zip(cues, res.cue_audio):
                A.save_audio(w, res.sample_rate, d / f"{c.index:04d}.{opts.fmt}", opts.fmt)
        if opts.write_report:
            out.with_suffix(".report.json").write_text(
                json.dumps(res.report, ensure_ascii=False, indent=1), "utf-8")
        item.seconds = len(res.audio) / res.sample_rate
    else:
        text = read_text_file(item.path)
        if not text.strip():
            raise ValueError("File văn bản trống.")
        wav = engine.synthesize(text, voice, opts.params, progress=progress, cancel=cancel)
        A.save_audio(wav, engine.sample_rate, out, opts.fmt)
        item.seconds = len(wav) / engine.sample_rate
    item.output = out
    return out


def run_batch(
    engine: VoiceEngine, items: List[BatchItem], opts: BatchOptions,
    on_item: Optional[Callable[[int, BatchItem], None]] = None,
    on_progress: Optional[Callable[[int, int, int, str], None]] = None,
    cancel: Optional[threading.Event] = None,
) -> List[BatchItem]:
    """Chạy lần lượt; một file lỗi không làm dừng cả lô."""
    taken: set = set()
    outs = [output_path_for(it, opts, taken) for it in items]
    for i, item in enumerate(items):
        if cancel is not None and cancel.is_set():
            item.status = "Đã huỷ"
            if on_item:
                on_item(i, item)
            continue
        item.status, item.error = "Đang chạy", ""
        if on_item:
            on_item(i, item)
        try:
            run_item(engine, item, opts,
                     progress=(lambda d, t, m, i=i: on_progress(i, d, t, m)) if on_progress else None,
                     cancel=cancel, out=outs[i])
            item.status = "Xong"
        except Cancelled:
            item.status = "Đã huỷ"
        except Exception as e:  # noqa: BLE001 — báo lỗi từng file
            item.status, item.error = "Lỗi", str(e)
        if on_item:
            on_item(i, item)
    return items
