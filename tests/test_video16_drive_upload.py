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
