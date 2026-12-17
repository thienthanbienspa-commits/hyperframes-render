#!/usr/bin/env python3
"""Build a HyperFrames project from a trusted local template and validated JSON."""
import argparse
import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {'hook': 70, 'idea_1': 90, 'idea_2': 90, 'cta': 90, 'website': 60}
DEFAULTS = {'label_1': 'GÓC NHÌN', 'label_2': '01 / KHÁM PHÁ', 'label_3': '02 / KẾT NỐI', 'label_4': 'HÀNH TRÌNH PHÁT TRIỂN', 'sub_1': 'Một góc nhìn để cùng suy ngẫm.', 'sub_2': 'Bắt đầu từ những điều gần gũi.', 'sub_3': 'Từng bước tạo nên thay đổi.', 'sub_4': 'Cùng tìm hiểu thêm.'}
VISUALS = ('compass', 'self', 'team', 'growth')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--job', default='shorts/jobs/demo.json')
    parser.add_argument('--logo', required=True, help='Path to an approved local PNG logo')
    parser.add_argument('--output', default='.shorts-build')
    args = parser.parse_args()
    data = json.loads(Path(args.job).read_text(encoding='utf-8'))
    if data.get('version') != 1:
        raise ValueError('unsupported job version')
    for key, value in DEFAULTS.items():
        data.setdefault(key, value)
    limits = {**FIELDS, **{key: 75 if key.startswith('sub_') else 40 for key in DEFAULTS}}
    for key, limit in limits.items():
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 and c != '\n' for c in value):
            raise ValueError(f'invalid {key}: expected 1–{limit} characters')
        if max(map(len, value.split('\n'))) > 36:
            raise ValueError(f'{key}: line too long (max 36 characters)')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', data['website']):
        raise ValueError('website must be a domain, without a URL or path')
    visual_choices = data.get('visuals', list(VISUALS))
    if not isinstance(visual_choices, list) or len(visual_choices) != 4 or any(x not in VISUALS for x in visual_choices):
        raise ValueError('visuals must contain four approved visual IDs')
    logo = Path(args.logo)
    if not logo.is_file() or logo.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('logo must be an existing PNG')
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    assets = output / 'assets'
    assets.mkdir(exist_ok=True)
    for source, dest in [(logo, 'logo.png'), (ROOT/'assets/fonts/BeVietnamPro-Regular.ttf','regular.ttf'), (ROOT/'assets/fonts/BeVietnamPro-Bold.ttf','bold.ttf'), (ROOT/'vendor/gsap.min.js','gsap.min.js')]:
        shutil.copyfile(source, assets/dest)
    template = (ROOT/'shorts/templates/index.html').read_text(encoding='utf-8')
    for key in limits:
        template = template.replace('{{'+key+'}}', html.escape(data[key], quote=True))
    for index, visual in enumerate(visual_choices, start=1):
        svg = (ROOT/'shorts/visuals'/f'{visual}.svg').read_text(encoding='utf-8')
        template = template.replace('{{visual_'+str(index)+'}}', svg)
    if re.search(r'\{\{\w+\}\}', template):
        raise ValueError('unresolved template field')
    (output/'index.html').write_text(template, encoding='utf-8')
    print(f'Built {output} from {args.job}')

if __name__ == '__main__':
    main()
