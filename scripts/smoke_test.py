#!/usr/bin/env python3
"""
Runs one small case through a running CrimeScope stack. Standard library only.

    docker compose up -d --build --wait
    ADMIN_PASSWORD=... python scripts/smoke_test.py

With a real AI key this costs a small amount of credit. Without one the case ends as
"partial", and the questions are skipped.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

API = os.getenv("SMOKE_API_BASE", "http://localhost:8000") + "/api/v1"
TIMEOUT_S = float(os.getenv("SMOKE_TIMEOUT", "300"))
TEXT = b"""Statement of Jordan Lee, 42 Elm Street.
At about ten I saw Marcus Williams leave Oakwood Drive in a dark blue sedan."""

token = ""


def call(method: str, path: str, body: dict | None = None, expect: int = 200) -> dict:
    request = urllib.request.Request(
        API + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    if status != expect:
        sys.exit(f"FAILED {method} {path}: {status} {raw.decode(errors='replace')[:300]}")
    print(f"ok     {method} {path.split('/')[1]} {status}")
    return json.loads(raw) if raw else {}


def upload(url: str, fields: dict[str, str]) -> None:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
        for k, v in fields.items()
    ]
    head = f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="s.txt"\r\n\r\n'
    body = "".join(parts).encode() + head.encode() + TEXT + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        print(f"ok     upload {response.status}")


def main() -> None:
    global token
    call("GET", "/healthz")
    token = call("POST", "/auth/token", {
        "username": os.getenv("ADMIN_USERNAME", "admin"),
        "password": os.getenv("ADMIN_PASSWORD", "crimescope"),
    })["access_token"]
    file = {"filename": "statement.txt", "content_type": "text/plain"}
    form = call("POST", "/upload/presign", {**file, "file_size": len(TEXT)})
    upload(form["upload_url"], form["fields"])
    case = call("POST", "/analysis/start", {
        "files": [{**file, "object_key": form["object_key"]}], "question": "Who left Oakwood Drive?",
    }, expect=202)["job_id"]

    deadline = time.time() + TIMEOUT_S
    while (detail := call("GET", f"/analysis/{case}"))["status"] in ("queued", "processing"):
        if time.time() > deadline:
            sys.exit("FAILED the case did not finish in time")
        time.sleep(3)
    result = detail["result"] or {}
    print(f"case   {detail['status']}: {len(result.get('entities', []))} entities, {result.get('warnings')}")
    if detail["status"] == "failed" or not result.get("entities"):
        sys.exit("FAILED nothing was found in the evidence")
    if result.get("report"):
        answer = call("POST", "/chat", {"job_id": case, "message": "Who left Oakwood Drive?"})
        print("answer", answer["message"][:120])
    call("DELETE", f"/analysis/{case}", expect=204)
    call("GET", f"/analysis/{case}", expect=404)
    print("All good")


if __name__ == "__main__":
    main()
