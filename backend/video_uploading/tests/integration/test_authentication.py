from typing import Annotated
from uuid import UUID, uuid4

from fake_auth import SigningKey, verifier_with
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from mytube_common.auth import JwtVerifier, Principal

from video_uploading.adapters.inbound.http.authentication import create_current_account


def client_for(verifier: JwtVerifier) -> TestClient:
    app = FastAPI()
    current_account = create_current_account(verifier)

    @app.get("/whoami")
    def whoami(principal: Annotated[Principal, Depends(current_account)]) -> dict[str, UUID]:
        return {"account_id": principal.account_id}

    return TestClient(app)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_a_valid_token_gives_the_account_to_the_endpoint():
    key, account_id = SigningKey(), uuid4()

    response = client_for(verifier_with(key)).get("/whoami", headers=bearer(key.token(account_id)))

    assert response.status_code == 200
    assert response.json() == {"account_id": str(account_id)}


def test_a_request_without_a_token_is_unauthorized_and_says_which_scheme_is_expected():
    response = client_for(verifier_with(SigningKey())).get("/whoami")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_a_header_that_is_not_a_bearer_token_is_unauthorized():
    response = client_for(verifier_with(SigningKey())).get("/whoami", headers={"Authorization": "Basic abc"})

    assert response.status_code == 401


def test_an_expired_token_is_unauthorized():
    key = SigningKey()

    response = client_for(verifier_with(key)).get("/whoami", headers=bearer(key.token(uuid4(), exp=1)))

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_a_token_signed_by_somebody_else_is_unauthorized():
    key, forger = SigningKey(), SigningKey()
    forger.kid = key.kid  # copied from a real token

    response = client_for(verifier_with(key)).get("/whoami", headers=bearer(forger.token(uuid4())))

    assert response.status_code == 401


def test_when_the_keys_of_auth_cannot_be_had_the_answer_is_unavailable_not_unauthorized():
    key = SigningKey()

    response = client_for(verifier_with(key, down=True)).get("/whoami", headers=bearer(key.token(uuid4())))

    assert response.status_code == 503  # nothing is wrong with the token; the user must not be told to log in again
    assert "www-authenticate" not in response.headers
