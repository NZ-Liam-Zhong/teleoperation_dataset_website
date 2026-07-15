import boto3
from botocore.client import Config as BotoConfig

from app.config import settings


class Storage:
    """Thin wrapper around an S3-compatible object store.

    Swapping providers (MinIO for local dev -> AWS S3 / R2 / Aliyun OSS in
    prod) is a matter of changing env vars, not code.
    """

    def __init__(self) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=BotoConfig(signature_version="s3v4"),
        )
        # Some providers need a different externally-reachable endpoint baked
        # into presigned URLs than the one the backend uses internally
        # (e.g. MinIO reachable at `minio:9000` inside docker-compose but
        # `localhost:9000` from a robot/browser on the host).
        self._public_client = self._client
        if settings.s3_public_endpoint_url:
            self._public_client = boto3.client(
                "s3",
                endpoint_url=settings.s3_public_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
                config=BotoConfig(signature_version="s3v4"),
            )

    def ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=settings.s3_bucket)
        except Exception:
            self._client.create_bucket(Bucket=settings.s3_bucket)

    @staticmethod
    def build_key(org_id: str, robot_id: str, episode_id: str, filename: str) -> str:
        return f"orgs/{org_id}/robots/{robot_id}/episodes/{episode_id}/{filename}"

    def presigned_put(self, key: str, content_type: str, expires: int = 3600) -> str:
        return self._public_client.generate_presigned_url(
            "put_object",
            Params={"Bucket": settings.s3_bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=expires,
        )

    def presigned_get(self, key: str, expires: int = 3600) -> str:
        return self._public_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": key},
            ExpiresIn=expires,
        )

    def get_object_bytes(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=settings.s3_bucket, Key=key)
        return resp["Body"].read()


storage = Storage()
