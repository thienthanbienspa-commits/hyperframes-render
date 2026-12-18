# Video nhiều cảnh cho Thầy Triết

Video kịch bản trong `video16/jobs/demo.json`; `version=1.0`, tối đa 24 cảnh và 1800 ký tự lời đọc mỗi cảnh. Các loại cảnh: `intro`, `definition`, `comparison` (đúng 2 items), `numbered_list` và `steps` (2–6 items), `quote`, `cta`. Kịch bản là nội dung do người giao việc chịu trách nhiệm duyệt; không mặc định trích dẫn là lời Thầy.

Chạy `python3 tools/video16_prepare.py --job video16/jobs/demo.json --voice edge --out .video16-build` sau `npm ci`, cài FFmpeg/ffprobe và `pip install -r video16/requirements.txt`. Dựng `cd .video16-build && ../node_modules/.bin/hyperframes check && ../node_modules/.bin/hyperframes render`; sau đó `python3 tools/video16_finish.py --project .video16-build`. MP4, SRT và timeline nằm ở `.video16-build/output`. `edge` dùng dịch vụ TTS trực tuyến của Microsoft Edge qua thư viện cộng đồng edge-tts; lời kịch bản được gửi tới dịch vụ, tính sẵn có không được bảo đảm. Giọng mặc định vi-VN-NamMinhNeural là giọng tổng hợp, không giả mạo giọng Thầy. Dùng `--voice espeak` cho kiểm thử offline; không coi giọng đó là chất lượng phát hành.

Thời lượng cảnh lấy từ ffprobe của từng đoạn audio và một khoảng nghỉ cố định. Với edge, phụ đề dùng mốc câu do TTS trả về và ước lượng vị trí trong câu theo tỷ lệ ký tự; espeak và giọng cung cấp dùng ước lượng theo thời lượng cảnh. Cả ba cần nghe soát. Cần nghe và soát phụ đề trước khi phát hành.

Trên GitHub Actions, PR chạy pipeline với edge để kiểm thử giọng đọc thực tế; nếu dịch vụ bên ngoài không truy cập được thì PR thất bại và cần kiểm tra nguyên nhân. Sau khi workflow có trên main, chạy Actions → Video 16x9 → Run workflow, mặc định edge để tạo giọng từ demo.json. Tác vụ này gửi nội dung demo công khai đến TTS và chưa tự động publish. PR được chạy bằng đầu vào trong repo; không đưa bí mật hay kịch bản riêng tư lên repo public. Artifact giữ 14 ngày. Đây là một luồng độc lập, chưa tự động gửi video lên Drive.

Giọng có sẵn: đặt file vào `video16/voiceovers/`, chọn `--voice provided` và đặt `audio_file` là tên file WAV/MP3/M4A trong mỗi cảnh. File phải khớp lời đọc, repo chỉ kiểm tra thời lượng chứ không xác minh nội dung lời nói. Để dùng trong Actions cần cung cấp file cho runner bằng nguồn hợp lệ; không commit file riêng tư vào repo public.

Logo thử nghiệm `assets/logo.png` là bản 80×80 trích từ video render trước dùng logo website anh cung cấp; độ phân giải thấp. Thay bằng PNG gốc được duyệt khi có, để tăng chất lượng và tránh phụ thuộc website khi chạy.
