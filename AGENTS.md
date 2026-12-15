# AGENTS.md — hyperframes-render

Đọc file này trước khi sửa repo. Mục tiêu: agent tạo/sửa video HyperFrames và để GitHub Actions render MP4 mà không phá pipeline.

## 1. Repo này là gì

- Project HyperFrames `0.10.29`, canvas **1920x1080, 10 giây, 30fps**.
- `index.html`: root composition `master` (10s) mount sub-composition `main` từ `compositions/main.html`; timeline `master` chỉ có drift nền nhẹ 0–9.5s để composition không bị báo "static".
- `compositions/main.html`: scene `#main-scene` (`class="clip"`, 0–10s) + timeline `main` (text/bar chạy 0.4–8.0s).
- Tài nguyên runtime local: `vendor/gsap.min.js`, `assets/fonts/BeVietnamPro-*.ttf`. Không load CDN.
- `package.json` + `package-lock.json`: pin `hyperframes@0.10.29`. Không dùng `@latest`.
- `.github/workflows/render.yml`: CI render/upload.
- Không commit: `renders/`, `node_modules/`, `.hyperframes/`.

## 2. Luồng chuẩn cho agent

1. Sửa nội dung/thời gian trong `compositions/main.html` (markup + timeline). Chỉ sửa `index.html` khi cần đổi root, duration, resolution hoặc mount.
2. Chạy `npm run check` — phải **0 error, 0 warning** (chỉ `audio_none` là info, không phải lỗi).
3. Chạy `npm run snapshot` (mặc định `--at 1,4,7`) và xem `contact-sheet.jpg`/frame trước khi render. Lỗi layout/motion phải sửa trước.
4. Chạy `npm run render`; kiểm tra MP4 bằng `ffprobe`: duration/resolution/codec khớp.
5. Commit + push lên `main`, hoặc Actions → **Run workflow**.
6. Xem CI xanh; tải artifact `hyperframes-render` và ffprobe lại nếu cần.

Lệnh local:

```bash
npm ci
npm run check
npm run snapshot          # = hyperframes snapshot --at 1,4,7
npm run render
ffprobe -v error -show_entries format=duration,size \
  -show_entries stream=codec_name,width,height,r_frame_rate \
  -of default=nw=1 "$(ls -t renders/*.mp4 | head -1)"
```

- Render 10s/1080p30 trên máy này ~20s; video ~80s có thể ~6 phút. Dùng timeout dài/background cho video dài.
- Report check: `.hyperframes/artifacts/checks/<id>.json`; frame: `.hyperframes/artifacts/snapshots/<id>/`.
- `renders/`, `node_modules/`, `.hyperframes/` nằm trong `.gitignore`, không commit.

## 3. Quy tắc render (bắt buộc)

1. Root: `<div id="root" data-composition-id="master" data-start="0" data-duration="10" data-width="1920" data-height="1080">`. Sub-composition mount bằng `data-composition-src`:
   ```html
   <div id="main-comp" data-composition-id="main"
        data-composition-src="compositions/main.html"
        data-start="0" data-duration="10" data-track-index="0"></div>
   ```
2. Mỗi element có thời điểm phải có `data-start` **và** `data-duration`. Cảnh full-frame dùng `class="clip"`; overlay dùng `clip` full-frame có child style riêng.
3. Mỗi composition đăng ký đúng một paused timeline:
   ```js
   window.__timelines = window.__timelines || {};
   window.__timelines["main"] = gsap.timeline({ paused: true });
   // ...tl.from(...)...
   window.__timelines["main"] = tl;
   tl.seek(0);
   ```
   Timeline con tự thêm vào root phải **không** paused (paused child không tiến khi root seek). Hiện tại `master` là timeline rỗng/drift nền; `main` là timeline scene.
4. Chỉ logic deterministic: không `Date.now()`, `Math.random()`, network fetch, CSS keyframes/transition. GSAP được; mọi thứ phải seek-safe.
5. Text ≥ 28px, tương phản WCAG AA, id ổn định cho edit target. Tránh dead stretch > 3s nếu không cố ý; nếu cố ý dùng `data-hold` trên element. Hiện `master` có drift nền 0–9.5s; đừng xóa hẳn nếu chưa có motion khác trải dài.
6. Video/audio: `<video data-has-audio="true">` **không** `muted` để giữ audio; b-roll im lặng thì `muted`; nhạc/voiceover dùng `<audio>` với `data-start`/`data-duration`. Repo hiện không audio (`audio_none` là info).
7. Sub-composition: `data-composition-src="compositions/file.html"`; root chỉ build từ sub-comp. Nếu lint báo `nested_structure_needs_subcomposition`, chuyển scene vào sub-comp (đã làm với `main`) rồi mount; nếu vẫn còn, flatten hoặc thêm id.
8. Vendor toàn bộ runtime asset (GSAP, font, video/ảnh). Không CDN; giữ license/notice; không secret trong repo.

## 4. Đổi độ dài / resolution

