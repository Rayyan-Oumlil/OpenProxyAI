"""Stripe billing routes: checkout, portal, and webhook receiver."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import time

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import CurrentUser, get_db, get_redis, get_real_ip
from app.models.organization import Organization
from app.services.billing_service import billing_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/billing", tags=["Billing"])


class CheckoutRequest(BaseModel):
    plan: str


class CheckoutResponse(BaseModel):
    checkout_url: str


class PortalResponse(BaseModel):
    portal_url: str


@asynccontextmanager
async def _stripe_errors() -> AsyncIterator[None]:
    try:
        yield
    except stripe.StripeError as error:
        logger.error("Stripe request failed: %s", error)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Stripe could not complete the request. Try again later."
        ) from error


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    payload: CheckoutRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> CheckoutResponse:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    org = await db.get(Organization, current_user.org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    async with _stripe_errors():
        checkout_url = await billing_service.create_checkout_session(org, payload.plan, db)
    await db.commit()
    return CheckoutResponse(checkout_url=checkout_url)


@router.post("/portal", response_model=PortalResponse)
async def create_portal(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> PortalResponse:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    org = await db.get(Organization, current_user.org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    async with _stripe_errors():
        portal_url = await billing_service.create_portal_session(org, db)
    await db.commit()
    return PortalResponse(portal_url=portal_url)


async def _check_webhook_rate_limit(redis: Redis, ip: str) -> None:
    """H02: Rate limit Stripe webhook by IP to prevent resource exhaustion."""
    rpm = settings.STRIPE_WEBHOOK_RATE_LIMIT_RPM
    minute_bucket = int(time.time()) // 60
    key = f"stripe_webhook_rl:{ip}:{minute_bucket}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 120)  # 2 min TTL
    if count > rpm:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Webhook rate limit exceeded",
        )


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> dict[str, bool]:
    ip = get_real_ip(request)
    await _check_webhook_rate_limit(redis, ip)
    payload = await request.body()
    signature = request.headers.get("Stripe-Signature", "")
    await billing_service.handle_webhook(payload=payload, sig_header=signature, db=db)
    return {"received": True}
