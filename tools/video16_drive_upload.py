#!/usr/bin/env python3
"""Upload one rendered MP4 to Drive using GitHub Actions OAuth secrets."""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER_ID = re.compile(r"^[A-Za-z0-9_-]{10,200}$")


def request_json(url, data, headers, timeout):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Never surface OAuth error bodies: they can include sensitive details.
        raise RuntimeError(f"Google API request failed (HTTP {exc.code})") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"Google API request failed ({type(exc).__name__})") from None


def access_token(client_id, client_secret, refresh_token):
    form = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode("utf-8")
    payload = request_json(TOKEN_URL, form, {"Content-Type": "application/x-www-form-urlencoded"}, 60)
    token = payload.get("access_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("Google OAuth did not return an access token")
    return token


def upload(path, folder_id, token):
    boundary = "codex_video16_" + uuid.uuid4().hex
    metadata = json.dumps({"name": path.name, "mimeType": "video/mp4", "parents": [folder_id]}, separators=(",", ":")).encode("utf-8")
    media = path.read_bytes()
    body = (
        b"--" + boundary.encode() + b"\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
        + metadata + b"\r\n--" + boundary.encode() + b"\r\nContent-Type: video/mp4\r\n\r\n"
        + media + b"\r\n--" + boundary.encode() + b"--"
    )
    query = urllib.parse.urlencode({"uploadType": "multipart", "fields": "id,name,mimeType,size,parents"})
    result = request_json(
        f"{UPLOAD_URL}?{query}",
        body,
        {"Authorization": f"Bearer {token}", "Content-Type": f"multipart/related; boundary={boundary}"},
        600,
    )
    if result.get("mimeType") != "video/mp4" or folder_id not in result.get("parents", []):
        raise RuntimeError("Drive returned a file outside the expected folder")
    return result


def record_status(path, summary):
    sidecar = path.parent / "drive-upload.json"
    result_path = path.parent / "result.json"
    sidecar.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if result_path.is_file():
        result_data = json.loads(result_path.read_text(encoding="utf-8"))
        result_data["drive_upload"] = summary
        result_path.write_text(json.dumps(result_data, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    args = parser.parse_args()
    path = Path(args.file).resolve()
    folder_id = os.environ.get("GDRIVE_FOLDER_ID", "")
    client_id = os.environ.get("GDRIVE_CLIENT_ID", "")
    client_secret = os.environ.get("GDRIVE_CLIENT_SECRET", "")
    refresh_token = os.environ.get("GDRIVE_REFRESH_TOKEN", "")
    if not path.is_file() or path.suffix.lower() != ".mp4":
        raise SystemExit("DRIVE_UPLOAD_FAILED: expected an existing MP4 file")
    if not FOLDER_ID.fullmatch(folder_id):
        raise SystemExit("DRIVE_UPLOAD_FAILED: GDRIVE_FOLDER_ID is invalid")
    missing = [name for name, value in (
        ("GDRIVE_CLIENT_ID", client_id),
        ("GDRIVE_CLIENT_SECRET", client_secret),
        ("GDRIVE_REFRESH_TOKEN", refresh_token),
    ) if not value]
    if missing:
        summary = {"status": "skipped", "reason": "missing_oauth_secrets", "missing": missing}
        record_status(path, summary)
        print(json.dumps(summary, ensure_ascii=False))
        return
    try:
        result = upload(path, folder_id, access_token(client_id, client_secret, refresh_token))
        summary = {
            "status": "uploaded",
            "name": result.get("name", path.name),
            "mime_type": result.get("mimeType"),
            "size_bytes": int(result.get("size", path.stat().st_size)),
        }
        record_status(path, summary)
        print(json.dumps(summary, ensure_ascii=False))
    except (RuntimeError, OSError, ValueError) as exc:
        summary = {"status": "failed", "reason": str(exc)}
        record_status(path, summary)
        print(f"DRIVE_UPLOAD_FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
