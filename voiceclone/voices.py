"""Thư viện giọng đã clone: lưu file mẫu, đặc trưng giọng và thông tin đồng ý của chủ giọng."""
from __future__ import annotations

import json
import re
import shutil
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from .paths import voices_dir


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFD", name).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s or "voice"


@dataclass
class Consent:
    """Xác nhận quyền sử dụng giọng: bắt buộc khi clone."""

    confirmed: bool
    owner: str                 # tên chủ giọng
    relation: str = "self"     # "self" = giọng của chính tôi, "permission" = được chủ giọng cho phép
    note: str = ""
    at: float = field(default_factory=time.time)


@dataclass
class VoiceMeta:
    name: str
    slug: str
    description: str = ""
    gender: str = ""
    created: float = field(default_factory=time.time)
    source_file: str = ""
    consent: Optional[dict] = None


class VoiceLibrary:
    def __init__(self, root: Optional[Path] = None):
        self.root = Path(root) if root else voices_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        self._cache: Dict[str, dict] = {}

    def _dir(self, slug: str) -> Path:
        return self.root / slug

    def list(self) -> List[VoiceMeta]:
        out = []
        for d in sorted(self.root.iterdir()):
            mf = d / "meta.json"
            if d.is_dir() and mf.exists() and (d / "voice.npz").exists():
                try:
                    out.append(VoiceMeta(**json.loads(mf.read_text("utf-8"))))
                except Exception:
                    continue
        return out

    def names(self) -> List[str]:
        return [v.name for v in self.list()]

    def find(self, name: str) -> Optional[VoiceMeta]:
        for v in self.list():
            if v.name == name or v.slug == name:
                return v
        return None

    def exists(self, name: str) -> bool:
        return self.find(name) is not None

    def save(
        self,
        name: str,
        speaker_emb: np.ndarray,
        codes: Optional[np.ndarray],
        ref_audio: Path,
        consent: Consent,
        description: str = "",
        gender: str = "",
        overwrite: bool = False,
    ) -> VoiceMeta:
        name = name.strip()
        if not name:
            raise ValueError("Tên giọng không được để trống.")
        if not consent.confirmed or not consent.owner.strip():
            raise PermissionError(
                "Cần xác nhận bạn là chủ giọng hoặc đã được chủ giọng cho phép, và ghi tên chủ giọng."
            )
        existing = self.find(name)
        if existing and not overwrite:
            raise FileExistsError(f"Đã có giọng tên '{name}'.")
        slug = existing.slug if existing else slugify(name)
        base, i = slug, 2
        while not existing and self._dir(slug).exists():
            slug, i = f"{base}_{i}", i + 1
        d = self._dir(slug)
        d.mkdir(parents=True, exist_ok=True)
        np.savez(
            d / "voice.npz",
            speaker_emb=np.asarray(speaker_emb, dtype=np.float32),
            codes=np.asarray(codes if codes is not None else [], dtype=np.int64),
            has_codes=np.array(codes is not None),
        )
        ext = Path(ref_audio).suffix or ".wav"
        shutil.copyfile(ref_audio, d / f"reference{ext}")
        meta = VoiceMeta(
            name=name, slug=slug, description=description, gender=gender,
            source_file=Path(ref_audio).name, consent=asdict(consent),
        )
        (d / "meta.json").write_text(json.dumps(asdict(meta), ensure_ascii=False, indent=2), "utf-8")
        self._cache.pop(slug, None)
        return meta

    def load_preset(self, name: str) -> dict:
        """Trả về dict {speaker_emb, codes} dùng được làm `voice=` cho VieNeu."""
        meta = self.find(name)
        if meta is None:
            raise KeyError(name)
        if meta.slug not in self._cache:
            z = np.load(self._dir(meta.slug) / "voice.npz")
            codes = z["codes"] if bool(z["has_codes"]) else None
            self._cache[meta.slug] = {"speaker_emb": z["speaker_emb"], "codes": codes,
                                      "description": meta.description}
        return self._cache[meta.slug]

    def reference_path(self, name: str) -> Optional[Path]:
        meta = self.find(name)
        if not meta:
            return None
        hits = sorted(self._dir(meta.slug).glob("reference.*"))
        return hits[0] if hits else None

    def delete(self, name: str) -> bool:
        meta = self.find(name)
        if not meta:
            return False
        shutil.rmtree(self._dir(meta.slug), ignore_errors=True)
        self._cache.pop(meta.slug, None)
        return True
