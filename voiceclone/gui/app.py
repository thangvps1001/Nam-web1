"""Giao diện desktop Nam Voice Studio (PySide6)."""
from __future__ import annotations

import logging
import secrets
import sys
import time
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
    QSpinBox, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .. import APP_NAME, __version__
from .. import audio as A
from ..api import ApiServer
from ..config import AppConfig
from ..engine import GenParams, SrtOptions, VoiceEngine
from ..jobs import BatchItem, BatchOptions, run_batch
from ..srt import Cue, fmt_time, load_srt
from ..voices import Consent
from .style import DARK
from .widgets import AudioPlayer, DropZone, Task, open_path, reveal

log = logging.getLogger(__name__)
AUDIO_FILTER = "Audio (*.wav *.mp3 *.m4a *.flac *.ogg *.aac *.wma)"
AUDIO_EXTS = [".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".wma"]


def group(title: str, *widgets_or_layouts, layout=None) -> QGroupBox:
    g = QGroupBox(title)
    lay = layout or QVBoxLayout()
    for w in widgets_or_layouts:
        (lay.addLayout if hasattr(w, "addWidget") and not isinstance(w, QWidget) else lay.addWidget)(w)
    g.setLayout(lay)
    return g


def hint(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("hint")
    l.setWordWrap(True)
    return l


class Ctx:
    """Thứ dùng chung giữa các trang."""

    def __init__(self, win: "MainWindow"):
        self.win = win
        self.cfg = AppConfig.load()
        self.engine = VoiceEngine(device=self.cfg.device, precision=self.cfg.cpu_precision)
        self.api: Optional[ApiServer] = None

    def params(self) -> GenParams:
        c = self.cfg
        return GenParams(temperature=c.temperature, top_k=c.top_k, top_p=c.top_p, speed=c.speed,
                         watermark=c.watermark)

    def require_model(self) -> bool:
        if not self.engine.loaded:
            QMessageBox.information(self.win, APP_NAME, "Mô hình đang được nạp, vui lòng đợi vài giây rồi thử lại.")
            return False
        return True

    def busy(self, on: bool, msg: str = "") -> None:
        self.win.set_busy(on, msg)

    def error(self, msg: str) -> None:
        self.busy(False)
        QMessageBox.warning(self.win, APP_NAME, msg)


class VoiceCombo(QComboBox):
    def __init__(self, ctx: Ctx, allow_default: bool = False, parent=None):
        super().__init__(parent)
        self.ctx, self.allow_default = ctx, allow_default
        self.setMinimumWidth(260)
        ctx.win.voices_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cur = self.currentData()
        self.blockSignals(True)
        self.clear()
        if self.allow_default:
            self.addItem("(Giọng mặc định)", None)
        if self.ctx.engine.loaded:
            for v in self.ctx.engine.all_voices():
                self.addItem(v["label"], v["id"])
        else:
            self.addItem("Đang nạp mô hình…", None)
        i = self.findData(cur) if cur else -1
        if i < 0 and not self.allow_default and self.ctx.cfg.default_voice:
            i = self.findData(self.ctx.cfg.default_voice)
        self.setCurrentIndex(max(0, i))
        self.blockSignals(False)

    def voice(self) -> Optional[str]:
        return self.currentData()


# ── Hộp thoại clone giọng ────────────────────────────────────────────────────
class CloneDialog(QDialog):
    def __init__(self, ctx: Ctx, ref_path: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Clone giọng mới")
        self.setMinimumWidth(560)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Ví dụ: Giọng của tôi")
        self.file = QLineEdit(ref_path or "")
        pick = QPushButton("Chọn audio…")
        pick.clicked.connect(self._pick)
        frow = QHBoxLayout()
        frow.addWidget(self.file, 1)
        frow.addWidget(pick)
        self.desc = QLineEdit()
        self.gender = QComboBox()
        self.gender.addItems(["", "Nam", "Nữ"])
        self.denoise = QCheckBox("Khử nhiễu audio mẫu")
        self.denoise.setChecked(True)
        self.owner = QLineEdit()
        self.owner.setPlaceholderText("Họ tên người sở hữu giọng nói")
        self.r_self = QRadioButton("Đây là giọng của chính tôi")
        self.r_perm = QRadioButton("Tôi đã được chủ giọng đồng ý cho phép clone")
        self.r_self.setChecked(True)
        self.consent = QCheckBox("Tôi xác nhận có quyền sử dụng giọng nói này và sẽ không dùng để mạo danh,\n"
                                 "lừa đảo hay gây hiểu lầm. Nội dung đăng công khai sẽ được ghi rõ là giọng AI.")
        form = QFormLayout()
        form.addRow("Tên giọng *", self.name)
        form.addRow("Audio mẫu *", frow)
        form.addRow("", hint("Nên dùng 3–10 giây, một người nói, rõ ràng, ít tạp âm và không có nhạc nền."))
        form.addRow("Mô tả", self.desc)
        form.addRow("Giới tính", self.gender)
        form.addRow("", self.denoise)
        cons = QVBoxLayout()
        cons.addWidget(QLabel("Chủ giọng *"))
        cons.addWidget(self.owner)
        cons.addWidget(self.r_self)
        cons.addWidget(self.r_perm)
        cons.addWidget(self.consent)
        box = group("Quyền sử dụng giọng nói", cons)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Clone giọng")
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(box)
        lay.addWidget(bb)

    def _pick(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn audio mẫu", "", AUDIO_FILTER)
        if f:
            self.file.setText(f)
            if not self.name.text():
                self.name.setText(Path(f).stem)

    def _ok(self):
        if not self.name.text().strip() or not Path(self.file.text()).is_file():
            QMessageBox.warning(self, APP_NAME, "Cần nhập tên giọng và chọn file audio mẫu.")
            return
        if not self.owner.text().strip() or not self.consent.isChecked():
            QMessageBox.warning(self, APP_NAME, "Cần ghi tên chủ giọng và tích ô xác nhận quyền sử dụng giọng nói.")
            return
        if not self.ctx.require_model():
            return
        name, path = self.name.text().strip(), self.file.text()
        consent = Consent(confirmed=True, owner=self.owner.text().strip(),
                          relation="self" if self.r_self.isChecked() else "permission")
        overwrite = False
        if self.ctx.engine.library.exists(name):
            if QMessageBox.question(self, APP_NAME, f"Đã có giọng '{name}'. Ghi đè?") != QMessageBox.Yes:
                return
            overwrite = True
        self.setEnabled(False)
        self.ctx.busy(True, f"Đang clone giọng '{name}'…")

        def work(progress, cancel):
            return self.ctx.engine.clone_voice(name, path, consent, denoise=self.denoise.isChecked(),
                                               description=self.desc.text(), gender=self.gender.currentText(),
                                               overwrite=overwrite)

        def done(meta):
            self.ctx.busy(False, f"Đã lưu giọng '{meta.name}'")
            self.ctx.win.voices_changed.emit()
            self.created = meta.name
            self.accept()

        def fail(msg):
            self.setEnabled(True)
            self.ctx.error(msg)

        self._task = Task(work, done, fail).start()


# ── Trang: Text to Speech / Studio ───────────────────────────────────────────
class StudioPage(QWidget):
    def __init__(self, ctx: Ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(
            "Nhập văn bản cần đọc…\n\nMẹo: một dòng bắt đầu bằng [Tên giọng] sẽ đổi sang giọng đó, ví dụ:\n"
            "[Ngọc Linh] Chào anh, hôm nay thế nào?\n[Xuân Vĩnh] Anh khoẻ, cảm ơn em.")
        self.text.setPlainText("Chị bất ngờ gọi cho tôi vào một ngày mưa Sài Gòn.")
        self.count = QLabel("")
        self.count.setObjectName("muted")
        self.text.textChanged.connect(lambda: self.count.setText(f"{len(self.text.toPlainText())} ký tự"))
        open_txt = QPushButton("Mở file .txt…")
        open_txt.clicked.connect(self._open_txt)
        trow = QHBoxLayout()
        trow.addWidget(open_txt)
        trow.addStretch()
        trow.addWidget(self.count)

        # nguồn giọng
        self.voice = VoiceCombo(ctx)
        self.quick = QCheckBox("Clone nhanh từ file mẫu (không lưu)")
        self.ref = DropZone("Thả audio mẫu vào đây (3–10 giây)\nhoặc bấm để chọn", AUDIO_FILTER, AUDIO_EXTS)
        self.ref.files_dropped.connect(self._set_ref)
        self.ref_label = QLabel("")
        self.ref_label.setObjectName("muted")
        self.ref_path: Optional[str] = None
        self.ref_player = AudioPlayer("Audio mẫu")
        save_voice = QPushButton("Lưu thành giọng…")
        save_voice.clicked.connect(self._save_voice)
        self.ref.setEnabled(False)
        self.quick.toggled.connect(lambda on: (self.ref.setEnabled(on), self.voice.setEnabled(not on)))
        vrow = QHBoxLayout()
        vrow.addWidget(QLabel("Giọng đọc"))
        vrow.addWidget(self.voice, 1)
        quick_row = QHBoxLayout()
        quick_row.addWidget(self.quick)
        quick_row.addStretch()
        quick_row.addWidget(save_voice)

        # tham số + xuất
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.5, 2.0)
        self.speed.setSingleStep(0.05)
        self.speed.setValue(ctx.cfg.speed)
        self.temp = QDoubleSpinBox()
        self.temp.setRange(0.1, 1.5)
        self.temp.setSingleStep(0.05)
        self.temp.setValue(ctx.cfg.temperature)
        self.fmt = QComboBox()
        self.fmt.addItems(["wav", "mp3"])
        self.fmt.setCurrentText(ctx.cfg.out_format)
        self.base = QLineEdit("tts")
        self.out_dir = QLineEdit(ctx.cfg.output_dir)
        pick = QPushButton("Chọn…")
        pick.clicked.connect(self._pick_out)
        orow = QHBoxLayout()
        orow.addWidget(self.out_dir, 1)
        orow.addWidget(pick)
        grid = QGridLayout()
        grid.addWidget(QLabel("Tốc độ"), 0, 0)
        grid.addWidget(self.speed, 0, 1)
        grid.addWidget(QLabel("Độ biến hoá (temperature)"), 0, 2)
        grid.addWidget(self.temp, 0, 3)
        grid.addWidget(QLabel("Định dạng"), 1, 0)
        grid.addWidget(self.fmt, 1, 1)
        grid.addWidget(QLabel("Tên file gốc"), 1, 2)
        grid.addWidget(self.base, 1, 3)
        grid.addWidget(QLabel("Thư mục đầu ra"), 2, 0)
        grid.addLayout(orow, 2, 1, 1, 3)

        self.go = QPushButton("Tạo giọng nói")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self._generate)
        self.stats = QLabel("")
        self.stats.setObjectName("muted")
        self.player = AudioPlayer("Kết quả")

        left = QVBoxLayout()
        left.addWidget(group("Văn bản cần đọc", self.text, trow), 1)
        right = QVBoxLayout()
        right.addWidget(group("Nguồn giọng", vrow, quick_row, self.ref, self.ref_label, self.ref_player))
        right.addWidget(group("Thiết lập && xuất file", grid))
        right.addWidget(self.go)
        right.addWidget(self.stats)
        right.addWidget(group("", self.player))
        right.addStretch()
        lay = QHBoxLayout(self)
        lay.addLayout(left, 5)
        lay.addLayout(right, 4)

    def _open_txt(self):
        f, _ = QFileDialog.getOpenFileName(self, "Mở văn bản", "", "Văn bản (*.txt)")
        if f:
            from ..srt import read_text_file

            self.text.setPlainText(read_text_file(f))
            self.base.setText(Path(f).stem)

    def _set_ref(self, files):
        self.ref_path = files[0]
        try:
            wav, sr = A.load_audio_mono(self.ref_path)
            d = len(wav) / sr
            warn = "  ⚠ nên 3–10 giây" if d < 2.5 or d > 15 else ""
            self.ref_label.setText(f"{Path(self.ref_path).name} · {d:.1f}s{warn}")
        except Exception:
            self.ref_label.setText(Path(self.ref_path).name)
        self.ref_player.load(self.ref_path, autoplay=False)

    def _save_voice(self):
        dlg = CloneDialog(self.ctx, self.ref_path, self)
        if dlg.exec() == QDialog.Accepted:
            self.quick.setChecked(False)
            i = self.voice.findData(getattr(dlg, "created", None))
            if i >= 0:
                self.voice.setCurrentIndex(i)

    def _pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "Thư mục đầu ra", self.out_dir.text())
        if d:
            self.out_dir.setText(d)
            self.ctx.cfg.output_dir = d
            self.ctx.cfg.save()

    def _generate(self):
        text = self.text.toPlainText().strip()
        if not text:
            return
        if not self.ctx.require_model():
            return
        quick = self.quick.isChecked()
        if quick and not self.ref_path:
            QMessageBox.information(self, APP_NAME, "Hãy chọn file audio mẫu để clone nhanh.")
            return
        if quick and QMessageBox.question(
                self, APP_NAME, "Bạn xác nhận có quyền sử dụng giọng nói trong file mẫu này "
                "(giọng của bạn hoặc đã được chủ giọng cho phép)?") != QMessageBox.Yes:
            return
        params = self.ctx.params()
        params.speed, params.temperature = self.speed.value(), self.temp.value()
        voice, ref = (None, self.ref_path) if quick else (self.voice.voice(), None)
        fmt, out_dir, base = self.fmt.currentText(), Path(self.out_dir.text()), self.base.text().strip() or "tts"
        self.go.setEnabled(False)
        self.ctx.busy(True, "Đang tạo giọng nói…")
        t0 = time.time()

        def work(progress, cancel):
            wav = self.ctx.engine.synthesize(text, voice, params, ref_audio=ref, progress=progress, cancel=cancel)
            i = 1
            while (p := out_dir / f"{base}_{i:03d}.{fmt}").exists():
                i += 1
            return A.save_audio(wav, self.ctx.engine.sample_rate, p, fmt), len(wav) / self.ctx.engine.sample_rate

        def done(res):
            path, dur = res
            took = time.time() - t0
            self.go.setEnabled(True)
            self.ctx.busy(False, f"Đã lưu {path}")
            self.stats.setText(f"Độ dài audio {dur:.1f}s · thời gian tạo {took:.1f}s · RTF {took / max(dur, 0.01):.2f}")
            self.player.load(path)

        def fail(msg):
            self.go.setEnabled(True)
            self.ctx.error(msg)

        self._task = Task(work, done, fail, self.ctx.win.progress).start()


# ── Trang: Đọc SRT ───────────────────────────────────────────────────────────
class SrtPage(QWidget):
    COLS = ["#", "Bắt đầu", "Kết thúc", "Thời lượng", "Nội dung", "Giọng", "Tốc độ"]

    def __init__(self, ctx: Ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        self.cues: List[Cue] = []
        self.srt_path: Optional[Path] = None
        self.drop = DropZone("Thả file .srt vào đây hoặc bấm để chọn", "Phụ đề (*.srt)", [".srt"])
        self.drop.setMinimumHeight(56)
        self.drop.files_dropped.connect(lambda f: self.load(f[0]))
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(4, QHeaderView.Stretch)
        for c in (0, 1, 2, 3, 5, 6):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.itemChanged.connect(self._edited)
        self.info = QLabel("Chưa chọn file SRT.")
        self.info.setObjectName("muted")

        self.default_voice = VoiceCombo(ctx)
        self.assign_voice = VoiceCombo(ctx, allow_default=True)
        assign = QPushButton("Gán cho dòng đang chọn")
        assign.clicked.connect(self._assign)
        self.timeline = QCheckBox("Khớp timeline (tự tăng tốc khi câu dài hơn dòng phụ đề)")
        self.timeline.setChecked(ctx.cfg.srt_timeline_match)
        self.max_speed = QDoubleSpinBox()
        self.max_speed.setRange(1.0, 3.0)
        self.max_speed.setSingleStep(0.1)
        self.max_speed.setValue(ctx.cfg.srt_max_speed)
        self.overflow = QCheckBox("Cho tràn sang khoảng trống trước dòng kế tiếp")
        self.overflow.setChecked(True)
        self.per_cue = QCheckBox("Xuất thêm mỗi dòng một file")
        self.per_cue.setChecked(ctx.cfg.srt_per_cue_files)
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.5, 2.0)
        self.speed.setSingleStep(0.05)
        self.speed.setValue(ctx.cfg.speed)
        self.fmt = QComboBox()
        self.fmt.addItems(["wav", "mp3"])
        self.fmt.setCurrentText(ctx.cfg.out_format)
        form = QFormLayout()
        form.addRow("Giọng mặc định", self.default_voice)
        arow = QHBoxLayout()
        arow.addWidget(self.assign_voice, 1)
        arow.addWidget(assign)
        form.addRow("Giọng theo dòng", arow)
        form.addRow("", hint("Cũng có thể gõ [Tên giọng] ở đầu nội dung dòng phụ đề. "
                             "Bấm đúp vào ô nội dung để sửa lời đọc."))
        form.addRow("", self.timeline)
        form.addRow("Tăng tốc tối đa", self.max_speed)
        form.addRow("", self.overflow)
        form.addRow("Tốc độ đọc chung", self.speed)
        form.addRow("Định dạng", self.fmt)
        form.addRow("", self.per_cue)
        self.go = QPushButton("Bắt đầu tạo âm thanh SRT")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self._generate)
        self.stop = QPushButton("Dừng")
        self.stop.setEnabled(False)
        self.stop.clicked.connect(lambda: self._task and self._task.cancel.set())
        brow = QHBoxLayout()
        brow.addWidget(self.go, 1)
        brow.addWidget(self.stop)
        self.player = AudioPlayer("Âm thanh SRT")
        self._task = None

        left = QVBoxLayout()
        left.addWidget(self.drop)
        left.addWidget(self.table, 1)
        left.addWidget(self.info)
        right = QVBoxLayout()
        right.addWidget(group("Giọng đọc && timeline", form))
        right.addLayout(brow)
        right.addWidget(group("", self.player))
        right.addStretch()
        lay = QHBoxLayout(self)
        lay.addLayout(left, 6)
        lay.addLayout(right, 4)

    def load(self, path: str):
        try:
            self.cues = load_srt(path)
        except Exception as e:  # noqa: BLE001
            self.ctx.error(f"Không đọc được SRT: {e}")
            return
        self.srt_path = Path(path)
        self._fill()

    def _fill(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.cues))
        for r, c in enumerate(self.cues):
            vals = [str(c.index), fmt_time(c.start), fmt_time(c.end), f"{c.duration:.2f}s", c.text,
                    c.voice or "(mặc định)", ""]
            for col, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if col != 4:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(r, col, it)
        self.table.blockSignals(False)
        total = self.cues[-1].end if self.cues else 0
        self.info.setText(f"{self.srt_path.name if self.srt_path else ''} · {len(self.cues)} dòng · "
                          f"dài {fmt_time(total)}")

    def _edited(self, it: QTableWidgetItem):
        if it.column() == 4 and it.row() < len(self.cues):
            self.cues[it.row()].text = it.text()

    def _assign(self):
        v = self.assign_voice.voice()
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            QMessageBox.information(self, APP_NAME, "Hãy chọn (bôi đen) các dòng cần gán giọng.")
            return
        for r in rows:
            self.cues[r].voice = v
            self.table.item(r, 5).setText(v or "(mặc định)")

    def _generate(self):
        if not self.cues:
            QMessageBox.information(self, APP_NAME, "Hãy chọn file SRT trước.")
            return
        if not self.ctx.require_model():
            return
        params = self.ctx.params()
        params.speed = self.speed.value()
        opts = SrtOptions(timeline_match=self.timeline.isChecked(), max_speed=self.max_speed.value(),
                          allow_overflow=self.overflow.isChecked(), per_cue_files=self.per_cue.isChecked())
        fmt = self.fmt.currentText()
        out_dir = Path(self.ctx.cfg.output_dir)
        stem = self.srt_path.stem if self.srt_path else "srt"
        cues, voice = self.cues, self.default_voice.voice()
        self.go.setEnabled(False)
        self.stop.setEnabled(True)
        self.ctx.busy(True, "Đang đọc SRT…")

        def work(progress, cancel):
            res = self.ctx.engine.synthesize_srt(cues, voice, params, opts, progress=progress, cancel=cancel)
            out = A.save_audio(res.audio, res.sample_rate, out_dir / f"{stem}_voice.{fmt}", fmt)
            if opts.per_cue_files:
                d = out_dir / f"{stem}_dong"
                for c, w in zip(cues, res.cue_audio):
                    A.save_audio(w, res.sample_rate, d / f"{c.index:04d}.{fmt}", fmt)
            return out, res.report

        def done(res):
            out, report = res
            for r, rep in enumerate(report):
                cell = self.table.item(r, 6)
                txt = f"x{rep['speed']:.2f}" + (" ✂" if rep["truncated"] else "")
                cell.setText(txt)
                if rep["truncated"] or rep["speed"] >= opts.max_speed - 0.01:
                    cell.setForeground(Qt.yellow)
            cut = sum(1 for r in report if r["truncated"])
            self._finish(f"Đã lưu {out}" + (f" · {cut} dòng bị cắt bớt vì quá dài" if cut else ""))
            self.player.load(out)

        def fail(msg):
            self._finish("")
            if msg != "Cancelled":
                self.ctx.error(msg)

        self._task = Task(work, done, fail, self.ctx.win.progress).start()

    def _finish(self, msg):
        self.go.setEnabled(True)
        self.stop.setEnabled(False)
        self.ctx.busy(False, msg)


