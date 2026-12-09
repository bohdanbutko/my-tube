import asyncio
from datetime import timedelta
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from video_uploading.application.errors import StorageUnavailable, UploadNotFound
from video_uploading.application.ports import SignedPart, UploadedPart

CONNECT_TIMEOUT = 3  # seconds
READ_TIMEOUT = 10


class ObjectNotFound(Exception):
    """There is no such object in the bucket (inside this adapter: `object_size` turns it into None)."""


class S3ObjectStorage:
    """The object storage over the S3 API (RustFS locally, S3-compatible storage elsewhere, 0036).

    boto3 is blocking, so the calls that go over the network run in a thread (`asyncio.to_thread`); a client of boto3
    may be used from several threads. The URLs are made by a client of their own: a signature covers the host, so it
    must be made for the address the browser uses (`public_endpoint`), which is not always the one this service uses.
    """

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

    async def start_multipart_upload(self, key: str, content_type: str) -> str:
        response = await self._call(
            self._client.create_multipart_upload, Bucket=self._bucket, Key=key, ContentType=content_type
        )
        return response["UploadId"]

    def sign_part(self, key: str, storage_upload_id: str, number: int, length: int, lifetime: timedelta) -> SignedPart:
        # ContentLength is part of the signature: the storage refuses a part of any other length
        url = self._signer.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "UploadId": storage_upload_id,
                "PartNumber": number,
                "ContentLength": length,
            },
            ExpiresIn=int(lifetime.total_seconds()),
        )
        return SignedPart(number=number, url=url, length=length)

    async def uploaded_parts(self, key: str, storage_upload_id: str) -> list[UploadedPart]:
        def list_all() -> list[UploadedPart]:
            pages = self._client.get_paginator("list_parts").paginate(
                Bucket=self._bucket, Key=key, UploadId=storage_upload_id
            )
            return [
                UploadedPart(part["PartNumber"], part["Size"], part["ETag"])
                for page in pages
                for part in page.get("Parts", [])
            ]

        return await self._call(list_all)

    async def complete_multipart_upload(self, key: str, storage_upload_id: str, parts: list[UploadedPart]) -> None:
        await self._call(
            self._client.complete_multipart_upload,
            Bucket=self._bucket,
            Key=key,
            UploadId=storage_upload_id,
            MultipartUpload={"Parts": [{"PartNumber": part.number, "ETag": part.etag} for part in parts]},
        )

    async def abort_multipart_upload(self, key: str, storage_upload_id: str) -> None:
        await self._call(self._client.abort_multipart_upload, Bucket=self._bucket, Key=key, UploadId=storage_upload_id)

    async def object_size(self, key: str) -> int | None:
        try:
            head = await self._call(self._client.head_object, Bucket=self._bucket, Key=key)
        except ObjectNotFound:
            return None
        return head["ContentLength"]

    async def _call(self, function: Any, **arguments: Any) -> Any:
        try:
            return await asyncio.to_thread(function, **arguments)
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code == "NoSuchUpload":
                raise UploadNotFound from error  # finished, aborted, or removed by the lifecycle rule of the bucket
            if code in ("404", "NoSuchKey", "NotFound"):
                raise ObjectNotFound from error
            raise StorageUnavailable from error
        except BotoCoreError as error:
            raise StorageUnavailable from error
