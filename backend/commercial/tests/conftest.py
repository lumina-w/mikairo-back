import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from rest_framework.test import APIClient

AUDIENCE = "mikairo:dev"
ISSUER = "lumina-os:dev"
ALL_SCOPES = (
    "commercial.meta:read commercial.accounts:read commercial.events:read "
    "commercial.activity:read commercial.subscriptions:read commercial.payments:read"
)
BASE = "/internal/commercial/v1"


def _public_pem(key: Ed25519PrivateKey) -> str:
    return (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )


@pytest.fixture(autouse=True)
def consent_covers_factory_users(settings):
    """The factory signs users up on policy 1: let it cover the purpose here.

    `test_consent.py` overrides this to test the gate itself.
    """
    settings.PRIVACY_POLICY_VERSION = "1"
    settings.INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION = 1


@pytest.fixture
def signing_key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


@pytest.fixture
def internal_api(settings, signing_key):
    settings.INTERNAL_COMMERCIAL_API_ENABLED = True
    settings.INTERNAL_COMMERCIAL_PUBLIC_KEYS = {"k1": _public_pem(signing_key)}
    settings.INTERNAL_COMMERCIAL_AUDIENCE = AUDIENCE
    settings.INTERNAL_COMMERCIAL_ISSUER = ISSUER
    settings.CF_ACCESS_AUD = ""
    return settings


@pytest.fixture
def make_token(signing_key):
    def make(**overrides):
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "scope": ALL_SCOPES,
            "iat": now,
            "exp": now + 60,
            "jti": str(uuid.uuid4()),
        }
        claims.update(overrides)
        claims = {k: v for k, v in claims.items() if v is not None}
        key = overrides.pop("_key", None) or signing_key
        kid = overrides.pop("_kid", None) or "k1"
        return jwt.encode(
            {k: v for k, v in claims.items() if not k.startswith("_")},
            key,
            algorithm="EdDSA",
            headers={"kid": kid},
        )

    return make


@pytest.fixture
def service(internal_api, make_token):
    """GET as Lúmina OS with a fresh assertion per call."""

    def get(path, token=None, **params):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token or make_token()}")
        return client.get(f"{BASE}{path}", params)

    return get
