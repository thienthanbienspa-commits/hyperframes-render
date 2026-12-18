# Video nhiều cảnh cho Thầy Triết

Hermes chỉ cần tạo JSON trong `video16/jobs/` theo `SCHEMA.md`. Repo chọn bố cục hình theo `type`, dựng composition cho từng cảnh, áp dụng hoạt ảnh vào cảnh theo ngữ nghĩa (so sánh trượt hai phía, danh sách xuất hiện lần lượt, quy trình theo nhịp, trích dẫn được nhấn nét vàng, CTA mở vòng quỹ đạo), tạo chuyển động Ken Burns nhẹ cho ảnh thương hiệu, chia timeline thành cây nhóm 3×3×3, đồng bộ audio theo ffprobe, tạo phụ đề và xuất MP4. Hermes không cần khai báo thêm trường motion. Tối đa 24 cảnh, 240 giây; không cần Hermes viết HTML/GSAP hoặc tính timestamp. Các loại cảnh: `intro`, `definition`, `comparison` (2 items), `numbered_list` và `steps` (2–6 items), `quote`, `cta`. Mỗi cảnh có tối đa 6 item. Kịch bản do Hermes tạo vẫn cần người chịu trách nhiệm duyệt; trích dẫn không mặc định là lời Thầy.

Chạy `python3 tools/video16_prepare.py --job video16/jobs/demo.json --voice edge --out .video16-build` sau `npm ci`, cài FFmpeg/ffprobe và `pip install -r video16/requirements.txt`. Dựng `cd .video16-build && ../node_modules/.bin/hyperframes check && ../node_modules/.bin/hyperframes snapshot --at 2,8,16 && ../node_modules/.bin/hyperframes render`; sau đó `python3 tools/video16_finish.py --project .video16-build`. MP4, SRT, timeline, từng scene composition và snapshot nằm trong `.video16-build`. `edge` dùng dịch vụ TTS trực tuyến qua thư viện cộng đồng edge-tts; lời kịch bản được gửi tới dịch vụ, tính sẵn có không được bảo đảm. Giọng mặc định vi-VN-NamMinhNeural là giọng tổng hợp, không giả mạo giọng Thầy. Dùng `--voice espeak` cho kiểm thử offline; không coi giọng đó là chất lượng phát hành.

Thời lượng cảnh lấy từ ffprobe của từng đoạn audio và một khoảng nghỉ cố định. Với edge, phụ đề dùng mốc câu do TTS trả về và ước lượng vị trí trong câu theo tỷ lệ ký tự; espeak/giọng cung cấp ước lượng theo thời lượng cảnh. Cả ba cần nghe soát. Cần nghe và soát phụ đề trước khi phát hành.

Trên GitHub Actions, PR chạy pipeline với edge để kiểm thử giọng đọc; nếu dịch vụ TTS không truy cập được thì job thất bại. Sau khi workflow có trên `main`, chạy Actions → Video 16x9 → Run workflow, chọn tên JSON trong `video16/jobs`. Tác vụ gửi lời đọc tới dịch vụ TTS và chưa tự động publish. Không đưa thông tin riêng tư vào repo public. Artifact giữ 14 ngày.

### Lưu video lên Google Drive

Workflow hỗ trợ upload Drive tùy chọn sau khi render. Cần thêm ba repository secrets: `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN`. Refresh token phải thuộc tài khoản Drive có quyền tạo file trong thư mục đích; không dán token vào JSON hoặc commit vào repo. Khi thiếu secret, workflow bỏ qua upload và vẫn giữ MP4 trong artifact. Folder ID đích được cấu hình trong workflow; không cần đưa ID hoặc link Drive vào kịch bản.

`long-validation.json` là kịch bản QA 20 cảnh (khoảng 3 phút). Mỗi lần push thay đổi video lên nhánh `codex/video16-p0`, workflow chọn job này để kiểm chứng thời lượng dài; PR chạy mẫu ngắn. Sau khi chuyển P0 sang nhánh chính, có thể chạy kịch bản QA qua `workflow_dispatch`.

Giọng có sẵn: đặt file vào `video16/voiceovers/`, chọn `--voice provided` và đặt `audio_file` là tên file WAV/MP3/M4A trong mỗi cảnh. File phải khớp lời đọc; repo chỉ kiểm tra thời lượng chứ không xác minh nội dung lời nói. Để dùng trong Actions cần cung cấp file cho runner bằng nguồn hợp lệ; không commit file riêng tư vào repo public.

Logo `assets/logo.png` là PNG gốc 300×300 lấy từ website Thầy Triết và được đóng gói trong repo. Actions dùng bản cục bộ nên không phụ thuộc website lúc render.

Ảnh chân dung, sân khấu và lớp học đã được đóng gói trong `assets/brand/thay-triet/`. Catalog `assets/brand/thay-triet/manifest.json` ghi ID, mô tả thay thế, kích thước và URL nguồn; font và bảng màu cũng được ghi trong đó. Hermes có thể thêm một `asset_id` tùy chọn ở từng cảnh (ví dụ `triet_portrait_seated`, `triet_keynote_wide`, `triet_training_room`). Repo kiểm tra ID theo catalog, copy file ảnh vào build và dựng khung ảnh cục bộ trong bố cục split-screen. Bỏ `asset_id` để cảnh chỉ dùng đồ họa vector. Không dùng URL bên ngoài hoặc nhúng dữ liệu ảnh dài vào JSON.
