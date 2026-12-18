#!/usr/bin/env python3
"""Validate a compact video script, synthesize scene audio and build HyperFrames."""
import argparse
import html
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TYPES = {'intro', 'definition', 'comparison', 'numbered_list', 'steps', 'quote', 'cta'}
ID = re.compile(r'^[a-z0-9][a-z0-9_-]{0,47}$')
VOICE = re.compile(r'^vi-VN-[A-Za-z]+Neural$')
FPS = 30
PAUSE = 0.45


def validate(data):
    if not isinstance(data, dict) or data.get('version') != '1.0' or data.get('brand') != 'thay-triet':
        raise ValueError('version must be 1.0 and brand must be thay-triet')
    if not isinstance(data.get('job_id'), str) or not ID.fullmatch(data['job_id']):
        raise ValueError('job_id must use lowercase letters, numbers, _ or -')
    scenes = data.get('scenes')
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 24:
        raise ValueError('scenes must contain 1–24 scenes')
    seen = set()
    for pos, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            raise ValueError(f'scene {pos}: expected object')
        sid = scene.get('id')
        if not isinstance(sid, str) or not ID.fullmatch(sid) or sid in seen:
            raise ValueError(f'scene {pos}: id invalid or duplicated')
        seen.add(sid)
        typ = scene.get('type')
        if typ not in TYPES:
            raise ValueError(f'scene {sid}: unsupported type')
        for key, limit in [('headline', 120), ('narration', 1800)]:
            val = scene.get(key)
            if not isinstance(val, str) or not val.strip() or len(val) > limit or any(ord(c) < 32 and c not in '\n\t' for c in val):
                raise ValueError(f'scene {sid}: invalid {key} (max {limit})')
        items = scene.get('items', [])
        if not isinstance(items, list) or len(items) > 6 or any(not isinstance(x, str) or not x.strip() or len(x) > 90 for x in items):
            raise ValueError(f'scene {sid}: items must contain at most 6 short strings')
        if typ == 'comparison' and len(items) != 2:
            raise ValueError(f'scene {sid}: comparison requires 2 items')
        if typ in ('numbered_list', 'steps') and len(items) < 2:
            raise ValueError(f'scene {sid}: {typ} requires 2–6 items')
    return data


def run(args, timeout=240):
    try:
        subprocess.run(args, check=True, timeout=timeout, stdout=subprocess.DEVNULL)
    except subprocess.SubprocessError as exc:
        raise ValueError(f'{Path(args[0]).name} failed ({type(exc).__name__})') from None


def probe(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', str(path)], text=True, timeout=30)
    duration = float(json.loads(out)['format']['duration'])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f'invalid audio duration: {path.name}')
    return duration


def stamp(t):
    ms = max(0, round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'


def captions(text, start, duration):
    # Approximate only: audio duration is real but within-scene timings are proportional.
    words = text.split(); groups = [' '.join(words[i:i+7]) for i in range(0, len(words), 7)]
    weights = [len(g) for g in groups]; total = sum(weights); cursor = start
    for index, (group, weight) in enumerate(zip(groups, weights)):
        end = start + duration if index == len(groups)-1 else cursor + duration * weight / total
        yield cursor, end, group
        cursor = end


def edge_captions(path, offset, duration):
    """Offset the provider's timed SRT cues; reject missing or invalid timing."""
    contents = path.read_text(encoding='utf-8-sig').replace('\r\n', '\n').strip()
    entries = []
    def seconds(value):
        h, m, tail = value.replace('.', ',').split(':')
        s, ms = tail.split(',')
        return int(h)*3600 + int(m)*60 + int(s) + int(ms)/1000
    for block in re.split(r'\n\s*\n', contents):
        lines = block.splitlines()
        if len(lines) < 3 or ' --> ' not in lines[1]:
            raise ValueError('TTS subtitles have invalid format')
        a, b = lines[1].split(' --> ', 1)
        start, end = seconds(a), seconds(b)
        text = ' '.join(lines[2:]).strip()
        if not text or start < 0 or end <= start or end > duration + .25:
            raise ValueError('TTS subtitle timestamp outside scene')
        entries.extend(captions(text, offset + start, min(end, duration) - start))
    if not entries:
        raise ValueError('TTS did not provide timed subtitles')
    return entries


def voice_asset(scene):
    name = scene.get('audio_file')
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-]+\.(?:wav|mp3|m4a)', name, re.IGNORECASE):
        raise ValueError(f"scene {scene['id']}: invalid audio_file")
    root = (ROOT/'video16/voiceovers').resolve()
    path = (root/name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"scene {scene['id']}: audio_file missing")
    return path


