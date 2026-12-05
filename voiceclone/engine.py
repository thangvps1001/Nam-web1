"""Bộ máy tổng hợp giọng: bọc VieNeu-TTS, thêm clone giọng có lưu trữ, đọc SRT theo timeline, đọc TXT."""
from __future__ import annotations

import logging
import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import audio as A
from .paths import setup_model_cache
from .srt import Cue
from .voices import Consent, VoiceLibrary, VoiceMeta

log = logging.getLogger(__name__)

ProgressFn = Callable[[int, int, str], None]   # (đã xong, tổng, thông điệp)


class Cancelled(Exception):
    pass


@dataclass
class GenParams:
    temperature: float = 0.8
    top_k: int = 25
    top_p: float = 0.95
    repetition_penalty: float = 1.2
    max_chars: int = 256
    speed: float = 1.0           # tốc độ đọc chung (1.0 = tự nhiên)
    denoise: bool = True         # khử nhiễu audio mẫu khi clone trực tiếp
    watermark: bool = True       # watermark AI không nghe thấy (nếu có cài resemble-perth)

    def sampling(self) -> dict:
        return dict(
            temperature=self.temperature, top_k=int(self.top_k), top_p=self.top_p,
            repetition_penalty=self.repetition_penalty, max_chars=int(self.max_chars),
            apply_watermark=self.watermark,
        )


@dataclass
class SrtOptions:
    timeline_match: bool = True     # tự chỉnh tốc độ cho khớp thời lượng từng dòng
    max_speed: float = 1.6          # tăng tốc tối đa khi câu đọc dài hơn dòng phụ đề
    allow_overflow: bool = True     # cho phép tràn sang khoảng trống trước dòng kế
    trim: bool = True               # cắt khoảng lặng đầu/cuối từng câu
    per_cue_files: bool = False     # xuất thêm mỗi dòng một file


@dataclass
class SrtResult:
    audio: np.ndarray
    sample_rate: int
    cue_audio: List[np.ndarray]
    report: List[dict] = field(default_factory=list)   # mỗi dòng: tốc độ đã dùng, có bị cắt không…


_VOICE_TAG = re.compile(r"^\s*\[([^\]]{1,60})\]\s*")


