# Nam Voice Studio

Phần mềm Windows để clone giọng và chuyển văn bản thành giọng nói tiếng Việt, chạy hoàn toàn trên máy bạn.
Lõi AI là **VieNeu-TTS v3 Turbo** (Apache-2.0, được phép dùng thương mại).

## Tính năng

| Tính năng | Chi tiết |
|---|---|
| **Clone giọng** | Từ đoạn mẫu 3–10 giây (wav/mp3/m4a…). Có khử nhiễu mẫu. Lưu vào thư viện giọng kèm thông tin chủ giọng và xác nhận quyền sử dụng |
| **Giọng có sẵn** | Khoảng 25 giọng Bắc, Trung, Nam, nam và nữ, được phép dùng thương mại |
| **Text to Speech** | Đọc văn bản dài: tự chia đoạn, ghép file, chỉnh tốc độ. Dòng bắt đầu bằng `[Tên giọng]` sẽ đổi sang giọng đó |
| **Đọc SRT khớp timeline** | Mỗi dòng phụ đề được đặt đúng mốc thời gian. Câu dài hơn dòng thì tự tăng tốc (giữ nguyên cao độ), có giới hạn tốc độ tối đa. Gán giọng riêng cho từng dòng. Xuất 1 file liền hoặc mỗi dòng 1 file |
| **Chạy lô** | Kéo thả nhiều file SRT/TXT, mỗi file một giọng, chạy tuần tự. File lỗi không làm dừng cả lô |
| **API cục bộ** | `POST /tts`, `/create`, `/srt`, `/voices`… để tool hoặc automation khác gọi vào. Có khoá `X-API-Key` |
| **GPU NVIDIA** | Đọc nhiều câu cùng lúc trên GPU (RTX 3060 trở lên rất nhanh). Không có GPU thì chạy CPU |
| **Bản quyền khi bán** | Key offline khoá theo máy, có hạn dùng hoặc vĩnh viễn (xem mục "Bán phần mềm") |

## Cài đặt trên Windows

**Cách 1 — dùng bản .exe đã đóng gói** (cho khách hàng):
giải nén `NamVoiceStudio-gpu-win64.zip` (máy có card NVIDIA) hoặc `-cpu-` (máy không có card), rồi chạy `NamVoiceStudio.exe`.
Lần đầu mở, app tự tải mô hình (khoảng 1–2 GB) về `%APPDATA%\NamVoiceStudio\models`.

