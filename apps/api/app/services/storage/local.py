from pathlib import Path

from app.services.storage.base import StorageBackend, StorageError


class LocalFilesystemStorage(StorageBackend):
    """Development-only storage backend. Documented in README as the dev default; production
    deployments should configure S3 (see S3Storage)."""

    def __init__(self, root: str = "/app/data/documents") -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents and path != self.root.resolve():
            raise StorageError("Invalid storage key.")
        return path

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise StorageError(f"No object at key {key!r}.")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()
