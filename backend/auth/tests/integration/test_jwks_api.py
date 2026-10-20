from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth.adapters.inbound.http.jwks import create_jwks_router

KEY = {"kty": "EC", "crv": "P-256", "x": "x-value", "y": "y-value", "kid": "key-1", "alg": "ES256", "use": "sig"}


def make_client() -> TestClient:
    app = FastAPI()
    app.include_router(create_jwks_router([KEY]))
    return TestClient(app)


def test_the_public_keys_are_published_as_a_jwks_at_the_well_known_address():
    response = make_client().get("/.well-known/jwks.json")

    assert response.status_code == 200
    assert response.json() == {"keys": [KEY]}


def test_services_may_cache_the_keys_for_a_while_instead_of_asking_on_every_request():
    response = make_client().get("/.well-known/jwks.json")

    assert response.headers["cache-control"] == "public, max-age=300"