# ── Trang: Chạy lô ───────────────────────────────────────────────────────────
class BatchPage(QWidget):
    COLS = ["#", "Tên file", "Loại", "Giọng", "Trạng thái", "Thời lượng", "Kết quả"]

    def __init__(self, ctx: Ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        self.items: List[BatchItem] = []
        self.drop = DropZone("Thả nhiều file .srt / .txt vào đây hoặc bấm để chọn",
                             "SRT / TXT (*.srt *.txt)", [".srt", ".txt"], multi=True)
        self.drop.setMinimumHeight(56)
        self.drop.files_dropped.connect(self.add_files)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        h = self.table.horizontalHeader()
        for c in range(len(self.COLS)):
            h.setSectionResizeMode(c, QHeaderView.Stretch if c == 1 else QHeaderView.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._open_result)
        rm = QPushButton("Xoá dòng chọn")
        rm.clicked.connect(self._remove)
        clear = QPushButton("Xoá tất cả")
        clear.clicked.connect(lambda: (self.items.clear(), self._fill()))
        trow = QHBoxLayout()
        trow.addWidget(rm)
        trow.addWidget(clear)
        trow.addStretch()

        self.default_voice = VoiceCombo(ctx)
        self.assign_voice = VoiceCombo(ctx, allow_default=True)
        assign = QPushButton("Gán cho file đang chọn")
        assign.clicked.connect(self._assign)
        self.timeline = QCheckBox("SRT: khớp timeline")
        self.timeline.setChecked(ctx.cfg.srt_timeline_match)
        self.max_speed = QDoubleSpinBox()
        self.max_speed.setRange(1.0, 3.0)
        self.max_speed.setSingleStep(0.1)
        self.max_speed.setValue(ctx.cfg.srt_max_speed)
        self.fmt = QComboBox()
        self.fmt.addItems(["wav", "mp3"])
        self.fmt.setCurrentText(ctx.cfg.out_format)
        self.out_dir = QLineEdit(ctx.cfg.output_dir)
        pick = QPushButton("Chọn…")
        pick.clicked.connect(self._pick_out)
        orow = QHBoxLayout()
        orow.addWidget(self.out_dir, 1)
        orow.addWidget(pick)
        form = QFormLayout()
        form.addRow("Giọng mặc định", self.default_voice)
        arow = QHBoxLayout()
        arow.addWidget(self.assign_voice, 1)
        arow.addWidget(assign)
        form.addRow("Giọng riêng", arow)
        form.addRow("", self.timeline)
        form.addRow("Tăng tốc tối đa", self.max_speed)
        form.addRow("Định dạng", self.fmt)
        form.addRow("Thư mục đầu ra", orow)
        form.addRow("", hint("File TXT: tự chia đoạn, đọc rồi ghép thành một file. "
                             "Dòng bắt đầu bằng [Tên giọng] sẽ đổi giọng."))
        self.go = QPushButton("Bắt đầu chạy lô")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self._run)
        self.stop = QPushButton("Dừng")
        self.stop.setEnabled(False)
        self.stop.clicked.connect(lambda: self._task and self._task.cancel.set())
        brow = QHBoxLayout()
        brow.addWidget(self.go, 1)
        brow.addWidget(self.stop)
        self.cur = QLabel("")
        self.cur.setObjectName("muted")
        self._task = None
        left = QVBoxLayout()
        left.addWidget(self.drop)
        left.addWidget(self.table, 1)
        left.addLayout(trow)
        right = QVBoxLayout()
        right.addWidget(group("Thiết lập", form))
        right.addLayout(brow)
        right.addWidget(self.cur)
        right.addStretch()
        lay = QHBoxLayout(self)
        lay.addLayout(left, 6)
        lay.addLayout(right, 4)

    def add_files(self, files):
        have = {str(i.path) for i in self.items}
        for f in files:
            if f not in have:
                self.items.append(BatchItem(Path(f)))
        self._fill()

    def _fill(self):
        self.table.setRowCount(len(self.items))
        for r, it in enumerate(self.items):
            self._row(r, it)

    def _row(self, r, it: BatchItem):
        vals = [str(r + 1), it.path.name, it.kind, it.voice or "(mặc định)",
                it.status + (f": {it.error}" if it.error else ""),
                f"{it.seconds:.1f}s" if it.seconds else "", it.output.name if it.output else ""]
        for c, v in enumerate(vals):
            cell = QTableWidgetItem(v)
            if c == 4 and it.status == "Lỗi":
                cell.setForeground(Qt.red)
            elif c == 4 and it.status == "Xong":
                cell.setForeground(Qt.green)
            self.table.setItem(r, c, cell)

    def _remove(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            del self.items[r]
        self._fill()

    def _assign(self):
        v = self.assign_voice.voice()
        for r in {i.row() for i in self.table.selectedIndexes()}:
            self.items[r].voice = v
        self._fill()

    def _pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "Thư mục đầu ra", self.out_dir.text())
        if d:
            self.out_dir.setText(d)

    def _open_result(self, r, c):
        if r < len(self.items) and self.items[r].output:
            reveal(self.items[r].output)

    def _run(self):
        if not self.items:
            QMessageBox.information(self, APP_NAME, "Hãy thêm file SRT/TXT.")
            return
        if not self.ctx.require_model():
            return
        for it in self.items:
            it.status, it.error, it.output, it.seconds = "Chờ", "", None, 0.0
        self._fill()
        opts = BatchOptions(
            output_dir=Path(self.out_dir.text()), fmt=self.fmt.currentText(),
            default_voice=self.default_voice.voice(), params=self.ctx.params(),
            srt=SrtOptions(timeline_match=self.timeline.isChecked(), max_speed=self.max_speed.value()))
        self.go.setEnabled(False)
        self.stop.setEnabled(True)
        self.ctx.busy(True, "Đang chạy lô…")
        items = self.items

        def work(progress, cancel):
            def on_item(i, it):
                progress(-1, i, "")       # tín hiệu cập nhật dòng

            def on_prog(i, d, t, m):
                progress(d, t, f"File {i + 1}/{len(items)}: {m}")

            return run_batch(self.ctx.engine, items, opts, on_item, on_prog, cancel)

        def prog(d, t, m):
            if d == -1:
                self._row(t, items[t])
            else:
                self.cur.setText(m)
                self.ctx.win.progress(d, t, m)

        def done(res):
            ok = sum(1 for i in res if i.status == "Xong")
            self._fill()
            self.go.setEnabled(True)
            self.stop.setEnabled(False)
            self.cur.setText(f"Hoàn tất {ok}/{len(res)} file → {opts.output_dir}")
            self.ctx.busy(False, f"Chạy lô xong: {ok}/{len(res)} file")

        def fail(msg):
            self.go.setEnabled(True)
            self.stop.setEnabled(False)
            self.ctx.error(msg)

        self._task = Task(work, done, fail, prog).start()


