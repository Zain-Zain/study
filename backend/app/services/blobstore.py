"""Lecture folders mirrored to R2. Local disk is a cache; everything is a no-op without r2_bucket."""

import os
import shutil
import threading
import uuid
from collections import defaultdict
from pathlib import Path

import boto3
from botocore.config import Config

from app.core.config import Settings

_client = None  # tests inject a fake with set_client
# one lock per directory so parallel requests wait for a single pull (keys are few, so never pruned)
_pull_locks: dict[Path, threading.Lock] = defaultdict(threading.Lock)


def set_client(client) -> None:
    global _client
    _client = client


def _s3(settings: Settings):
    global _client
    if _client is None:
        _client = boto3.client(
            "s3",
            endpoint_url=settings.r2_endpoint,
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=(
                settings.r2_secret_access_key.get_secret_value()
                if settings.r2_secret_access_key
                else None
            ),
            region_name="auto",
            # boto3 >= 1.36 adds CRC32 checksums to every upload by default; R2 may reject them
            config=Config(
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )
    return _client


def _prefix(settings: Settings, directory: Path) -> str:
    return directory.relative_to(settings.uploads_dir).as_posix() + "/"


def _keys(client, bucket: str, prefix: str) -> list[str]:
    keys: list[str] = []
    token = None
    while True:
        kwargs = {"Bucket": bucket, "Prefix": prefix}
        if token:
            kwargs["ContinuationToken"] = token
        page = client.list_objects_v2(**kwargs)
        keys += [o["Key"] for o in page.get("Contents", [])]
        token = page.get("NextContinuationToken")
        if not token:
            return keys


def push_dir(settings: Settings, directory: Path) -> None:
    if not settings.r2_bucket:
        return
    client, prefix = _s3(settings), _prefix(settings, directory)
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            key = prefix + path.relative_to(directory).as_posix()
            client.upload_file(str(path), settings.r2_bucket, key)


def pull_dir(settings: Settings, directory: Path) -> None:
    if not settings.r2_bucket:
        return
    with _pull_locks[directory]:
        if directory.is_dir() and any(directory.iterdir()):
            return
        client, prefix = _s3(settings), _prefix(settings, directory)
        keys = _keys(client, settings.r2_bucket, prefix)
        if not keys:
            return
        # fill a sibling dir and rename it in, so nobody sees a half-filled folder
        tmp = directory.with_name(f"{directory.name}.pulling-{uuid.uuid4().hex}")
        try:
            for key in keys:
                target = tmp / key[len(prefix):]
                target.parent.mkdir(parents=True, exist_ok=True)
                client.download_file(settings.r2_bucket, key, str(target))
            os.replace(tmp, directory)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def delete_dir(settings: Settings, directory: Path) -> None:
    if not settings.r2_bucket:
        return
    client = _s3(settings)
    keys = _keys(client, settings.r2_bucket, _prefix(settings, directory))
    for i in range(0, len(keys), 1000):
        client.delete_objects(
            Bucket=settings.r2_bucket,
            Delete={"Objects": [{"Key": k} for k in keys[i : i + 1000]]},
        )
