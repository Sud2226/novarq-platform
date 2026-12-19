"""Insight behind the NOVARQ platform gateway: the gateway's signed pass replaces Insight's own login."""
import base64
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import platform
from app.config import get_settings
from app.platform_auth import Verifier

KEY = Ed25519PrivateKey.generate()
KID = "test-kid"


def _jwks(key=KEY):
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    x = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    return {"keys": [{"kty": "OKP", "crv": "Ed25519", "x": x, "kid": KID, "alg": "EdDSA", "use": "sig"}]}


def _pass(sub="p-user-1", role="standard", platform_role="standard_user", app="insight", key=KEY, exp_in=60,
          username="asha", email="asha@example.com"):
    now = int(time.time())
    return jwt.encode({"iss": "novarq-platform", "aud": f"novarq:{app}", "sub": sub, "iat": now, "exp": now + exp_in,
                       "username": username, "name": username.title(), "email": email, "role": role,
                       "platform_role": platform_role}, key, algorithm="EdDSA", headers={"kid": KID})


def _h(p, token=None):
    h = {"X-Platform-Assertion": p}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


@pytest.fixture
def on_platform(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "platform_app", "insight")
    monkeypatch.setattr(platform, "_verifier", Verifier(jwks=_jwks()))
    yield s


def test_pass_exchanges_for_an_insight_session_with_the_mapped_role(on_platform, client):
    r = client.post("/api/auth/platform", headers=_h(_pass(sub="p-std", username="sam", email="")))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"]["role"] == "Editor"
    assert body["user"]["email"] == "sam@novarq-platform.invalid"
    me = client.get("/api/auth/me", headers=_h(_pass(sub="p-std"), body["access_token"]))
    assert me.status_code == 200 and me.json()["id"] == body["user"]["id"]


def test_everyone_shares_one_organisation_and_roles_follow_the_platform(on_platform, client):
    a = client.post("/api/auth/platform", headers=_h(_pass(sub="p-a", username="ana", role="admin"))).json()
    v = client.post("/api/auth/platform", headers=_h(_pass(sub="p-v", username="vik", role="read_only"))).json()
    o = client.post("/api/auth/platform",
                    headers=_h(_pass(sub="p-o", username="own", role="admin", platform_role="super_admin"))).json()
    assert (a["user"]["role"], v["user"]["role"], o["user"]["role"]) == ("Admin", "Viewer", "Owner")
    assert a["user"]["organization"]["id"] == v["user"]["organization"]["id"] == o["user"]["organization"]["id"]
    # A viewer can't upload; promotion on the platform takes effect at the next sign-in.
    up = client.post("/api/uploads", headers=_h(_pass(sub="p-v"), v["access_token"]), files={"file": ("a.csv", b"x,y\n1,2\n")})
    assert up.status_code == 403
    again = client.post("/api/auth/platform", headers=_h(_pass(sub="p-v", username="vik", role="manager"))).json()
    assert again["user"]["role"] == "Editor" and again["user"]["id"] == v["user"]["id"]


def test_token_is_refused_with_another_persons_pass(on_platform, client):
    a = client.post("/api/auth/platform", headers=_h(_pass(sub="p-x", username="xan"))).json()
    client.post("/api/auth/platform", headers=_h(_pass(sub="p-y", username="yas")))
    assert client.get("/api/auth/me", headers=_h(_pass(sub="p-y"), a["access_token"])).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {a['access_token']}"}).status_code == 401


@pytest.mark.parametrize("bad", [
    _pass(app="leadpilot"),
    _pass(exp_in=-120),
    _pass(key=Ed25519PrivateKey.generate()),
    "not-a-token",
])
def test_bad_passes_are_refused(on_platform, client, bad):
    assert client.post("/api/auth/platform", headers=_h(bad)).status_code == 401


def test_native_login_and_sign_up_are_off_on_the_platform(on_platform, client):
    assert client.post("/api/auth/register", json={"organization_name": "Rogue", "full_name": "R", "email": "r@example.com",
                                                   "password": "Passw0rd!"}).status_code == 404
    assert client.post("/api/auth/login", json={"email": "r@example.com", "password": "Passw0rd!"}).status_code == 404


def test_standalone_install_has_no_platform_exchange(client):
    assert client.post("/api/auth/platform", headers=_h(_pass())).status_code == 404