- Đổi duration: sửa `data-duration` ở **3 chỗ** — `index.html` `#root`, `index.html` `#main-comp`, `compositions/main.html` `data-duration` — giữ bằng nhau. Sửa timing timeline để không vượt duration; cập nhật `package.json` script `snapshot` (`--at ...`) cho khớp.
- Đổi resolution: sửa CSS `html, body` + `#root` và `data-width`/`data-height` ở `#root`, `#main-comp`, sub-comp; rồi check lại text/caption (ký tự/line height có thể tràn).
- Nếu thêm scene thứ 2: tạo `compositions/<id>.html` (template + timeline paused), mount trong root bằng `data-composition-id/src/data-start/data-duration/data-track-index`; giữ root có motion hoặc dùng `data-hold` cho cảnh cố ý.

## 5. CI

- Trigger: push `main` (skip doc-only `AGENTS.md`/`README.md` do `paths-ignore`) hoặc Actions → **Run workflow** (`workflow_dispatch`).
- Job `ubuntu-latest`, `timeout-minutes: 30`, concurrency cancel theo ref.
- Steps: checkout → Node 22 + npm cache → `npm ci` → cài `ffmpeg` (runner không đảm bảo) → `hyperframes doctor` → `npm run check` → `npm run snapshot` → `npm run render` → `ffprobe` verify → upload artifact `hyperframes-render` (30 ngày).
- Artifact gồm: `renders/*.mp4`, `**/contact-sheet.jpg`, `.hyperframes/artifacts/snapshots/**/*.png`.
- Runner GitHub-hosted: 4 vCPU/16GB, **không GPU**; HTML/CSS/GSAP CPU ổn. Cần GPU/ML thì phải cloud GPU/self-hosted. Repo public miễn phí phút; private dùng quota.
- Video ~10s CI ~1 phút; ~80s ~6 phút. Timeout 30 phút; video dài cần tăng timeout hoặc tách job.

### Tải artifact

```bash
gh run list --limit 1 --json databaseId,conclusion
gh run watch <run-id> --exit-status --interval 20
gh run download <run-id> -n hyperframes-render -D <dir>
ffprobe -v error -show_entries format=duration,size \
  -show_entries stream=codec_name,width,height,r_frame_rate \
  -of default=nw=1 <dir>/renders/*.mp4
```

Nếu `gh run download` treo, dùng Actions UI/API; step **Verify MP4** trong run đã chứng minh file hợp lệ trên runner.

## 6. Xử lý sự cố CI

| Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|
| Fail ở bước ffmpeg/render | Runner thiếu ffmpeg | Workflow đã cài qua `apt`; không bỏ bước này |
| `npm ci` lỗi EUSAGE | `package-lock.json` không khớp `package.json` | `npm install`, commit lock |
| Asset 404 / output không ổn định | CDN hoặc đường dẫn sai | Vendor local, đường dẫn tương đối |
| Lint `nested_structure_needs_subcomposition` | Scene nằm lồng trong timeline root | Chuyển scene sang sub-comp + mount |
| Craft `dead_stretch` | Không có motion > 3s | Thêm motion hoặc `data-hold` nếu cố ý |
| Check xanh nhưng render trắng/static | Timeline id/duration không khớp, sub-comp không mount, timeline không paused/registered | Kiểm tra snapshot ở mốc đầu/giữa/cuối |
| Artifact rỗng | Snapshot/upload glob sai | Chạy `npm run snapshot`, kiểm tra path upload |
| ffprobe không stream | Render fail/output rỗng | Đọc log step Render, không đoán |

Chỉ sửa nguyên nhân fail; không push lại bằng cách đổi step chỉ để "qua".

## 7. Checklist trước khi push

- [ ] `npm run check`: 0 error, 0 warning có substance (`audio_none` info được chấp nhận).
- [ ] `npm run render`: MP4 duration/resolution khớp; `ffprobe` OK.
- [ ] Tài nguyên local, không CDN; font/GSAP vendored; không secret/API key.
- [ ] Không commit `renders/`, `node_modules/`, `.hyperframes/`.
- [ ] CI xanh; artifact tải/ffprobe OK.

## 8. Tạo video mới

1. Sửa text/timing trong `compositions/main.html`: `.overline`, `h1`, `.sub`, `.footer`, selector `.overline`/`h1`/`.sub`/`.bar i` trong timeline.
2. Đổi duration/resolution nếu cần (mục 4).
3. Thêm asset vào `assets/`; tham chiếu đường dẫn tương đối; font/GSAP phải local.
4. `check` → `snapshot` → xem contact sheet → `render`; sửa layout/motion trước khi push.
5. Commit/push `main`; CI render; tải artifact `hyperframes-render`.

Project mới hoàn toàn có thể dùng repo này làm template, hoặc:

```bash
npx --yes hyperframes@0.10.29 init <name> --example blank \
  --resolution 1080p --non-interactive --skip-skills
```

Sau đó vendor GSAP/font, copy workflow, pin version, và làm lại checklist ở trên. Không trộn engine: repo HyperFrames không được gọi renderer Rust fframes/Manim.