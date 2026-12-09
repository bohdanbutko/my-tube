from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from in_memory import LIMITS, NOW, FakeStorage, InMemoryDatabase, InMemoryUnitOfWork, MiB
from mytube_common.http import create_current_account
from mytube_common.testing.auth import SigningKey, verifier_with

from video_uploading.adapters.inbound.http.errors import register_error_handlers
from video_uploading.adapters.inbound.http.uploads import create_uploads_router
from video_uploading.application.cancel_upload import CancelUpload
from video_uploading.application.complete_upload import CompleteUpload
from video_uploading.application.get_upload import GetUpload
from video_uploading.application.ports import UploadedPart
from video_uploading.application.retry_processing import RetryProcessing
from video_uploading.application.sign_parts import SignParts
from video_uploading.application.start_upload import StartUpload
from video_uploading.domain.upload import UploadStatus

KEY = SigningKey()
AUTHOR = uuid4()
# Not uuid4() in the parameters of a test: they would be new on every import, and the test would get a new id each time.
# VS Code (like pytest-xdist) asks for the tests it found by their ids, and a test whose id has changed is not found.
SOME_VIDEO = UUID("0191a0de-0000-7000-8000-000000000001")
BODY = {"title": "Cats on a roof", "description": "Two cats", "content_type": "video/mp4", "size": 40 * MiB}


@pytest.fixture
def database() -> InMemoryDatabase:
    return InMemoryDatabase()


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def client(database: InMemoryDatabase, storage: FakeStorage) -> TestClient:
    def unit_of_work() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(database)

    app = FastAPI()
    register_error_handlers(app)
    app.include_router(
        create_uploads_router(
            create_current_account(verifier_with(KEY)),
            StartUpload(unit_of_work, storage, lambda: NOW, LIMITS),
            SignParts(unit_of_work, storage, lambda: NOW, LIMITS),
            GetUpload(unit_of_work, storage),
            CompleteUpload(unit_of_work, storage),
            RetryProcessing(unit_of_work, LIMITS, lambda: NOW),
            CancelUpload(unit_of_work, storage),
        )
    )
    return TestClient(app)


def as_author(account_id: UUID = AUTHOR) -> dict[str, str]:
    return {"Authorization": f"Bearer {KEY.token(account_id)}"}


def test_the_author_cancels_an_upload_and_it_no_longer_counts_against_the_quota(
    client: TestClient, database: InMemoryDatabase
):
    ids = [start(client) for _ in range(LIMITS.max_open_uploads)]
    assert client.post("/uploads", json=BODY, headers=as_author()).status_code == 429

    cancelled = client.delete(f"/uploads/{ids[0]}", headers=as_author())

    assert cancelled.status_code == 204
    assert database.uploads[UUID(ids[0])].status == UploadStatus.CANCELLED
    assert client.get(f"/uploads/{ids[0]}", headers=as_author()).status_code == 404  # it is gone for the author
    assert client.post("/uploads", json=BODY, headers=as_author()).status_code == 201


def test_cancelling_somebody_elses_upload_is_a_404_and_one_that_was_sent_is_a_409(
    client: TestClient, database: InMemoryDatabase
):
    video_id = start(client)

    assert client.delete(f"/uploads/{video_id}", headers=as_author(uuid4())).status_code == 404
    database.uploads[UUID(video_id)] = database.uploads[UUID(video_id)].confirm()
    assert client.delete(f"/uploads/{video_id}", headers=as_author()).status_code == 409


