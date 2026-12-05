"""API cục bộ (FastAPI) để tool / website / automation khác gọi vào.

Mặc định chỉ nghe trên 127.0.0.1. Nếu đặt token thì mọi request phải gửi header `X-API-Key`.
"""
from __future__ import annotations

import io
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import __version__
from . import audio as A
from .engine import GenParams, SrtOptions, VoiceEngine
from .srt import parse_srt
from .voices import Consent

MEDIA = {"wav": "audio/wav", "mp3": "audio/mpeg"}


class TTSRequest(BaseModel):
    text: str = Field(..., description="Văn bản cần đọc. Dòng bắt đầu bằng [Tên giọng] để đổi giọng.")
    voice: Optional[str] = Field(None, description="Tên giọng (giọng có sẵn hoặc giọng đã clone)")
    format: str = "wav"
    speed: float = 1.0
    temperature: float = 0.8
    top_k: int = 25
    top_p: float = 0.95
    output_folder: Optional[str] = Field(None, description="Nếu có: lưu file vào đây và trả về đường dẫn thay vì audio")
    base_file_name: Optional[str] = None


class SrtRequest(BaseModel):
    srt: str = Field(..., description="Nội dung file SRT")
    voice: Optional[str] = None
    format: str = "wav"
    speed: float = 1.0
    timeline_match: bool = True
    max_speed: float = 1.6
    output_folder: Optional[str] = None
    base_file_name: Optional[str] = None


def _next_name(folder: Path, base: str, fmt: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    i = 1
    while (p := folder / f"{base}_{i:03d}.{fmt}").exists():
        i += 1
    return p


def create_app(engine: VoiceEngine, token: Optional[str] = None) -> FastAPI:
    app = FastAPI(title="Nam Voice Studio API", version=__version__)

    def auth(x_api_key: Optional[str] = Header(None)):
        if token and not (x_api_key and secrets.compare_digest(x_api_key, token)):
            raise HTTPException(401, "Sai hoặc thiếu X-API-Key")

    def _fmt(f: str) -> str:
        f = (f or "wav").lower()
        if f not in MEDIA:
            raise HTTPException(400, "format phải là wav hoặc mp3")
        return f

    def _respond(wav, sr, fmt, folder, base, extra: dict):
        if folder:
            p = A.save_audio(wav, sr, _next_name(Path(folder), base or "tts", fmt), fmt)
            return {"ok": True, "file": str(p), "duration": round(len(wav) / sr, 3), **extra}
        with tempfile.TemporaryDirectory() as td:
            p = A.save_audio(wav, sr, Path(td) / f"out.{fmt}", fmt)
            data = p.read_bytes()
        return Response(data, media_type=MEDIA[fmt], headers={"X-Duration": f"{len(wav) / sr:.3f}"})

    @app.get("/health")
    def health():
        return {"ok": True, "version": __version__, "model_loaded": engine.loaded, "backend": engine.backend}

    @app.get("/voices", dependencies=[Depends(auth)])
    def voices():
        return {"voices": engine.all_voices()}

    @app.post("/voices", dependencies=[Depends(auth)])
    async def add_voice(
        name: str = Form(...), file: UploadFile = File(...),
        consent: bool = Form(False, description="Xác nhận là chủ giọng / được chủ giọng cho phép"),
        owner: str = Form("", description="Tên chủ giọng"),
        relation: str = Form("self"), description: str = Form(""), denoise: bool = Form(True),
        overwrite: bool = Form(False),
    ):
        suffix = Path(file.filename or "ref.wav").suffix or ".wav"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / f"upload{suffix}"
            p.write_bytes(await file.read())
            try:
                meta = engine.clone_voice(
                    name, p, Consent(confirmed=consent, owner=owner, relation=relation,
                                     note="Tạo qua API"),
                    denoise=denoise, description=description, overwrite=overwrite)
            except PermissionError as e:
                raise HTTPException(403, str(e))
            except (ValueError, FileExistsError) as e:
                raise HTTPException(400, str(e))
        return {"ok": True, "voice": meta.name}

    @app.delete("/voices/{name}", dependencies=[Depends(auth)])
    def delete_voice(name: str):
        if not engine.delete_voice(name):
            raise HTTPException(404, "Không có giọng này")
        return {"ok": True}

    @app.post("/tts", dependencies=[Depends(auth)])
    def tts(req: TTSRequest):
        fmt = _fmt(req.format)
        params = GenParams(temperature=req.temperature, top_k=req.top_k, top_p=req.top_p, speed=req.speed)
        t = time.time()
        try:
            wav = engine.synthesize(req.text, req.voice, params)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return _respond(wav, engine.sample_rate, fmt, req.output_folder, req.base_file_name,
                        {"infer_time": round(time.time() - t, 3)})

    @app.post("/create", dependencies=[Depends(auth)])
    def create(body: dict):
        """Dạng gọn: {"source": "<giọng>", "text": "...", "outputFolder": "...", "baseFileName": "..."}"""
        req = TTSRequest(text=body.get("text", ""), voice=body.get("source") or body.get("voice"),
                         format=body.get("format", "wav"), speed=float(body.get("speed", 1.0)),
                         output_folder=body.get("outputFolder"), base_file_name=body.get("baseFileName"))
        return tts(req)

    @app.post("/srt", dependencies=[Depends(auth)])
    def srt(req: SrtRequest):
        fmt = _fmt(req.format)
        cues = parse_srt(req.srt)
        if not cues:
            raise HTTPException(400, "SRT không có dòng nào")
        res = engine.synthesize_srt(
            cues, req.voice, GenParams(speed=req.speed),
            SrtOptions(timeline_match=req.timeline_match, max_speed=req.max_speed))
        return _respond(res.audio, res.sample_rate, fmt, req.output_folder, req.base_file_name or "srt",
                        {"report": res.report})

    return app


class ApiServer:
    """Chạy API trong một luồng nền (dùng cho app desktop)."""

    def __init__(self, engine: VoiceEngine, host: str = "127.0.0.1", port: int = 27526, token: Optional[str] = None):
        self.engine, self.host, self.port, self.token = engine, host, port, token
        self._server = None
        self._thread: Optional[threading.Thread] = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        import uvicorn

        if self.running:
            return
        config = uvicorn.Config(create_app(self.engine, self.token), host=self.host, port=self.port,
                                log_level="warning", log_config=None)
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        for _ in range(100):
            if self._server.started or not self._thread.is_alive():
                break
            time.sleep(0.05)
        if not self._server.started:
            raise RuntimeError(f"Không mở được cổng {self.port} (có thể đang bị chương trình khác dùng).")

    def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout=5)
        self._thread = None
