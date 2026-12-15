import hashlib
import ipaddress
import re
import socket
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "169.254.169.254",
}

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
ALLOWED_VIDEO_MIME_PREFIXES = ("video/", "application/octet-stream")


class UnsafeURLError(ValueError):
    """Raised when a URL fails sanitization or SSRF checks."""


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: str, email: str, plan: str, expires_minutes: int = 60 * 24 * 7) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "plan": plan,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.internal_jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.internal_jwt_secret, algorithms=[settings.jwt_algorithm])


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_external_media_url(raw_url: str) -> str:
    """Validate scheme, host, and resolved IP addresses to prevent SSRF attacks."""
    settings = get_settings()
    url = raw_url.strip()
    if not url or len(url) > 2048:
        raise UnsafeURLError("URL must be between 1 and 2048 characters.")

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURLError("Only http:// and https:// URLs are supported.")

    if not parsed.hostname:
        raise UnsafeURLError("URL is missing a valid hostname.")

    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs containing embedded credentials are not allowed.")

    hostname = parsed.hostname.lower().rstrip(".")
    if not settings.allow_private_media_urls:
        if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
            raise UnsafeURLError("Local or internal network URLs are blocked.")

        try:
            # If hostname is a literal IP, inspect immediately
            ipaddress.ip_address(hostname)
            if _is_disallowed_ip(hostname):
                raise UnsafeURLError("Private or reserved IP addresses are not allowed.")
        except ValueError:
            # Domain name: resolve DNS and check every returned address
            try:
                infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
            except socket.gaierror as exc:
                raise UnsafeURLError(f"Could not resolve hostname: {hostname}") from exc

            if not infos:
                raise UnsafeURLError(f"Hostname resolved to no addresses: {hostname}")

            for info in infos:
                resolved_ip = info[4][0]
                if _is_disallowed_ip(resolved_ip):
                    raise UnsafeURLError("Target hostname resolves to a private or reserved IP address.")

    return url


def normalize_url_for_cache(raw_url: str) -> tuple[str, str]:
    """Normalize tracking query params while preserving video IDs, returning (normalized_url, sha256)."""
    parsed = urlparse(raw_url.strip())
    host = (parsed.hostname or "").lower()

    # Canonicalize youtu.be/<id> -> youtube.com/watch?v=<id>
    if host == "youtu.be":
        vid = parsed.path.strip("/").split("/")[0]
        normalized = f"https://www.youtube.com/watch?v={vid}"
    else:
        tracking_prefixes = ("utm_", "fbclid", "gclid", "si", "feature", "pp", "ab_channel")
        filtered_qs = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if not any(k.lower().startswith(p) for p in tracking_prefixes)
        ]
        filtered_qs.sort()
        normalized = urlunparse(
            (
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                re.sub(r"/+$", "", parsed.path) or "/",
                "",
                urlencode(filtered_qs),
                "",
            )
        )

    url_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return normalized, url_hash
