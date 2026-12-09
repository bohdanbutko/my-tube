"""What `storage-users` and `storage-access-check` share: the S3 client, the admin API of RustFS, and the file of access."""

import hashlib
import os

import boto3
import httpx
import yaml
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.config import Config
from botocore.credentials import Credentials

ENDPOINT = os.environ.get("STORAGE_ENDPOINT", "http://localhost:9000")  # the storage as the host sees it
REGION = "us-east-1"  # RustFS accepts any region, SigV4 only needs one

# The S3 actions of each kind of access. A multipart upload is a put, plus the steps that look at and drop its parts.
ACTIONS = {
    "read": ["s3:GetObject", "s3:ListBucket"],
    "write": [
        "s3:PutObject",
        "s3:AbortMultipartUpload",
        "s3:ListMultipartUploadParts",
        "s3:ListBucketMultipartUploads",
    ],
    "delete": ["s3:DeleteObject", "s3:ListBucket"],  # a worker lists a prefix to find what to delete
    "all": ["s3:*"],
}


def s3_client(access_key: str, secret_key: str):
    return boto3.client(
        "s3",
        endpoint_url=ENDPOINT,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=REGION,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def root_credentials() -> tuple[str, str]:
    return os.environ["RUSTFS_ACCESS_KEY"], os.environ["RUSTFS_SECRET_KEY"]


def admin(method: str, path: str, params: dict[str, str] | None = None, body: bytes = b"") -> httpx.Response:
    """A call of the admin API of RustFS, signed with the root key."""
    access_key, secret_key = root_credentials()
    request = AWSRequest(method=method, url=ENDPOINT + path, data=body, params=params)
    request.headers["x-amz-content-sha256"] = hashlib.sha256(body).hexdigest()
    SigV4Auth(Credentials(access_key, secret_key), "s3", REGION).add_auth(request)
    response = httpx.request(
        method, ENDPOINT + path, params=params, content=body, headers=dict(request.headers), timeout=10
    )
    response.raise_for_status()
    return response


def load_access() -> list[dict]:
    with open("infra/storage/access.yml") as file:
        return yaml.safe_load(file)["users"]


def load_buckets() -> list[str]:
    with open("infra/storage/buckets.yml") as file:
        return [bucket["name"] for bucket in yaml.safe_load(file)["buckets"]]


def keys_of(user: dict) -> tuple[str, str]:
    return os.environ[user["access_key_env"]], os.environ[user["secret_key_env"]]


def grants_on(user: dict, bucket: str) -> set[str]:
    return {a for grant in user["grants"] if grant["bucket"] == bucket for a in grant["access"]}
