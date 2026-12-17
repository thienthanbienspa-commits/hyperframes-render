import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('shorts', Path(__file__).parents[1]/'tools/build_shorts.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class ShortsBuilderTest(unittest.TestCase):
    def test_escapes_html_and_rejects_invalid_job(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ['shorts/templates','shorts/visuals','assets/fonts','vendor']:
                (root/name).mkdir(parents=True)
            for name in ['index.html','main.html']:
                (root/'shorts/templates'/name).write_text('{{hook}} {{website}}')
            for name in mod.VISUALS:
                (root/'shorts/visuals'/f'{name}.svg').write_text('<svg></svg>')
            for name in ['assets/fonts/BeVietnamPro-Regular.ttf','assets/fonts/BeVietnamPro-Bold.ttf','vendor/gsap.min.js']:
                (root/name).write_bytes(b'fixture')
            logo=root/'logo.png'; logo.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
            data={'version':1,'hook':'<img onerror=x>','idea_1':'Một','idea_2':'Hai','cta':'Ba','website':'example.com'}
            job=root/'job.json'; job.write_text(json.dumps(data),encoding='utf-8')
            output=root/'out'
            with patch.object(mod,'ROOT',root),patch.object(sys,'argv',['build','--job',str(job),'--logo',str(logo),'--output',str(output)]):
                mod.main()
                self.assertIn('&lt;img onerror=x&gt;', (output/'index.html').read_text())
                data['website']='https://evil.test'; job.write_text(json.dumps(data))
                with self.assertRaises(ValueError): mod.main()
                data['website']='example.com'; data['visuals']=['../../secret'] * 4; job.write_text(json.dumps(data))
                with self.assertRaises(ValueError): mod.main()

if __name__=='__main__': unittest.main()
