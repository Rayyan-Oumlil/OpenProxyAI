"""LLM provider key management — CRUD for org-scoped provider API keys."""

import time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import CurrentUser, get_db, get_redis
from app.models.llm_provider_key import LLMProviderKey
from app.schemas.provider_key import ProviderKeyCreateRequest, ProviderKeyResponse, ProviderKeyUpdateRequest
from app.services.admin_audit_service import get_ip, log_admin_action, serialize_provider_key
from app.services.adaptive_sampling_service import get_error_rate, get_latency_p99
from app.services.circuit_breaker_service import get_open_until, is_enabled as circuit_breaker_enabled
from app.services import vault_client as vault
from app.services.crypto_service import decrypt, encrypt
from app.models.request_log import RequestLog
from app.services.usage_stats import Usage, usage_by
from app.services import aws_secrets as aws
from app.services.key_secrets import display_label, is_external
from app.services.provider_key_service import rotate_key as rotate_key_service
from app.utils.provider_endpoint import validate_api_base

router = APIRouter(prefix="/api/v1/provider-keys", tags=["Provider Keys"])

_ADMIN_ONLY = "Only admins can manage provider keys"


def _stored_secret_or_placeholder(key: LLMProviderKey) -> str:
	"""What the list masks. A Vault key is never read just to be listed: its place in Vault is shown instead, and its value is not fetched."""
	if is_external(key):
		return ""
	try:
		return decrypt(key.api_key_encrypted or "")
	except ValueError:
		return "????????"  # decryption failed: show a placeholder


def _mask_key(raw_key: str) -> str:
	"""Return the first 8 characters followed by '…' to indicate truncation."""
	return raw_key[:8] + "…"


def _to_response(
	key: LLMProviderKey,
	raw_key: str,
	*,
	circuit_open_until: float | None = None,
	latency_p99_ms: float | None = None,
	error_rate: float | None = None,
	effective_weight: int | None = None,
) -> ProviderKeyResponse:
	return ProviderKeyResponse(
		id=key.id,
		provider=key.provider,
		key_alias=key.key_alias,
		secret_source=getattr(key, "secret_source", "local"),
		vault_path=getattr(key, "vault_path", None),
		key_prefix=display_label(key) if is_external(key) else _mask_key(raw_key),
		weight=key.weight,
		is_active=key.is_active,
		region=key.region,
		api_base=key.api_base,
		max_data_class=key.max_data_class,
		is_internal=key.is_internal,
		created_at=key.created_at,
		circuit_open_until=circuit_open_until,
		latency_p99_ms=latency_p99_ms,
		error_rate=error_rate,
		effective_weight=effective_weight,
		health_status=getattr(key, "health_status", None) or "unknown",
		consecutive_failures=getattr(key, "consecutive_failures", None) or 0,
		last_health_check_at=getattr(key, "last_health_check_at", None),
	)


async def _check_api_base(api_base: str | None, is_internal: bool, provider: str) -> None:
	if api_base is None:
		return
	error = await validate_api_base(api_base, is_internal=is_internal, provider=provider)
	if error:
		raise HTTPException(
			status_code=422,
			detail={"error": "invalid_api_base", "detail": error},
		)


def _compute_effective_weight(
	base_weight: int,
	p99: float | None,
	error_rate: float | None,
) -> int:
	"""Mirror llm_service formula: health = 1/(1 + p99/10000 + err*10); effective = max(floor, health) * base."""
	if p99 is None and error_rate is None:
		return base_weight
	floor = float(getattr(settings, "ADAPTIVE_LB_WEIGHT_FLOOR", 0.1))
	lat_penalty = (p99 or 0) / 10000
	err_penalty = (error_rate or 0) * 10
	health = 1.0 / (1.0 + lat_penalty + err_penalty)
	effective = max(floor, health) * base_weight
	return max(1, int(effective))


async def _check_aws_source(org_id, name: str, field: str | None) -> None:
	"""Refuse an AWS secret outside the org's folder or unreadable now. The value read is discarded."""
	try:
		aws.validate_name(org_id, name, field)
	except ValueError as exc:
		raise HTTPException(status_code=422, detail={"error": "invalid_aws_secret", "detail": str(exc)}) from None
	if not aws.configured():
		raise HTTPException(status_code=422, detail={"error": "aws_not_configured", "detail": "AWS Secrets Manager is not enabled on this gateway."})
	try:
		await aws.aws_secrets.read(org_id, name, field)
	except aws.AwsSecretError as exc:
		raise HTTPException(status_code=422, detail={"error": "aws_unreadable", "detail": str(exc)}) from None


