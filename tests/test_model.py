"""Chạy với mô hình thật (chậm): RUN_MODEL_TESTS=1 pytest tests/test_model.py"""
import os
import threading

import numpy as np
import pytest
from fastapi.testclient import TestClient

from voiceclone import audio as A
from voiceclone.api import create_app
from voiceclone.engine import GenParams, SrtOptions, VoiceEngine
from voiceclone.srt import parse_srt
from voiceclone.voices import Consent, VoiceLibrary

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_MODEL_TESTS"), reason="cần tải mô hình")


@pytest.fixture(scope="module")
def engine(tmp_path_factory):
    return VoiceEngine(device="cpu", library=VoiceLibrary(tmp_path_factory.mktemp("voices"))).load()


def test_clone_tts_srt_api(engine, tmp_path):
    sr = engine.sample_rate
    ref = engine.synthesize("Xin chào, tôi đang ghi âm giọng mẫu để thử nhân bản giọng nói.", "Xuân Vĩnh")
    ref_path = A.save_audio(ref, sr, tmp_path / "ref.wav")
    with pytest.raises(PermissionError):
        engine.clone_voice("Thử", ref_path, Consent(confirmed=False, owner=""))
    engine.clone_voice("Giọng thử", ref_path, Consent(confirmed=True, owner="Người test"))
    assert "Giọng thử" in [v["id"] for v in engine.all_voices()]

    segs = engine.split_voice_segments("Mở đầu.\n[Ngọc Linh] Đoạn hai [cười].\n[không phải giọng] vẫn giữ", "Giọng thử")
    assert [s[0] for s in segs] == ["Giọng thử", "Ngọc Linh"] and "[không phải giọng]" in segs[1][1]

    srt = parse_srt("1\n00:00:00,500 --> 00:00:01,300\nCâu này khá dài so với thời lượng của dòng phụ đề.\n\n"
                    "2\n00:00:03,000 --> 00:00:06,000\n[Ngọc Linh] Câu ngắn.\n")
    res = engine.synthesize_srt(srt, "Giọng thử", GenParams(), SrtOptions(max_speed=1.6))
    assert abs(len(res.audio) / sr - 6.0) < 1.5
    r0, r1 = res.report
    assert r0["speed"] > 1.0 and r1["voice"] == "Ngọc Linh"
    # dòng 1 không được tràn qua dòng 2
    assert r0["audio_s"] <= 3.0 - 0.5 + 0.05

    client = TestClient(create_app(engine, token="abc"))
    assert client.get("/voices").status_code == 401
    h = {"X-API-Key": "abc"}
    r = client.post("/tts", json={"text": "Gọi qua API.", "voice": "Giọng thử"}, headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and len(r.content) > 10000
    r = client.post("/create", json={"source": "Ngọc Linh", "text": "Thử", "outputFolder": str(tmp_path), "baseFileName": "mmo"}, headers=h)
    assert r.json()["file"].endswith("mmo_001.wav")
    r = client.post("/voices", files={"file": ("a.wav", ref_path.read_bytes())}, data={"name": "x"}, headers=h)
    assert r.status_code == 403
