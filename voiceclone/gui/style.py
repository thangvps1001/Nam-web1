DARK = """
* { font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size: 13px; color: #e8e9f3; }
QMainWindow, QWidget#page, QStackedWidget { background: #12131c; }
QWidget#sidebar { background: #0c0d14; }
QLabel#brand { font-size: 20px; font-weight: 700; color: #ffffff; padding: 6px 4px 2px 4px; }
QLabel#brandsub { color: #8b8fa8; font-size: 11px; padding: 0 4px 14px 4px; }
QLabel#h1 { font-size: 18px; font-weight: 700; color: #ffffff; }
QLabel#muted, QLabel#hint { color: #8b8fa8; }
QLabel#warn { color: #ffcf66; }
QPushButton#nav { text-align: left; padding: 10px 14px; border: none; border-radius: 8px; background: transparent; color: #b9bcd2; }
QPushButton#nav:hover { background: #1b1d2b; }
QPushButton#nav:checked { background: #5b5cf0; color: #ffffff; font-weight: 600; }
QGroupBox { border: 1px solid #262838; border-radius: 10px; margin-top: 14px; padding: 12px 10px 10px 10px; background: #171925; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #ffffff; font-weight: 600; }
QPushButton { background: #232536; border: 1px solid #30334a; border-radius: 7px; padding: 7px 12px; }
QPushButton:hover { background: #2c2f45; }
QPushButton:disabled { color: #5d6078; }
QPushButton#primary { background: #5b5cf0; border: none; color: white; font-weight: 600; padding: 9px 16px; }
QPushButton#primary:hover { background: #6d6ef5; }
QPushButton#primary:disabled { background: #34356b; color: #9a9bc4; }
QPushButton#danger { background: #4a1e28; border-color: #6b2a38; }
QPushButton#dropzone { border: 2px dashed #3d4063; border-radius: 10px; background: #141624; color: #8f92ff; font-size: 14px; }
QPushButton#dropzone:hover { border-color: #5b5cf0; }
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
  background: #0f1018; border: 1px solid #2a2d42; border-radius: 7px; padding: 6px; selection-background-color: #5b5cf0; }
QComboBox QAbstractItemView { background: #171925; border: 1px solid #2a2d42; selection-background-color: #5b5cf0; }
QTableWidget, QListWidget { background: #0f1018; border: 1px solid #2a2d42; border-radius: 7px; gridline-color: #22243a; alternate-background-color: #13141f; }
QHeaderView::section { background: #4b4cd6; color: white; padding: 6px; border: none; font-weight: 600; }
QTableWidget::item:selected, QListWidget::item:selected { background: #34366e; }
QProgressBar { background: #0f1018; border: 1px solid #2a2d42; border-radius: 6px; text-align: center; height: 16px; }
QProgressBar::chunk { background: #5b5cf0; border-radius: 6px; }
QSlider::groove:horizontal { height: 5px; background: #2a2d42; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #5bb8f0; border-radius: 2px; }
QSlider::handle:horizontal { background: #ffffff; width: 14px; margin: -5px 0; border-radius: 7px; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QStatusBar { background: #0c0d14; color: #8b8fa8; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #2e3148; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""