# ── Trang: Thư viện giọng ────────────────────────────────────────────────────
class VoicesPage(QWidget):
    COLS = ["Tên giọng", "Mô tả", "Chủ giọng", "Xác nhận", "Ngày tạo"]

    def __init__(self, ctx: Ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        add = QPushButton("+ Clone giọng mới")
        add.setObjectName("primary")
        add.clicked.connect(self._add)
        play = QPushButton("Nghe audio mẫu")
        play.clicked.connect(self._play_ref)
        test = QPushButton("Đọc thử")
        test.clicked.connect(self._test)
        default = QPushButton("Đặt làm mặc định")
        default.clicked.connect(self._default)
        rm = QPushButton("Xoá giọng")
        rm.setObjectName("danger")
        rm.clicked.connect(self._delete)
        folder = QPushButton("Mở thư mục giọng")
        folder.clicked.connect(lambda: open_path(self.ctx.engine.library.root))
        row = QHBoxLayout()
        for b in (add, play, test, default, folder):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(rm)
        self.test_text = QLineEdit("Xin chào, đây là giọng đọc được tạo bằng trí tuệ nhân tạo.")
        self.player = AudioPlayer("Nghe")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Giọng đã clone", objectName="h1"))
        lay.addWidget(hint("Mỗi giọng lưu kèm thông tin chủ giọng và xác nhận quyền sử dụng. "
                           "Ngoài ra mô hình có sẵn khoảng 25 giọng đọc được phép dùng thương mại."))
        lay.addLayout(row)
        lay.addWidget(self.table, 1)
        trow = QHBoxLayout()
        trow.addWidget(QLabel("Câu đọc thử"))
        trow.addWidget(self.test_text, 1)
        lay.addLayout(trow)
        lay.addWidget(group("", self.player))
        ctx.win.voices_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        vs = self.ctx.engine.library.list()
        self.table.setRowCount(len(vs))
        for r, v in enumerate(vs):
            c = v.consent or {}
            rel = {"self": "Giọng của tôi", "permission": "Được cho phép"}.get(c.get("relation"), "")
            vals = [v.name, v.description, c.get("owner", ""), rel,
                    time.strftime("%d/%m/%Y %H:%M", time.localtime(v.created))]
            for col, val in enumerate(vals):
                self.table.setItem(r, col, QTableWidgetItem(val))

    def _sel(self) -> Optional[str]:
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        if not it:
            QMessageBox.information(self, APP_NAME, "Hãy chọn một giọng trong danh sách.")
        return it.text() if it else None

    def _add(self):
        CloneDialog(self.ctx, parent=self).exec()

    def _play_ref(self):
        n = self._sel()
        p = n and self.ctx.engine.library.reference_path(n)
        if p:
            self.player.load(p)

    def _default(self):
        n = self._sel()
        if n:
            self.ctx.cfg.default_voice = n
            self.ctx.cfg.save()
            self.ctx.win.voices_changed.emit()
            self.ctx.busy(False, f"Giọng mặc định: {n}")

    def _test(self):
        n = self._sel()
        if not n or not self.ctx.require_model():
            return
        text = self.test_text.text().strip() or "Xin chào."
        self.ctx.busy(True, f"Đang đọc thử giọng {n}…")
        import tempfile

        out = Path(tempfile.gettempdir()) / f"namvoice_test_{int(time.time())}.wav"

        def work(p, c):
            wav = self.ctx.engine.synthesize(text, n, self.ctx.params())
            return A.save_audio(wav, self.ctx.engine.sample_rate, out)

        self._task = Task(work, lambda p: (self.ctx.busy(False, ""), self.player.load(p)),
                          self.ctx.error).start()

    def _delete(self):
        n = self._sel()
        if n and QMessageBox.question(self, APP_NAME, f"Xoá giọng '{n}'?") == QMessageBox.Yes:
            self.ctx.engine.delete_voice(n)
            self.ctx.win.voices_changed.emit()


# ── Trang: API ───────────────────────────────────────────────────────────────
class ApiPage(QWidget):
    def __init__(self, ctx: Ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(ctx.cfg.api_port)
        self.token = QLineEdit(ctx.cfg.api_token)
        self.token.setPlaceholderText("Để trống = không cần khoá")
        gen = QPushButton("Tạo khoá")
        gen.clicked.connect(lambda: self.token.setText(secrets.token_urlsafe(18)))
        self.auto = QCheckBox("Tự bật API khi mở ứng dụng")
        self.auto.setChecked(ctx.cfg.api_autostart)
        self.state = QLabel("Đang tắt")
        self.on = QPushButton("Bật API")
        self.on.setObjectName("primary")
        self.off = QPushButton("Tắt API")
        self.on.clicked.connect(self.start)
        self.off.clicked.connect(self.stop)
        trow = QHBoxLayout()
        trow.addWidget(self.token, 1)
        trow.addWidget(gen)
        brow = QHBoxLayout()
        brow.addWidget(self.state, 1)
        brow.addWidget(self.on)
        brow.addWidget(self.off)
        form = QFormLayout()
        form.addRow("Cổng (port)", self.port)
        form.addRow("Khoá API (X-API-Key)", trow)
        form.addRow("", self.auto)
        form.addRow("Trạng thái", brow)
        self.doc = QPlainTextEdit()
        self.doc.setReadOnly(True)
        self.doc.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("API cục bộ", objectName="h1"))
        lay.addWidget(hint("Cho phép tool khác, website hay automation gọi vào. Chỉ nhận kết nối từ chính máy này "
                           "(127.0.0.1)."))
        lay.addWidget(group("Máy chủ", form))
        lay.addWidget(group("Cách gọi", self.doc), 1)
        self._update_doc()
        self.port.valueChanged.connect(self._update_doc)
        self.token.textChanged.connect(self._update_doc)

    def _update_doc(self):
        base = f"http://127.0.0.1:{self.port.value()}"
        key = f' -H "X-API-Key: {self.token.text()}"' if self.token.text() else ""
        self.doc.setPlainText(f"""GET  {base}/health                 kiểm tra trạng thái
GET  {base}/voices                 danh sách giọng
POST {base}/tts                    đọc văn bản → trả về file audio (hoặc lưu vào output_folder)
POST {base}/create                 dạng gọn: source, text, outputFolder, baseFileName
POST {base}/srt                    đọc nội dung SRT theo timeline
POST {base}/voices                 clone giọng mới (multipart: name, file, owner, consent=true)
DELETE {base}/voices/<tên>         xoá giọng
Tài liệu tương tác: {base}/docs

Ví dụ (Windows CMD / PowerShell dùng curl.exe):
curl -X POST {base}/tts{key} -H "Content-Type: application/json" ^
     -d "{{\\"text\\": \\"Xin chào\\", \\"voice\\": \\"Ngọc Linh\\", \\"format\\": \\"mp3\\"}}" -o out.mp3

curl -X POST {base}/create{key} -H "Content-Type: application/json" ^
     -d "{{\\"source\\": \\"Ngọc Linh\\", \\"text\\": \\"Xin chào\\", \\"outputFolder\\": \\"D:/VOICE/output\\", \\"baseFileName\\": \\"mmo\\"}}"

Python:
import requests
r = requests.post("{base}/tts", json={{"text": "Xin chào", "voice": "Ngọc Linh"}},
                  headers={{"X-API-Key": "{self.token.text()}"}})
open("out.wav", "wb").write(r.content)
""")

    def _save(self):
        c = self.ctx.cfg
        c.api_port, c.api_token, c.api_autostart = self.port.value(), self.token.text().strip(), self.auto.isChecked()
        c.save()

    def start(self):
        self._save()
        self.stop()
        try:
            self.ctx.api = ApiServer(self.ctx.engine, port=self.port.value(), token=self.token.text().strip() or None)
            self.ctx.api.start()
            self.state.setText(f"Đang chạy · http://127.0.0.1:{self.port.value()}")
            self.ctx.win.statusBar().showMessage("Đã bật API", 4000)
        except Exception as e:  # noqa: BLE001
            self.ctx.api = None
            self.ctx.error(str(e))

    def stop(self):
        if self.ctx.api:
            self.ctx.api.stop()
            self.ctx.api = None
        self.state.setText("Đang tắt")


# ── Trang: Cài đặt ───────────────────────────────────────────────────────────
class SettingsPage(QWidget):
    def __init__(self, ctx: Ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        c = ctx.cfg
        self.device = QComboBox()
        for label, val in (("Tự động (khuyên dùng)", "auto"), ("GPU NVIDIA (CUDA)", "cuda"), ("CPU", "cpu")):
            self.device.addItem(label, val)
        self.device.setCurrentIndex(max(0, self.device.findData(c.device)))
        self.prec = QComboBox()
        self.prec.addItem("fp32 — chất lượng tối đa", "fp32")
        self.prec.addItem("int8 — nhanh hơn ~3 lần (CPU đời mới)", "int8")
        self.prec.setCurrentIndex(max(0, self.prec.findData(c.cpu_precision)))
        self.top_k = QSpinBox()
        self.top_k.setRange(1, 200)
        self.top_k.setValue(c.top_k)
        self.top_p = QDoubleSpinBox()
        self.top_p.setRange(0.1, 1.0)
        self.top_p.setSingleStep(0.05)
        self.top_p.setValue(c.top_p)
        self.temp = QDoubleSpinBox()
        self.temp.setRange(0.1, 1.5)
        self.temp.setSingleStep(0.05)
        self.temp.setValue(c.temperature)
        self.watermark = QCheckBox("Chèn watermark AI không nghe thấy vào audio (cần gói resemble-perth)")
        self.watermark.setChecked(c.watermark)
        self.out_dir = QLineEdit(c.output_dir)
        self.model = QLabel("")
        save = QPushButton("Lưu cài đặt")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        form = QFormLayout()
        form.addRow("Thiết bị chạy", self.device)
        form.addRow("Độ chính xác (CPU)", self.prec)
        form.addRow("", hint("Đổi thiết bị chạy cần mở lại ứng dụng."))
        form.addRow("Temperature", self.temp)
        form.addRow("Top-k", self.top_k)
        form.addRow("Top-p", self.top_p)
        form.addRow("", self.watermark)
        form.addRow("Thư mục đầu ra", self.out_dir)
        info = QVBoxLayout()
        info.addWidget(self.model)
        info.addWidget(hint(
            "Mô hình: VieNeu-TTS v3 Turbo (Apache-2.0) — được phép dùng thương mại, kể cả các giọng có sẵn. "
            "Khi phân phối lại phải giữ thông báo bản quyền (xem THIRD_PARTY_NOTICES.md).\n"
            "Lưu ý pháp lý: chỉ clone giọng của bạn hoặc giọng đã được chủ giọng đồng ý. Luật Trí tuệ nhân tạo "
            "(hiệu lực 01/03/2026) yêu cầu gắn nhãn nội dung AI mô phỏng người thật; YouTube/TikTok cũng yêu cầu "
            "công khai nội dung tổng hợp."))
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Cài đặt", objectName="h1"))
        lay.addWidget(group("Mô hình && tham số", form))
        lay.addWidget(group("Thông tin", info))
        lay.addWidget(save)
        lay.addStretch()

    def refresh_model(self):
        e = self.ctx.engine
        dev = ""
        try:
            import torch

            if torch.cuda.is_available():
                dev = f" · GPU: {torch.cuda.get_device_name(0)}"
        except Exception:
            pass
        from .. import licensing as L

        lic = ("\n" + L.load_saved().describe()) if L.enforcement_enabled() else ""
        self.model.setText(f"Trạng thái mô hình: {'đã nạp' if e.loaded else 'chưa nạp'} · backend: {e.backend}{dev}"
                           f"\nMã máy: {L.machine_id()}{lic}")

    def _save(self):
        c = self.ctx.cfg
        c.device, c.cpu_precision = self.device.currentData(), self.prec.currentData()
        c.temperature, c.top_k, c.top_p = self.temp.value(), self.top_k.value(), self.top_p.value()
        c.watermark, c.output_dir = self.watermark.isChecked(), self.out_dir.text()
        c.save()
        self.ctx.win.statusBar().showMessage("Đã lưu cài đặt", 3000)


# ── Kích hoạt bản quyền (chỉ khi bản build có kèm khoá công khai) ─────────────
class LicenseDialog(QDialog):
    def __init__(self, reason: str, parent=None):
        super().__init__(parent)
        from .. import licensing as L

        self.L = L
        self.setWindowTitle(f"Kích hoạt {APP_NAME}")
        self.setMinimumWidth(520)
        self.mid = QLineEdit(L.machine_id())
        self.mid.setReadOnly(True)
        copy = QPushButton("Sao chép")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.mid.text()))
        row = QHBoxLayout()
        row.addWidget(self.mid, 1)
        row.addWidget(copy)
        self.key = QPlainTextEdit()
        self.key.setPlaceholderText("Dán key bản quyền vào đây")
        self.key.setFixedHeight(80)
        self.msg = QLabel(reason, objectName="warn")
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Kích hoạt")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Gửi <b>mã máy</b> dưới đây cho người bán để nhận key:"))
        lay.addLayout(row)
        lay.addWidget(self.key)
        lay.addWidget(self.msg)
        lay.addWidget(bb)

    def _ok(self):
        info = self.L.activate(self.key.toPlainText())
        if info.valid:
            self.accept()
        else:
            self.msg.setText(info.reason)


