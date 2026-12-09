import asyncio
from datetime import timedelta
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from user.application.errors import StorageUnavailable
from user.application.ports import SignedUpload

CONNECT_TIMEOUT = 3  # seconds
READ_TIMEOUT = 10


class S3AvatarStorage:
    """The object storage over the S3 API (RustFS locally, S3-compatible storage elsewhere, as for the uploads of
    videos, 0036). boto3 is blocking, so the calls that go over the network run in a thread. The URLs are made by a
    client of their own: a signature covers the host, so it must be made for the address the browser uses
    (`public_endpoint`), which is not always the one this service uses."""

    def __init__(self, endpoint: str, public_endpoint: str, access_key: str, secret_key: str, bucket: str):
        self._bucket = bucket
        self._client = self._make_client(endpoint, access_key, secret_key, retries=True)
        self._signer = self._make_client(public_endpoint, access_key, secret_key, retries=False)

    @staticmethod
    def _make_client(endpoint: str, access_key: str, secret_key: str, retries: bool) -> Any:
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",  # RustFS accepts any region, SigV4 only needs one
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},  # no bucket subdomains on localhost
                connect_timeout=CONNECT_TIMEOUT,
                read_timeout=READ_TIMEOUT,
                retries={"max_attempts": 3 if retries else 1},
            ),
        )

    def sign_upload(self, key: str, content_type: str, size: int, lifetime: timedelta) -> SignedUpload:
        # The type and the length are part of the signature: the storage refuses a file of any other kind or size.
        url = self._signer.generate_presigned_url(
            "put_object",
            Params={"Bucket": self._bucket, "Key": key, "ContentType": content_type, "ContentLength": size},
            ExpiresIn=int(lifetime.total_seconds()),
        )
        return SignedUpload(url, {"Content-Type": content_type}, lifetime)

    async def copy(self, source: str, target: str) -> None:
        try:
            await asyncio.to_thread(
                self._client.copy_object,
                Bucket=self._bucket,
                Key=target,
                CopySource={"Bucket": self._bucket, "Key": source},
            )
        except (ClientError, BotoCoreError) as error:
            raise StorageUnavailable from error

    async def delete(self, key: str) -> None:
        try:
            await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)
        except (ClientError, BotoCoreError) as error:
            raise StorageUnavailable from error

    async def object_size(self, key: str) -> int | None:
        try:
            head = await asyncio.to_thread(self._client.head_object, Bucket=self._bucket, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise StorageUnavailable from error
        except BotoCoreError as error:
            raise StorageUnavailable from error
        return head["ContentLength"]
