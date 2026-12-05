from functools import lru_cache

from app.config import get_settings
from app.services.storage.base import StorageBackend
from app.services.storage.local import LocalFilesystemStorage


@lru_cache
def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.s3_configured:
        from app.services.storage.s3 import S3Storage

        return S3Storage(settings)
    return LocalFilesystemStorage(settings.local_storage_path)
