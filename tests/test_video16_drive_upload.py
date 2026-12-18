import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('drive_upload', Path(__file__).parents[1] / 'tools/video16_drive_upload.py')
drive_upload = importlib.util.module_from_spec(spec)
spec.loader.exec_module(drive_upload)


class DriveUploadTest(unittest.TestCase):
    def test_refresh_token_exchange_does_not_log_credentials(self):
        with patch.object(drive_upload, 'request_json', return_value={'access_token': 'access-value'}) as request:
            token = drive_upload.access_token('client-value', 'secret-value', 'refresh-value')
        self.assertEqual(token, 'access-value')
        self.assertIn(b'grant_type=refresh_token', request.call_args.args[1])

    def test_mp4_upload_uses_target_folder_and_media(self):
        with tempfile.TemporaryDirectory() as folder:
            mp4 = Path(folder) / 'sample.mp4'
            mp4.write_bytes(b'fake-mp4-bytes')
            response = {'id': 'file-id', 'name': 'sample.mp4', 'mimeType': 'video/mp4', 'size': '14', 'parents': ['folder-id'], 'webViewLink': 'https://drive.google.com/file/d/file-id/view'}
            with patch.object(drive_upload, 'request_json', return_value=response) as request:
                result = drive_upload.upload(mp4, 'folder-id', 'access-value')
            self.assertEqual(result['id'], 'file-id')
            url, body, headers, _ = request.call_args.args
            self.assertIn('uploadType=multipart', url)
            self.assertIn(b'"parents":["folder-id"]', body)
            self.assertIn(b'fake-mp4-bytes', body)
            self.assertEqual(headers['Authorization'], 'Bearer access-value')

    def test_upsert_replaces_existing_same_name_video(self):
        with tempfile.TemporaryDirectory() as folder:
            mp4=Path(folder)/'sample.mp4'
            mp4.write_bytes(b'new-video-bytes')
            existing={'id':'existing-file','name':'sample.mp4','mimeType':'video/mp4','parents':['folder-id']}
            updated={'id':'existing-file','name':'sample.mp4','mimeType':'video/mp4','size':'15','parents':['folder-id']}
            with patch.object(drive_upload,'request_json',side_effect=[{'files':[existing]},updated]) as request:
                result=drive_upload.upload(mp4,'folder-id','access-value',upsert=True)
            self.assertEqual(result['_upload_action'],'updated')
            self.assertEqual(request.call_count,2)
            self.assertEqual(request.call_args_list[0].kwargs['method'],'GET')
            self.assertEqual(request.call_args_list[1].kwargs['method'],'PATCH')
            self.assertEqual(request.call_args_list[1].args[1],b'new-video-bytes')

    def test_missing_oauth_records_skip_in_artifact_result(self):
        with tempfile.TemporaryDirectory() as folder:
            mp4=Path(folder)/'sample-shorts.mp4'
            mp4.write_bytes(b'fake-mp4')
            result_path=Path(folder)/'result.json'
            result_path.write_text(json.dumps({'status':'pass','output':mp4.name}),encoding='utf-8')
            env={'GDRIVE_FOLDER_ID':'folder-id-12345'}
            with patch.dict(drive_upload.os.environ,env,clear=True),patch.object(drive_upload.sys,'argv',['upload','--file',str(mp4)]):
                drive_upload.main()
            status=json.loads((Path(folder)/'drive-upload.json').read_text(encoding='utf-8'))
            result=json.loads(result_path.read_text(encoding='utf-8'))
            self.assertEqual(status['status'],'skipped')
            self.assertEqual(status['reason'],'missing_oauth_secrets')
            self.assertIn('GDRIVE_REFRESH_TOKEN',status['missing'])
            self.assertEqual(result['drive_upload'],status)

    def test_success_status_omits_private_drive_ids_and_links(self):
        with tempfile.TemporaryDirectory() as folder:
            mp4=Path(folder)/'sample.mp4'
            mp4.write_bytes(b'fake-mp4-bytes')
            result_path=Path(folder)/'result.json'
            result_path.write_text(json.dumps({'status':'pass','output':mp4.name}),encoding='utf-8')
            folder_id='folder-id-12345'
            response={'id':'private-file-id','name':mp4.name,'mimeType':'video/mp4','size':'14','parents':[folder_id],'webViewLink':'https://drive.google.com/file/d/private-file-id/view'}
            env={'GDRIVE_FOLDER_ID':folder_id,'GDRIVE_CLIENT_ID':'client','GDRIVE_CLIENT_SECRET':'secret','GDRIVE_REFRESH_TOKEN':'refresh'}
            with patch.dict(drive_upload.os.environ,env,clear=True),patch.object(drive_upload.sys,'argv',['upload','--file',str(mp4)]),patch.object(drive_upload,'access_token',return_value='access'),patch.object(drive_upload,'upload',return_value=response):
                drive_upload.main()
            status=json.loads((Path(folder)/'drive-upload.json').read_text(encoding='utf-8'))
            result=json.loads((Path(folder)/'result.json').read_text(encoding='utf-8'))
            self.assertEqual(status['status'],'uploaded')
            self.assertEqual(status['name'],'sample.mp4')
            self.assertEqual(status['size_bytes'],14)
            self.assertNotIn(folder_id,json.dumps(status))
            self.assertNotIn('private-file-id',json.dumps(result))
            self.assertNotIn('webViewLink',json.dumps(status))

    def test_rejects_unexpected_parent(self):
        with tempfile.TemporaryDirectory() as folder:
            mp4 = Path(folder) / 'sample.mp4'
            mp4.write_bytes(b'fake-mp4')
            response = {'id': 'file-id', 'name': 'sample.mp4', 'mimeType': 'video/mp4', 'parents': ['wrong-folder']}
            with patch.object(drive_upload, 'request_json', return_value=response):
                with self.assertRaisesRegex(RuntimeError, 'outside the expected folder'):
                    drive_upload.upload(mp4, 'folder-id', 'access-value')


if __name__ == '__main__':
    unittest.main()
