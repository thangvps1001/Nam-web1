"""Xử lý audio: cắt khoảng lặng, đổi tốc độ giữ cao độ, dựng timeline, xuất WAV/MP3."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import numpy as np
import soundfile as sf

FADE_S = 0.015


@lru_cache(maxsize=1)
def ffmpeg_exe() -> Optional[str]:
    """Đường dẫn ffmpeg: ưu tiên bản đóng gói sẵn (imageio-ffmpeg), sau đó PATH."""
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    from shutil import which

    return which("ffmpeg")


def _run(cmd: List[str]) -> None:
    flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
    subprocess.run(cmd, check=True, capture_output=True, creationflags=flags)


def trim_silence(wav: np.ndarray, sr: int, top_db: float = 40.0, keep_s: float = 0.03) -> np.ndarray:
    """Bỏ khoảng lặng ở đầu/cuối, chừa lại một chút cho tự nhiên."""
    if wav.size == 0:
        return wav
    frame = max(1, int(sr * 0.01))
    n = len(wav) // frame
    if n == 0:
        return wav
    rms = np.sqrt(np.mean(wav[: n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12)
    thr = rms.max() * (10 ** (-top_db / 20))
    voiced = np.nonzero(rms > thr)[0]
    if voiced.size == 0:
        return wav[:0]
    keep = int(keep_s * sr)
    a = max(0, voiced[0] * frame - keep)
    b = min(len(wav), (voiced[-1] + 1) * frame + keep)
    return wav[a:b]


def _atempo_chain(factor: float) -> str:
    parts = []
    f = factor
    while f > 2.0:
        parts.append(2.0)
        f /= 2.0
    while f < 0.5:
        parts.append(0.5)
        f /= 0.5
    parts.append(f)
    return ",".join(f"atempo={p:.5f}" for p in parts)


def change_speed(wav: np.ndarray, sr: int, factor: float) -> np.ndarray:
    """Đổi tốc độ đọc (factor > 1 = nhanh hơn) nhưng giữ nguyên cao độ giọng."""
    if wav.size == 0 or abs(factor - 1.0) < 0.01:
        return wav
    exe = ffmpeg_exe()
    if exe:
        with tempfile.TemporaryDirectory() as td:
            src, dst = os.path.join(td, "in.wav"), os.path.join(td, "out.wav")
            sf.write(src, wav, sr, subtype="FLOAT")
            _run([exe, "-y", "-loglevel", "error", "-i", src, "-filter:a", _atempo_chain(factor), dst])
            out, _ = sf.read(dst, dtype="float32")
            return out if out.ndim == 1 else out.mean(axis=1)
    import librosa  # dự phòng khi không có ffmpeg

    return librosa.effects.time_stretch(wav.astype(np.float32), rate=factor)


def fade(wav: np.ndarray, sr: int, fade_s: float = FADE_S) -> np.ndarray:
    n = min(len(wav) // 2, int(fade_s * sr))
    if n <= 0:
        return wav
    wav = wav.copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
    wav[:n] *= ramp
    wav[-n:] *= ramp[::-1]
    return wav


def silence(seconds: float, sr: int) -> np.ndarray:
    return np.zeros(max(0, int(round(seconds * sr))), dtype=np.float32)


def concat(parts: Sequence[np.ndarray], sr: int, gap_s: float = 0.0) -> np.ndarray:
    out: List[np.ndarray] = []
    for i, p in enumerate(parts):
        if i and gap_s > 0:
            out.append(silence(gap_s, sr))
        out.append(p.astype(np.float32))
    return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)


def fit_to_slot(
    wav: np.ndarray, sr: int, slot_s: float, max_speed: float = 1.6, min_speed: float = 1.0
) -> Tuple[np.ndarray, float]:
    """Nén audio cho vừa khoảng thời gian `slot_s`.

    - Dài hơn slot: tăng tốc tối đa `max_speed` lần.
    - Ngắn hơn slot: giữ nguyên (hoặc chậm lại tới `min_speed` nếu < 1).
    Trả về (audio, hệ số tốc độ đã dùng).
    """
    dur = len(wav) / sr
    if slot_s <= 0 or dur == 0:
        return wav, 1.0
    need = dur / slot_s
    if need > 1.0:
        factor = min(need, max_speed)
    elif min_speed < 1.0:
        factor = max(need, min_speed)
    else:
        factor = 1.0
    return change_speed(wav, sr, factor), factor


def place_on_timeline(
    clips: Sequence[Tuple[float, np.ndarray]], sr: int, total_s: Optional[float] = None
) -> np.ndarray:
    """Đặt các clip (thời điểm bắt đầu, audio) lên một track; clip sau đè lên phần tràn của clip trước."""
    end = max((start + len(w) / sr for start, w in clips), default=0.0)
    total = max(end, total_s or 0.0)
    track = np.zeros(int(round(total * sr)) + 1, dtype=np.float32)
    for start, w in clips:
        a = int(round(start * sr))
        b = min(len(track), a + len(w))
        track[a:b] = w[: b - a]  # ghi đè, không cộng dồn → không bị chồng tiếng
    return track


def normalize_peak(wav: np.ndarray, peak: float = 0.95) -> np.ndarray:
    m = float(np.max(np.abs(wav))) if wav.size else 0.0
    return wav if m < 1e-6 or m <= peak else wav * (peak / m)


def save_audio(wav: np.ndarray, sr: int, path: str | Path, fmt: Optional[str] = None) -> Path:
    """Lưu WAV (mặc định) hoặc MP3 (qua ffmpeg). Định dạng lấy theo đuôi file nếu không chỉ định."""
    path = Path(path)
    fmt = (fmt or path.suffix.lstrip(".") or "wav").lower()
    path = path.with_suffix("." + fmt)
    path.parent.mkdir(parents=True, exist_ok=True)
    wav = normalize_peak(np.asarray(wav, dtype=np.float32))
    if fmt == "wav":
        sf.write(str(path), wav, sr, subtype="PCM_16")
        return path
    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("Cần ffmpeg để xuất MP3. Hãy chọn định dạng WAV.")
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "in.wav")
        sf.write(src, wav, sr, subtype="PCM_16")
        codec = ["-codec:a", "libmp3lame", "-b:a", "192k"] if fmt == "mp3" else []
        _run([exe, "-y", "-loglevel", "error", "-i", src, *codec, str(path)])
    return path


def load_audio_mono(path: str | Path) -> Tuple[np.ndarray, int]:
    wav, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    return wav, sr


def ensure_wav(path: str | Path, out_dir: str | Path) -> Path:
    """Chuyển file audio bất kỳ (mp3, m4a, ogg…) sang WAV mono để làm giọng mẫu."""
    path = Path(path)
    out = Path(out_dir) / (path.stem + "_ref.wav")
    try:
        wav, sr = load_audio_mono(path)
        sf.write(str(out), wav, sr)
        return out
    except Exception:
        exe = ffmpeg_exe()
        if not exe:
            raise
        _run([exe, "-y", "-loglevel", "error", "-i", str(path), "-ac", "1", str(out)])
        return out
