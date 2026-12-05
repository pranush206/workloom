import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import Settings
from app.services.storage.base import StorageBackend, StorageError


class S3Storage(StorageBackend):
    def __init__(self, settings: Settings) -> None:
        if not settings.s3_configured:
            raise StorageError("S3 storage is not configured.")
        self.bucket = settings.s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
        )
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except (ClientError, BotoCoreError):
            self.client.create_bucket(Bucket=self.bucket)

    def save(self, key: str, data: bytes) -> None:
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"Failed to write {key!r} to S3: {exc}") from exc

    def read(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            return response["Body"].read()
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"Failed to read {key!r} from S3: {exc}") from exc

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"Failed to delete {key!r} from S3: {exc}") from exc
