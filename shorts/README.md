# Shorts Thầy Triết

Mẫu 18 giây, 1080×1920, 30 fps. Đây là video đồ họa chữ mẫu, không có giọng nói/nhạc và nội dung không phải trích dẫn nguyên văn của Thầy. Cần duyệt nội dung và hình ảnh trước khi xuất bản. Hermes sửa bản sao `shorts/jobs/demo.json`, giữ version 1 và giới hạn ký tự/độ dài dòng; không đưa bí mật, dữ liệu khách hàng, hoặc nội dung chưa công bố vào repo public.

Các cảnh sử dụng đồ họa SVG trong `shorts/visuals`: `compass` (định hướng), `self` (thấu hiểu), `team` (kết nối), `growth` (hành trình). Trường `visuals` chọn đúng bốn mã, theo thứ tự cảnh; nếu bỏ qua, dùng mặc định theo thứ tự trên. `label_1..4` và `sub_1..4` là tùy chọn; hệ thống cung cấp mặc định. Chỉ nhập dữ liệu JSON, không viết HTML/GSAP cho từng video. Trường `title` là metadata; chữ trên màn hình lấy từ `hook`, `idea_1`, `idea_2`, `cta`. Sau khi đổi nội dung cần xem snapshot để kiểm tra độ dài và vùng an toàn; preset đồ họa chưa tự chứng minh đúng ngữ cảnh. Chi phí token chưa đo.

Workflow `Thay Triet Shorts` tạo project từ JSON, tải logo do người dùng cung cấp, chạy HyperFrames, chụp 4 frame và xác minh MP4. PR chỉ render artifact, không dùng secrets hay tải lên Drive. Sau khi merge, vào Actions → Thay Triet Shorts → Run workflow trên `main`; bật `upload_drive` để lưu video. Artifact giữ 30 ngày. Mẫu là điểm xuất phát và hiện dùng một job JSON trong repo, chưa có hàng đợi nhiều job, giọng đọc hay xuất bản tự động.

## Cấu hình Drive cho Actions

Kết nối Drive trong ChatGPT không cung cấp credential cho GitHub runner. Trong Google Cloud cần bật Drive API và tạo OAuth client phù hợp; cấp quyền truy cập Drive cho tài khoản có quyền ghi vào thư mục đích, sau đó lấy refresh token từ luồng OAuth của chính tài khoản đó. Với ứng dụng OAuth ở trạng thái Testing, refresh token có thể hết hạn; cấu hình production theo chính sách của Google. Không dán token vào chat hoặc commit.

Trong Settings → Secrets and variables → Actions của repository, thêm **secrets** `DRIVE_CLIENT_ID`, `DRIVE_CLIENT_SECRET`, `DRIVE_REFRESH_TOKEN`, và **variable** `DRIVE_SHORTS_FOLDER_ID` với ID thư mục đầu ra được chọn. Token phải có scope cho phép tìm và tạo file trong thư mục đích và quyền truy cập shared drive nếu thư mục nằm trên shared drive. Không tự mở rộng chia sẻ thư mục. Upload chỉ chạy với workflow_dispatch trên main, và chỉ khi chọn upload_drive; nếu thiếu thông tin, bước upload báo lỗi, artifact vẫn có sẵn.

Đối với video dựng từ bài viết, thư mục hiện có: `02 · Short 11:00 — dựng từ bài viết` bên trong `Thầy Triết`. Xác nhận tài khoản OAuth có quyền ghi; thử một lần upload, kiểm tra file trong Drive và chạy lại cùng run nếu cần để kiểm tra chống trùng. Kết nối này chưa được xác thực cho đến khi thử thành công với credential thật.

Không chạy workflow có secrets từ mã chưa được tin cậy. Nội dung video và log của Actions trên repo public có thể bị người khác xem; nội dung riêng tư phải ở môi trường và kho phù hợp.
