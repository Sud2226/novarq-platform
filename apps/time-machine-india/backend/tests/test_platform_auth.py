"""The studio behind the NOVARQ platform gateway: it accepts the gateway's signed pass instead of the studio token."""
import base64
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import security
from app.config import get_settings
from app.platform_auth import Verifier
from app.services import ig_config

KEY = Ed25519PrivateKey.generate()
KID = "test-kid"


def _jwks(key=KEY):
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    x = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    return {"keys": [{"kty": "OKP", "crv": "Ed25519", "x": x, "kid": KID, "alg": "EdDSA", "use": "sig"}]}


def _pass(role="standard", app="timemachine", key=KEY, exp_in=60):
    now = int(time.time())
    return jwt.encode({"iss": "novarq-platform", "aud": f"novarq:{app}", "sub": "u1", "iat": now, "exp": now + exp_in,
                       "username": "asha", "role": role}, key, algorithm="EdDSA", headers={"kid": KID})


@pytest.fixture
def platform(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "platform_app", "timemachine")
    monkeypatch.setattr(s, "studio_api_token", "studio-secret")
    monkeypatch.setattr(security, "_platform_verifier", Verifier(jwks=_jwks()))
    yield s


def test_signed_pass_opens_the_studio(platform, client):
    assert client.get("/api/series", headers={"X-Platform-Assertion": _pass()}).status_code == 200


def test_without_a_pass_the_studio_token_still_works_as_a_header(platform, client):
    assert client.get("/api/series", headers={"Authorization": "Bearer studio-secret"}).status_code == 200
    assert client.get("/api/series").status_code == 401


def test_studio_token_in_the_url_is_refused_on_the_platform(platform, client):
    assert client.get("/api/series?token=studio-secret").status_code == 401


def test_read_only_pass_cannot_change_anything(platform, client):
    h = {"X-Platform-Assertion": _pass(role="read_only")}
    assert client.get("/api/series", headers=h).status_code == 200
    assert client.post("/api/facts", json={}, headers=h).status_code == 403


@pytest.mark.parametrize("token", [
    _pass(app="insight"),                         # meant for another app
    _pass(key=Ed25519PrivateKey.generate()),      # signed by someone else
    _pass(exp_in=-120),                           # expired
    "not-a-token",
])
def test_bad_passes_are_refused(platform, client, token):
    assert client.get("/api/series", headers={"X-Platform-Assertion": token}).status_code == 401


def test_standalone_install_ignores_platform_headers(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "platform_app", "")
    monkeypatch.setattr(s, "studio_api_token", "studio-secret")
    assert client.get("/api/series", headers={"X-Platform-Assertion": _pass()}).status_code == 401


def test_base_path_is_kept_in_the_instagram_base_url(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "app_base_path", "/timemachine")
    assert ig_config.normalise_base_url("srv2290730.hstgr.cloud") == "https://srv2290730.hstgr.cloud/timemachine"
    assert ig_config.normalise_base_url("https://srv2290730.hstgr.cloud/timemachine/") == "https://srv2290730.hstgr.cloud/timemachine"
    assert ig_config.normalise_base_url(
        "https://srv2290730.hstgr.cloud/timemachine/api/instagram/callback") == "https://srv2290730.hstgr.cloud/timemachine"
    with pytest.raises(ValueError):
        ig_config.normalise_base_url("https://srv2290730.hstgr.cloud/elsewhere")
    assert ig_config.redirect_uri_for(ig_config.normalise_base_url("srv2290730.hstgr.cloud")) == \
        "https://srv2290730.hstgr.cloud/timemachine/api/instagram/callback"
