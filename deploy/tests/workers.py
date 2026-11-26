#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# dependencies = ["httpx"]
# ///
"""E12-S6: several workers process the queue in parallel, and stopping a pod does not lose a job.

Uploads a few videos through the public APIs, watches the queue, stops a worker that is busy, and expects every video to
be ready in the end.
"""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

CONTEXT, NAMESPACE = "kind-my-tube", "my-tube"
AUTH, UPLOADING, CATALOG = "http://localhost:8000", "http://localhost:8002", "http://localhost:8004"
VIDEOS = 4
SECONDS = 90  # long enough for a worker to be busy with one video for a while


def kubectl(*args: str) -> str:
    result = subprocess.run(
        ["kubectl", "--context", CONTEXT, "--namespace", NAMESPACE, *args], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def worker_pods() -> list[str]:
    names = kubectl("get", "pods", "-l", "app.kubernetes.io/name=video-processing-worker", "-o", "name")
    return [name.removeprefix("pod/") for name in names.splitlines()]


def queue() -> tuple[int, int]:
    """(consumers, jobs a worker has taken and not answered) of the work queue."""
    out = kubectl(
        "exec", "rabbitmq-0", "--", "rabbitmqctl", "list_queues", "name", "consumers", "messages_unacknowledged"
    )
    for line in out.splitlines():
        parts = line.split()
        if parts[:1] == ["transcoding"]:
            return int(parts[1]), int(parts[2])
    raise SystemExit("FAILED: the queue transcoding is not there")


def make_video(directory: Path) -> Path:
    """A long enough test video, made by the ffmpeg of the worker image."""
    pod = worker_pods()[0]
    source = f"testsrc2=duration={SECONDS}:size=1280x720:rate=30"
    command = f"ffmpeg -v error -y -f lavfi -i {source} -c:v libx264 -preset ultrafast /tmp/long.mp4"
    kubectl("exec", pod, "--", "sh", "-c", command)
    target = directory / "long.mp4"
    kubectl("cp", f"{pod}:/tmp/long.mp4", str(target))
    return target


def upload(client: httpx.Client, token: dict[str, str], path: Path, title: str) -> str:
    size = path.stat().st_size
    started = client.post(
        f"{UPLOADING}/uploads", headers=token, json={"title": title, "content_type": "video/mp4", "size": size}
    )
    started.raise_for_status()
    video_id, part_size = started.json()["video_id"], started.json()["part_size"]
    numbers = list(range(1, started.json()["parts_count"] + 1))
    signed = client.post(f"{UPLOADING}/uploads/{video_id}/parts", headers=token, json={"numbers": numbers}).json()[
        "parts"
    ]
    data = path.read_bytes()
    for part in signed:
        chunk = data[(part["number"] - 1) * part_size : part["number"] * part_size]
        client.put(part["url"], content=chunk).raise_for_status()
    client.post(f"{UPLOADING}/uploads/{video_id}/complete", headers=token).raise_for_status()
    return video_id


def statuses(client: httpx.Client, token: dict[str, str]) -> dict[str, str]:
    items = client.get(f"{CATALOG}/me/videos", headers=token, params={"limit": 50}).json()["items"]
    return {item["video_id"]: item["status"] for item in items}


def main() -> None:
    pods = worker_pods()
    if len(pods) < 2:
        raise SystemExit(
            f"FAILED: {len(pods)} worker(s), the test needs several (replicas in deploy/services/video-processing.yaml)"
        )
    consumers, _ = queue()
    assert consumers == len(pods), f"FAILED: {consumers} consumers for {len(pods)} workers"
    print(f"ok: {len(pods)} workers, all of them consume the queue")

    with httpx.Client(timeout=60) as client, tempfile.TemporaryDirectory() as directory:
        email = f"workers-{int(time.time())}@example.com"
        client.post(f"{AUTH}/accounts", json={"email": email, "password": "correct horse battery"}).raise_for_status()
        login = client.post(f"{AUTH}/login", json={"email": email, "password": "correct horse battery"}).json()
        token = {"Authorization": f"Bearer {login['access_token']}"}

        video = make_video(Path(directory))
        ids = [upload(client, token, video, f"Load {n}") for n in range(VIDEOS)]
        print(f"ok: {VIDEOS} videos uploaded")

        # Parallel: while the videos are processed, at least two jobs are in the hands of workers at the same moment.
        most, deadline = 0, time.monotonic() + 120
        while most < 2 and time.monotonic() < deadline:
            most = max(most, queue()[1])
            time.sleep(1)
        assert most >= 2, f"FAILED: never more than {most} job(s) in hand at once"
        print(f"ok: {most} jobs processed at the same moment")

        # A busy worker is stopped (what a rollout or a scale-down does): its job goes back and is done by another.
        victim = worker_pods()[0]
        kubectl("delete", "pod", victim, "--wait=false")
        print(f"ok: the worker {victim} was stopped while the queue was busy")

        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            now = statuses(client, token)
            if all(now.get(video_id) in {"ready", "failed"} for video_id in ids):
                break
            time.sleep(3)
        final = statuses(client, token)
        lost = {video_id: final.get(video_id) for video_id in ids if final.get(video_id) != "ready"}
        assert not lost, f"FAILED: not every video is ready: {json.dumps(lost)}"
        print(f"ok: all {VIDEOS} videos are ready, none was lost")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as error:
        print(error, file=sys.stderr)
        sys.exit(1)