async def _check_vault_source(org_id, path: str, field: str | None) -> None:
	"""Refuse a Vault reference that is outside the org's folder or cannot be read now. The value read is discarded."""
	try:
		vault.validate_path(org_id, path, field)
	except ValueError as exc:
		raise HTTPException(status_code=422, detail={"error": "invalid_vault_path", "detail": str(exc)}) from None
	if not vault.configured():
		raise HTTPException(status_code=422, detail={"error": "vault_not_configured", "detail": "Vault is not configured on this gateway."})
	try:
		await vault.vault_client.read(org_id, path, field)
	except vault.VaultError as exc:
		raise HTTPException(status_code=422, detail={"error": "vault_unreadable", "detail": str(exc)}) from None


@router.get("", response_model=list[ProviderKeyResponse])
async def list_provider_keys(
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
	redis=Depends(get_redis),
) -> list[ProviderKeyResponse]:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_ADMIN_ONLY)
	rows = await db.scalars(
		select(LLMProviderKey)
		.where(LLMProviderKey.org_id == current_user.org_id)
		.order_by(LLMProviderKey.created_at)
	)
	adaptive = getattr(settings, "ADAPTIVE_LB_ENABLED", False) and redis is not None
	usage = await usage_by(db, current_user.org_id, RequestLog.provider_key_id)
	result: list[ProviderKeyResponse] = []
	for key in rows:
		raw = _stored_secret_or_placeholder(key)
		circuit_until = None
		if circuit_breaker_enabled() and redis:
			open_until = await get_open_until(redis, key.id)
			if open_until is not None and open_until > 0 and time.time() < open_until:
				circuit_until = open_until
		latency_p99_ms = None
		error_rate = None
		effective_weight = None
		if adaptive and redis:
			p99 = await get_latency_p99(redis, key.id)
			err = await get_error_rate(redis, key.id)
			if p99 is not None or err is not None:
				latency_p99_ms = p99
				error_rate = err
				effective_weight = _compute_effective_weight(key.weight, p99, err)
		result.append(
			_to_response(
				key,
				raw,
				circuit_open_until=circuit_until,
				latency_p99_ms=latency_p99_ms,
				error_rate=error_rate,
				effective_weight=effective_weight,
			).model_copy(update=usage.get(str(key.id), Usage()).model_dump(include={"requests_30d", "spend_30d", "p99_ms_30d"})),
		)
	return result


@router.post("", response_model=ProviderKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_provider_key(
	payload: ProviderKeyCreateRequest,
	request: Request,
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
) -> ProviderKeyResponse:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_ADMIN_ONLY)

	await _check_api_base(payload.api_base, payload.is_internal, payload.provider)

	if payload.vault_path is not None:
		await _check_vault_source(current_user.org_id, payload.vault_path, payload.vault_field)
	if payload.aws_secret_name is not None:
		await _check_aws_source(current_user.org_id, payload.aws_secret_name, payload.aws_secret_field)

	key = LLMProviderKey(
		org_id=current_user.org_id,
		provider=payload.provider,
		key_alias=payload.key_alias,
		secret_source="vault" if payload.vault_path is not None else "aws" if payload.aws_secret_name is not None else "local",
		api_key_encrypted=encrypt(payload.api_key) if payload.api_key is not None else None,
		vault_path=payload.vault_path or payload.aws_secret_name,
		vault_field=payload.vault_field or payload.aws_secret_field,
		weight=payload.weight,
		is_active=True,
		region=payload.region,
		api_base=payload.api_base,
		max_data_class=payload.max_data_class,
		is_internal=payload.is_internal,
	)
	db.add(key)

	await log_admin_action(
		db,
		org_id=current_user.org_id,
		actor_id=current_user.id,
		actor_email=current_user.email,
		action="provider_key.created",
		resource_type="provider_key",
		resource_id=key.key_alias,
		before=None,
		after=serialize_provider_key(key),
		ip_address=get_ip(request),
	)

	await db.commit()
	await db.refresh(key)
	return _to_response(key, payload.api_key)


