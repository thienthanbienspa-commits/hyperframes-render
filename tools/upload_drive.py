#!/usr/bin/env python3
"""Upload an MP4 to Drive using a scoped OAuth refresh token supplied by Actions secrets."""
import json
import mimetypes
import os
import re
import sys
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

def request(url, data=None, headers=None, method=None):
    try:
        req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.load(response)
    except Exception as exc:
        # HTTP response bodies can contain sensitive credentials: do not print them.
        print(f'Drive request failed: {type(exc).__name__}', file=sys.stderr)
        raise SystemExit(1)

def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: upload_drive.py VIDEO.mp4_OR_RENDER_DIRECTORY')
    required = ('DRIVE_CLIENT_ID', 'DRIVE_CLIENT_SECRET', 'DRIVE_REFRESH_TOKEN', 'DRIVE_FOLDER_ID', 'GITHUB_RUN_ID')
    if any(not os.environ.get(key) for key in required):
        raise SystemExit('Missing Drive OAuth credentials, folder ID, or run ID')
    path = Path(sys.argv[1])
    if path.is_dir():
        files = list(path.glob('*.mp4'))
        if len(files) != 1:
            raise SystemExit('Expected exactly one rendered MP4')
        path = files[0]
    if path.suffix.lower() != '.mp4' or not path.is_file() or path.stat().st_size > 100_000_000:
        raise SystemExit('Expected a local MP4 smaller than 100 MB')
    folder, run_id = os.environ['DRIVE_FOLDER_ID'], os.environ['GITHUB_RUN_ID']
    if not re.fullmatch(r'[A-Za-z0-9_-]+', folder) or not run_id.isdigit():
        raise SystemExit('Invalid folder or run ID')
    payload = urllib.parse.urlencode({'client_id': os.environ['DRIVE_CLIENT_ID'], 'client_secret': os.environ['DRIVE_CLIENT_SECRET'], 'refresh_token': os.environ['DRIVE_REFRESH_TOKEN'], 'grant_type': 'refresh_token'}).encode()
    token = request('https://oauth2.googleapis.com/token', payload)['access_token']
    headers = {'Authorization': 'Bearer '+token}
    query = f"'{folder}' in parents and trashed = false and appProperties has {{ key='hyperframes_run_id' and value='{run_id}' }}"
    params = urllib.parse.urlencode({'q': query, 'fields': 'files(id,name,webViewLink)', 'supportsAllDrives': 'true', 'includeItemsFromAllDrives': 'true'})
    found = request('https://www.googleapis.com/drive/v3/files?'+params, headers=headers).get('files', [])
    if found:
        print('Already uploaded:', found[0].get('webViewLink', found[0]['id']))
        return
    boundary = 'hf_'+uuid.uuid4().hex
    metadata = {'name': f'thay-triet-short-{run_id}.mp4', 'parents': [folder], 'appProperties': {'hyperframes_run_id': run_id}}
    body = (f'--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'.encode()+json.dumps(metadata).encode()+f'\r\n--{boundary}\r\nContent-Type: video/mp4\r\n\r\n'.encode()+path.read_bytes()+f'\r\n--{boundary}--\r\n'.encode())
    headers['Content-Type'] = f'multipart/related; boundary={boundary}'
    result = request('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&supportsAllDrives=true&fields=id,webViewLink', data=body, headers=headers, method='POST')
    print('Uploaded:', result.get('webViewLink', result['id']))

if __name__ == '__main__':
    main()