**Cách 2 — chạy từ mã nguồn** (nhẹ hơn, dễ cập nhật):
1. Cài [Python 3.12](https://www.python.org/downloads/), nhớ tích *Add python.exe to PATH*.
2. Bấm đúp `install.bat`. Script tự nhận card NVIDIA để cài bản GPU, không có thì cài bản CPU.
3. Bấm đúp `run.bat` để mở app.

Cấu hình khuyến nghị: Windows 10/11, RAM 16 GB, SSD, card NVIDIA RTX 3060 trở lên (4 GB VRAM là đủ), driver NVIDIA 570 trở lên.

## Dùng nhanh

- **Text to Speech:** nhập văn bản, chọn giọng, bấm *Tạo giọng nói*. File được lưu vào `Documents\NamVoiceStudio`.
- **Clone giọng:** vào *Thư viện giọng*, bấm *+ Clone giọng mới*, chọn file mẫu, ghi tên chủ giọng và tích ô xác nhận.
- **Đọc SRT:** thả file .srt vào, chọn giọng mặc định. Muốn đổi giọng thì bôi đen các dòng rồi bấm *Gán cho dòng đang chọn*. Sau đó bấm *Bắt đầu*. Cột *Tốc độ* cho biết mỗi dòng đã tăng tốc bao nhiêu. Dòng có dấu ✂ là câu quá dài, bị cắt bớt: nên rút gọn lời hoặc tăng giới hạn tốc độ.
- **Đổi giọng trong văn bản hoặc SRT:**
  ```
  [Ngọc Linh] Chào anh, hôm nay thế nào?
  [Xuân Vĩnh] Anh khoẻ, cảm ơn em.
  ```

## API

Bật ở trang **API**, hoặc chạy không giao diện bằng `run_api.bat` / `python -m voiceclone api --port 27526 --token KHOA`.

```bash
# đọc văn bản → nhận file mp3
curl -X POST http://127.0.0.1:27526/tts -H "X-API-Key: KHOA" -H "Content-Type: application/json" \
     -d '{"text": "Xin chào", "voice": "Ngọc Linh", "format": "mp3"}' -o out.mp3

# lưu thẳng vào thư mục, tự đặt tên mmo_001.wav, mmo_002.wav…
curl -X POST http://127.0.0.1:27526/create -H "Content-Type: application/json" \
     -d '{"source": "Ngọc Linh", "text": "Xin chào", "outputFolder": "D:/VOICE/output", "baseFileName": "mmo"}'

# đọc SRT theo timeline
curl -X POST http://127.0.0.1:27526/srt -H "Content-Type: application/json" \
     -d '{"srt": "1\n00:00:00,000 --> 00:00:02,000\nXin chào", "voice": "Ngọc Linh"}' -o srt.wav
```
Tài liệu tương tác: `http://127.0.0.1:27526/docs`.

Dòng lệnh: `python -m voiceclone tts "Xin chào" -v "Ngọc Linh" -o a.wav` · `python -m voiceclone srt phim.srt -v "Xuân Vĩnh"` · `python -m voiceclone voices`.

## Bán phần mềm

1. **Tạo cặp khoá (làm 1 lần):** `python tools/keygen.py init`.
   - Lệnh này tạo `seller_private.pem`. **Giữ bí mật và sao lưu cẩn thận.** File đã được đưa vào `.gitignore`.
   - Đồng thời tạo `voiceclone/license_pub.pem`. Từ đó, mọi bản build đều bắt nhập key khi mở.
2. Khách mở app sẽ thấy **mã máy** và gửi mã đó cho bạn.
3. **Cấp key:** `python tools/keygen.py issue <MÃ-MÁY> "Tên khách" --days 30`. Dùng `--days 365` cho key 1 năm, `--days 0` cho key vĩnh viễn.
4. **Build .exe:** trên GitHub, vào *Actions → Build Windows → Run workflow*, hoặc đẩy một tag `v0.1.0`. Bản build nằm ở mục Artifacts.
   - Bản GPU rất nặng (vài GB, do thư viện CUDA của PyTorch) nên được chia thành nhiều phần `.zip.001`, `.zip.002`…
   - Muốn build trên máy mình: `pip install -r requirements-dev.txt`, rồi chạy `pyinstaller packaging/NamVoiceStudio.spec`.

Lưu ý: key offline chỉ là lớp bảo vệ cơ bản, vì ứng dụng Python có thể bị dịch ngược. Muốn chặt hơn, có thể làm rối mã (PyArmor) hoặc kiểm tra key qua máy chủ.

**Nghĩa vụ giấy phép khi bán:**
- Giữ file `THIRD_PARTY_NOTICES.md` trong bản phát hành. Đây là điều kiện của Apache-2.0, đồng thời ghi công VieNeu-TTS.
- PySide6 dùng LGPL: không gộp tĩnh Qt vào file thực thi. Bản đóng gói hiện tại đã để Qt ở dạng DLL riêng, đáp ứng yêu cầu này.

## Sử dụng có trách nhiệm

- Chỉ clone **giọng của bạn** hoặc giọng mà **chủ giọng đã đồng ý**. App luôn yêu cầu xác nhận trước khi clone.
- Không dùng để mạo danh, lừa đảo hay làm deepfake. Công an đã nhiều lần cảnh báo lừa đảo bằng giọng giả.
- Luật Trí tuệ nhân tạo (số 134/2025/QH15, hiệu lực từ 01/03/2026) yêu cầu gắn nhãn nội dung AI mô phỏng người thật. Luật Bảo vệ dữ liệu cá nhân 2025 có thể coi giọng nói là dữ liệu cá nhân.
- Nên ghi rõ "giọng đọc AI" khi đăng công khai. YouTube và TikTok yêu cầu công khai nội dung tổng hợp, và YouTube có thể tắt kiếm tiền với kênh đăng hàng loạt nội dung lặp lại.
- Bản GPU tự chèn watermark AI không nghe thấy (Perth) để nhận diện audio do AI tạo.

## Cấu trúc mã nguồn

```
voiceclone/
  engine.py     bọc VieNeu-TTS: clone, đọc văn bản, đọc SRT theo timeline
  audio.py      cắt khoảng lặng, đổi tốc độ (ffmpeg atempo), dựng timeline, xuất wav/mp3
  srt.py        đọc/ghi SRT        voices.py   thư viện giọng + thông tin đồng ý
  jobs.py       chạy lô            api.py      FastAPI cục bộ
  licensing.py  key bản quyền      gui/        giao diện PySide6
tools/keygen.py  công cụ cấp key (người bán)
packaging/       PyInstaller spec, icon, launcher
tests/           pytest (RUN_MODEL_TESTS=1 để chạy cả test có mô hình)
```