@router.patch("/{key_id}", response_model=ProviderKeyResponse)
async def update_provider_key(
	key_id: UUID,
	payload: ProviderKeyUpdateRequest,
	request: Request,
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
	redis=Depends(get_redis),
) -> ProviderKeyResponse:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_ADMIN_ONLY)

	key = await db.scalar(
		select(LLMProviderKey).where(
			LLMProviderKey.id == key_id,
			LLMProviderKey.org_id == current_user.org_id,
		)
	)
	if key is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider key not found")

	before = serialize_provider_key(key)

	updates = payload.model_dump(exclude_unset=True)
	if "api_base" in updates or "is_internal" in updates:
		await _check_api_base(
			updates.get("api_base", key.api_base),
			updates.get("is_internal", key.is_internal),
			key.provider,
		)
	for field_name, field_value in updates.items():
		setattr(key, field_name, field_value)

	after = serialize_provider_key(key)

	await log_admin_action(
		db,
		org_id=current_user.org_id,
		actor_id=current_user.id,
		actor_email=current_user.email,
		action="provider_key.updated",
		resource_type="provider_key",
		resource_id=str(key_id),
		before=before,
		after=after,
		ip_address=get_ip(request),
	)

	await db.commit()
	await db.refresh(key)

	raw = _stored_secret_or_placeholder(key)
	circuit_until = None
	if circuit_breaker_enabled() and redis:
		open_until = await get_open_until(redis, key.id)
		if open_until is not None and open_until > 0 and time.time() < open_until:
			circuit_until = open_until
	latency_p99_ms = None
	error_rate = None
	effective_weight = None
	if getattr(settings, "ADAPTIVE_LB_ENABLED", False) and redis:
		p99 = await get_latency_p99(redis, key.id)
		err = await get_error_rate(redis, key.id)
		if p99 is not None or err is not None:
			latency_p99_ms = p99
			error_rate = err
			effective_weight = _compute_effective_weight(key.weight, p99, err)
	return _to_response(
		key,
		raw,
		circuit_open_until=circuit_until,
		latency_p99_ms=latency_p99_ms,
		error_rate=error_rate,
		effective_weight=effective_weight,
	)


@router.post("/{key_id}/rotate")
async def rotate_provider_key(
	key_id: UUID,
	request: Request,
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
) -> dict:
	"""Re-encrypt the stored provider key with a fresh Fernet token (zero-downtime rotation).

	The plaintext API key is unchanged — only the ciphertext is replaced.
	This satisfies CC9.2 vendor risk management (key rotation) under SOC 2.
	"""
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_ADMIN_ONLY)

	existing = await db.scalar(select(LLMProviderKey).where(LLMProviderKey.id == key_id, LLMProviderKey.org_id == current_user.org_id))
	if existing is not None and is_external(existing):
		raise HTTPException(
			status_code=status.HTTP_409_CONFLICT,
			detail={"error": "vault_backed_key", "detail": "This key is read from a secret manager, so it is rotated there. Nothing is stored here to re-encrypt."},
		)

	rotated = await rotate_key_service(
		db,
		key_id,
		current_user.org_id,
		actor_id=current_user.id,
		actor_email=current_user.email,
		ip_address=get_ip(request),
	)
	if not rotated:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider key not found")

	await db.commit()
	return {"rotated": True, "key_id": str(key_id)}


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider_key(
	key_id: UUID,
	request: Request,
	current_user: CurrentUser,
	db: AsyncSession = Depends(get_db),
) -> None:
	if current_user.role != "admin":
		raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_ADMIN_ONLY)

	key = await db.scalar(
		select(LLMProviderKey).where(
			LLMProviderKey.id == key_id,
			LLMProviderKey.org_id == current_user.org_id,
		)
	)
	if key is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider key not found")

	before = serialize_provider_key(key)

	await log_admin_action(
		db,
		org_id=current_user.org_id,
		actor_id=current_user.id,
		actor_email=current_user.email,
		action="provider_key.deleted",
		resource_type="provider_key",
		resource_id=str(key_id),
		before=before,
		after=None,
		ip_address=get_ip(request),
	)

	await db.delete(key)
	await db.commit()
