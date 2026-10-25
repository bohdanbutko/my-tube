"""The keys and the buckets of the RustFS that the tests start (see conftest.py)."""

import boto3
from botocore.config import Config

STORAGE_ACCESS_KEY = "test-access-key"
STORAGE_SECRET_KEY = "test-secret-key"
RAW_BUCKET = "raw-videos"
PROCESSED_BUCKET = "processed-videos"


def s3_client(endpoint: str):
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=STORAGE_ACCESS_KEY,
        aws_secret_access_key=STORAGE_SECRET_KEY,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
