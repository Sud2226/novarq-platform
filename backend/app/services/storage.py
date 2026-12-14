"""S3-compatible (MinIO) or local file storage, with optional app-level encryption at rest."""
import os
from pathlib import Path
from app.core.config import settings
from app.core.crypto import encrypt_bytes, decrypt_bytes

_MAGIC = b"NVQENC1:"


def _s3():
    import boto3
    return boto3.client("s3", endpoint_url=settings.s3_endpoint, aws_access_key_id=settings.s3_access_key,
                        aws_secret_access_key=settings.s3_secret_key, region_name="us-east-1")


def ensure_bucket():
    if settings.storage_backend != "s3":
        return
    c = _s3()
    try:
        c.head_bucket(Bucket=settings.s3_bucket)
    except Exception:
        c.create_bucket(Bucket=settings.s3_bucket)


def put(key: str, data: bytes) -> str:
    blob = _MAGIC + encrypt_bytes(data) if settings.storage_encrypt else data
    if settings.storage_backend == "s3":
        _s3().put_object(Bucket=settings.s3_bucket, Key=key, Body=blob)
    else:
        p = Path(settings.storage_path) / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(blob)
    return key


def get(key: str) -> bytes:
    if settings.storage_backend == "s3":
        blob = _s3().get_object(Bucket=settings.s3_bucket, Key=key)["Body"].read()
    else:
        blob = (Path(settings.storage_path) / key).read_bytes()
    return decrypt_bytes(blob[len(_MAGIC):]) if blob.startswith(_MAGIC) else blob


def delete(key: str):
    try:
        if settings.storage_backend == "s3":
            _s3().delete_object(Bucket=settings.s3_bucket, Key=key)
        else:
            os.remove(Path(settings.storage_path) / key)
    except Exception:
        pass
