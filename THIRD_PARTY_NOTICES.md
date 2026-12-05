# Thông báo bản quyền bên thứ ba

Nam Voice Studio dùng các thành phần mã nguồn mở dưới đây. Khi phân phối lại (kể cả bán), phải giữ nguyên file này.

| Thành phần | Giấy phép | Nguồn |
|---|---|---|
| VieNeu-TTS v3 Turbo: mô hình, giọng có sẵn, thư viện `vieneu` | Apache-2.0 | https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo · https://github.com/pnnbao97/VieNeu-TTS |
| MOSS-Audio-Tokenizer-Nano và bản ONNX (codec âm thanh) | Apache-2.0 | https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano · https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX |
| sea-g2p (chuyển chữ sang âm vị) | xem gói trên PyPI | https://pypi.org/project/sea-g2p/ |
| ONNX Runtime | MIT | https://github.com/microsoft/onnxruntime |
| PyTorch (bản GPU) | BSD-3-Clause | https://pytorch.org |
| Qt for Python (PySide6) | LGPL-3.0 | https://www.qt.io/qt-for-python |
| FastAPI / Uvicorn | MIT / BSD-3-Clause | https://fastapi.tiangolo.com |
| FFmpeg (qua imageio-ffmpeg) | LGPL/GPL tuỳ bản build | https://ffmpeg.org |
| resemble-perth (watermark) | MIT | https://github.com/resemble-ai/Perth |

Theo thẻ mô hình VieNeu-TTS v3 Turbo: trọng số và các giọng có sẵn được phân phối theo Apache-2.0, audio tạo ra
được dùng cho nội dung thương mại hoặc có kiếm tiền. Văn bản giấy phép Apache-2.0: https://www.apache.org/licenses/LICENSE-2.0

**PySide6 (LGPL-3.0):** bản .exe đóng gói thư viện Qt dưới dạng DLL riêng, người dùng có thể thay thế. Không được
gộp tĩnh Qt vào file thực thi.

**FFmpeg:** imageio-ffmpeg đi kèm một bản FFmpeg dựng sẵn. Trước khi bán, hãy kiểm tra giấy phép của bản đó
(LGPL hay GPL). Nếu cần chắc chắn, có thể thay bằng một bản FFmpeg build theo LGPL.
