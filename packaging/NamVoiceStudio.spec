# -*- mode: python ; coding: utf-8 -*-
# Build:  pyinstaller packaging/NamVoiceStudio.spec --noconfirm
# Kết quả: dist/NamVoiceStudio/NamVoiceStudio.exe (dạng thư mục — nén zip để phát hành)
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas, binaries, hidden = [], [], []
for pkg in ("vieneu", "vieneu_utils", "sea_g2p", "kaldi_native_fbank", "soxr", "imageio_ffmpeg",
            "onnxruntime", "tokenizers", "perth"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
hidden += collect_submodules("uvicorn") + collect_submodules("voiceclone")
pub = os.path.join(ROOT, "voiceclone", "license_pub.pem")
if os.path.exists(pub):
    datas.append((pub, "voiceclone"))
for f in ("THIRD_PARTY_NOTICES.md",):
    datas.append((os.path.join(ROOT, f), "."))
icon_png = os.path.join(ROOT, "voiceclone", "gui", "icon.png")
if os.path.exists(icon_png):
    datas.append((icon_png, "voiceclone/gui"))
icon_ico = os.path.join(ROOT, "packaging", "icon.ico")

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["gradio", "gradio_client", "matplotlib", "pandas", "IPython", "jupyter", "tkinter",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="NamVoiceStudio",
    console=False,
    icon=icon_ico if os.path.exists(icon_ico) else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="NamVoiceStudio")
