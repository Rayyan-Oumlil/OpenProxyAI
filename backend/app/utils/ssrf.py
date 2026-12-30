"""Outbound URL guard: HTTPS only, no private, loopback, link-local or CGN destinations.

Shared by webhook delivery and the MCP gateway (both call URLs that org admins configure). Only the MCP
gateway can be opened to internal servers, by the operator (ALLOW_INTERNAL_MCP_SERVERS).
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

_EXTRA_BLOCKED_NETWORKS = [
    ipaddress.ip_network("100.64.0.0/10"),  # Carrier-Grade NAT (RFC 6598)
]


_NEVER_ALLOWED_NETWORKS = [
    ipaddress.ip_network("169.254.0.0/16"),  # link-local, incl. the cloud metadata address
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fd00:ec2::/32"),  # AWS IPv6 metadata
    ipaddress.ip_network("fd20:ce::254/128"),  # GCP IPv6 metadata
    ipaddress.ip_network("100.100.100.200/32"),  # Alibaba Cloud metadata
    ipaddress.ip_network("192.0.0.192/32"),  # Oracle Cloud metadata
    ipaddress.ip_network("168.63.129.16/32"),  # Azure platform endpoint: a public-looking address inside every VM
]

_NAT64_NETWORK = ipaddress.ip_network("64:ff9b::/96")  # RFC 6052: the last 32 bits are the IPv4 destination


def _parse_ip(ip_str: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """An address, with an IPv4-mapped IPv6 address (``::ffff:10.0.0.5``) judged as the IPv4 address inside it."""
    try:
        ip = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def never_allowed_ip(ip_str: str) -> bool:
    """Addresses nothing may reach, not even a private endpoint the operator enabled: cloud metadata and its kin."""
    ip = _parse_ip(ip_str)
    if ip is None:
        return True
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = ipaddress.IPv4Address(ip.packed[-4:]) if ip in _NAT64_NETWORK else ip.sixtofour
        if embedded is not None and never_allowed_ip(str(embedded)):
            return True
    return ip.is_unspecified or ip.is_multicast or ip.is_link_local or any(ip in net for net in _NEVER_ALLOWED_NETWORKS)


def ip_allowed(ip_str: str, *, internal: bool) -> bool:
    """May the gateway connect to this address? Public ones always; private ones only for an internal endpoint."""
    if never_allowed_ip(ip_str):
        return False
    return internal or not is_private_or_local_ip(ip_str)


def is_private_or_local_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if ip.is_private or ip.is_loopback or ip.is_link_local:
        return True
    return any(ip in net for net in _EXTRA_BLOCKED_NETWORKS)


def resolve_safe_url(url: str, *, internal: bool = False) -> tuple[bool, str | None]:
    """Resolve the hostname and reject private/local/CGN IPs.

    ``internal`` (operator-enabled only) also accepts plain http and private addresses, never the
    ``never_allowed_ip`` ones.

    Returns (is_safe, first_resolved_ip_str). The resolved IP is used only for validation;
    the request itself goes to the original URL so TLS hostname verification works normally.
    """
    try:
        parsed = urlparse(url)
    except ValueError:
        return False, None
    schemes = ("http", "https") if internal else ("https",)
    if parsed.scheme.lower() not in schemes or not parsed.hostname:
        return False, None
    try:
        port = parsed.port or (80 if parsed.scheme.lower() == "http" else 443)  # raises ValueError for out-of-range or non-numeric ports
        addr_infos = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError, ValueError):  # gaierror is an OSError; IDNA failures are UnicodeError
        return False, None
    if not addr_infos:
        return False, None
    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr or not (ip_allowed(sockaddr[0], internal=True) if internal else not is_private_or_local_ip(sockaddr[0])):
            return False, None
    return True, addr_infos[0][4][0]


def is_safe_https_url(url: str) -> bool:
    return resolve_safe_url(url)[0]


async def resolve_public_ip(url: str) -> str | None:
    """Validate ``url`` and return the public IP to connect to, or None if it is unsafe.

    Resolution runs in a worker thread (getaddrinfo blocks). Callers must connect to the returned
    address instead of resolving the hostname again, which closes the DNS-rebinding window.
    """
    safe, ip = await asyncio.to_thread(resolve_safe_url, url)
    return ip if safe else None


async def resolve_internal_ip(url: str) -> str | None:
    """``resolve_public_ip`` for a gateway whose operator allows internal servers. Same pinning duty."""
    safe, ip = await asyncio.to_thread(resolve_safe_url, url, internal=True)
    return ip if safe else None
