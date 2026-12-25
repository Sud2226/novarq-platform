"""Shared Graph API calls for Instagram and Facebook."""
from __future__ import annotations

import httpx

from ...services import instagram as ig
from ...services.ig_config import resolve
from .base import SocialError


def explain(e: ig.IGError) -> SocialError:
    msg = str(e).replace("Instagram API error: ", "")
    if ig.is_token_error(e):
        return SocialError(f"Meta no longer accepts this connection: {msg}", "reauth")
    if e.code == 368:
        return SocialError(f"Meta has temporarily blocked this action: {msg}", "permanent")
    if ig.is_permission_error(e):
        return SocialError(f"Meta refused this for lack of permission: {msg} Connect the account again and allow everything it asks for.", "reauth")
    limited = e.code in (4, 17, 32, 613, 80002) or e.subcode in ig.RATE_LIMIT_SUBCODES
    return SocialError(msg, "retry" if e.retryable else "permanent", 3600 if limited else None)


class Graph:
    def __init__(self, http: httpx.Client, token: str, base: str | None = None):
        self.http, self.token, self.base = http, token, base or resolve().graph_base

    def _run(self, method: str, url: str, final: bool = False, **kw) -> dict:
        """final=True marks a call that posts something: if its answer is lost, nobody may simply repeat it."""
        try:
            return ig._raise_for(self.http.request(method, url, **kw))
        except httpx.ConnectError as e:
            raise SocialError("Meta couldn't be reached", "retry") from e
        except httpx.HTTPError as e:
            raise SocialError("Meta didn't answer in time, so the post may or may not be there", "unclear" if final else "retry") from e
        except ig.IGError as e:
            if final and (e.status or 0) >= 500:
                raise SocialError(f"Meta answered with a server error while posting ({e})", "unclear") from e
            raise explain(e) from e

    def get(self, path: str, **params) -> dict:
        return self._run("GET", f"{self.base}/{path}", params={**params, "access_token": self.token})

    def post(self, path: str, final: bool = False, files=None, **data) -> dict:
        return self._run("POST", f"{self.base}/{path}", final, data={**{k: v for k, v in data.items() if v is not None}, "access_token": self.token}, files=files)


def metrics(g: Graph, path: str, names: list[str], **params) -> dict:
    """{name: value or None}. One refused metric doesn't hide the others."""
    def read(body: dict) -> dict:
        out = {}
        for row in body.get("data") or []:
            vals = row.get("values") or []
            v = vals[-1].get("value") if vals else (row.get("total_value") or {}).get("value")
            out[row["name"]] = sum(x for x in v.values() if isinstance(x, (int, float))) if isinstance(v, dict) else v
        return out
    out: dict = dict.fromkeys(names)
    try:
        return {**out, **read(g.get(path, metric=",".join(names), **params))}
    except SocialError as e:
        if e.kind != "permanent":
            raise
    for n in names:
        try:
            out.update(read(g.get(path, metric=n, **params)))
        except SocialError as e:
            if e.kind == "retry":
                raise
    return out
