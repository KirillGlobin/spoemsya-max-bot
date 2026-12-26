import json

import httpx

API = "https://api.kie.ai/api/v1/jobs/"


def song_pair(client, key, task=None, body=None, *, report_rejection=False):
    headers = {"Authorization": "Bearer " + key}
    if task:
        reply = client.get(API + "recordInfo", headers=headers, params={"taskId": task})
    else:
        reply = client.post(API + "createTask", headers=headers, json=body)
    obj = reply.raise_for_status().json()
    if obj["code"] != 200:
        raise ValueError("Kie error")
    data = obj["data"]
    if not task:
        if not isinstance(data["taskId"], str) or not data["taskId"]:
            raise ValueError("Missing task")
        return data["taskId"]
    if data["state"] == "fail":
        if report_rejection:
            reason = " ".join(str(data.get(field) or "") for field in ("failMsg", "errorMessage")).lower()
            if "artist" in reason and ("tag" in reason or "name" in reason):
                return "rejected_style"
        return False
    if data["state"] != "success":
        return None
    result = json.loads(data["resultJson"])
    tracks = result.get("data")
    if tracks is None:
        tracks = result["resultObject"]["lyricsData"]
    urls = [item["audio_url"] for item in tracks]
    if len(urls) != 2 or urls[0] == urls[1]:
        raise ValueError("Expected two tracks")
    return urls


def download(client, url, path):
    u = httpx.URL(url)
    if (
        u.scheme != "https"
        or u.host not in ("tempfile.aiquickdraw.com", "cdn2.suno.ai")
        or u.port
    ):
        raise ValueError("Unexpected music host")
    with client.stream("GET", u, follow_redirects=False) as response:
        response.raise_for_status()
        with path.open("wb") as f:
            for chunk in response.iter_bytes(65536):
                if f.tell() + len(chunk) > 24 * 1024 * 1024:
                    raise ValueError("Track too large")
                f.write(chunk)
