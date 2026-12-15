# Harness library — tự nâng cấp agent (Harness²-style)

Model giữ nguyên; harness là hệ thống xung quanh model: system prompt, guardrails, memory, skills, tool guidance, scripts, subagents, plugins/workflows. File này là **improvement harness** bền vững: mỗi thay đổi phải có execution contrast; chỉ lưu lesson khi có evidence.

Nguồn: Google Research **Harness²** — *Recursive Agent Harnessing for an Open World* (arXiv 2610.14224, Apache-2.0). Framework đầy đủ cần Python 3.12/uv, credentials và benchmark; repo này dùng bản nhẹ: **Propose–Probe–Compose** + library entry.

## Cách dùng

- Task mới: đọc entry liên quan (mục "Situation" khớp domain); không copy fact task cụ thể vào prompt chung.
- Baseline/probe: `python3 tools/video_harness_eval.py` (full: check + docs + render/ffprobe) hoặc `--quick` (check + docs).
- Propose candidate (invariant + domain), probe cùng task/conditions, compose chỉ phần hỗ trợ, chạy full eval/regression, giữ hoặc revert.
- Sau task: nếu có contrast, thêm entry với situation/lesson/evidence/components/harness change/status; nếu không, ghi "no lesson/deferred". Không thêm entry chỉ bằng cảm nhận.
- Ưu tiên invariant dùng lại; fact task để trong run log. Đo regression ≥2 scenario; chấp nhận stochastic, chạy lại nếu biên.

## Entries

### H-001 — Nested structure: đưa scene vào sub-composition
- **Situation:** root timeline element `#main-scene` chứa div lồng; lint `nested_structure_needs_subcomposition`.
- **Lesson:** root composition nên là mount sub-compositions; chuyển scene + timeline vào `compositions/main.html`, mount bằng `data-composition-src`; nếu lint vẫn báo, flatten hoặc thêm id.
- **Evidence:** check trước 0 errors/1 warning; sau 0 errors/0 warnings (`audio_none` info); render 10.00s/1920x1080/30fps/h264; CI `49507142475` xanh 1m29s.
- **Components:** skills (tool guidance), scripts (check), workflows (CI).
- **Harness change:** `index.html` root `master` + mount; `compositions/main.html`.
- **Status:** adopted.

### H-002 — Root mount cần motion
- **Situation:** root timeline rỗng hoặc chỉ animation ngắn; check báo `sweep_static`/`dead_stretch`.
- **Lesson:** root mount phải có ít nhất một animation trải duration (drift nền nhẹ) hoặc `data-hold` nếu cố ý still; đừng xóa motion root khi tách sub-comp.
- **Evidence:** root rỗng -> Layout warning `sweep_static`; background 4s -> Craft `dead_stretch` 4.25s (2.75–7.00); background 9.5s -> 0 errors/0 warnings.
- **Components:** skills, scripts (check).
- **Harness change:** `index.html` master timeline background 0–9.5s.
- **Status:** adopted.

### H-003 — CI thiếu ffmpeg
- **Situation:** runner GitHub không đảm bảo ffmpeg; render fail trước khi có MP4.
- **Lesson:** cài ffmpeg/ffprobe rõ ràng trong job; đừng giả định runner image.
- **Evidence:** run `49502906869` fail ở bước render; run `49503181690` pass 1m11s sau khi thêm `apt-get install -y ffmpeg`.
- **Components:** plugins/workflows, scripts.
- **Harness change:** `.github/workflows/render.yml` step Install ffmpeg.
- **Status:** adopted.

### H-004 — Docs site sinh từ AGENTS.md
- **Situation:** guide web dễ lệch `AGENTS.md` nếu sửa tay `docs/index.html`.
- **Lesson:** `docs/index.html` là artifact sinh từ `AGENTS.md` bằng `tools/build_site.py`; sửa `AGENTS.md` -> chạy script -> commit cả hai; không sửa tay `docs/index.html`. `docs/`, `AGENTS.md`, `README.md` nằm trong `paths-ignore` CI.
- **Evidence:** Pages build `built` at commit `a22e93b`; HTTP 200; assets 200; TOC 8 links; full eval docs PASS.
- **Components:** scripts, plugins/workflows, memory (docs).
- **Harness change:** `tools/build_site.py`, `tools/site_template.html`, `docs/`.
- **Status:** adopted.

### H-005 — Eval gate cho thay đổi harness
- **Situation:** thay đổi skill/script/workflow mà không có probe chung tay.
- **Lesson:** thêm `tools/video_harness_eval.py` làm probe chuẩn (check + docs + render/ffprobe); full khi quyết định giữ/rollback, `--quick` khi nháp.
- **Evidence:** full eval PASS: check 0/0, docs `toc=True`/`h2=8`, render 10.00s/1920x1080/30fps/h264/162.9 KB.
- **Components:** scripts, skills, memory.
- **Harness change:** `tools/video_harness_eval.py`, `HARNESS_LIBRARY.md`, skill `harness2-loop`.
- **Status:** adopted.

## Loop log — 2026-12-15

**Task:** áp dụng Harness²-style self-improvement cho agent video.

**Baseline:** check 0 errors/0 warnings; docs Pages 200; CI green; chưa có gate eval chung.

**Candidates:**
- **A. Thêm eval script + library + skill.** Probe: full eval PASS (check 0/0; docs 8 H2/TOC; render 10.00s/1920x1080/30fps/h264/162.9 KB). **Decision: keep.**
- **B. Thêm CI job chạy full eval.** Not probed; sẽ duplicate ~20s render và thêm phút CI; CI đã render/verify. **Decision: deferred** (không có evidence tăng năng suất).
- **C. Bỏ drift nền root / dùng `data-hold`.** Dựa trên log trước: root rỗng/ngắn đã gây `sweep_static`/`dead_stretch`; đây là regression cùng nguyên nhân. **Decision: reject.**

**Result:** A kept. **Lesson:** biến probe thành script, gate keep/revert bằng score; log cả option bị reject; chỉ promote evidence đã chạy thành lesson.