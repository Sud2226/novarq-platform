"""Object storage abstraction. Local filesystem implementation; keys are tenant-scoped so an
S3/MinIO backend can drop in with the same interface (put/open/path/delete)."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .config import settings


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents and p != self.root:
            raise ValueError("storage key escapes root")
        return p

    def ensure_parent(self, key: str) -> Path:
        p = self.path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def commit(self, tmp: Path, key: str) -> Path:
        """Atomically move a finished temp file into place (no half-written outputs)."""
        dst = self.ensure_parent(key)
        os.replace(tmp, dst)
        return dst

    def delete_prefix(self, key: str) -> None:
        p = self.path(key)
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.exists():
            p.unlink()

    def size(self, key: str) -> int:
        return self.path(key).stat().st_size


storage = LocalStorage(settings.storage_dir)