def check_license(parent=None) -> bool:
    from .. import licensing as L

    if not L.enforcement_enabled():
        return True
    info = L.load_saved()
    if info.valid:
        return True
    return LicenseDialog(info.reason, parent).exec() == QDialog.Accepted


# ── Cửa sổ chính ─────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    voices_changed = Signal()

    def __init__(self, load_model: bool = True):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1360, 840)
        self.ctx = Ctx(self)
        side = QWidget(objectName="sidebar")
        side.setFixedWidth(210)
        sl = QVBoxLayout(side)
        sl.addWidget(QLabel("🎙 Nam Voice", objectName="brand"))
        sl.addWidget(QLabel("Clone giọng · Text to Speech", objectName="brandsub"))
        self.stack = QStackedWidget()
        self.pages = [
            ("Text to Speech", StudioPage(self.ctx)),
            ("Đọc SRT", SrtPage(self.ctx)),
            ("Chạy lô SRT/TXT", BatchPage(self.ctx)),
            ("Thư viện giọng", VoicesPage(self.ctx)),
            ("API", ApiPage(self.ctx)),
            ("Cài đặt", SettingsPage(self.ctx)),
        ]
        grp = QButtonGroup(self)
        for i, (name, page) in enumerate(self.pages):
            b = QPushButton(name, objectName="nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, i=i: self.stack.setCurrentIndex(i))
            grp.addButton(b)
            sl.addWidget(b)
            self.stack.addWidget(page)
            if i == 0:
                b.setChecked(True)
        sl.addStretch()
        self.dev_label = QLabel("", objectName="muted")
        self.dev_label.setWordWrap(True)
        sl.addWidget(self.dev_label)
        central = QWidget()
        cl = QHBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(side)
        wrap = QWidget(objectName="page")
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 14, 16, 10)
        wl.addWidget(self.stack)
        cl.addWidget(wrap, 1)
        self.setCentralWidget(central)
        self.bar = QProgressBar()
        self.bar.setMaximumWidth(260)
        self.bar.setVisible(False)
        self.statusBar().addPermanentWidget(self.bar)
        if load_model:
            QTimer.singleShot(100, self.load_model)

    # trạng thái bận / tiến độ
    def set_busy(self, on: bool, msg: str = "") -> None:
        self.bar.setVisible(on)
        if on:
            self.bar.setRange(0, 0)
        if msg:
            self.statusBar().showMessage(msg, 0 if on else 8000)

    def progress(self, done: int, total: int, msg: str) -> None:
        if total > 0 and done >= 0:
            self.bar.setRange(0, total)
            self.bar.setValue(done)
        if msg:
            self.statusBar().showMessage(msg)

    def load_model(self):
        self.set_busy(True, "Đang nạp mô hình… (lần đầu sẽ tải khoảng 1–2 GB, vui lòng đợi)")

        def work(p, c):
            return self.ctx.engine.load()

        def done(_):
            self.set_busy(False, f"Sẵn sàng · backend: {self.ctx.engine.backend}")
            self.dev_label.setText(f"Mô hình: VieNeu v3 Turbo\nBackend: {self.ctx.engine.backend}")
            self.voices_changed.emit()
            self.pages[5][1].refresh_model()
            if self.ctx.cfg.api_autostart:
                self.pages[4][1].start()

        def fail(msg):
            self.set_busy(False, "Nạp mô hình thất bại")
            QMessageBox.critical(self, APP_NAME, f"Không nạp được mô hình:\n{msg}\n\n"
                                 "Kiểm tra kết nối mạng (lần đầu cần tải mô hình) rồi mở lại ứng dụng.")

        self._load_task = Task(work, done, fail).start()

    def closeEvent(self, e):
        if self.ctx.api:
            self.ctx.api.stop()
        super().closeEvent(e)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NamVoiceStudio")
        except Exception:
            pass
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(DARK)
    icon = Path(__file__).with_name("icon.png")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    if not check_license():
        return 0
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
