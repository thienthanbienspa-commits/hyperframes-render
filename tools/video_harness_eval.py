#!/usr/bin/env python3
"""Probe the hyperframes-render harness with observable checks.

Usage:
  python3 tools/video_harness_eval.py           # check + docs + render (full)
  python3 tools/video_harness_eval.py --quick   # check + docs only
  python3 tools/video_harness_eval.py --json    # machine-readable output

Checks:
  check  npm run check: exit 0 and 0 errors / 0 warnings (audio_none info ok)
  docs   python3 tools/build_site.py: exit 0, docs/index.html has a TOC and H2s
  render npm run render + ffprobe: newest MP4, expected duration/resolution/fps/codec

Exit 0 when all enabled checks pass, 1 otherwise. The render check writes to
renders/ (git-ignored); the docs check rewrites the generated docs/index.html.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS_HTML = ROOT / "docs" / "index.html"
RENDERS = ROOT / "renders"

ANSI = re.compile(r"\x1b\[[0-9;]*m")
COUNT = re.compile(
    r"(\d+)\s+error\(s\),\s*(\d+)\s+warning\(s\)"
    r"(?:,\s*(\d+)\s+info\(s\))?"
)


def run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=timeout)


def plain(text: str) -> str:
    return ANSI.sub("", text)


def check_counts(output: str) -> tuple[int, int, int] | None:
    errors = warnings = infos = 0
    matches = list(COUNT.finditer(plain(output)))
    if not matches:
        return None
    for match in matches:
        errors += int(match.group(1))
        warnings += int(match.group(2))
        infos += int(match.group(3) or 0)
    return errors, warnings, infos


def tail(text: str, lines: int = 40) -> str:
    return "\n".join(plain(text).strip().splitlines()[-lines:])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="skip the render check")
    parser.add_argument("--duration", type=float, default=10.0, help="expected render duration (s)")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a text scorecard")
    args = parser.parse_args()

    results: list[dict[str, object]] = []

    def record(name: str, passed: bool | None, detail: str) -> None:
        status = "skipped" if passed is None else "pass" if passed else "fail"
        results.append({"name": name, "status": status, "pass": passed, "detail": detail})

    # 1. HyperFrames check.
    proc = run(["npm", "run", "check"], timeout=600)
    counts = check_counts(proc.stdout + "\n" + proc.stderr)
    ok = proc.returncode == 0 and counts is not None and counts[0] == 0 and counts[1] == 0
    record("check", ok, f"exit={proc.returncode}, counts={counts}")
    if not ok:
        print("check output tail:\n" + tail(proc.stdout + "\n" + proc.stderr), file=sys.stderr)

    # 2. Generated docs site.
    proc = run(["python3", "tools/build_site.py"], timeout=120)
    docs_ok = proc.returncode == 0 and DOCS_HTML.exists()
    toc_ok = False
    h2 = 0
    if docs_ok:
        text = DOCS_HTML.read_text(encoding="utf-8")
        toc_ok = 'id="toc"' in text
        h2 = len(re.findall(r"<h2[ >]", text))
    docs_ok = docs_ok and toc_ok and h2 >= 5
    record("docs", docs_ok, f"exit={proc.returncode}, toc={toc_ok}, h2={h2}")
    if not docs_ok:
        print("build output tail:\n" + tail(proc.stdout + "\n" + proc.stderr), file=sys.stderr)

    # 3. Render + probe.
    if args.quick:
        record("render", None, "skipped (--quick)")
    elif shutil.which("ffprobe") is None:
        record("render", False, "ffprobe not found")
    else:
        started_ns = time.time_ns()
        proc = run(["npm", "run", "render"], timeout=900)
        mp4s = sorted((path for path in RENDERS.glob("*.mp4") if path.stat().st_mtime_ns >= started_ns), key=lambda path: path.stat().st_mtime_ns) if RENDERS.exists() else []
        if proc.returncode != 0 or not mp4s:
            record("render", False, f"render exit={proc.returncode}, mp4s={len(mp4s)}")
            print("render output tail:\n" + tail(proc.stdout + "\n" + proc.stderr), file=sys.stderr)
        else:
            mp4 = mp4s[-1]
            probe = run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-show_entries",
                    "stream=codec_type,codec_name,width,height,r_frame_rate",
                    "-of",
                    "json",
                    str(mp4),
                ],
                timeout=60,
            )
            try:
                if probe.returncode != 0:
                    raise ValueError(f"ffprobe exit={probe.returncode}")
                data = json.loads(probe.stdout)
                video = next(stream for stream in data["streams"] if stream.get("codec_type") == "video")
                duration = float(data["format"]["duration"])
                numerator, denominator = video["r_frame_rate"].split("/")
                fps = int(numerator) / int(denominator)
                ok = (
                    abs(duration - args.duration) <= 0.5
                    and video["width"] == 1920
                    and video["height"] == 1080
                    and abs(fps - 30) <= 0.01
                    and video.get("codec_name") == "h264"
                )
                record(
                    "render",
                    ok,
                    f"{mp4.name}: {duration:.2f}s, {video['width']}x{video['height']}, "
                    f"{fps:g}fps, {video.get('codec_name')}, {mp4.stat().st_size / 1024:.1f} KB",
                )
            except Exception as exc:  # noqa: BLE001 - report any probe/parse failure
                record("render", False, f"ffprobe parse failed: {exc}")

    passed = sum(1 for item in results if item["status"] == "pass")
    failed = sum(1 for item in results if item["status"] == "fail")
    skipped = sum(1 for item in results if item["status"] == "skipped")
    if args.json:
        print(json.dumps({"passed": passed, "failed": failed, "skipped": skipped, "total": len(results), "checks": results}, ensure_ascii=False, indent=2))
    else:
        print("Harness eval")
        for item in results:
            print(f"[{item['status'].upper()}] {item['name']}: {item['detail']}")
        print(f"Overall: {'FAIL' if failed else 'PARTIAL' if skipped else 'PASS'} (pass={passed}, fail={failed}, skipped={skipped})")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
