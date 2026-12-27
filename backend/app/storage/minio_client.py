"""
CrimeScope — evidence file storage (MinIO or any S3-compatible service).

Browsers upload straight to storage with a signed form. The form fixes the file's
key, type and maximum size, and the storage server enforces all three.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from minio import Minio
from minio.datatypes import PostPolicy
from minio.deleteobjects import DeleteObject
from minio.error import S3Error
from urllib3 import PoolManager, Retry, Timeout
from urllib3.exceptions import HTTPError

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("crimescope.storage")

UPLOAD_EXPIRY_S = 900
_BUCKET_EXISTS = {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}
_FAILURES = (S3Error, HTTPError, OSError, ValueError)


class StorageError(Exception):
    """Storage failed or refused."""


class MinIOClient:
    """Blocking client. Call it through asyncio.to_thread from request handlers."""

    def __init__(self) -> None:
        self.client: Minio | None = None  # inside the container network
        self._public: Minio | None = None  # signs forms for the browser's address

    @property
    def connected(self) -> bool:
        return self.client is not None

    def connect(self, ensure_bucket: bool = True) -> None:
        s = get_settings()
        public_secure = s.minio_secure if s.minio_public_secure is None else s.minio_public_secure

        def make(endpoint: str, secure: bool) -> Minio:
            # Without a fixed region the client asks the server for it. For the public
            # address that call would leave the container and fail.
            return Minio(
                endpoint, access_key=s.minio_access_key, secret_key=s.minio_secret_key,
                secure=secure, region=s.minio_region,
                http_client=PoolManager(
                    maxsize=20,
                    timeout=Timeout(connect=3, read=30),
                    retries=Retry(total=2, backoff_factor=0.2, status_forcelist=[502, 503, 504]),
                ),
            )

        self.client = make(s.minio_endpoint, s.minio_secure)
        self._public = make(s.minio_endpoint_public or s.minio_endpoint, public_secure)
        if ensure_bucket:
            try:
                self._ensure_bucket(s.minio_bucket)
            except _FAILURES as e:
                logger.warning("Storage not reachable yet: %s", type(e).__name__)

    def _require(self) -> Minio:
        if self.client is None:
            raise StorageError("Storage is not configured")
        return self.client

    def _ensure_bucket(self, bucket: str) -> None:
        client = self._require()
        if client.bucket_exists(bucket):
            return
        try:
            client.make_bucket(bucket)
        except S3Error as e:
            if e.code not in _BUCKET_EXISTS:  # another process may create it first
                raise

    def upload_form(self, object_key: str, content_type: str, max_bytes: int) -> dict[str, Any]:
        """Address and fields for one upload of at most max_bytes."""
        if self._public is None:
            raise StorageError("Storage is not configured")
        s = get_settings()
        policy = PostPolicy(s.minio_bucket, datetime.now(UTC) + timedelta(seconds=UPLOAD_EXPIRY_S))
        policy.add_equals_condition("key", object_key)
        policy.add_equals_condition("Content-Type", content_type)
        policy.add_content_length_range_condition(1, max_bytes)
        fields = self._public.presigned_post_policy(policy)
        secure = s.minio_secure if s.minio_public_secure is None else s.minio_public_secure
        host = s.minio_endpoint_public or s.minio_endpoint
        return {
            "upload_url": f"{'https' if secure else 'http'}://{host}/{s.minio_bucket}",
            "fields": {"key": object_key, "Content-Type": content_type, **fields},
        }

    def size(self, object_key: str) -> int | None:
        """Size in bytes, or None when the object does not exist."""
        try:
            return self._require().stat_object(get_settings().minio_bucket, object_key).size
        except S3Error as e:
            if e.code in {"NoSuchKey", "NoSuchObject"}:
                return None
            raise StorageError("Storage request failed") from e
        except _FAILURES as e:
            raise StorageError("Storage is not reachable") from e

    def download(self, object_key: str, target: Path) -> None:
        """Stream an object to disk. Stops at the configured maximum size."""
        s = get_settings()
        limit = s.max_download_mb * 1024 * 1024
        response = None
        try:
            response = self._require().get_object(s.minio_bucket, object_key)
            written = 0
            with target.open("wb") as f:
                for chunk in response.stream(1024 * 1024):
                    written += len(chunk)
                    if written > limit:
                        raise StorageError(f"The file is larger than {s.max_download_mb} MB")
                    f.write(chunk)
        except _FAILURES as e:
            logger.warning("Download failed: %s", type(e).__name__)
            raise StorageError("The file could not be downloaded") from e
        finally:
            if response is not None:
                response.close()
                response.release_conn()

    def delete(self, object_keys: list[str]) -> None:
        try:
            errors = list(self._require().remove_objects(
                get_settings().minio_bucket, [DeleteObject(k) for k in object_keys]
            ))
        except _FAILURES as e:
            raise StorageError("Storage is not reachable") from e
        if errors:
            raise StorageError(f"{len(errors)} files could not be deleted")

    def health(self) -> dict[str, str]:
        try:
            exists = self._require().bucket_exists(get_settings().minio_bucket)
            return {"status": "ok" if exists else "degraded"}
        except (StorageError, *_FAILURES):
            return {"status": "error"}


_minio_client = MinIOClient()


def get_minio() -> MinIOClient:
    return _minio_client
