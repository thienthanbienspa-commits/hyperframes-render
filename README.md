# hyperframes-render

Render video HyperFrames bằng GitHub Actions. Bạn sửa `index.html`, push lên `main` → Actions render MP4 và upload artifact.

## Cách dùng

1. Sửa `index.html` (text, màu, animation) và các file trong `assets/` nếu cần.
2. Cài dependency và thử local:
   ```bash
   npm install
   npm run check
   npm run render
   ```
   Output MP4 nằm trong `renders/`.
3. Commit + push lên `main` (hoặc tab Actions → **Run workflow**).
4. Vào tab **Actions** → run mới nhất → mục **Artifacts** → tải `hyperframes-render` (MP4 + frame/contact sheet nếu có).

## Quy tắc render

- Canvas 1920x1080, 10 giây (sửa `data-duration` trên `#root`).
- Element có thời điểm cần `data-start` + `data-duration`; cảnh chạy full-frame dùng `class="clip"`.
- Đăng ký đúng một paused timeline trên `window.__timelines["main"]`.
- Chỉ logic deterministic: không `Date.now()`, `Math.random()`, network fetch. GSAP được; CSS keyframes/transition không seek-safe.
- Tài nguyên đặt local (`assets/`, `assets/fonts/`); không load CDN.
- Thêm video/audio: dùng `<video data-has-audio="true">` / `<audio>` với đường dẫn tương đối.

## CI

- Workflow: `.github/workflows/render.yml`.
- Node 22, `npm ci`, `hyperframes doctor`, `check`, `snapshot`, `render`, upload artifact 30 ngày.
- Lần đầu có thể chậm hơn vì tải Chrome/ffmpeg; các lần sau nhanh hơn.
- Run fail: `gh run view <run-id> --log-failed`.

## Giới hạn

- Runner GitHub-hosted không có GPU; nội dung HTML/CSS/GSAP chạy CPU là ổn. Cần GPU/ML thì dùng cloud GPU.
- Repo public: không commit secret.