class VoiceEngine:
    """An toàn khi gọi từ nhiều luồng (GUI, API): mọi lần gọi mô hình đều qua một khoá."""

    def __init__(self, device: str = "auto", precision: str = "fp32", library: Optional[VoiceLibrary] = None):
        self.device = device
        self.precision = precision
        self.library = library or VoiceLibrary()
        self._tts = None
        self._lock = threading.RLock()
        self._load_lock = threading.Lock()
        self.sample_rate = 48_000

    # ── nạp mô hình ────────────────────────────────────────────────────────
    @property
    def loaded(self) -> bool:
        return self._tts is not None

    @property
    def backend(self) -> str:
        return getattr(self._tts, "backend", "?") if self._tts else "chưa nạp"

    def load(self) -> "VoiceEngine":
        with self._load_lock:
            if self._tts is None:
                setup_model_cache()
                from vieneu import Vieneu

                t = time.time()
                kw = {"device": self.device}
                if self.device == "cpu":
                    kw["backend"] = "onnx"
                    kw["precision"] = self.precision
                self._tts = Vieneu(mode="v3turbo", **kw)
                self.sample_rate = self._tts.sample_rate
                log.info("Đã nạp mô hình (%s) trong %.1fs", self.backend, time.time() - t)
        return self

    @property
    def tts(self):
        return self.load()._tts

    # ── giọng ──────────────────────────────────────────────────────────────
    def preset_voices(self) -> List[Tuple[str, str]]:
        """[(nhãn hiển thị, id)] các giọng có sẵn của mô hình."""
        return list(self.tts.list_preset_voices())

    def all_voices(self) -> List[dict]:
        out = [{"id": m.name, "label": f"🎙 {m.name} (giọng clone)", "kind": "clone"} for m in self.library.list()]
        out += [{"id": vid, "label": label, "kind": "preset"} for label, vid in self.preset_voices()]
        return out

    def is_voice(self, name: str) -> bool:
        if self.library.exists(name):
            return True
        return self.tts.resolve_voice_name(name) is not None

    def _voice_arg(self, voice: Optional[str]):
        if not voice:
            return None
        if self.library.exists(voice):
            return self.library.load_preset(voice)
        if self.tts.resolve_voice_name(voice) is None:
            raise ValueError(f"Không tìm thấy giọng '{voice}'.")
        return voice

    def clone_voice(
        self, name: str, ref_audio: str | Path, consent: Consent, denoise: bool = True,
        description: str = "", gender: str = "", overwrite: bool = False,
    ) -> VoiceMeta:
        """Tạo giọng mới từ đoạn mẫu (khuyên dùng 3–10 giây, nói rõ, ít tạp âm)."""
        if not consent.confirmed or not consent.owner.strip():
            raise PermissionError("Cần xác nhận quyền sử dụng giọng trước khi clone.")
        if self.library.exists(name) and not overwrite:
            raise FileExistsError(f"Đã có giọng tên '{name}'.")
        with tempfile.TemporaryDirectory() as td:
            wav_path = A.ensure_wav(ref_audio, td)
            wav, sr = A.load_audio_mono(wav_path)
            dur = len(wav) / sr
            if dur < 1.0:
                raise ValueError(f"Đoạn mẫu quá ngắn ({dur:.1f}s). Cần ít nhất 2–3 giây.")
            if dur > 30:
                wav = wav[: 15 * sr]   # mô hình chỉ cần vài giây; cắt bớt cho nhanh
                import soundfile as sf

                sf.write(str(wav_path), wav, sr)
            with self._lock:
                emb, codes = self.tts.encode_reference(str(wav_path), denoise=denoise)
            return self.library.save(
                name, emb, codes, Path(ref_audio), consent,
                description=description, gender=gender, overwrite=overwrite,
            )

    def delete_voice(self, name: str) -> bool:
        return self.library.delete(name)

    # ── đọc văn bản ────────────────────────────────────────────────────────
    def _infer(self, text: str, voice: Optional[str], params: GenParams, ref_audio: Optional[str] = None) -> np.ndarray:
        kw = params.sampling()
        if ref_audio:
            kw.update(ref_audio=str(ref_audio), denoise=params.denoise)
        else:
            kw["voice"] = self._voice_arg(voice)
        with self._lock:
            wav = self.tts.infer(text, **kw)
        return np.asarray(wav, dtype=np.float32)

    def _infer_many(self, texts: Sequence[str], voice: Optional[str], params: GenParams) -> List[np.ndarray]:
        if not texts:
            return []
        with self._lock:
            wavs = self.tts.infer_batch(list(texts), voice=self._voice_arg(voice), **params.sampling())
        return [np.asarray(w, dtype=np.float32) for w in wavs]

    def split_voice_segments(self, text: str, default_voice: Optional[str]) -> List[Tuple[Optional[str], str]]:
        """Dòng bắt đầu bằng [Tên giọng] sẽ đổi sang giọng đó cho tới khi gặp thẻ giọng khác.

        Thẻ không phải tên giọng (ví dụ [cười]) được giữ nguyên trong văn bản.
        """
        segs: List[Tuple[Optional[str], List[str]]] = [(default_voice, [])]
        for line in text.replace("\r\n", "\n").split("\n"):
            m = _VOICE_TAG.match(line)
            if m and self.is_voice(m.group(1).strip()):
                segs.append((m.group(1).strip(), []))
                line = line[m.end():]
            segs[-1][1].append(line)
        out = []
        for v, lines in segs:
            t = "\n".join(lines).strip()
            if t:
                out.append((v, t))
        return out

    def synthesize(
        self, text: str, voice: Optional[str] = None, params: Optional[GenParams] = None,
        ref_audio: Optional[str] = None, progress: Optional[ProgressFn] = None,
        cancel: Optional[threading.Event] = None, paragraph_gap: float = 0.35,
    ) -> np.ndarray:
        """Đọc văn bản dài: chia theo đoạn (hỗ trợ thẻ [Tên giọng]), đọc từng phần rồi ghép."""
        params = params or GenParams()
        if ref_audio:
            segs = [(None, text.strip())]
        else:
            segs = self.split_voice_segments(text, voice)
        # chia nhỏ thêm theo đoạn văn để báo tiến độ & không giữ quá nhiều trong bộ nhớ
        pieces: List[Tuple[Optional[str], str]] = []
        for v, t in segs:
            buf = ""
            for para in re.split(r"\n\s*\n", t):
                para = para.strip()
                if not para:
                    continue
                if buf and len(buf) + len(para) > 1500:
                    pieces.append((v, buf))
                    buf = ""
                buf = f"{buf}\n\n{para}" if buf else para
            if buf:
                pieces.append((v, buf))
        wavs = []
        for i, (v, t) in enumerate(pieces):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if progress:
                progress(i, len(pieces), f"Đang đọc phần {i + 1}/{len(pieces)}")
            wavs.append(self._infer(t, v, params, ref_audio=ref_audio))
        if progress:
            progress(len(pieces), len(pieces), "Xong")
        out = A.concat(wavs, self.sample_rate, gap_s=paragraph_gap)
        return A.change_speed(out, self.sample_rate, params.speed)

    # ── đọc SRT ────────────────────────────────────────────────────────────
    def synthesize_srt(
        self, cues: Sequence[Cue], default_voice: Optional[str] = None,
        params: Optional[GenParams] = None, opts: Optional[SrtOptions] = None,
        progress: Optional[ProgressFn] = None, cancel: Optional[threading.Event] = None,
        batch: int = 16,
    ) -> SrtResult:
        params = params or GenParams()
        opts = opts or SrtOptions()
        sr = self.sample_rate
        cues = list(cues)
        total = len(cues)
        raw: Dict[int, np.ndarray] = {}

        # gom các dòng theo giọng để GPU đọc theo lô
        groups: Dict[Optional[str], List[int]] = {}
        for i, c in enumerate(cues):
            v, t = c.voice or default_voice, c.text
            m = _VOICE_TAG.match(t)
            if m and self.is_voice(m.group(1).strip()):
                v, t = m.group(1).strip(), t[m.end():]
            c.extra["say"] = t.strip()
            c.extra["voice_used"] = v
            groups.setdefault(v, []).append(i)

        done = 0
        for v, idxs in groups.items():
            idxs = [i for i in idxs if cues[i].extra["say"]]
            for k in range(0, len(idxs), batch):
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                part = idxs[k:k + batch]
                if progress:
                    progress(done, total, f"Đang đọc dòng {done + 1}–{done + len(part)}/{total}")
                for i, w in zip(part, self._infer_many([cues[i].extra["say"] for i in part], v, params)):
                    raw[i] = w
                done += len(part)
        if progress:
            progress(total, total, "Đang dựng timeline…")

        clips, cue_audio, report = [], [], []
        for i, c in enumerate(cues):
            w = raw.get(i, np.zeros(0, dtype=np.float32))
            if opts.trim:
                w = A.trim_silence(w, sr)
            w = A.change_speed(w, sr, params.speed)
            factor = 1.0
            truncated = False
            if opts.timeline_match and w.size:
                nxt = cues[i + 1].start if i + 1 < len(cues) else None
                slot = c.duration
                w, factor = A.fit_to_slot(w, sr, slot, max_speed=opts.max_speed)
                limit = (nxt - c.start) if (opts.allow_overflow and nxt is not None) else (
                    None if (opts.allow_overflow and nxt is None) else slot)
                if limit is not None and len(w) / sr > limit + 0.02:
                    w = w[: int(limit * sr)]
                    truncated = True
            w = A.fade(w, sr)
            clips.append((c.start, w))
            cue_audio.append(w)
            report.append({
                "index": c.index, "start": c.start, "end": c.end, "voice": c.extra.get("voice_used"),
                "audio_s": round(len(w) / sr, 3), "speed": round(factor, 3), "truncated": truncated,
            })
        total_s = cues[-1].end if cues else 0.0
        track = A.place_on_timeline(clips, sr, total_s=total_s)
        if progress:
            progress(total, total, "Xong")
        return SrtResult(audio=track, sample_rate=sr, cue_audio=cue_audio, report=report)