def start(client: TestClient, account_id: UUID = AUTHOR) -> str:
    return client.post("/uploads", json=BODY, headers=as_author(account_id)).json()["video_id"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/uploads"),
        ("POST", f"/uploads/{SOME_VIDEO}/parts"),
        ("GET", f"/uploads/{SOME_VIDEO}"),
        ("POST", f"/uploads/{SOME_VIDEO}/complete"),
        ("POST", f"/uploads/{SOME_VIDEO}/retry"),
        ("DELETE", f"/uploads/{SOME_VIDEO}"),
    ],
)
def test_every_endpoint_needs_an_access_token(client: TestClient, method: str, path: str):
    response = client.request(method, path, json={})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_starting_an_upload_gives_the_id_of_the_video_and_the_size_and_number_of_parts(
    client: TestClient, database: InMemoryDatabase
):
    response = client.post("/uploads", json=BODY, headers=as_author())

    assert response.status_code == 201
    body = response.json()
    assert (body["part_size"], body["parts_count"]) == (16 * MiB, 3)
    assert database.uploads[UUID(body["video_id"])].author_id == AUTHOR  # the author is whoever the token says


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"title": " "}, "title"),
        ({"description": "x" * 5001}, "description"),
        ({"content_type": "text/html"}, "content_type"),
        ({"size": 0}, "size"),
    ],
)
def test_input_that_is_not_acceptable_is_a_422_that_names_the_field(client: TestClient, changes: dict, field: str):
    response = client.post("/uploads", json=BODY | changes, headers=as_author())

    assert response.status_code == 422
    (problem,) = response.json()["detail"]
    assert problem["loc"] == ["body", field]


def test_a_body_of_the_wrong_shape_is_a_422(client: TestClient):
    response = client.post("/uploads", json={"title": "Cats"}, headers=as_author())

    assert response.status_code == 422


def test_when_the_storage_is_down_starting_an_upload_is_a_503_and_nothing_is_stored(
    client: TestClient, storage: FakeStorage, database: InMemoryDatabase
):
    storage.down = True

    response = client.post("/uploads", json=BODY, headers=as_author())

    assert response.status_code == 503
    assert database.uploads == {}


def test_the_urls_of_the_parts_come_with_their_lengths_and_the_time_they_expire(client: TestClient):
    video_id = start(client)

    response = client.post(f"/uploads/{video_id}/parts", json={"numbers": [1, 3]}, headers=as_author())

    assert response.status_code == 200
    body = response.json()
    assert [(part["number"], part["length"]) for part in body["parts"]] == [(1, 16 * MiB), (3, 8 * MiB)]
    assert all(part["url"].startswith("https://storage.test/") for part in body["parts"])
    assert body["expires_at"] == (NOW + timedelta(hours=1)).isoformat().replace("+00:00", "Z")


@pytest.mark.parametrize("numbers", [[], [0], [4], [1, 1]])
def test_parts_that_cannot_be_asked_for_are_a_422(client: TestClient, numbers: list[int]):
    video_id = start(client)

    response = client.post(f"/uploads/{video_id}/parts", json={"numbers": numbers}, headers=as_author())

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "numbers"]


def test_somebody_elses_upload_and_an_unknown_one_are_both_a_404(client: TestClient):
    video_id = start(client)
    other = as_author(uuid4())

    assert client.post(f"/uploads/{video_id}/parts", json={"numbers": [1]}, headers=other).status_code == 404
    assert client.get(f"/uploads/{video_id}", headers=other).status_code == 404
    assert client.get(f"/uploads/{uuid4()}", headers=as_author()).status_code == 404


def test_the_progress_lists_the_parts_the_storage_has(client: TestClient, storage: FakeStorage):
    video_id = start(client)
    storage.uploaded = [
        UploadedPart(number=1, size=16 * MiB, etag="e1"),
        UploadedPart(number=2, size=16 * MiB, etag="e2"),
    ]

    response = client.get(f"/uploads/{video_id}", headers=as_author())

    assert response.status_code == 200
    assert response.json() == {
        "status": "started",
        "part_size": 16 * MiB,
        "parts_count": 3,
        "uploaded": [{"number": 1, "size": 16 * MiB}, {"number": 2, "size": 16 * MiB}],
    }


def test_when_the_storage_is_down_the_progress_is_a_503(client: TestClient, storage: FakeStorage):
    video_id = start(client)
    storage.down = True

    assert client.get(f"/uploads/{video_id}", headers=as_author()).status_code == 503


