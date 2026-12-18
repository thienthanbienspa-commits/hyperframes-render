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
FORMATS = {'landscape': (1920, 1080), 'shorts': (1080, 1920)}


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
        if 'asset_id' in scene:
            asset_id = scene['asset_id']
            if not isinstance(asset_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', asset_id):
                raise ValueError(f'scene {sid}: invalid asset_id')
            brand_asset(asset_id)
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


def brand_asset(asset_id):
    manifest = ROOT/'assets/brand/thay-triet/manifest.json'
    try:
        assets = json.loads(manifest.read_text(encoding='utf-8'))['assets']
    except (OSError, KeyError, json.JSONDecodeError):
        raise ValueError('brand asset manifest is missing or invalid') from None
    item = next((asset for asset in assets if asset.get('id') == asset_id), None)
    if item is None:
        raise ValueError(f'unknown brand asset_id: {asset_id}')
    root = (ROOT/'assets/brand/thay-triet').resolve()
    path = (ROOT/item.get('path', '')).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in ('.jpg', '.jpeg', '.png', '.webp') or not path.is_file():
        raise ValueError(f'brand asset is not a local supported image: {asset_id}')
    kind = item.get('kind')
    if kind not in ('portrait', 'wide-stage-photo', 'training-photo'):
        raise ValueError(f'brand asset kind is unsupported: {asset_id}')
    return dict(item, source_path=path)


def esc(value):
    return html.escape(str(value), quote=True)


def visual_markup(scene):
    """Choose a reusable visual grammar from the scene type and script data."""
    items = scene.get('items', [])
    if scene['type'] == 'comparison':
        return '<div class="compare">' + ''.join(
            f'<div class="compare-card"><span class="num">0{i+1}</span><span>{esc(value)}</span></div>'
            for i, value in enumerate(items)
        ) + '<span class="versus" data-layout-ignore="true">VS</span></div>'
    if scene['type'] == 'steps':
        return '<div class="steps">' + ''.join(
            f'<div class="step"><span class="step-no">{i+1:02}</span><span>{esc(value)}</span></div>'
            for i, value in enumerate(items)
        ) + '</div>'
    if scene['type'] == 'numbered_list':
        return '<div class="list-grid">' + ''.join(
            f'<div class="list-card"><span class="num">{i+1:02}</span><span>{esc(value)}</span></div>'
            for i, value in enumerate(items)
        ) + '</div>'
    if scene['type'] == 'quote':
        text = items[0] if items else scene['headline']
        return f'<div class="quote"><span class="quote-mark">“</span><span>{esc(text)}</span><i></i></div>'
    if items:
        return '<div class="concepts">' + ''.join(
            f'<div class="concept"><span class="concept-dot">{i+1:02}</span><span>{esc(value)}</span></div>'
            for i, value in enumerate(items)
        ) + '</div>'
    if scene['type'] == 'cta':
        return '<div class="cta-orbit"><span class="orbit orbit-a"></span><span class="orbit orbit-b"></span><span class="orbit-core">CÙNG<br>PHÁT TRIỂN</span></div>'
    return '<div class="concept-map"><span class="map-node node-a">NHẬN DIỆN</span><span class="map-line"></span><span class="map-node node-b">THẤU HIỂU</span><span class="map-line"></span><span class="map-node node-c">HÀNH ĐỘNG</span></div>'


SCENE_CSS = '''
@font-face{font-family:Be;src:url(../assets/regular.ttf)}@font-face{font-family:Be;src:url(../assets/bold.ttf);font-weight:700}
*{box-sizing:border-box}html,body{margin:0;width:1920px;height:1080px;overflow:hidden;background:#081824;color:#f8f7ee;font-family:Be,"DejaVu Sans",sans-serif}.clip{position:absolute;inset:0}
#root{position:relative;width:1920px;height:1080px;overflow:hidden;background:radial-gradient(ellipse at 82% 22%,#285451 0,#11343d 34%,#091a26 76%)}
#root:before{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#d6c28a08 1px,transparent 1px),linear-gradient(#d6c28a08 1px,transparent 1px);background-size:64px 64px;mask-image:linear-gradient(90deg,transparent,#000 40%,#000)}
.glow{position:absolute;width:620px;height:620px;right:-165px;top:180px;border:1px solid #e2cb8c24;border-radius:50%;box-shadow:0 0 0 58px #e2cb8c08,0 0 0 116px #e2cb8c06}
.scene{position:absolute;inset:0}.brand{position:absolute;top:54px;left:104px;display:flex;align-items:center;gap:20px;font-size:30px;font-weight:700;letter-spacing:.04em;color:#f4e4b7}.brand img{width:84px;height:84px;border-radius:50%;background:white;padding:4px;object-fit:contain}.watermark{position:absolute;right:104px;top:80px;font-size:28px;color:#c4d2cc;letter-spacing:.02em}
.scene-body{position:absolute;top:205px;left:140px;right:140px}.label{font-size:30px;letter-spacing:.16em;color:#e2cb8c;font-weight:700}.headline{font-size:68px;line-height:1.15;max-width:1540px;margin:20px 0 22px;color:#fffdf4;font-weight:700;letter-spacing:-.02em}.goldline{width:116px;height:6px;background:#e1c481;margin:0 0 44px;border-radius:8px}.footer{position:absolute;bottom:56px;left:104px;color:#c4d1c5;font-size:28px;letter-spacing:.08em}.scene-progress{position:absolute;top:auto;right:auto;bottom:0;left:0;width:100%;height:8px;transform-origin:left center;background:linear-gradient(90deg,#c5a85f,#f4e3b5,#8db7a3)}audio{display:none}
.scene-body.has-photo{top:172px;left:120px;right:120px;display:grid;grid-template-columns:minmax(0,1.12fr) minmax(430px,.88fr);gap:56px;align-items:center}.scene-copy{min-width:0}.has-photo .headline{font-size:60px;max-width:100%}.has-photo .concepts,.has-photo .list-grid{grid-template-columns:1fr;gap:14px}.has-photo .concept,.has-photo .list-card{min-height:92px;padding:18px 22px;font-size:34px}.has-photo .compare{gap:34px;max-width:100%}.has-photo .compare-card{min-height:220px;padding:28px;font-size:30px}.has-photo .versus{width:66px;height:66px;font-size:23px}.has-photo .steps{gap:18px}.has-photo .step{min-height:170px;padding:22px 18px;font-size:34px}.scene-photo{position:relative;margin:26px 0 0;height:560px;overflow:hidden;border:2px solid #e1c48199;border-radius:30px;background:linear-gradient(145deg,#285451,#091a26);box-shadow:0 26px 70px #0005,0 0 0 10px #e1c4810d}.scene-photo img{display:block;width:100%;height:100%;object-fit:cover;object-position:center}.photo-portrait .scene-photo{height:580px;max-width:500px;justify-self:center;aspect-ratio:0.86}.photo-wide-stage-photo .scene-photo,.photo-training-photo .scene-photo{height:440px;align-self:center}.scene-photo:after{content:"";position:absolute;inset:45% 0 0;background:linear-gradient(transparent,#06151de8)}.scene-photo figcaption{position:absolute;z-index:1;bottom:25px;left:28px;right:28px;color:#f4e4b7;font-size:21px;letter-spacing:.1em;font-weight:700;text-transform:uppercase}
.concepts,.list-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px;max-width:1550px}.concept,.list-card{display:flex;align-items:center;gap:22px;min-height:142px;padding:28px 30px;border:1px solid #d7c38855;border-radius:22px;background:linear-gradient(135deg,#ffffff13,#ffffff05);font-size:34px;line-height:1.22;font-weight:700;box-shadow:0 18px 44px #0002}.num{display:grid;place-items:center;flex:0 0 58px;height:58px;border:1px solid #e2cb8c99;border-radius:50%;font-size:28px;color:#f0d99c;background:#d6c28a12}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:52px;max-width:1480px;position:relative}.compare-card{min-height:250px;padding:38px;display:flex;flex-direction:column;justify-content:space-between;border-radius:28px;border:1px solid #d7c38866;background:linear-gradient(145deg,#ffffff18,#ffffff06);font-size:38px;line-height:1.22;font-weight:700}.compare-card:nth-child(2){border-color:#8fc1a088;background:linear-gradient(145deg,#70b29a27,#ffffff06)}.versus{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);display:grid;place-items:center;width:88px;height:88px;border-radius:50%;border:2px solid #0b2630;background:#dfc78e;color:#12262a;font-size:30px;font-weight:700}
.steps{display:flex;align-items:stretch;gap:26px;max-width:1550px;position:relative}.step{position:relative;flex:1;min-height:190px;padding:28px 26px;border:1px solid #d7c38855;border-radius:22px;background:#ffffff0d;display:flex;flex-direction:column;justify-content:space-between;gap:24px;font-size:33px;line-height:1.2;font-weight:700}.step:not(:last-child):after{content:"";position:absolute;right:-29px;top:50%;width:30px;height:3px;background:#dfc78e}.step-no{font-size:30px;color:#e5ce91}
.quote{position:relative;max-width:1320px;padding:50px 58px 54px 100px;border-left:5px solid #e1c481;background:linear-gradient(90deg,#d6c28a18,transparent);font-size:48px;font-weight:700;line-height:1.25}.quote-mark{position:absolute;left:28px;top:18px;font-size:84px;color:#e1c481}.quote i{display:block;width:110px;height:5px;margin-top:32px;background:#e1c481}
.concept-map{display:flex;align-items:center;gap:22px;max-width:1500px}.map-node{padding:30px 34px;border:1px solid #d7c38877;border-radius:999px;background:#ffffff0d;font-size:32px;font-weight:700;white-space:nowrap}.node-b{background:#d6c28a;color:#12262a}.map-line{height:3px;flex:1;min-width:45px;background:linear-gradient(90deg,#d6c28a55,#d6c28a)}
.cta-orbit{position:relative;width:360px;height:300px;margin-left:70px}.orbit{position:absolute;left:26px;top:0;width:260px;height:260px;border:2px solid #dfc78e66;border-radius:50%}.orbit-b{left:84px;top:38px;border-color:#8fc1a088}.orbit-core{position:absolute;left:69px;top:78px;width:160px;height:160px;display:grid;place-content:center;text-align:center;border-radius:50%;background:#e1c481;color:#10252c;font-size:30px;line-height:1.15;font-weight:700}
.caption-rail{position:absolute;left:50%;bottom:58px;width:max-content;max-width:calc(100% - 220px);padding:12px 24px;border:1px solid #e1c48188;border-radius:16px;background:#06151df0;box-shadow:0 12px 30px #0006;color:#fffdf4;font-size:28px;line-height:1.2;font-weight:700;text-align:center;text-shadow:0 2px 12px #000;opacity:0;visibility:hidden;pointer-events:none;z-index:8}
'''

SHORTS_CSS = '''
html,body,#root{width:1080px;height:1920px}
.brand{top:200px;left:130px;gap:14px;font-size:28px}.brand img{width:72px;height:72px}
.watermark{display:none}
.scene-body{top:350px;left:130px;right:300px;bottom:700px;display:flex;flex-direction:column;justify-content:center}
.label{font-size:28px}.headline{font-size:64px;line-height:1.1;max-width:650px;margin:16px 0 22px}.goldline{width:100px;height:5px;margin-bottom:30px}
.footer{display:none}
.scene-body.has-photo{top:350px;left:130px;right:300px;bottom:700px;display:flex;flex-direction:column;justify-content:flex-start;gap:22px}
.scene-body.has-photo .scene-copy{order:2}.scene-photo{order:1;width:100%;height:220px;margin:0;border-radius:24px;flex:0 0 auto}
.photo-portrait .scene-photo{width:250px;max-width:100%;height:290px;aspect-ratio:.86;align-self:center;flex:0 0 290px}.photo-portrait .scene-photo img{object-position:center 20%}
.photo-wide-stage-photo .scene-photo,.photo-training-photo .scene-photo{width:100%;max-width:940px;height:220px;align-self:center;flex:0 0 220px}.scene-body.type-steps .scene-photo{height:170px;flex-basis:170px}
.scene-photo figcaption{display:none}
.has-photo .headline{font-size:50px;line-height:1.08;margin:12px 0 16px}
.has-photo .goldline{margin-bottom:20px}
.concepts,.list-grid{grid-template-columns:1fr;gap:14px;max-width:100%}
.concept,.list-card{min-height:90px;padding:18px 22px;font-size:34px}
.compare{grid-template-columns:1fr;gap:26px;max-width:100%}.compare-card{min-height:165px;padding:28px;font-size:32px}.versus{width:70px;height:70px;font-size:28px}
.has-photo .compare-card{min-height:130px;font-size:34px;padding:22px}
.steps{flex-direction:column;gap:18px;max-width:100%}.step{min-height:100px;flex:0 0 auto;padding:20px 22px;font-size:34px}
.step:not(:last-child):after{right:50%;top:auto;bottom:-20px;width:3px;height:22px}
.concept-map{flex-direction:column;align-items:stretch;gap:10px;max-width:780px}.map-node{white-space:normal;text-align:center;font-size:28px;padding:22px 24px}.map-line{width:3px;height:20px;min-width:3px;align-self:center;flex:0 0 20px}
.quote{max-width:100%;font-size:38px;padding:40px 36px 40px 78px}.quote-mark{left:20px;top:4px;font-size:64px}
.cta-orbit{margin:16px auto 0;transform:scale(.92);transform-origin:top center}
.scene-progress{height:8px}
.caption-rail{bottom:190px;max-width:calc(100% - 160px);padding:14px 22px;border-radius:18px;font-size:34px;line-height:1.18}
'''


def composition_css(width, height):
    css = SCENE_CSS.replace('1920px', f'{width}px').replace('1080px', f'{height}px')
    return css + SHORTS_CSS if (width, height) == FORMATS['shorts'] else css


def composition_shell(comp_id, duration, body, width=1920, height=1080):
    css = composition_css(width, height)
    return f'''<!doctype html><html lang="vi"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div id="root" data-composition-id="{esc(comp_id)}" data-width="{width}" data-height="{height}" data-duration="{duration:.3f}">{body}</div>
<script src="../assets/gsap.min.js"></script><script>window.__timelines=window.__timelines||{{}};const tl=gsap.timeline({{paused:true}});TIMELINE
window.__timelines["{esc(comp_id)}"]=tl;tl.seek(0);</script></body></html>'''


def scene_html(scene, asset=None, width=1920, height=1080):
    sid, duration = scene['id'], scene['duration']
    audio_duration = scene.get('audio_duration', duration)
    label = {'intro':'GÓC NHÌN LÃNH ĐẠO', 'definition':'ĐIỀU CẦN HIỂU', 'comparison':'HAI GÓC NHÌN', 'numbered_list':'DẤU HIỆU', 'steps':'CÁC BƯỚC HÀNH ĐỘNG', 'quote':'GÓC SUY NGẪM', 'cta':'CÙNG PHÁT TRIỂN'}[scene['type']]
    copy = f'<div class="scene-copy"><div class="label">{label}</div><h1 class="headline">{esc(scene["headline"])}</h1><div class="goldline"></div>{visual_markup(scene)}</div>'
    copy_content = copy[len('<div class="scene-copy">'):-len('</div>')]
    if asset:
        photo = f'<figure class="scene-photo"><img src="../{esc(asset["output_path"])}" alt="{esc(asset["alt"])}"><figcaption>DƯƠNG MINH TRIẾT</figcaption></figure>'
        scene_body = f'<div class="scene-body has-photo type-{esc(scene["type"])} photo-{esc(asset["kind"])}">{copy}{photo}</div>'
    else:
        scene_body = f'<div class="scene-body">{copy_content}</div>'
    caption_html = ''.join(
        f'<div class="caption-rail" data-layout-ignore="true" id="{esc(sid)}-caption-{i:02}">{esc(cue["text"])}</div>'
        for i, cue in enumerate(scene.get('caption_cues', []))
    )
    body = f'''<div class="glow" data-layout-ignore="true"></div><div class="clip scene" id="{esc(sid)}-scene" data-start="0" data-duration="{duration:.3f}" data-track-index="0">
<div class="brand"><img src="../assets/logo.png" alt="">DƯƠNG MINH TRIẾT</div><div class="watermark">duongminhtriet.com</div>
{scene_body}{caption_html}
<div class="footer">NHÌN LẠI · HIỂU MÌNH · PHÁT TRIỂN</div><div class="clip scene-progress" id="{esc(sid)}-progress" data-start="0" data-duration="{duration:.3f}" data-track-index="1"></div><audio class="clip voice-audio" id="{esc(sid)}-voice" data-start="0" data-duration="{audio_duration:.3f}" data-track-index="2" src="../assets/{esc(scene.get('audio_filename', 'audio-00.wav'))}"></audio></div>'''
    timeline = scene_timeline(scene, duration, bool(asset))
    return composition_shell(sid, duration, body, width, height).replace('TIMELINE', timeline)


def scene_motion(scene):
    """Apply a deterministic, type-specific entrance to the existing visual grammar."""
    sid = scene['id']
    return {
        'intro': f'''tl.from("#{sid}-scene .map-node",{{y:28,opacity:0,stagger:.16,duration:.55,ease:"back.out(1.4)"}},.45);
tl.from("#{sid}-scene .map-line",{{scaleX:0,transformOrigin:"left center",stagger:.14,duration:.42,ease:"power2.out"}},.65);''',
        'definition': f'''tl.from("#{sid}-scene .concept,#{sid}-scene .map-node",{{y:24,opacity:0,stagger:.12,duration:.5,ease:"power2.out"}},.45);
tl.from("#{sid}-scene .map-line",{{scaleX:0,transformOrigin:"left center",stagger:.12,duration:.4}},.62);''',
        'comparison': f'''tl.from("#{sid}-scene .compare-card:first-child",{{x:-58,opacity:0,duration:.58,ease:"power3.out"}},.45);
tl.from("#{sid}-scene .compare-card:nth-child(2)",{{x:58,opacity:0,duration:.58,ease:"power3.out"}},.52);
tl.from("#{sid}-scene .versus",{{scale:0,rotation:-24,opacity:0,duration:.8,ease:"back.out(1.8)"}},.5);''',
        'numbered_list': f'''tl.from("#{sid}-scene .list-card",{{y:34,scale:.94,opacity:0,stagger:.11,duration:.48,ease:"back.out(1.35)"}},.45);''',
        'steps': f'''tl.from("#{sid}-scene .step",{{x:24,opacity:0,stagger:.14,duration:.5,ease:"power2.out"}},.45);
tl.from("#{sid}-scene .step-no",{{scale:.55,opacity:0,stagger:.14,duration:.42,ease:"back.out(1.7)"}},.6);''',
        'quote': f'''tl.from("#{sid}-scene .quote",{{x:-38,opacity:0,duration:.62,ease:"power2.out"}},.45);
tl.from("#{sid}-scene .quote-mark",{{rotation:-18,scale:.7,opacity:0,duration:.48,ease:"back.out(1.7)"}},.58);
tl.from("#{sid}-scene .quote i",{{scaleX:0,transformOrigin:"left center",duration:.52,ease:"power2.out"}},.9);''',
        'cta': f'''tl.from("#{sid}-scene .orbit",{{rotation:-28,scale:.86,opacity:0,stagger:.12,duration:.78,ease:"power2.out"}},.45);
tl.from("#{sid}-scene .orbit-core",{{scale:.65,opacity:0,duration:.58,ease:"back.out(1.8)"}},.72);'''
    }[scene['type']]


def scene_timeline(scene, duration, has_photo=False):
    sid = scene['id']
    photo_motion = f'tl.fromTo("#{sid}-scene .scene-photo img",{{scale:1}},{{scale:1.045,duration:{min(duration,9):.3f},ease:"none"}},.4);' if has_photo else ''
    caption_motion = []
    for index, cue in enumerate(scene.get('caption_cues', [])):
        cue_id = f'{sid}-caption-{index:02}'
        start = max(0, min(float(cue['start']), duration))
        end = max(start + .04, min(float(cue['end']), duration))
        hide_at = max(start + .04, end - .1)
        caption_motion.append(
            f'tl.fromTo("#{cue_id}",{{autoAlpha:0,y:12}},{{autoAlpha:1,y:0,duration:.18,ease:"power2.out",immediateRender:false}},{start:.3f});'
            f'tl.to("#{cue_id}",{{autoAlpha:0,y:-4,duration:.12,ease:"power1.in"}},{hide_at:.3f});'
        )
    return f'''tl.fromTo("#{sid}-scene .scene-body",{{opacity:0,y:30}},{{opacity:1,y:0,duration:.55,ease:"power2.out",immediateRender:false}},.08);
tl.from("#{sid}-scene .brand,#{sid}-scene .watermark,#{sid}-scene .footer",{{opacity:0,duration:.45}},.12);
tl.fromTo("#{sid}-scene .goldline",{{scaleX:0,transformOrigin:"left center"}},{{scaleX:1,duration:.62,ease:"power2.out"}},.32);
{scene_motion(scene)}{photo_motion}
{''.join(caption_motion)}
tl.fromTo("#{sid}-progress",{{scaleX:0}},{{scaleX:1,duration:{duration:.3f},ease:"none"}},0);'''



def group_html(comp_id, children, duration, width=1920, height=1080):
    mounts = ''.join(
        f'<div class="clip" id="mount-{esc(item["id"])}" data-composition-id="{esc(item["id"])}" data-composition-src="{esc(item["src"])}" data-start="{item["start"]:.3f}" data-duration="{item["duration"]:.3f}" data-track-index="{i}"></div>'
        for i, item in enumerate(children)
    )
    return composition_shell(comp_id, duration, mounts, width, height).replace('TIMELINE', '')


def build_compositions(scenes, total, out, brand_assets=None, width=1920, height=1080):
    """Build a balanced 3×3 composition tree so every track stays reviewable."""
    brand_assets = brand_assets or {}
    for scene in scenes:
        asset = brand_assets.get(scene.get('asset_id'))
        (out/'compositions'/f'{scene["id"]}.html').write_text(scene_html(scene, asset, width, height), encoding='utf-8')
    # Groups contain at most three scenes; chapters contain at most three groups;
    # the master contains at most three chapters (capacity: 27 scenes).
    groups = []
    for g, offset in enumerate(range(0, len(scenes), 3), 1):
        batch = scenes[offset:offset+3]
        start = batch[0]['start']
        duration = batch[-1]['start'] + batch[-1]['duration'] - start
        children = [dict(id=s['id'], src=f'compositions/{s["id"]}.html', start=s['start']-start, duration=s['duration']) for s in batch]
        cid = f'segment-{g:02}'
        (out/'compositions'/f'{cid}.html').write_text(group_html(cid, children, duration, width, height), encoding='utf-8')
        groups.append(dict(id=cid, src=f'compositions/{cid}.html', start=start, duration=duration))
    chapters = []
    for c, offset in enumerate(range(0, len(groups), 3), 1):
        batch = groups[offset:offset+3]
        start = batch[0]['start']
        duration = batch[-1]['start'] + batch[-1]['duration'] - start
        children = [dict(id=x['id'], src=f'compositions/{x["id"]}.html', start=x['start']-start, duration=x['duration']) for x in batch]
        cid = f'chapter-{c:02}'
        (out/'compositions'/f'{cid}.html').write_text(group_html(cid, children, duration, width, height), encoding='utf-8')
        chapters.append(dict(id=cid, src=f'compositions/{cid}.html', start=start, duration=duration))
    mounts = ''.join(
        f'<div class="clip" id="mount-{x["id"]}" data-composition-id="{x["id"]}" data-composition-src="{x["src"]}" data-start="{x["start"]:.3f}" data-duration="{x["duration"]:.3f}" data-track-index="{i}"></div>'
        for i, x in enumerate(chapters)
    )
    root = f'''<!doctype html><html lang="vi"><head><meta charset="utf-8"><style>html,body,#root{{margin:0;width:{width}px;height:{height}px;overflow:hidden;background:#091a26}}#root{{position:relative}}.clip{{position:absolute;inset:0}}</style></head><body><div id="root" data-composition-id="master" data-start="0" data-duration="{total:.3f}" data-width="{width}" data-height="{height}">{mounts}</div><script src="assets/gsap.min.js"></script><script>window.__timelines=window.__timelines||{{}};const tl=gsap.timeline({{paused:true}});tl.fromTo("#root",{{backgroundColor:"#091a26"}},{{backgroundColor:"#102a32",duration:{total:.3f},ease:"none"}},0);window.__timelines.master=tl;tl.seek(0);</script></body></html>'''
    (out/'index.html').write_text(root, encoding='utf-8')


def prepare(data, out, voice, logo, voice_name='vi-VN-NamMinhNeural', video_format='landscape'):
    validate(data)
    if video_format not in FORMATS:
        raise ValueError('unsupported video format')
    width, height = FORMATS[video_format]
    if voice not in ('edge', 'espeak', 'provided') or not VOICE.fullmatch(voice_name):
        raise ValueError('unsupported voice provider or voice name')
    if not logo.is_file() or logo.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('approved logo PNG is required')
    if out.exists() and any(out.iterdir()):
        raise ValueError('output directory must be empty')
    assets = out/'assets'; assets.mkdir(parents=True, exist_ok=True)
    for src, name in [(logo, 'logo.png'), (ROOT/'assets/fonts/BeVietnamPro-Regular.ttf','regular.ttf'), (ROOT/'assets/fonts/BeVietnamPro-Bold.ttf','bold.ttf'), (ROOT/'vendor/gsap.min.js','gsap.min.js')]:
        shutil.copyfile(src, assets/name)
    rendered_assets = {}
    for asset_id in sorted({scene['asset_id'] for scene in data['scenes'] if 'asset_id' in scene}):
        item = brand_asset(asset_id)
        relative_path = Path('brand')/'thay-triet'/item['source_path'].name
        destination = assets/relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item['source_path'], destination)
        rendered_assets[asset_id] = dict(item, output_path=Path('assets')/relative_path)
    processed = []; cursor = 0; all_captions = []
    for i, scene in enumerate(data['scenes']):
        raw = out/f'voice-{i:02}.wav'; padded = assets/f'audio-{i:02}.wav'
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
        entry = dict(scene, start=cursor, duration=length, audio_duration=audio_duration, audio_filename=padded.name)
        scene_captions = list(edge_captions(srt,cursor,audio_duration) if voice == 'edge' else captions(scene['narration'],cursor,audio_duration))
        entry['caption_cues'] = [
            {'start': round(a-cursor, 3), 'end': round(b-cursor, 3), 'text': caption_text}
            for a, b, caption_text in scene_captions
        ]
        processed.append(entry)
        all_captions.extend(scene_captions)
        cursor += length
        if cursor > 240:
            raise ValueError('video exceeds 240 seconds')
    # Remove TTS intermediates; composition assets below are the only audio files
    # HyperFrames needs to inspect and render.
    for path in out.glob('voice-*'):
        path.unlink()
    (out/'compositions').mkdir(parents=True, exist_ok=True)
    build_compositions(processed,cursor,out,rendered_assets,width,height)
    for i in range(len(all_captions) - 1):
        a, b, txt = all_captions[i]
        next_start = all_captions[i+1][0]
        if b > next_start:
            if next_start <= a:
                raise ValueError('overlapping subtitle timestamps')
            all_captions[i] = (a, next_start, txt)
    (out/'captions.srt').write_text('\n'.join(f'{i}\n{stamp(a)} --> {stamp(b)}\n{txt}\n' for i,(a,b,txt) in enumerate(all_captions,1)),encoding='utf-8')
    alignment = 'edge_sentence_boundaries_interpolated' if voice == 'edge' else 'estimated_proportional'
    (out/'timeline.json').write_text(json.dumps({'job_id':data['job_id'],'output_filename':(data['job_id']+'-shorts.mp4' if video_format == 'shorts' else data['job_id']+'.mp4'),'format':video_format,'width':width,'height':height,'duration':cursor,'fps':FPS,'subtitle_alignment':alignment,'scenes':[{'id':s['id'],'type':s['type'],'start':s['start'],'duration':s['duration'],'audio_duration':s['audio_duration'],'asset_id':s.get('asset_id')} for s in processed]}, ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'job_id':data['job_id'],'scenes':len(processed),'duration':round(cursor,3),'subtitle_alignment':alignment},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--job',required=True);parser.add_argument('--logo',required=True);parser.add_argument('--out',default='.video16-build');parser.add_argument('--voice',choices=['edge','espeak','provided'],default='edge');parser.add_argument('--voice-name',default='vi-VN-NamMinhNeural');parser.add_argument('--format',dest='video_format',choices=FORMATS,default='landscape');args=parser.parse_args()
    try:
        prepare(json.loads(Path(args.job).read_text(encoding='utf-8')),Path(args.out),args.voice,Path(args.logo),args.voice_name,args.video_format)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f'PREPARE_FAILED: {exc}')

if __name__ == '__main__': main()
