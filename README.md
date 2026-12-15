# hyperframes-render

Render video HyperFrames bằng GitHub Actions. Sửa nội dung → push lên `main` → CI render MP4 và upload artifact.

**Trang web:** https://thienthanbienspa-commits.github.io/hyperframes-render/ (nội dung đồng bộ với `AGENTS.md`)

## Harness² loop

- Xem `HARNESS_LIBRARY.md`: Propose–Probe–Compose, library entry, loop log, option bị reject.
- Probe: `python3 tools/video_harness_eval.py` (full: check + docs + render/ffprobe) hoặc `--quick` (check + docs).
- Skill Hermes `harness2-loop` áp dụng nguyên lý này; `hyperframes-video-edit` và `hyperframes-video-github-actions` cho chi tiết video/CI.

## Đọc trước

- **`AGENTS.md`** — hướng dẫn đầy đủ cho agent: quy tắc render, lệnh local/CI, đổi duration/resolution, troubleshooting, checklist.
- `index.html` — root `master` + mount sub-composition `main`.
- `compositions/main.html` — scene `#main-scene` + timeline `main` (chỗ sửa text/animation chính).

## Cách dùng

1. Sửa text/timing trong `compositions/main.html`; thêm asset vào `assets/`; đổi duration/resolution theo `AGENTS.md` mục 4.
2. Thử local:
   ```bash
   npm ci
   npm run check
   npm run snapshot
   npm run render
   ffprobe -v error -show_entries format=duration,size \
     -show_entries stream=codec_name,width,height,r_frame_rate \
     -of default=nw=1 "$(ls -t renders/*.mp4 | head -1)"
   ```
3. Commit + push lên `main`, hoặc tab **Actions** → **Run workflow**.
4. Vào **Actions** → run mới nhất → **Artifacts** → tải `hyperframes-render` (MP4 + contact sheet/frames, giữ 30 ngày).

## Quy tắc render

- Canvas 1920x1080, 10 giây, 30fps (mặc định). Mỗi element có thời điểm cần `data-start` + `data-duration`; cảnh full-frame dùng `class="clip"`.
- Mỗi composition đăng ký đúng một paused timeline trên `window.__timelines`; timeline con tự thêm vào root không được paused.
- Chỉ logic deterministic: không `Date.now()`, `Math.random()`, network fetch, CSS keyframes/transition. GSAP được.
- Tài nguyên runtime local (`assets/`, `assets/fonts/`, `vendor/gsap.min.js`); không CDN. Không commit secret.
- `npm run check` phải 0 error/0 warning có substance; `audio_none` chỉ là info. Render MP4 và ffprobe trước khi coi là xong.
- Không commit `renders/`, `node_modules/`, `.hyperframes/`.

## CI

- Workflow: `.github/workflows/render.yml`.
- Node 22, `npm ci`, cài `ffmpeg` (runner không đảm bảo), `doctor`/`check`/`snapshot`/`render`, ffprobe verify, upload artifact 30 ngày.
- Skip CI khi chỉ sửa `AGENTS.md`/`README.md`; push code/asset thì chạy.
- Runner GitHub-hosted không có GPU; HTML/CSS/GSAP CPU ổn. Video ~10s ~1 phút, ~80s ~6 phút; timeout 30 phút.
- Run fail: `gh run view <run-id> --log-failed`; hướng dẫn chi tiết trong `AGENTS.md` mục 6.

## Giới hạn

- Repo public: Actions miễn phí phút; không commit secret/API key.
- Cần GPU/ML thì phải dùng cloud GPU/self-hosted; runner GitHub-hosted không có GPU.