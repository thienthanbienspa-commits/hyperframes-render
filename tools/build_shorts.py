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

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--job', default='shorts/jobs/demo.json')
    parser.add_argument('--logo', required=True, help='Path to an approved local PNG logo')
    parser.add_argument('--output', default='.shorts-build')
    args = parser.parse_args()
    data = json.loads(Path(args.job).read_text(encoding='utf-8'))
    if data.get('version') != 1:
        raise ValueError('unsupported job version')
    for key, limit in FIELDS.items():
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 and c != '\n' for c in value):
            raise ValueError(f'invalid {key}: expected 1–{limit} characters')
        if max(map(len, value.split('\n'))) > 36:
            raise ValueError(f'{key}: line too long (max 36 characters)')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', data['website']):
        raise ValueError('website must be a domain, without a URL or path')
    logo = Path(args.logo)
    if not logo.is_file() or logo.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('logo must be an existing PNG')
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    assets = output / 'assets'
    assets.mkdir(exist_ok=True)
    (output / 'compositions').mkdir(exist_ok=True)
    for source, dest in [(logo, 'logo.png'), (ROOT/'assets/fonts/BeVietnamPro-Regular.ttf','regular.ttf'), (ROOT/'assets/fonts/BeVietnamPro-Bold.ttf','bold.ttf'), (ROOT/'vendor/gsap.min.js','gsap.min.js')]:
        shutil.copyfile(source, assets/dest)
    for name in ('index.html','main.html'):
        template = (ROOT/'shorts/templates'/name).read_text(encoding='utf-8')
        for key in FIELDS:
            template = template.replace('{{'+key+'}}', html.escape(data[key], quote=True))
        if re.search(r'\{\{\w+\}\}', template):
            raise ValueError('unresolved template field')
        target = output / name if name == 'index.html' else output / 'compositions' / name
        target.write_text(template, encoding='utf-8')
    print(f'Built {output} from {args.job}')

if __name__ == '__main__':
    main()
