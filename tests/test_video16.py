import copy
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('video16',Path(__file__).parents[1]/'tools/video16_prepare.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
DEMO={'version':'1.0','brand':'thay-triet','job_id':'test-001','scenes':[{'id':'a','type':'intro','headline':'Xin chào <script>','narration':'Một hai ba bốn năm sáu bảy tám.'},{'id':'b','type':'comparison','headline':'Hai lựa chọn','narration':'Một bài kiểm tra khác.','items':['Một','Hai']}]}

class VideoTest(unittest.TestCase):
    def test_long_validation_job_uses_supported_schema_and_bounds(self):
        job=Path(__file__).parents[1]/'video16/jobs/long-validation.json'
        data=json.loads(job.read_text(encoding='utf-8'))
        m.validate(data)
        self.assertEqual(len(data['scenes']),20)
        self.assertLess(sum(len(scene['narration']) for scene in data['scenes']),3000)

    def test_brand_asset_ids_are_allowlisted(self):
        data=copy.deepcopy(DEMO)
        data['scenes'][0]['asset_id']='triet_portrait_seated'
        m.validate(data)
        data['scenes'][0]['asset_id']='external-or-unknown'
        with self.assertRaisesRegex(ValueError,'unknown brand asset_id'):
            m.validate(data)

    def test_local_brand_photo_is_copied_and_rendered(self):
        data=copy.deepcopy(DEMO)
        data['scenes'][0]['asset_id']='triet_portrait_seated'
        repo=Path(__file__).parents[1]
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'out'
            logo=repo/'video16/assets/logo.png'
            original=m.run
            def fake_speech(args,timeout=240):
                if args[0]=='espeak-ng':
                    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','sine=frequency=440:duration=1','-ar','48000','-ac','1',args[args.index('-w')+1]],check=True)
                else: original(args,timeout)
            with patch.object(m,'run',side_effect=fake_speech):
                m.prepare(data,out,'espeak',logo)
            photo=out/'assets/brand/thay-triet/speaker-portrait.jpg'
            html=(out/'compositions/a.html').read_text(encoding='utf-8')
            self.assertTrue(photo.is_file())
            self.assertIn('has-photo type-intro photo-portrait',html)
            self.assertIn('../assets/brand/thay-triet/speaker-portrait.jpg',html)
            self.assertIn('Chân dung Thạc sĩ Dương Minh Triết',html)
            self.assertIn('scale:1.045',html)
            shorts=Path(d)/'shorts'
            with patch.object(m,'run',side_effect=fake_speech):
                m.prepare(data,shorts,'espeak',logo,video_format='shorts')
            shorts_timeline=json.loads((shorts/'timeline.json').read_text(encoding='utf-8'))
            shorts_html=(shorts/'compositions/a.html').read_text(encoding='utf-8')
            self.assertEqual((shorts_timeline['width'],shorts_timeline['height']),(1080,1920))
            self.assertEqual(shorts_timeline['output_filename'],'test-001-shorts.mp4')
            self.assertIn('data-width="1080" data-height="1920"',shorts_html)
            self.assertIn('../assets/brand/thay-triet/speaker-portrait.jpg',shorts_html)

    def test_each_scene_type_has_purposeful_motion(self):
        cases={
            'intro':('map-node','back.out(1.4)'),
            'definition':('.concept,','map-line'),
            'comparison':('compare-card:first-child','back.out(1.8)'),
            'numbered_list':('list-card','back.out(1.35)'),
            'steps':('step-no','power2.out'),
            'quote':('quote-mark','quote i'),
            'cta':('orbit-core','rotation:-28')
        }
        for kind, expected in cases.items():
            scene={'id':'motion-test','type':kind,'headline':'Một ý chính','narration':'Lời đọc ngắn.','duration':4.0}
            if kind=='comparison':scene['items']=['Cách một','Cách hai']
            if kind in ('numbered_list','steps'):scene['items']=['Bước một','Bước hai']
            output=m.scene_html(scene)
            for cue in expected:
                self.assertIn(cue,output,(kind,cue))

    def test_native_timed_caption_rail_is_in_hyperframes_scene(self):
        scene=dict(DEMO['scenes'][0],duration=4.0,audio_duration=3.55,
                   caption_cues=[{'start':.25,'end':.9,'text':'Giao việc rõ ràng'}])
        output=m.scene_html(scene,width=1080,height=1920)
        self.assertIn('class="caption-rail" data-layout-ignore="true" id="a-caption-00">Giao việc rõ ràng</div>',output)
        self.assertIn('tl.fromTo("#a-caption-00"',output)
        self.assertIn('tl.to("#a-caption-00"',output)
        self.assertIn('.caption-rail{bottom:190px',output)

    def test_shorts_canvas_uses_vertical_safe_layout(self):
        scene=dict(DEMO['scenes'][0],duration=4.0,audio_duration=3.55)
        output=m.scene_html(scene,width=1080,height=1920)
        self.assertIn('data-width="1080" data-height="1920"',output)
        self.assertIn('html,body,#root{width:1080px;height:1920px}',output)
        self.assertIn('bottom:700px',output)
        self.assertIn('top:350px;left:130px;right:300px;bottom:700px',output)
        self.assertIn('.footer{display:none}',output)
        self.assertIn('.watermark{display:none}',output)
        self.assertIn('.photo-portrait .scene-photo{width:250px;max-width:100%;height:290px;aspect-ratio:.86;align-self:center;flex:0 0 290px}',output)
        self.assertIn('.scene-body.type-steps .scene-photo{height:170px;flex-basis:170px}',output)
        self.assertIn('flex-direction:column',output)
        self.assertIn('.concept,.list-card{min-height:90px;padding:18px 22px;font-size:34px}',output)

    def test_validate_rejects_invalid_and_duplicate_scene(self):
        m.validate(copy.deepcopy(DEMO))
        x=copy.deepcopy(DEMO);x['scenes'][1]['id']='a'
        with self.assertRaisesRegex(ValueError,'duplicated'):m.validate(x)
        x=copy.deepcopy(DEMO);x['scenes'][1]['items']=['only one']
        with self.assertRaisesRegex(ValueError,'requires 2'):m.validate(x)
        x=copy.deepcopy(DEMO);x['job_id']='../../escape'
        with self.assertRaisesRegex(ValueError,'job_id'):m.validate(x)
        with self.assertRaisesRegex(ValueError,'audio_file'):m.voice_asset({'id':'a','audio_file':'../../secret.wav'})
    def test_caption_timing_and_escape(self):
        captions=list(m.captions('một hai ba bốn năm sáu bảy tám chín',2,3))
        self.assertEqual(captions[0][0],2);self.assertAlmostEqual(captions[-1][1],5)
        self.assertLessEqual(captions[0][1],captions[1][0]+.0001)
        s=dict(DEMO['scenes'][0],start=0,duration=3,audio_duration=2.55)
        output=m.scene_html(s)
        self.assertIn('&lt;script&gt;',output);self.assertNotIn('Xin chào <script>',output)
        self.assertIn('scene-progress',output)
        self.assertIn('id="a-voice" data-start="0" data-duration="2.550"',output)
    def test_visual_grammar_and_balanced_composition_tree(self):
        scenes=[];cursor=0
        types=['intro','definition','comparison','numbered_list','steps','quote','cta']*2
        for i,kind in enumerate(types):
            duration=4.0
            scene={'id':f'scene-{i:02}','type':kind,'headline':f'Tiêu đề {i}','start':cursor,'duration':duration,'items':['Một','Hai','Ba'] if kind in ('comparison','numbered_list','steps') else []}
            if kind=='comparison':scene['items']=['Cách cũ','Cách mới']
            if kind=='quote':scene['items']=['Một suy ngẫm ngắn']
            scenes.append(scene);cursor+=duration
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'compositions').mkdir()
            m.build_compositions(scenes,cursor,root)
            index=(root/'index.html').read_text()
            self.assertEqual(index.count('data-composition-src='),2)
            self.assertTrue((root/'compositions/scene-02.html').is_file())
            self.assertIn('versus', (root/'compositions/scene-02.html').read_text())
            self.assertIn('list-grid', (root/'compositions/scene-03.html').read_text())
            self.assertIn('steps', (root/'compositions/scene-04.html').read_text())
            self.assertIn('quote-mark', (root/'compositions/scene-05.html').read_text())
            for path in (root/'compositions').glob('segment-*.html'):
                self.assertLessEqual(path.read_text().count('data-composition-src='),3)
            for path in (root/'compositions').glob('chapter-*.html'):
                self.assertLessEqual(path.read_text().count('data-composition-src='),3)
    def test_edge_subtitle_offsets_and_bad_timestamps(self):
        with tempfile.TemporaryDirectory() as d:
            srt=Path(d)/'speech.srt'
            srt.write_text('1\n00:00:00,100 --> 00:00:01,500\nXin chào\n',encoding='utf-8')
            cues=m.edge_captions(srt,7,2)
            self.assertAlmostEqual(cues[0][0],7.1);self.assertAlmostEqual(cues[0][1],8.5)
            srt.write_text('1\n00:00:00,100 --> 00:00:07,500\nXin chào\n',encoding='utf-8')
            with self.assertRaises(ValueError):m.edge_captions(srt,0,2)
    def test_real_audio_padding_and_scene_timeline(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'assets/fonts').mkdir(parents=True);(root/'vendor').mkdir()
            for x in ['assets/fonts/BeVietnamPro-Regular.ttf','assets/fonts/BeVietnamPro-Bold.ttf','vendor/gsap.min.js']:(root/x).write_bytes(b'test')
            logo=root/'logo.png';logo.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
            original=m.run
            def fake_speech(args,timeout=240):
                if args[0]=='espeak-ng':
                    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','sine=frequency=440:duration=1','-ar','48000','-ac','1',args[args.index('-w')+1]],check=True)
                else: original(args,timeout)
            with patch.object(m,'ROOT',root),patch.object(m,'run',side_effect=fake_speech):m.prepare(copy.deepcopy(DEMO),root/'out','espeak',logo)
            t=json.loads((root/'out/timeline.json').read_text())
            self.assertEqual(len(t['scenes']),2);self.assertAlmostEqual(t['scenes'][1]['start'],t['scenes'][0]['duration'])
            self.assertGreaterEqual(t['scenes'][0]['duration'],1.45)
            for i in range(2):self.assertAlmostEqual(m.probe(root/f'out/assets/audio-{i:02}.wav'),t['scenes'][i]['duration'],places=2)
            self.assertEqual(t['subtitle_alignment'],'estimated_proportional')

    def test_provided_voice_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'assets/fonts').mkdir(parents=True);(root/'vendor').mkdir();(root/'video16/voiceovers').mkdir(parents=True)
            for x in ['assets/fonts/BeVietnamPro-Regular.ttf','assets/fonts/BeVietnamPro-Bold.ttf','vendor/gsap.min.js']:(root/x).write_bytes(b'test')
            logo=root/'logo.png';logo.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
            for name in ('a.wav','b.wav'):
                subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','sine=frequency=440:duration=1','-ar','48000','-ac','1',str(root/'video16/voiceovers'/name)],check=True)
            data=copy.deepcopy(DEMO)
            for scene,name in zip(data['scenes'],('a.wav','b.wav')):scene['audio_file']=name
            with patch.object(m,'ROOT',root):m.prepare(data,root/'out','provided',logo)
            t=json.loads((root/'out/timeline.json').read_text())
            for i in range(2):self.assertAlmostEqual(m.probe(root/f'out/assets/audio-{i:02}.wav'),t['scenes'][i]['duration'],places=2)

if __name__=='__main__':unittest.main()
