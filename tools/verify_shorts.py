#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

files = list(Path(sys.argv[1]).glob('*.mp4'))
if len(files) != 1:
    raise SystemExit('Expected exactly one freshly rendered MP4')
data = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type,codec_name,width,height,r_frame_rate','-of','json',str(files[0])], text=True))
video = next(x for x in data['streams'] if x['codec_type'] == 'video')
fps_parts = video['r_frame_rate'].split('/')
fps = int(fps_parts[0])/int(fps_parts[1])
duration = float(data['format']['duration'])
if video['codec_name'] != 'h264' or (video['width'],video['height']) != (1080,1920) or abs(fps-30)>.01 or abs(duration-18)>.5:
    raise SystemExit('Video does not match 1080x1920 h264 30fps 18s')
print(f'PASS: {files[0].name}, {duration:.2f}s, 1080x1920, {fps:g}fps, h264')