def scene_markup(scene, start, duration):
    esc = lambda x: html.escape(x, quote=True)
    label = {'intro':'GÓC NHÌN LÃNH ĐẠO', 'definition':'ĐIỀU CẦN HIỂU', 'comparison':'HAI GÓC NHÌN', 'numbered_list':'DẤU HIỆU', 'steps':'CÁC BƯỚC HÀNH ĐỘNG', 'quote':'GÓC SUY NGẪM', 'cta':'CÙNG PHÁT TRIỂN'}[scene['type']]
    items = scene.get('items', [])
    cards = ''.join(f'<div class="card"><span class="num">{i:02}</span><span>{esc(item)}</span></div>' for i, item in enumerate(items, 1))
    if not cards:
        cards = '<div class="graphic"><span class="circle one"></span><span class="circle two"></span><span class="diamond"></span></div>'
    return f'<div class="clip scene" id="{esc(scene["id"])}" data-start="{start:.3f}" data-duration="{duration:.3f}" data-track-index="0"><div class="scene-body"><div class="label">{label}</div><h1>{esc(scene["headline"])}</h1><div class="goldline"></div><div class="cards {esc(scene["type"])}">{cards}</div></div></div>'


def build_html(scenes, total):
    markup = ''.join(scene_markup(s, s['start'], s['duration']) for s in scenes)
    animations = []
    for s in scenes:
        animations.append(f'tl.from("#{s["id"]} .scene-body",{{opacity:0,y:24,duration:.45,ease:"power2.out"}},{s["start"]:.3f});')
        if s.get('items'):
            animations.append(f'tl.from("#{s["id"]} .card",{{opacity:0,y:16,duration:.45,stagger:.35,immediateRender:false}},{s["start"]+.5:.3f});')
        else:
            animations.append(f'tl.from("#{s["id"]} .graphic",{{opacity:0,scale:.8,duration:.7,immediateRender:false}},{s["start"]+.3:.3f});')
    js = '\n'.join(animations)
    return '''<!doctype html><html lang="vi"><head><meta charset="utf-8"><style>
@font-face{font-family:Be;src:url(assets/regular.ttf)}@font-face{font-family:Be;src:url(assets/bold.ttf);font-weight:700}*{box-sizing:border-box}html,body{margin:0;width:1920px;height:1080px;background:#091a26;overflow:hidden}#root{position:relative;width:1920px;height:1080px;overflow:hidden;color:#f8f7ee;font-family:Be,sans-serif;background:radial-gradient(ellipse at 85% 30%,#254f4d,#0b2832 40%,#081824 80%)}.brand{position:absolute;top:65px;left:110px;display:flex;align-items:center;gap:22px;font-size:26px;font-weight:700;color:#f6e4aa}.brand img{width:80px;height:80px;border-radius:50%;background:white;padding:4px}.watermark{position:absolute;right:110px;top:90px;font-size:23px;color:#c2cfc2}.clip{position:absolute;inset:0}.scene-body{position:absolute;top:205px;left:145px;right:145px}.label{font-size:26px;letter-spacing:.14em;color:#e2cb8c;font-weight:700}h1{font-size:67px;line-height:1.18;max-width:1480px;margin:24px 0;color:#fbf9ef}.goldline{width:110px;height:6px;background:#e1c481;margin:20px 0 30px}.cards{display:flex;gap:24px;flex-wrap:wrap;max-width:1530px}.card{display:flex;align-items:center;gap:20px;flex:1 1 30%;min-width:420px;max-width:740px;min-height:112px;padding:24px 30px;border:2px solid #b9cca955;border-radius:20px;background:#b9cca916;font-size:30px;line-height:1.25;font-weight:700}.num{font-size:25px;color:#dfc78e}.graphic{position:relative;width:650px;height:310px}.circle{position:absolute;border-radius:50%;border:3px solid #d8c28766}.one{width:250px;height:250px;left:80px;top:28px}.two{width:250px;height:250px;left:205px;top:28px}.diamond{position:absolute;background:#e0ca8e;transform:rotate(45deg);width:60px;height:60px;left:240px;top:120px}.footer{position:absolute;bottom:60px;left:110px;color:#c4d1c5;font-size:23px}
</style></head><body><div id="root" data-composition-id="master" data-start="0" data-duration="TOTAL" data-width="1920" data-height="1080"><div class="brand"><img src="assets/logo.png" alt="">DƯƠNG MINH TRIẾT</div><div class="watermark">duongminhtriet.com</div>MARKUP<div class="footer">NHÌN LẠI · HIỂU MÌNH · PHÁT TRIỂN</div></div><script src="assets/gsap.min.js"></script><script>window.__timelines=window.__timelines||{};const tl=gsap.timeline({paused:true});JS window.__timelines.master=tl;tl.seek(0);</script></body></html>'''.replace('TOTAL', f'{total:.3f}').replace('JS window', js+'\nwindow').replace('MARKUP', markup)


