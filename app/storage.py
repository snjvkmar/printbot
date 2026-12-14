"""Where generated PDFs live between rendering and delivery."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Protocol

_ID = re.compile(r"^[0-9a-f]{32}$")


def _check(request_id: str) -> str:
    if not _ID.match(request_id):
        raise ValueError("invalid request id")
    return request_id


class Storage(Protocol):
    def save(self, request_id: str, data: bytes) -> None: ...

    def load(self, request_id: str) -> bytes: ...

    def delete(self, request_id: str) -> None: ...


class LocalStorage:
    def __init__(self, directory: str | Path):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)

    def save(self, request_id: str, data: bytes) -> None:
        (self.dir / f"{_check(request_id)}.pdf").write_bytes(data)

    def load(self, request_id: str) -> bytes:
        return (self.dir / f"{_check(request_id)}.pdf").read_bytes()

    def delete(self, request_id: str) -> None:
        (self.dir / f"{_check(request_id)}.pdf").unlink(missing_ok=True)


class S3Storage:
    """S3-compatible storage (AWS, R2, Hetzner...). boto3 is imported lazily."""

    def __init__(self, bucket: str, endpoint_url: str | None = None):
        import boto3

        self.bucket = bucket
        self.client = boto3.client("s3", endpoint_url=endpoint_url, region_name=os.environ.get("S3_REGION") or None)

    def save(self, request_id: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=f"{_check(request_id)}.pdf", Body=data, ContentType="application/pdf")

    def load(self, request_id: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=f"{_check(request_id)}.pdf")["Body"].read()

    def delete(self, request_id: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=f"{_check(request_id)}.pdf")


def get_storage() -> Storage:
    if os.environ.get("STORAGE_BACKEND", "local") == "s3":
        return S3Storage(os.environ["S3_BUCKET"], os.environ.get("S3_ENDPOINT_URL"))
    return LocalStorage(os.environ.get("STORAGE_DIR", "out/pdfs"))
