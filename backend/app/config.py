from typing import List, Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://postgres:postgres@localhost:5432/teleop"

    jwt_secret: str = "change-me-in-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    # S3-compatible object storage. Works unmodified with AWS S3, Cloudflare R2,
    # MinIO (local/self-hosted), or Aliyun OSS in S3-compatibility mode -- just
    # swap the endpoint/keys via env vars, no code changes needed.
    s3_endpoint_url: Optional[str] = "http://localhost:9000"
    s3_public_endpoint_url: Optional[str] = None  # if presigned URLs need a different host for browser/robot access
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "teleop-episodes"
    s3_region: str = "us-east-1"

    cors_origins: List[str] = ["http://localhost:3000"]

    class Config:
        env_file = ".env"


settings = Settings()
