import shutil
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import boto3
from botocore.client import Config

from app.core.config import get_settings


class StorageBackend:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.client = None
        self.public_client = None

        if not self.settings.local_mode:
            cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})
            self.client = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint_url,
                aws_access_key_id=self.settings.s3_access_key_id,
                aws_secret_access_key=self.settings.s3_secret_access_key,
                region_name=self.settings.s3_region,
                use_ssl=self.settings.s3_use_ssl,
                config=cfg,
            )
            self.public_client = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_public_endpoint_url,
                aws_access_key_id=self.settings.s3_access_key_id,
                aws_secret_access_key=self.settings.s3_secret_access_key,
                region_name=self.settings.s3_region,
                use_ssl=self.settings.s3_public_endpoint_url.startswith("https://"),
                config=cfg,
            )

    def _local_path(self, key: str) -> Path:
        root = Path(self.settings.local_storage_dir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        dest = (root / key.lstrip("/")).resolve()
        if root not in dest.parents and dest != root:
            raise ValueError("Invalid storage key path")
        return dest

    def ensure_bucket(self) -> None:
        if self.settings.local_mode:
            Path(self.settings.local_storage_dir).mkdir(parents=True, exist_ok=True)
            return
        existing = [b["Name"] for b in self.client.list_buckets().get("Buckets", [])]
        if self.settings.s3_bucket not in existing:
            self.client.create_bucket(Bucket=self.settings.s3_bucket)

    def upload_file(self, local_path: str | Path, key: str, content_type: Optional[str] = None) -> str:
        if self.settings.local_mode:
            dest = self._local_path(key)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(local_path), str(dest))
            return key
        extra = {"ContentType": content_type} if content_type else None
        self.client.upload_file(str(local_path), self.settings.s3_bucket, key, ExtraArgs=extra)
        return key

    def download_file(self, key: str, local_path: str | Path) -> Path:
        dest = Path(local_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if self.settings.local_mode:
            src = self._local_path(key)
            shutil.copy2(str(src), str(dest))
            return dest
        self.client.download_file(self.settings.s3_bucket, key, str(dest))
        return dest

    def generate_presigned_get(self, key: str, expires_in: int = 3600, filename: Optional[str] = None) -> str:
        if self.settings.local_mode:
            base = f"{self.settings.next_public_api_url}/api/local-storage/{quote(key.lstrip('/'))}"
            return f"{base}?filename={quote(filename)}" if filename else base
        params: dict[str, str] = {"Bucket": self.settings.s3_bucket, "Key": key}
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        return self.public_client.generate_presigned_url("get_object", Params=params, ExpiresIn=expires_in)

    def generate_presigned_put(self, key: str, content_type: str = "video/mp4", expires_in: int = 3600) -> str:
        if self.settings.local_mode:
            return f"{self.settings.next_public_api_url}/api/local-storage/{quote(key.lstrip('/'))}"
        return self.public_client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.settings.s3_bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=expires_in,
        )

    def head_object(self, key: str) -> dict:
        if self.settings.local_mode:
            p = self._local_path(key)
            if not p.exists():
                raise FileNotFoundError(key)
            return {"ContentLength": p.stat().st_size}
        return self.client.head_object(Bucket=self.settings.s3_bucket, Key=key)

    def delete_object(self, key: str) -> None:
        if self.settings.local_mode:
            p = self._local_path(key)
            if p.exists():
                p.unlink()
            return
        self.client.delete_object(Bucket=self.settings.s3_bucket, Key=key)


storage = StorageBackend()
