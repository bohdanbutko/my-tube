import asyncio
import mimetypes
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from video_processing.application.errors import ObjectNotFound, StorageUnavailable

CONNECT_TIMEOUT = 3  # seconds
READ_TIMEOUT = 60  # a part of a large file takes a while

# What players and browsers need to see on the files of HLS and the preview (`mimetypes` does not know HLS).
CONTENT_TYPES = {".m3u8": "application/vnd.apple.mpegurl", ".ts": "video/mp2t", ".jpg": "image/jpeg"}


class S3ObjectStorage:
    """The object storage over the S3 API. boto3 is blocking, so its calls run in a thread; files go to and from the
    disk in pieces, as a raw video may be many gigabytes."""

    def __init__(self, endpoint: str, access_key: str, secret_key: str):
        self._client: Any = boto3.client(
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
                retries={"max_attempts": 3},
            ),
        )

    async def download(self, bucket: str, key: str, to: Path) -> None:
        await self._call(self._client.download_file, bucket, key, str(to))

    async def upload_directory(self, bucket: str, prefix: str, directory: Path) -> None:
        # The playlists last: nothing that points to a file is there before the file is.
        files = sorted((p for p in directory.rglob("*") if p.is_file()), key=lambda p: (p.suffix == ".m3u8", p))
        for path in files:
            key = prefix + path.relative_to(directory).as_posix()
            content_type = CONTENT_TYPES.get(path.suffix) or mimetypes.guess_type(path.name)[0]
            extra = {"ContentType": content_type} if content_type else {}
            await self._call(self._client.upload_file, str(path), bucket, key, ExtraArgs=extra)

    async def delete_prefix(self, bucket: str, prefix: str, keep: str | None = None) -> None:
        await self._call(self._delete_prefix, bucket, prefix, keep)

    def _delete_prefix(self, bucket: str, prefix: str, keep: str | None) -> None:
        pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
        keys = [item["Key"] for page in pages for item in page.get("Contents", [])]
        keys = [key for key in keys if keep is None or not key.startswith(keep)]
        for start in range(0, len(keys), 1000):  # the most the API takes at once
            batch = [{"Key": key} for key in keys[start : start + 1000]]
            answer = self._client.delete_objects(Bucket=bucket, Delete={"Objects": batch, "Quiet": True})
            if answer.get("Errors"):  # the call itself is a 200 even when some of the files were not deleted
                raise StorageUnavailable

    async def _call(self, function: Any, *arguments: Any, **options: Any) -> None:
        try:
            await asyncio.to_thread(function, *arguments, **options)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                raise ObjectNotFound from error
            raise StorageUnavailable from error
        except BotoCoreError as error:
            raise StorageUnavailable from error
