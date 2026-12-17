import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("video_harness_eval", Path(__file__).parents[1] / "tools/video_harness_eval.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class HarnessTests(unittest.TestCase):
    def test_check_counts_fails_closed_on_unrecognized_output(self):
        self.assertIsNone(module.check_counts("check completed but output changed"))
        self.assertEqual(module.check_counts("0 error(s), 0 warning(s), 1 info(s)"), (0, 0, 1))
        self.assertEqual(module.check_counts("0 error(s), 2 warning(s)"), (0, 2, 0))

    def evaluate(self, args, counts, render_writes=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs.html"
            docs.write_text('<div id="toc"></div>' + '<h2>title</h2>' * 5)
            renders = root / "renders"
            renders.mkdir()
            (renders / "old.mp4").write_bytes(b"stale")
            def fake_run(cmd, timeout=0):
                if cmd[:3] == ["npm", "run", "check"]:
                    return subprocess.CompletedProcess(cmd, 0, counts, "")
                if cmd[0] == "python3":
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                if cmd[:3] == ["npm", "run", "render"]:
                    if render_writes:
                        (renders / "new.mp4").write_bytes(b"video")
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                if cmd[0] == "ffprobe":
                    payload = {"format": {"duration": "10"}, "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080, "r_frame_rate": "30/1"}]}
                    return subprocess.CompletedProcess(cmd, 0, json.dumps(payload), "")
                raise AssertionError(cmd)
            out = io.StringIO()
            with patch.object(module, "DOCS_HTML", docs), patch.object(module, "RENDERS", renders), patch.object(module, "run", side_effect=fake_run), patch.object(module.shutil, "which", return_value="/usr/bin/ffprobe"), patch.object(sys, "argv", ["eval", "--json", *args]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = module.main()
            return code, json.loads(out.getvalue())

    def test_quick_reports_skipped_not_pass(self):
        code, result = self.evaluate(["--quick"], "0 error(s), 0 warning(s)")
        self.assertEqual(code, 0)
        self.assertEqual((result["passed"], result["skipped"]), (2, 1))
        self.assertEqual(result["checks"][2]["status"], "skipped")

    def test_unknown_check_output_fails(self):
        code, result = self.evaluate(["--quick"], "unknown output")
        self.assertEqual(code, 1)
        self.assertEqual(result["checks"][0]["status"], "fail")

    def test_stale_video_is_not_accepted(self):
        code, result = self.evaluate([], "0 error(s), 0 warning(s)")
        self.assertEqual(code, 1)
        self.assertEqual(result["checks"][2]["status"], "fail")

    def test_new_video_is_verified(self):
        code, result = self.evaluate([], "0 error(s), 0 warning(s)", render_writes=True)
        self.assertEqual(code, 0)
        self.assertEqual(result["checks"][2]["status"], "pass")


if __name__ == "__main__":
    unittest.main()
