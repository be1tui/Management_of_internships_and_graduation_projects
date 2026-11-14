import io

from minio import Minio
from urllib3 import PoolManager
from urllib3.util import Timeout

from app.core.config import get_settings


def client():
    settings = get_settings()
    return Minio(
        settings.storage_endpoint,
        access_key=settings.storage_access_key.get_secret_value(),
        secret_key=settings.storage_secret_key.get_secret_value(),
        secure=settings.storage_secure,
        http_client=PoolManager(timeout=Timeout(connect=3, read=20), retries=0),
    )


def put(key, content, mime):
    client().put_object(
        get_settings().storage_bucket, key, io.BytesIO(content), len(content), content_type=mime
    )


def get(key):
    response = client().get_object(get_settings().storage_bucket, key)
    try:
        return response.read(30 * 1024 * 1024 + 1)
    finally:
        response.close()
        response.release_conn()


def remove(key):
    client().remove_object(get_settings().storage_bucket, key)
