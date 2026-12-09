from pathlib import Path

import pytest
from rustfs import PROCESSED_BUCKET, RAW_BUCKET, STORAGE_ACCESS_KEY, STORAGE_SECRET_KEY, s3_client

from video_processing.adapters.outbound.s3.storage import S3ObjectStorage
from video_processing.application.errors import ObjectNotFound, StorageUnavailable

pytestmark = pytest.mark.integration


def storage_at(endpoint: str) -> S3ObjectStorage:
    return S3ObjectStorage(endpoint, STORAGE_ACCESS_KEY, STORAGE_SECRET_KEY)


async def test_a_raw_file_is_taken_from_the_storage_to_a_file_with_all_its_bytes(storage_endpoint: str, tmp_path: Path):
    content = bytes(range(256)) * 20_000  # 5 MB: more than a part of a transfer
    s3_client(storage_endpoint).put_object(Bucket=RAW_BUCKET, Key="v1/source", Body=content)

    await storage_at(storage_endpoint).download(RAW_BUCKET, "v1/source", tmp_path / "source")

    assert (tmp_path / "source").read_bytes() == content


async def test_a_file_that_is_not_there_is_not_found(storage_endpoint: str, tmp_path: Path):
    with pytest.raises(ObjectNotFound):
        await storage_at(storage_endpoint).download(RAW_BUCKET, "nobody/source", tmp_path / "source")


async def test_the_files_under_a_prefix_are_deleted_except_those_under_the_one_to_keep(storage_endpoint: str):
    client = s3_client(storage_endpoint)
    for key in ["v9/old/a.ts", "v9/old/b.ts", "v9/new/a.ts", "v90/other/a.ts"]:
        client.put_object(Bucket=PROCESSED_BUCKET, Key=key, Body=b"x")

    await storage_at(storage_endpoint).delete_prefix(PROCESSED_BUCKET, "v9/", keep="v9/new/")

    left = [item["Key"] for item in client.list_objects_v2(Bucket=PROCESSED_BUCKET, Prefix="v9")["Contents"]]
    assert sorted(left) == ["v9/new/a.ts", "v90/other/a.ts"]  # "v90" is another video, not under "v9/"


async def test_a_deletion_that_the_storage_refuses_for_some_files_is_not_taken_for_done():
    class Page:
        def paginate(self, **_):
            return [{"Contents": [{"Key": "v8/a/1.ts"}, {"Key": "v8/a/2.ts"}]}]

    class PartlyRefusing:
        def get_paginator(self, _name):
            return Page()

        def delete_objects(self, **_):  # an answer of 200 that names the files it did not delete
            return {"Errors": [{"Key": "v8/a/2.ts", "Code": "AccessDenied"}]}

    storage = storage_at("http://127.0.0.1:1")
    storage._client = PartlyRefusing()

    with pytest.raises(StorageUnavailable):
        await storage.delete_prefix(PROCESSED_BUCKET, "v8/")


async def test_a_directory_goes_to_the_storage_under_a_prefix_with_the_content_types_players_need(
    storage_endpoint: str, tmp_path: Path
):
    (tmp_path / "hls" / "720p").mkdir(parents=True)
    (tmp_path / "hls" / "master.m3u8").write_text("#EXTM3U master")
    (tmp_path / "hls" / "720p" / "index.m3u8").write_text("#EXTM3U 720p")
    (tmp_path / "hls" / "720p" / "000.ts").write_bytes(b"segment")
    (tmp_path / "preview.jpg").write_bytes(b"jpeg")

    await storage_at(storage_endpoint).upload_directory(PROCESSED_BUCKET, "v2/", tmp_path)

    client = s3_client(storage_endpoint)
    keys = sorted(o["Key"] for o in client.list_objects_v2(Bucket=PROCESSED_BUCKET, Prefix="v2/")["Contents"])
    assert keys == ["v2/hls/720p/000.ts", "v2/hls/720p/index.m3u8", "v2/hls/master.m3u8", "v2/preview.jpg"]
    types = {key: client.head_object(Bucket=PROCESSED_BUCKET, Key=key)["ContentType"] for key in keys}
    assert types["v2/hls/master.m3u8"] == "application/vnd.apple.mpegurl"
    assert types["v2/hls/720p/000.ts"] == "video/mp2t"
    assert types["v2/preview.jpg"] == "image/jpeg"
    assert client.get_object(Bucket=PROCESSED_BUCKET, Key="v2/hls/720p/000.ts")["Body"].read() == b"segment"


async def test_a_storage_that_cannot_be_reached_is_unavailable(tmp_path: Path):
    storage = storage_at("http://127.0.0.1:1")
    (tmp_path / "preview.jpg").write_bytes(b"jpeg")

    with pytest.raises(StorageUnavailable):
        await storage.download(RAW_BUCKET, "v/source", tmp_path / "source")
    with pytest.raises(StorageUnavailable):
        await storage.upload_directory(PROCESSED_BUCKET, "v/", tmp_path)
