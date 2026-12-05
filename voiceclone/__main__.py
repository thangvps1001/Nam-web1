"""python -m voiceclone            → mở giao diện
python -m voiceclone api        → chỉ chạy API (không giao diện)
python -m voiceclone tts ...    → đọc văn bản từ dòng lệnh
python -m voiceclone srt ...    → đọc file SRT từ dòng lệnh"""
import sys


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in {"api", "tts", "srt", "voices", "-h", "--help"}:
        from .cli import main as cli_main

        return cli_main(sys.argv[1:])
    from .gui.app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
