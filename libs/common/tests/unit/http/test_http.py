from uuid import uuid4

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr

from mytube_common.auth import JwksClient, JwtVerifier, Principal
from mytube_common.http import (
    create_current_account,
    create_ready_router,
    health_router,
    invalid_field,
    register_validation_error_handler,
)
from mytube_common.testing.auth import ISSUER, JWKS_URL, FakeAuth, SigningKey


class Login(BaseModel):
    password: SecretStr


def app_with(auth: FakeAuth, ready: bool = True) -> TestClient:
    verifier = JwtVerifier(JwksClient(JWKS_URL, auth.http()), issuer=ISSUER)
    current_account = create_current_account(verifier)
    router = APIRouter()

    @router.get("/me")
    async def me(principal: Principal = Depends(current_account)) -> dict[str, str]:  # noqa: B008
        return {"account": str(principal.account_id)}

    @router.post("/login")
    async def login(request: Login) -> None:
        raise invalid_field("password", "too short")

    async def is_ready() -> bool:
        return ready

    app = FastAPI()
    app.include_router(health_router)
    app.include_router(create_ready_router(is_ready))
    app.include_router(router)
    register_validation_error_handler(app)
    return TestClient(app)


def test_health_is_always_ok():
    assert app_with(FakeAuth()).get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize(("ready", "status", "body"), [(True, 200, "ok"), (False, 503, "unavailable")])
def test_ready_says_whether_the_dependencies_are_up(ready: bool, status: int, body: str):
    response = app_with(FakeAuth(), ready).get("/ready")

    assert (response.status_code, response.json()) == (status, {"status": body})


def test_a_valid_token_gives_the_account():
    key, account = SigningKey(), uuid4()

    response = app_with(FakeAuth(key)).get("/me", headers={"Authorization": f"Bearer {key.token(account)}"})

    assert response.json() == {"account": str(account)}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer garbage"}], ids=["no-token", "not-a-token"])
def test_a_missing_or_bad_token_is_401_with_the_scheme(headers: dict[str, str]):
    response = app_with(FakeAuth(SigningKey())).get("/me", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_an_expired_token_is_401_with_the_scheme():
    key = SigningKey()

    response = app_with(FakeAuth(key)).get("/me", headers={"Authorization": f"Bearer {key.token(exp=1)}"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_a_header_that_is_not_a_bearer_token_is_401():
    response = app_with(FakeAuth(SigningKey())).get("/me", headers={"Authorization": "Basic abc"})

    assert response.status_code == 401


def test_a_token_signed_by_somebody_else_with_a_copied_key_id_is_401():
    key, forger = SigningKey(), SigningKey()
    forger.kid = key.kid  # copied from a real token

    response = app_with(FakeAuth(key)).get("/me", headers={"Authorization": f"Bearer {forger.token()}"})

    assert response.status_code == 401


def test_keys_that_cannot_be_had_are_503_not_401():
    auth = FakeAuth()
    auth.down = True

    response = app_with(auth).get("/me", headers={"Authorization": f"Bearer {SigningKey().token()}"})

    assert response.status_code == 503  # nothing is wrong with the token; the user must not be told to log in again
    assert "www-authenticate" not in response.headers


def test_a_field_refused_by_the_domain_has_the_shape_of_a_validation_error():
    response = app_with(FakeAuth()).post("/login", json={"password": "x"})

    assert response.status_code == 422
    assert response.json() == {
        "detail": [{"loc": ["body", "password"], "msg": "too short", "type": "invalid_password"}]
    }


def test_a_validation_error_never_repeats_what_the_client_sent():
    response = app_with(FakeAuth()).post("/login", json={"secret": "hunter2"})

    assert response.status_code == 422
    assert "hunter2" not in response.text
    assert all(set(item) == {"loc", "msg", "type"} for item in response.json()["detail"])
