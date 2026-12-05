import numpy as np
import pytest

from voiceclone import audio as A
from voiceclone.srt import parse_srt, to_srt
from voiceclone.voices import Consent, VoiceLibrary, slugify

SRT = """1
00:00:01,000 --> 00:00:03,500
<i>Xin chào</i> các bạn

2
00:00:04,000 --> 00:00:05,000
[Ngọc Linh] Câu thứ hai

3
00:00:07.000 --> 00:00:08.200
{\\an8}Dòng ba
dòng ba tiếp
"""


def test_parse_srt():
    cues = parse_srt(SRT)
    assert [c.index for c in cues] == [1, 2, 3]
    assert cues[0].start == 1.0 and cues[0].end == 3.5 and cues[0].text == "Xin chào các bạn"
    assert cues[2].text == "Dòng ba dòng ba tiếp" and abs(cues[2].duration - 1.2) < 1e-6
    assert parse_srt(to_srt(cues))[1].text == cues[1].text


def test_fit_and_timeline():
    sr = 16000
    tone = np.sin(np.linspace(0, 2000, sr * 3)).astype(np.float32)  # 3s
    out, f = A.fit_to_slot(tone, sr, 2.0, max_speed=1.6)
    assert f == pytest.approx(1.5) and abs(len(out) / sr - 2.0) < 0.1
    out, f = A.fit_to_slot(tone, sr, 1.0, max_speed=1.6)
    assert f == pytest.approx(1.6)
    track = A.place_on_timeline([(0.5, np.ones(sr, np.float32)), (1.0, np.ones(sr, np.float32) * 0.5)], sr, 3)
    assert len(track) >= 3 * sr and track[int(0.75 * sr)] == 1 and track[int(1.25 * sr)] == 0.5


def test_trim():
    sr = 16000
    w = np.concatenate([np.zeros(sr), np.ones(sr, np.float32) * 0.5, np.zeros(sr)])
    assert abs(len(A.trim_silence(w, sr)) / sr - 1.06) < 0.05


def test_library_requires_consent(tmp_path):
    lib = VoiceLibrary(tmp_path)
    ref = tmp_path / "r.wav"
    A.save_audio(np.zeros(16000, np.float32), 16000, ref)
    with pytest.raises(PermissionError):
        lib.save("A", np.zeros(4), None, ref, Consent(confirmed=False, owner="x"))
    m = lib.save("Giọng Đức", np.ones(4), np.arange(6), ref, Consent(confirmed=True, owner="Tôi"))
    assert m.slug == slugify("Giọng Đức") == "giong_duc"
    p = lib.load_preset("Giọng Đức")
    assert p["codes"].tolist() == list(range(6))
    assert lib.delete("Giọng Đức") and not lib.list()


def test_batch_output_names(tmp_path):
    from pathlib import Path

    from voiceclone.jobs import BatchItem, BatchOptions, output_path_for

    opts = BatchOptions(output_dir=tmp_path)
    taken = set()
    names = [output_path_for(BatchItem(Path(p)), opts, taken).name
             for p in ("a/demo.srt", "b/demo.txt", "c/demo.srt", "x.txt")]
    assert names == ["demo.wav", "demo_txt.wav", "demo_srt.wav", "x.wav"]


def test_license_roundtrip():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from voiceclone.licensing import sign, verify

    k = Ed25519PrivateKey.generate()
    priv = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    key = sign(priv, "AAAA-BBBB-CCCC-DDDD", "Khách A", days=30)
    assert verify(key, "AAAA-BBBB-CCCC-DDDD", pub).valid
    assert not verify(key, "AAAA-BBBB-CCCC-EEEE", pub).valid
    assert not verify(key[:-3] + "abc", "AAAA-BBBB-CCCC-DDDD", pub).valid
    assert not verify(sign(priv, "M", "x", days=-1), "M", pub).valid
