from __future__ import annotations
import os
import httpx

from ._exceptions import (
    AuthError,
    PolicyViolationError,
    RateLimitError,
    BudgetExceededError,
    ProviderError,
    APIError,
)

BASE_URL_VARIABLE = "OPENPROXY_BASE_URL"
DEFAULT_TIMEOUT = 60.0
MAX_RETRIES = 3


def _gateway_address(base_url: str | None) -> str:
    """There is no hosted gateway, so there is no default address: fail here rather than on the first request."""
    address = base_url or os.environ.get(BASE_URL_VARIABLE)
    if not address:
        raise ValueError(
            f"No gateway address. OpenProxyAI runs in your own environment: pass base_url or set {BASE_URL_VARIABLE}."
        )
    return address.rstrip("/")


def _raise_for_status(response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    try:
        body = response.json()
    except Exception:
        body = {"detail": response.text}

    error = body.get("error", "")
    detail_raw = body.get("detail", str(response.status_code))
    if isinstance(detail_raw, dict):
        detail = str(
            detail_raw.get("detail")
            or detail_raw.get("message")
            or detail_raw
        )
    else:
        detail = str(detail_raw)

    if response.status_code == 401:
        raise AuthError(detail, status_code=401, response=body)
    # 446 is a policy block. Older gateways answered 403 with error=policy_violation, so accept that too.
    if response.status_code == 446 or (response.status_code == 403 and error == "policy_violation"):
        raise PolicyViolationError(
            detail,
            reason_code=body.get("reason_code"),
            explanation=body.get("explanation"),
            triggered_rules=body.get("triggered_rules", []),
            status_code=response.status_code,
            response=body,
        )
    if response.status_code == 403:
        raise AuthError(detail, status_code=403, response=body)
    if response.status_code == 429:
        limit_type = body.get("limit_type", "")
        retry_after = body.get("retry_after")
        if "budget" in limit_type:
            raise BudgetExceededError(detail, limit_type=limit_type, retry_after=retry_after, response=body)
        raise RateLimitError(detail, limit_type=limit_type, retry_after=retry_after, response=body)
    if response.status_code in (502, 504):
        provider = response.headers.get("x-openproxyai-provider")
        raise ProviderError(detail, provider=provider, status_code=response.status_code, response=body)
    raise APIError(detail, status_code=response.status_code, response=body)


def _should_retry(exc: Exception, attempt: int) -> bool:
    if attempt >= MAX_RETRIES:
        return False
    if isinstance(exc, (RateLimitError, ProviderError)):
        return True
    if isinstance(exc, httpx.TransportError):
        return True
    return False


def _backoff(attempt: int) -> float:
    return min(2 ** attempt * 0.5, 8.0)
