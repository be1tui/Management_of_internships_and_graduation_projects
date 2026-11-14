"""Create private bucket idempotently; never delete existing objects."""

from minio import Minio
from minio.error import S3Error

from app.core.config import get_settings

settings = get_settings()
client = Minio(
    settings.storage_endpoint,
    access_key=settings.storage_access_key.get_secret_value(),
    secret_key=settings.storage_secret_key.get_secret_value(),
    secure=settings.storage_secure,
)
try:
    if not client.bucket_exists(settings.storage_bucket):
        client.make_bucket(settings.storage_bucket)
except S3Error as exc:
    if exc.code not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
        raise
# A bucket with an anonymous policy is unsafe; fail instead of changing existing permissions.
try:
    policy = client.get_bucket_policy(settings.storage_bucket)
except S3Error as exc:
    if exc.code != "NoSuchBucketPolicy":
        raise
else:
    raise RuntimeError("Bucket đã có policy; cần kiểm duyệt private trước khi API chạy")
print("Private bucket ready; no sample objects created")
