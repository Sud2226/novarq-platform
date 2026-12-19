"""Object storage: local filesystem (dev) or any S3-compatible bucket (production).

Work happens on local paths; `put()` uploads to S3 when configured. `public_url()` returns a URL
Instagram can cURL — or raises a clear error when none is configured, instead of pretending.
"""
from __future__ import annotations

import mimetypes
import shutil
from pathlib import Path

from .config import get_settings


class StorageError(RuntimeError):
    pass


def media_root() -> Path:
    p = Path(get_settings().media_root)
    p.mkdir(parents=True, exist_ok=True)
    return p


def local_path(key: str) -> Path:
    p = (media_root() / key).resolve()
    if media_root().resolve() not in p.parents and p != media_root().resolve():
        raise StorageError("invalid storage key")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _s3():
    import boto3

    s = get_settings()
    return boto3.client(
        "s3",
        region_name=s.s3_region or None,
        endpoint_url=s.s3_endpoint_url or None,
        aws_access_key_id=s.s3_access_key_id or None,
        aws_secret_access_key=s.s3_secret_access_key or None,
    )


def put(key: str, src: Path | None = None) -> str:
    """Make sure `key` is stored. If src is given it's copied to the local path first."""
    dst = local_path(key)
    if src is not None and Path(src).resolve() != dst:
        shutil.copyfile(src, dst)
    s = get_settings()
    if s.s3_bucket:
        ctype = mimetypes.guess_type(str(dst))[0] or "application/octet-stream"
        _s3().upload_file(str(dst), s.s3_bucket, key, ExtraArgs={"ContentType": ctype})
    return key


def exists(key: str) -> bool:
    return bool(key) and local_path(key).exists()


def studio_url(key: str) -> str:
    """URL used by the studio UI for previews (served by the API at /media)."""
    if not key:
        return ""
    return f"{get_settings().api_public_url.rstrip('/')}/media/{key}"


def public_url(key: str) -> str:
    """URL that Meta's servers can fetch. Must be public HTTPS."""
    s = get_settings()
    if s.s3_bucket:
        return _s3().generate_presigned_url(
            "get_object", Params={"Bucket": s.s3_bucket, "Key": key}, ExpiresIn=s.s3_presign_seconds
        )
    if s.public_media_base_url:
        base = s.public_media_base_url.rstrip("/")
        if not base.startswith("https://"):
            raise StorageError("PUBLIC_MEDIA_BASE_URL must be https:// for Instagram to fetch media.")
        return f"{base}/{key}"
    raise StorageError(
        "No public media URL configured. Set S3_BUCKET (recommended) or PUBLIC_MEDIA_BASE_URL so Instagram can fetch the video."
    )
