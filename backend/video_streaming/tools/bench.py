# /// script
# requires-python = ">=3.14"
# dependencies = ["boto3", "httpx", "cryptography", "pyjwt", "psutil"]
# ///
"""Where does the time go for a segment: the storage alone, or the storage through video_streaming? (I-13)

It needs a RustFS that nobody else uses, with the root key below, on 127.0.0.1:19000:

    docker run -d --name rfs-bench -p 127.0.0.1:19000:9000 -e RUSTFS_ADDRESS=:9000 -e RUSTFS_VOLUMES=/data \
        -e RUSTFS_ACCESS_KEY=rootkey -e RUSTFS_SECRET_KEY=rootsecret12345 rustfs/rustfs:1.0.1
    cargo build --release && uv run tools/bench.py ./target/release/video_streaming

It makes its own key pair for the tokens and serves the public key itself, puts 20 segments of 1.5 MB in the bucket
`processed-videos`, starts the service, and times the same reads with and without it. The client is Python with threads,
so the numbers at many requests at once are the limit of the client, not of the service; the CPU time of the service per
segment is the figure to look at there.
"""
import base64, json, os, statistics, subprocess, sys, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer

import boto3, httpx, jwt, psutil
from botocore.config import Config
from cryptography.hazmat.primitives.asymmetric import ec

STORAGE = "http://127.0.0.1:19000"; SERVICE = "http://127.0.0.1:18006"
key = ec.generate_private_key(ec.SECP256R1())
nums = key.public_key().public_numbers()
b64 = lambda n: base64.urlsafe_b64encode(n.to_bytes(32, "big")).rstrip(b"=").decode()
jwks = json.dumps({"keys": [{"kty": "EC", "crv": "P-256", "alg": "ES256", "use": "sig", "kid": "k1", "x": b64(nums.x), "y": b64(nums.y)}]}).encode()

class Jwks(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "max-age=300"); self.end_headers(); self.wfile.write(jwks)
    def log_message(self, *a): pass
threading.Thread(target=HTTPServer(("127.0.0.1", 18099), Jwks).serve_forever, daemon=True).start()

s3 = boto3.client("s3", endpoint_url=STORAGE, aws_access_key_id="rootkey", aws_secret_access_key="rootsecret12345", region_name="us-east-1", config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, max_pool_connections=64))
try: s3.create_bucket(Bucket="processed-videos")
except Exception: pass
SEGMENT = 1_500_000  # a segment of 6 s at about 2 Mbit/s
KEYS = [f"bench/{i}/segment_00001.ts" for i in range(20)]
for k in KEYS: s3.put_object(Bucket="processed-videos", Key=k, Body=os.urandom(SEGMENT))
s3.put_object(Bucket="processed-videos", Key="bench/index.m3u8", Body=b"#EXTM3U\n" * 100)

env = {**os.environ, "VIDEO_STREAMING_BIND_ADDRESS": "127.0.0.1:18006", "VIDEO_STREAMING_JWKS_URL": "http://127.0.0.1:18099/jwks.json", "VIDEO_STREAMING_STORAGE_ENDPOINT": STORAGE, "VIDEO_STREAMING_STORAGE_ACCESS_KEY": "rootkey", "VIDEO_STREAMING_STORAGE_SECRET_KEY": "rootsecret12345", "RUST_LOG": "error"}
server = subprocess.Popen([sys.argv[1]], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
token = jwt.encode({"sub": str(uuid.uuid4()), "iss": "mytube-auth", "aud": "mytube", "exp": int(time.time()) + 3600}, key, algorithm="ES256", headers={"kid": "k1"})
for _ in range(50):
    try:
        if httpx.get(f"{SERVICE}/health").status_code == 200: break
    except Exception: time.sleep(0.2)

client = httpx.Client(headers={"Authorization": f"Bearer {token}"}, limits=httpx.Limits(max_connections=64), timeout=30)
def direct(k): s3.get_object(Bucket="processed-videos", Key=k)["Body"].read()
def through(k):
    r = client.get(f"{SERVICE}/files/processed-videos/{k}"); assert r.status_code == 200 and len(r.content) in (SEGMENT, 800)
def run(fn, keys, workers, rounds):
    lat = []
    def one(k):
        t = time.perf_counter(); fn(k); lat.append(time.perf_counter() - t)
    start = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool: list(pool.map(one, keys * rounds))
    wall = time.perf_counter() - start
    lat.sort(); n = len(lat)
    return f"p50 {lat[n//2]*1000:6.1f} ms  p95 {lat[int(n*.95)]*1000:6.1f} ms  {n/wall:6.0f} req/s  {n*SEGMENT/wall/1e6:6.0f} MB/s"
proc = psutil.Process(server.pid)
def cpu(): t = proc.cpu_times(); return t.user + t.system
try:
    for k in KEYS: direct(k); through(k)  # warm
    before = cpu(); started = time.perf_counter()
    print(f"32 at once  via service, 2000 requests: {run(through, KEYS, 32, 100)}")
    used = cpu() - before
    print(f"            the service used {used:.2f} s of CPU for 2000 segments ({used/2000*1000:.2f} ms each), rss {proc.memory_info().rss/1e6:.0f} MB")
    for workers in (1, 8, 32):
        print(f"{workers:>2} at once  storage alone: {run(direct, KEYS, workers, 5)}")
        print(f"{workers:>2} at once  via service:   {run(through, KEYS, workers, 5)}")
    small = ["bench/index.m3u8"]
    print(f" 1 at once  playlist (1 KB) storage alone: {run(direct, small, 1, 200)}")
    print(f" 1 at once  playlist (1 KB) via service:   {run(lambda k: client.get(f'{SERVICE}/files/processed-videos/{k}').raise_for_status(), small, 1, 200)}")
finally:
    server.terminate()
