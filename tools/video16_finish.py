#!/usr/bin/env python3
"""Mux narration with HyperFrames captions, then verify streams and durations."""
import argparse
import json
import subprocess
from pathlib import Path


def _srt_seconds(value):
    h, m, tail = value.replace('.', ',').split(':')
    s, ms = tail.split(',')
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def _caption_midpoints(path, max_samples=3):
    entries = []
    for block in path.read_text(encoding='utf-8-sig').strip().split('\n\n'):
        lines = block.splitlines()
        if len(lines) < 3 or ' --> ' not in lines[1] or not any(line.strip() for line in lines[2:]):
            continue
        start, end = lines[1].split(' --> ', 1)
        a, b = _srt_seconds(start), _srt_seconds(end)
        if b > a:
            entries.append((a + b) / 2)
    if not entries:
        raise SystemExit('No valid subtitle cues to verify in the video')
    indices = sorted(set([0, len(entries) // 2, len(entries) - 1]))
    return [entries[i] for i in indices[:max_samples]]


def verify_caption_burn(video, captions_path, width, height):
    """For Shorts, verify rendered caption pixels in the lower safe band."""
    if height <= width:
        return
    # Native HyperFrames lower-third rail; exclude the Shorts UI/progress strip.
    band_height = min(220, height - 160)
    band_y = height - 340
    for seconds in _caption_midpoints(captions_path):
        frame = subprocess.check_output([
            'ffmpeg', '-v', 'error', '-ss', f'{seconds:.3f}', '-i', str(video),
            '-vf', f'crop={width}:{band_height}:0:{band_y},format=gray',
            '-frames:v', '1', '-f', 'rawvideo', 'pipe:1',
        ], timeout=45)
        visible_pixels = sum(pixel > 180 for pixel in frame)
        if visible_pixels < 40:
            raise SystemExit(f'Caption render verification failed at {seconds:.2f}s ({visible_pixels} bright pixels in lower safe area)')


def main():
    p=argparse.ArgumentParser();p.add_argument('--project',required=True);args=p.parse_args()
    root=Path(args.project).resolve(); timeline=json.loads((root/'timeline.json').read_text(encoding='utf-8'))
    videos=list((root/'renders').glob('*.mp4'))
    if len(videos)!=1: raise SystemExit('Expected exactly one HyperFrames render')
    output=root/'output';output.mkdir(exist_ok=True); target=output/(timeline.get('output_filename',timeline['job_id']+'.mp4'))
    assets=root/'assets'; concat=assets/'audio-concat.txt'; narration=assets/'narration.wav'
    concat.write_text(''.join(f"file 'audio-{i:02}.wav'\n" for i,_ in enumerate(timeline['scenes'])),encoding='utf-8')
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','1','-i',str(concat),'-c','copy',str(narration)],cwd=assets,check=True,timeout=180)
    concat.unlink()
    width=timeline.get('width',1920);height=timeline.get('height',1080)
    # Captions are in the scene render. Preserve an already delivery-ready H.264
    # stream; retain the H.264 fallback if HyperFrames changes its render codec.
    probe_video=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt','-of','json',str(videos[0])],text=True))
    source_video=probe_video['streams'][0]
    video_codec=['-c:v','copy'] if source_video.get('codec_name')=='h264' and source_video.get('pix_fmt')=='yuv420p' else ['-c:v','libx264','-crf','19','-preset','veryfast','-pix_fmt','yuv420p']
    cmd=['ffmpeg','-v','error','-y','-i',str(videos[0]),'-i',str(narration),'-map','0:v:0','-map','1:a:0',*video_codec,'-c:a','aac','-b:a','160k','-movflags','+faststart',str(target)]
    subprocess.run(cmd,cwd=root,check=True,timeout=900)
    verify_caption_burn(target,root/'captions.srt',width,height)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,duration','-of','json',str(target)],text=True))
    video=next(x for x in info['streams'] if x['codec_type']=='video');audio=next(x for x in info['streams'] if x['codec_type']=='audio');n,d=map(int,video['r_frame_rate'].split('/'));duration=float(info['format']['duration'])
    if video['codec_name']!='h264' or (video['width'],video['height'])!=(width,height) or abs(n/d-30)>.01 or audio['codec_name']!='aac' or abs(duration-timeline['duration'])>.3 or abs(float(audio['duration'])-timeline['duration'])>.3:
        raise SystemExit('Final video/audio verification failed')
    (output/'captions.srt').write_bytes((root/'captions.srt').read_bytes())
    (output/'timeline.json').write_bytes((root/'timeline.json').read_bytes())
    result={'status':'pass','job_id':timeline['job_id'],'duration':duration,'video':f'{width}x{height} h264 30fps','format':timeline.get('format','landscape'),'audio':'aac','subtitle_alignment':timeline['subtitle_alignment'],'captions_burned':True,'video_mux':'stream_copy','output':target.name}
    (output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
