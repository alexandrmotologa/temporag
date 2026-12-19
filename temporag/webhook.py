"""Anti-SSRF outbound webhook delivery with HMAC-SHA256 signing."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import socket
import time
from typing import Any
from urllib.parse import urlparse

import httpx

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "metadata.google.internal",
        "metadata.goog",
        "169.254.169.254",
    }
)


class WebhookValidationError(ValueError):
    """Raised when an outbound webhook URL fails anti-SSRF validation."""


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_webhook_url(url: str) -> str:
    """Validate that webhook target is public HTTPS with no embedded credentials or private IPs."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise WebhookValidationError("Webhook URL must use HTTPS.")
    if not parsed.hostname:
        raise WebhookValidationError("Webhook URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise WebhookValidationError("Webhook URL must not include embedded credentials.")

    host = parsed.hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        raise WebhookValidationError("Webhook host is blocked by anti-SSRF policy.")

    try:
        ip_literal = ipaddress.ip_address(host)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_forbidden_ip(ip_literal):
            raise WebhookValidationError("Webhook target IP is blocked by anti-SSRF policy.")
        return cleaned

    try:
        addr_info = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise WebhookValidationError(f"Webhook hostname resolution failed: {exc}") from exc

    if not addr_info:
        raise WebhookValidationError("Webhook hostname resolved to no addresses.")

    for info in addr_info:
        ip_str = info[4][0]
        try:
            resolved_ip = ipaddress.ip_address(ip_str)
        except ValueError:
            raise WebhookValidationError("Webhook hostname resolved to an invalid IP.") from None
        if _is_forbidden_ip(resolved_ip):
            raise WebhookValidationError("Webhook hostname resolves to a restricted IP range.")

    return cleaned


def compute_signature(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(
        secret.encode("utf-8"),
        f"{timestamp}.".encode() + body,
        hashlib.sha256,
    )
    return f"sha256={mac.hexdigest()}"


def send_cutover_webhook(
    url: str,
    secret: str,
    payload: dict[str, Any],
    timeout_sec: float = 4.0,
) -> dict[str, Any]:
    """Send a signed policy cutover notification if a public HTTPS webhook is configured."""
    if not url.strip():
        return {"sent": False, "reason": "not_configured"}

    validated_url = validate_webhook_url(url)
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-Temporag-Timestamp": timestamp,
    }
    if secret:
        headers["X-Temporag-Signature"] = compute_signature(secret, timestamp, body)

    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=False) as client:
            resp = client.post(validated_url, content=body, headers=headers)
        return {
            "sent": 200 <= resp.status_code < 300,
            "status_code": resp.status_code,
        }
    except httpx.HTTPError as exc:
        return {"sent": False, "reason": f"delivery_error: {type(exc).__name__}"}
