# Hợp đồng kịch bản v1.0

Hermes tạo JSON UTF-8 theo `jobs/demo.json`. Trường bắt buộc: `version` (`1.0`), `job_id` (chữ thường ASCII/số, `_`, `-`, tối đa 48 ký tự), `brand` (`thay-triet`), và `scenes` (1–24 cảnh). Mỗi cảnh cần `id` duy nhất, `type`, `headline` (tối đa 120 ký tự), `narration` (tối đa 1800 ký tự). `items` tối đa 6 chuỗi, 90 ký tự/chuỗi; `comparison` cần đúng 2, `steps` và `numbered_list` cần 2–6. Nội dung hiển thị có giới hạn không gian và cần xem lại frame, giới hạn ký tự không bảo đảm không tràn. Các loại hiện có: `intro`, `definition`, `comparison`, `numbered_list`, `steps`, `quote`, `cta`.

`title` chỉ là metadata. Trường `narration` là lời đọc và được gửi cho nhà cung cấp TTS khi chọn `edge`; không nhập bí mật hay thông tin chưa được phép chia sẻ. Có thể chạy `espeak` để thử offline. Độ dài tối đa sau tổng hợp là 240 giây. Trình dựng cảnh hiện dùng văn bản và đồ hình template, chưa hỗ trợ ảnh diễn giả hay chọn file voiceover có sẵn. Phụ đề edge dùng timestamp của TTS; espeak căn gần đúng theo thời lượng. Cả hai cần nghe soát.

Cảnh báo của HyperFrames không mặc định làm CI thất bại, và video không được tự động xuất bản. Khi cần sửa lỗi, đọc trạng thái CI và `output/result.json`; không đưa log dài hoặc file media vào ngữ cảnh Hermes. Quy trình cache, đo token và Drive chưa được triển khai trong pipeline này.
