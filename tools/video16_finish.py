#!/usr/bin/env python3
"""Mux narration and estimated captions, then verify streams and durations."""
import argparse
import json
import subprocess
from pathlib import Path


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
    subtitle_style=("Fontname=DejaVu Sans,Fontsize=48,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H0008141D,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginL=130,MarginR=240,MarginV=350" if height>width else "Fontname=DejaVu Sans,Fontsize=30,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00102028,BorderStyle=3,Outline=2,Shadow=1,MarginV=54")
    # Paths passed to subtitles are fixed relative to cwd, not user-supplied filter expressions.
    cmd=['ffmpeg','-v','error','-y','-i',str(videos[0]),'-i',str(narration),'-vf',f"subtitles=filename=captions.srt:force_style='{subtitle_style}'",'-map','0:v:0','-map','1:a:0','-c:v','libx264','-crf','19','-preset','veryfast','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(target)]
    subprocess.run(cmd,cwd=root,check=True,timeout=900)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,duration','-of','json',str(target)],text=True))
    video=next(x for x in info['streams'] if x['codec_type']=='video');audio=next(x for x in info['streams'] if x['codec_type']=='audio');n,d=map(int,video['r_frame_rate'].split('/'));duration=float(info['format']['duration'])
    if video['codec_name']!='h264' or (video['width'],video['height'])!=(width,height) or abs(n/d-30)>.01 or audio['codec_name']!='aac' or abs(duration-timeline['duration'])>.3 or abs(float(audio['duration'])-timeline['duration'])>.3:
        raise SystemExit('Final video/audio verification failed')
    (output/'captions.srt').write_bytes((root/'captions.srt').read_bytes())
    (output/'timeline.json').write_bytes((root/'timeline.json').read_bytes())
    result={'status':'pass','job_id':timeline['job_id'],'duration':duration,'video':f'{width}x{height} h264 30fps','format':timeline.get('format','landscape'),'audio':'aac','subtitle_alignment':timeline['subtitle_alignment'],'output':target.name}
    (output/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
