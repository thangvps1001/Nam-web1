"""Điểm vào cho bản .exe (PyInstaller)."""
import multiprocessing
import os
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # Bản đóng gói không có console: ghi log ra file để tiện hỗ trợ khách.
    if getattr(sys, "frozen", False) and sys.stdout is None:
        from voiceclone.paths import data_dir

        log = open(os.path.join(data_dir(), "app.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    from voiceclone.__main__ import main

    sys.exit(main())
