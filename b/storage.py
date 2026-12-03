import os
from functools import lru_cache

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv

load_dotenv(".env.local", override=False)
load_dotenv(".env", override=False)


class ObjectStorageError(RuntimeError):
    pass


def _storage_settings() -> tuple[str, str, str, str, str]:
    names = {
        "endpoint": "OBJECT_STORAGE_ENDPOINT_URL",
        "access key": "OBJECT_STORAGE_ACCESS_KEY_ID",
        "secret key": "OBJECT_STORAGE_SECRET_ACCESS_KEY",
        "region": "OBJECT_STORAGE_REGION",
        "bucket": "OBJECT_STORAGE_BUCKET",
    }
    values = {label: os.getenv(name) for label, name in names.items()}
    missing = [label for label, value in values.items() if not value]
    if missing:
        raise ObjectStorageError(
            "Object storage is not configured; missing " + ", ".join(missing) + "."
        )

    return (
        values["endpoint"] or "",
        values["access key"] or "",
        values["secret key"] or "",
        values["region"] or "",
        values["bucket"] or "",
    )


@lru_cache(maxsize=1)
def _client():
    endpoint, access_key, secret_key, region, _ = _storage_settings()
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
    )


def store_invoice_file(file_hash: str, suffix: str, data: bytes, mime_type: str) -> str:
    _, _, _, _, bucket = _storage_settings()
    key = f"invoices/{file_hash}{suffix}"
    try:
        _client().put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=mime_type,
        )
    except ClientError as error:
        response = error.response
        code = response.get("Error", {}).get("Code", "unknown")
        status = response.get("ResponseMetadata", {}).get(
            "HTTPStatusCode", "unknown"
        )
        raise ObjectStorageError(
            f"Object storage rejected the upload ({code}, HTTP {status})."
        ) from error
    except BotoCoreError as error:
        raise ObjectStorageError(
            f"Object storage request failed ({type(error).__name__})."
        ) from error
    return f"s3://{bucket}/{key}"
