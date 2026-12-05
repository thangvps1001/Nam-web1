"""Widget dùng chung: chạy tác vụ nền, trình phát audio, ô thả file."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QStyle, QVBoxLayout, QWidget,
)


class _Signals(QObject):
    progress = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str)


class Task(QRunnable):
    """Chạy `fn(progress, cancel)` ở luồng nền, báo kết quả về luồng giao diện."""

    def __init__(self, fn: Callable, on_done=None, on_fail=None, on_progress=None):
        super().__init__()
        self.fn = fn
        self.cancel = threading.Event()
        self.signals = _Signals()
        if on_done:
            self.signals.done.connect(on_done)
        if on_fail:
            self.signals.failed.connect(on_fail)
        if on_progress:
            self.signals.progress.connect(on_progress)

    def run(self):
        try:
            res = self.fn(lambda d, t, m: self.signals.progress.emit(d, t, m), self.cancel)
            self.signals.done.emit(res)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.signals.failed.emit(f"{type(e).__name__}: {e}" if not str(e) else str(e))

    def start(self) -> "Task":
        QThreadPool.globalInstance().start(self)
        return self


def open_path(path: str | Path) -> None:
    path = str(path)
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def reveal(path: str | Path) -> None:
    p = Path(path)
    if sys.platform == "win32" and p.is_file():
        subprocess.Popen(["explorer", "/select,", str(p)])
    else:
        open_path(p if p.is_dir() else p.parent)


def fmt_s(s: float) -> str:
    s = max(0, int(s))
    return f"{s // 60:02d}:{s % 60:02d}"


class AudioPlayer(QWidget):
    """Thanh phát audio gọn: play/pause/stop + kéo tua."""

    def __init__(self, title: str = "Nghe thử", parent=None):
        super().__init__(parent)
        self._player = None
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

            self._player = QMediaPlayer(self)
            self._out = QAudioOutput(self)
            self._player.setAudioOutput(self._out)
            self._player.positionChanged.connect(self._pos)
            self._player.durationChanged.connect(self._dur)
        except Exception:  # noqa: BLE001 — máy không có backend multimedia
            self._player = None
        self.title = QLabel(f"<b>{title}</b>")
        self.file = QLabel("Chưa có audio")
        self.file.setObjectName("muted")
        st = self.style()
        self.btn_play = QPushButton(st.standardIcon(QStyle.SP_MediaPlay), "")
        self.btn_pause = QPushButton(st.standardIcon(QStyle.SP_MediaPause), "")
        self.btn_stop = QPushButton(st.standardIcon(QStyle.SP_MediaStop), "")
        self.btn_open = QPushButton("Mở thư mục")
        for b in (self.btn_play, self.btn_pause, self.btn_stop):
            b.setFixedWidth(40)
        self.slider = QSlider(Qt.Horizontal)
        self.time = QLabel("00:00 / 00:00")
        self.btn_play.clicked.connect(lambda: self._player and self._player.play())
        self.btn_pause.clicked.connect(lambda: self._player and self._player.pause())
        self.btn_stop.clicked.connect(lambda: self._player and self._player.stop())
        self.slider.sliderMoved.connect(lambda v: self._player and self._player.setPosition(v))
        self.btn_open.clicked.connect(lambda: self._path and reveal(self._path))
        self._path: Optional[str] = None
        top = QHBoxLayout()
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.file)
        row = QHBoxLayout()
        for w in (self.btn_play, self.btn_pause, self.btn_stop):
            row.addWidget(w)
        row.addWidget(self.slider, 1)
        row.addWidget(self.time)
        row.addWidget(self.btn_open)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addLayout(row)
        self.setObjectName("player")

    def load(self, path: str | Path, autoplay: bool = True) -> None:
        self._path = str(path)
        self.file.setText(Path(path).name)
        if self._player:
            self._player.stop()
            self._player.setSource(QUrl.fromLocalFile(str(path)))
            if autoplay:
                self._player.play()

    def _pos(self, ms):
        self.slider.setValue(ms)
        self.time.setText(f"{fmt_s(ms / 1000)} / {fmt_s(self.slider.maximum() / 1000)}")

    def _dur(self, ms):
        self.slider.setRange(0, ms)
        self.time.setText(f"00:00 / {fmt_s(ms / 1000)}")


class DropZone(QPushButton):
    """Ô thả file / bấm để chọn file."""

    files_dropped = Signal(list)

    def __init__(self, text: str, filters: str, exts: List[str], multi: bool = False, parent=None):
        super().__init__(text, parent)
        self.setObjectName("dropzone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(86)
        self.filters, self.exts, self.multi = filters, [e.lower() for e in exts], multi
        self.clicked.connect(self._pick)

    def _pick(self):
        if self.multi:
            files, _ = QFileDialog.getOpenFileNames(self, "Chọn file", "", self.filters)
        else:
            f, _ = QFileDialog.getOpenFileName(self, "Chọn file", "", self.filters)
            files = [f] if f else []
        if files:
            self.files_dropped.emit(files)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls()]
        files = [f for f in files if Path(f).suffix.lower() in self.exts]
        if files:
            self.files_dropped.emit(files if self.multi else files[:1])
