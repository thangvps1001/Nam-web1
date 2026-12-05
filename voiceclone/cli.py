"""Dòng lệnh: chạy API, đọc văn bản, đọc SRT."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import audio as A
from .engine import GenParams, SrtOptions, VoiceEngine
from .srt import load_srt, read_text_file


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="voiceclone", description="Nam Voice Studio — dòng lệnh")
    p.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("api", help="chạy API cục bộ")
    a.add_argument("--host", default="127.0.0.1")
    a.add_argument("--port", type=int, default=27526)
    a.add_argument("--token", default=None, help="khoá X-API-Key (khuyên dùng nếu mở ra ngoài 127.0.0.1)")
    t = sub.add_parser("tts", help="đọc văn bản")
    t.add_argument("text", help="văn bản hoặc đường dẫn file .txt")
    t.add_argument("-v", "--voice")
    t.add_argument("-o", "--out", default="out.wav")
    t.add_argument("--speed", type=float, default=1.0)
    s = sub.add_parser("srt", help="đọc file SRT theo timeline")
    s.add_argument("file")
    s.add_argument("-v", "--voice")
    s.add_argument("-o", "--out")
    s.add_argument("--max-speed", type=float, default=1.6)
    s.add_argument("--no-timeline", action="store_true")
    sub.add_parser("voices", help="liệt kê giọng")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    engine = VoiceEngine(device=args.device)

    if args.cmd == "api":
        import uvicorn

        from .api import create_app

        engine.load()
        uvicorn.run(create_app(engine, args.token), host=args.host, port=args.port)
        return 0
    engine.load()
    if args.cmd == "voices":
        for v in engine.all_voices():
            print(f"{v['kind']:7} {v['id']}")
        return 0
    if args.cmd == "tts":
        text = read_text_file(args.text) if Path(args.text).is_file() else args.text
        wav = engine.synthesize(text, args.voice, GenParams(speed=args.speed),
                                progress=lambda d, t, m: print(m, file=sys.stderr))
        print(A.save_audio(wav, engine.sample_rate, args.out))
        return 0
    if args.cmd == "srt":
        res = engine.synthesize_srt(load_srt(args.file), args.voice, GenParams(),
                                    SrtOptions(timeline_match=not args.no_timeline, max_speed=args.max_speed),
                                    progress=lambda d, t, m: print(m, file=sys.stderr))
        out = args.out or str(Path(args.file).with_suffix(".wav"))
        print(A.save_audio(res.audio, res.sample_rate, out))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