FULL = [
    UploadedPart(number=1, size=16 * MiB, etag="e1"),
    UploadedPart(number=2, size=16 * MiB, etag="e2"),
    UploadedPart(number=3, size=8 * MiB, etag="e3"),
]


def test_a_complete_upload_is_confirmed_and_the_event_is_written(
    client: TestClient, storage: FakeStorage, database: InMemoryDatabase
):
    video_id = start(client)
    storage.uploaded = FULL

    response = client.post(f"/uploads/{video_id}/complete", headers=as_author())

    assert response.status_code == 200
    assert response.json() == {"video_id": video_id, "status": "confirmed"}
    assert len(database.events) == 1


def test_confirming_again_gives_the_same_answer_and_no_second_event(
    client: TestClient, storage: FakeStorage, database: InMemoryDatabase
):
    video_id = start(client)
    storage.uploaded = FULL
    first = client.post(f"/uploads/{video_id}/complete", headers=as_author())

    again = client.post(f"/uploads/{video_id}/complete", headers=as_author())

    assert (again.status_code, again.json()) == (first.status_code, first.json())
    assert len(database.events) == 1


def test_an_upload_with_parts_missing_is_a_409_that_names_them(
    client: TestClient, storage: FakeStorage, database: InMemoryDatabase
):
    video_id = start(client)
    storage.uploaded = [FULL[0], FULL[2]]

    response = client.post(f"/uploads/{video_id}/complete", headers=as_author())

    assert response.status_code == 409
    assert response.json()["detail"] == {"message": "Some parts are not uploaded", "missing_parts": [2]}
    assert database.events == []


def test_somebody_elses_upload_cannot_be_confirmed(client: TestClient, storage: FakeStorage):
    video_id = start(client)
    storage.uploaded = FULL

    assert client.post(f"/uploads/{video_id}/complete", headers=as_author(uuid4())).status_code == 404


def test_when_the_storage_is_down_confirming_is_a_503(client: TestClient, storage: FakeStorage):
    video_id = start(client)
    storage.down = True

    assert client.post(f"/uploads/{video_id}/complete", headers=as_author()).status_code == 503


def test_the_progress_of_a_confirmed_upload_says_so(client: TestClient, storage: FakeStorage):
    video_id = start(client)
    storage.uploaded = FULL
    client.post(f"/uploads/{video_id}/complete", headers=as_author())

    body = client.get(f"/uploads/{video_id}", headers=as_author()).json()

    assert body["status"] == "confirmed"
    assert [part["number"] for part in body["uploaded"]] == [1, 2, 3]


def test_the_author_of_a_sent_video_asks_for_the_processing_again(client: TestClient, database: InMemoryDatabase):
    video_id = start(client)
    database.uploads[UUID(video_id)] = database.uploads[UUID(video_id)].confirm()

    response = client.post(f"/uploads/{video_id}/retry", headers=as_author())

    assert response.status_code == 202
    assert [event.video_id for event in database.events] == [UUID(video_id)]


def test_asking_again_for_somebody_elses_video_or_one_that_was_not_sent_is_a_404(client: TestClient):
    video_id = start(client)

    assert client.post(f"/uploads/{video_id}/retry", headers=as_author()).status_code == 404  # not sent yet
    assert client.post(f"/uploads/{video_id}/retry", headers=as_author(uuid4())).status_code == 404


def test_an_author_who_has_started_too_many_uploads_gets_a_429_and_another_author_does_not(client: TestClient):
    for _ in range(LIMITS.max_open_uploads):
        assert client.post("/uploads", json=BODY, headers=as_author()).status_code == 201

    refused = client.post("/uploads", json=BODY, headers=as_author())
    other = client.post("/uploads", json=BODY, headers=as_author(uuid4()))

    assert (refused.status_code, other.status_code) == (429, 201)