def prepare(data, out, voice, logo, voice_name='vi-VN-NamMinhNeural'):
    validate(data)
    if voice not in ('edge', 'espeak', 'provided') or not VOICE.fullmatch(voice_name):
        raise ValueError('unsupported voice provider or voice name')
    if not logo.is_file() or logo.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('approved logo PNG is required')
    if out.exists() and any(out.iterdir()):
        raise ValueError('output directory must be empty')
    assets = out/'assets'; assets.mkdir(parents=True, exist_ok=True)
    for src, name in [(logo, 'logo.png'), (ROOT/'assets/fonts/BeVietnamPro-Regular.ttf','regular.ttf'), (ROOT/'assets/fonts/BeVietnamPro-Bold.ttf','bold.ttf'), (ROOT/'vendor/gsap.min.js','gsap.min.js')]:
        shutil.copyfile(src, assets/name)
    processed = []; cursor = 0; all_captions = []; wavs = []
    for i, scene in enumerate(data['scenes']):
        raw = out/f'voice-{i:02}.wav'; padded = out/f'audio-{i:02}.wav'
        if voice == 'edge':
            mp3 = out/f'voice-{i:02}.mp3'
            srt = out/f'voice-{i:02}.srt'
            run(['edge-tts', '--voice', voice_name, '--text', scene['narration'], '--write-media', str(mp3), '--write-subtitles', str(srt)])
            run(['ffmpeg','-v','error','-y','-i',str(mp3),'-ar','48000','-ac','1',str(raw)])
        elif voice == 'espeak':
            run(['espeak-ng','-v','vi','-s','160','-w',str(raw),scene['narration']])
        else:
            run(['ffmpeg','-v','error','-y','-i',str(voice_asset(scene)),'-ar','48000','-ac','1',str(raw)])
        audio_duration = probe(raw)
        frames = math.ceil((audio_duration+PAUSE)*FPS); length = frames/FPS
        run(['ffmpeg','-v','error','-y','-i',str(raw),'-af',f'apad,atrim=duration={length:.6f}','-ar','48000','-ac','1',str(padded)])
        wavs.append(padded); entry = dict(scene, start=cursor, duration=length, audio_duration=audio_duration)
        processed.append(entry)
        all_captions.extend(edge_captions(srt,cursor,audio_duration) if voice == 'edge' else captions(scene['narration'],cursor,audio_duration))
        cursor += length
        if cursor > 240:
            raise ValueError('video exceeds 240 seconds')
    concat = out/'audio-concat.txt'
    concat.write_text(''.join(f"file '{p.name}'\n" for p in wavs), encoding='utf-8')
    run(['ffmpeg','-v','error','-y','-f','concat','-safe','1','-i',str(concat),'-c','copy',str(out/'narration.wav')])
    (out/'index.html').write_text(build_html(processed,cursor), encoding='utf-8')
    for i in range(len(all_captions) - 1):
        a, b, txt = all_captions[i]
        next_start = all_captions[i+1][0]
        if b > next_start:
            if next_start <= a:
                raise ValueError('overlapping subtitle timestamps')
            all_captions[i] = (a, next_start, txt)
    (out/'captions.srt').write_text('\n'.join(f'{i}\n{stamp(a)} --> {stamp(b)}\n{txt}\n' for i,(a,b,txt) in enumerate(all_captions,1)),encoding='utf-8')
    alignment = 'edge_sentence_boundaries_interpolated' if voice == 'edge' else 'estimated_proportional'
    (out/'timeline.json').write_text(json.dumps({'job_id':data['job_id'],'duration':cursor,'fps':FPS,'subtitle_alignment':alignment,'scenes':[{'id':s['id'],'type':s['type'],'start':s['start'],'duration':s['duration'],'audio_duration':s['audio_duration']} for s in processed]}, ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'job_id':data['job_id'],'scenes':len(processed),'duration':round(cursor,3),'subtitle_alignment':alignment},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--job',required=True);parser.add_argument('--logo',required=True);parser.add_argument('--out',default='.video16-build');parser.add_argument('--voice',choices=['edge','espeak','provided'],default='edge');parser.add_argument('--voice-name',default='vi-VN-NamMinhNeural');args=parser.parse_args()
    try:
        prepare(json.loads(Path(args.job).read_text(encoding='utf-8')),Path(args.out),args.voice,Path(args.logo),args.voice_name)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f'PREPARE_FAILED: {exc}')

if __name__ == '__main__': main()
