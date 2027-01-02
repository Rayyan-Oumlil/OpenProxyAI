"""Analytics service querying mv_daily_spend and request logs with org isolation."""

from datetime import UTC, date, datetime, timedelta
from calendar import monthrange
from decimal import Decimal
from math import ceil
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import and_, exists, func, or_, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.request_decision import RequestDecision
from app.models.request_log import RequestLog
from app.models.user import User
from app.services.model_runner import CLIENT_GONE_STATUS
from app.schemas.paging import decode_cursor, encode_cursor

from app.schemas.analytics import (
	AnalyticsResponse,
	CacheAnalyticsResponse,
	CostByModel,
	CostByTeam,
	CostByKey,
	CostByUser,
	DailyUsageTrend,
	PolicyActionStat,
	PolicyAnalyticsResponse,
	PolicyReasonStat,
	UsageOverview,
)
from app.schemas.logs import LogPage, RequestLogDetail, RequestLogItem, TraceStep
from app.schemas.reconcile import (
	ProviderRecord,
	ReconcileReport,
	ReconcileRowDelta,
	ReconcileSummary,
)


# The names the request timer uses, where they differ from the stage a decision names.
_TIMED_AS = {"routing": "route", "provider": "upstream", "budget": "rate_limit"}


def _trace_steps(stages: list[dict], decision: RequestDecision) -> list[TraceStep]:
	"""The timed steps in order, the deciding one marked with what was decided."""
	decided = _TIMED_AS.get(decision.stage, decision.stage)
	status = "passed" if decision.outcome == "passed" else decision.outcome
	steps = [
		TraceStep(stage=s["name"], status=status if s["name"] == decided else "passed", ms=max(int(s.get("ms", 0)), 0))
		for s in stages if isinstance(s, dict) and "name" in s
	]
	if status != "passed" and not any(step.stage == decided for step in steps):
		steps.append(TraceStep(stage=decided, status=status, ms=0))
	return steps


def _status(code: int) -> str:
	if code == CLIENT_GONE_STATUS:
		return "cancelled"
	return "success" if code < 400 else "error"


class AnalyticsService:
	async def get_overview(
		self,
		db: AsyncSession,
		org_id: UUID,
		period_days: int = 30,
		team_id: UUID | None = None,
		session_id: str | None = None,
	) -> AnalyticsResponse:
		since = datetime.now(UTC).date() - timedelta(days=period_days - 1)
		overview = await self._overview_stats(db, org_id, since, period_days, team_id=team_id, session_id=session_id)
		by_model = await self._cost_by_model(db, org_id, since, team_id=team_id, session_id=session_id)
		by_user = await self._cost_by_user(db, org_id, since, team_id=team_id, session_id=session_id)
		by_key = await self._cost_by_key(db, org_id, since, team_id=team_id, session_id=session_id)
		by_team = await self._cost_by_team(db, org_id, since)
		daily_trend = await self._daily_trend(db, org_id, since, team_id=team_id, session_id=session_id)
		return AnalyticsResponse(
			overview=overview,
			by_model=by_model,
			by_user=by_user,
			by_key=by_key,
			by_team=by_team,
			daily_trend=daily_trend,
			generated_at=datetime.now(UTC),
		)

	def _team_filter_sql(self, team_id: UUID | None) -> tuple[str, dict]:
		"""Return SQL fragment and params for team_id filter on request_logs."""
		if team_id is None:
			return "", {}
		return " AND request_metadata->>'team_id' = :team_id", {"team_id": str(team_id)}

	def _session_filter_sql(self, session_id: str | None) -> tuple[str, dict]:
		"""Return SQL fragment and params for session_id filter on request_logs."""
		if not session_id or not session_id.strip():
			return "", {}
		return " AND request_metadata->>'session_id' = :session_id", {"session_id": session_id.strip()}

	async def _overview_stats(
		self,
		db: AsyncSession,
		org_id: UUID,
		since: date,
		period_days: int,
		team_id: UUID | None = None,
		session_id: str | None = None,
	) -> UsageOverview:
		team_sql, team_params = self._team_filter_sql(team_id)
		session_sql, session_params = self._session_filter_sql(session_id)
		extra_sql = team_sql + session_sql
		base_params = {"org_id": str(org_id), "since": since}
		params = {**base_params, **team_params, **session_params}

		# Totals come from live request_logs, not mv_daily_spend (refreshed every 5 minutes): the success and
		# failure counts below are live, so a view-based total disagreed with them right after traffic.
		mv_row = (
			await db.execute(
				text(
					f"""
					SELECT
						COALESCE(COUNT(*), 0)::bigint AS total_requests,
						COALESCE(SUM(total_tokens), 0)::bigint AS total_tokens,
						COALESCE(SUM(cost_usd), 0) AS total_cost_usd,
						COALESCE(AVG(latency_ms), 0) AS avg_latency_ms
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  {extra_sql}
					"""
				),
				params,
			)
		).mappings().one()

		log_row = (
			await db.execute(
				text(
					f"""
					SELECT
						-- A 499 is a reply the caller stopped reading: it was sent and answered, so it is not a failure.
						COALESCE(SUM(CASE WHEN status_code < 400 OR status_code = 499 THEN 1 ELSE 0 END), 0) AS successful_requests,
						COALESCE(SUM(CASE WHEN status_code >= 400 AND status_code <> 499 THEN 1 ELSE 0 END), 0) AS failed_requests,
						COALESCE(AVG(ttft_ms), 0) AS avg_ttft_ms,
						-- A refusal is a 446 even when the org policy said allow (MCP tools), or an explicit block.
						COUNT(*) FILTER (
							WHERE status_code = 446 OR request_metadata->'policy'->>'action' = 'block'
						) AS policy_blocked_requests,
						COUNT(*) FILTER (
							WHERE status_code <> 446 AND request_metadata->'policy'->>'action' = 'log_only'
						) AS policy_flagged_requests
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  {extra_sql}
					"""
				),
				params,
			)
		).mappings().one()

		percentile_row = (
			await db.execute(
				text(
					f"""
					SELECT
						percentile_cont(0.50) WITHIN GROUP (ORDER BY latency_ms) AS p50_latency_ms,
						percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms,
						percentile_cont(0.99) WITHIN GROUP (ORDER BY latency_ms) AS p99_latency_ms
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  AND latency_ms IS NOT NULL
					  {extra_sql}
					"""
				),
				params,
			)
		).mappings().one()

		today = datetime.now(UTC).date()
		month_start = today.replace(day=1)
		days_elapsed = today.day
		days_in_month = monthrange(today.year, today.month)[1]
		month_params = {**base_params, "month_start": month_start, "today": today, **team_params, **session_params}
		month_cost_row = (
			await db.execute(
				text(
					f"""
					SELECT COALESCE(SUM(cost_usd), 0) AS month_cost_usd
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :month_start
					  AND created_at::date <= :today
					  AND archived_at IS NULL
					  {extra_sql}
					"""
				),
				month_params,
			)
		).mappings().one()
		month_cost = float(Decimal(str(month_cost_row["month_cost_usd"] or 0)))
		projected_month_end_cost_usd = (
			round((month_cost / days_elapsed) * days_in_month, 6) if days_elapsed > 0 else None
		)

		def _round_or_none(val: object) -> int | None:
			return round(float(val)) if val is not None else None

		return UsageOverview(
			period_days=period_days,
			total_requests=int(mv_row["total_requests"] or 0),
			successful_requests=int(log_row["successful_requests"] or 0),
			failed_requests=int(log_row["failed_requests"] or 0),
			policy_blocked_requests=int(log_row["policy_blocked_requests"] or 0),
			policy_flagged_requests=int(log_row["policy_flagged_requests"] or 0),
			total_tokens=int(mv_row["total_tokens"] or 0),
			total_cost_usd=float(Decimal(str(mv_row["total_cost_usd"] or 0))),
			avg_latency_ms=float(mv_row["avg_latency_ms"] or 0),
			avg_ttft_ms=float(log_row["avg_ttft_ms"] or 0),
			p50_latency_ms=_round_or_none(percentile_row["p50_latency_ms"]),
			p95_latency_ms=_round_or_none(percentile_row["p95_latency_ms"]),
			p99_latency_ms=_round_or_none(percentile_row["p99_latency_ms"]),
			projected_month_end_cost_usd=projected_month_end_cost_usd,
			forecast_basis_days=days_elapsed,
		)

	async def get_policy_summary(
		self,
		db: AsyncSession,
		org_id: UUID,
		period_days: int = 30,
	) -> PolicyAnalyticsResponse:
		since = datetime.now(UTC).date() - timedelta(days=period_days - 1)
		action_rows = (
			await db.execute(
				text(
					"""
					SELECT
						request_metadata->'policy'->>'action' AS action,
						COUNT(*) AS count
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  AND request_metadata->'policy'->>'action' IS NOT NULL
					GROUP BY request_metadata->'policy'->>'action'
					ORDER BY count DESC
					"""
				),
				{"org_id": str(org_id), "since": since},
			)
		).mappings().all()

		reason_rows = (
			await db.execute(
				text(
					"""
					SELECT
						request_metadata->'policy'->>'reason_code' AS reason_code,
						COALESCE(request_metadata->'policy'->>'action', 'unknown') AS action,
						COUNT(*) AS count
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  AND request_metadata->'policy'->>'reason_code' IS NOT NULL
					GROUP BY request_metadata->'policy'->>'reason_code', request_metadata->'policy'->>'action'
					ORDER BY count DESC
					LIMIT 20
					"""
				),
				{"org_id": str(org_id), "since": since},
			)
		).mappings().all()

		by_action = [
			PolicyActionStat(action=str(row["action"]), count=int(row["count"] or 0))
			for row in action_rows
		]
		by_reason = [
			PolicyReasonStat(
				reason_code=str(row["reason_code"]),
				action=str(row["action"]),
				count=int(row["count"] or 0),
			)
			for row in reason_rows
		]
		total_policy_events = sum(item.count for item in by_action)

		return PolicyAnalyticsResponse(
			period_days=period_days,
			total_policy_events=total_policy_events,
			by_action=by_action,
			by_reason=by_reason,
			generated_at=datetime.now(UTC),
		)

	async def _cost_by_model(
		self,
		db: AsyncSession,
		org_id: UUID,
		since: date,
		team_id: UUID | None = None,
		session_id: str | None = None,
	) -> list[CostByModel]:
		team_sql, team_params = self._team_filter_sql(team_id)
		session_sql, session_params = self._session_filter_sql(session_id)
		extra_sql = team_sql + session_sql
		params = {"org_id": str(org_id), "since": since, **team_params, **session_params}
		rows = (
			await db.execute(
				text(
					f"""
					SELECT
						model,
						provider,
						COALESCE(COUNT(*), 0) AS requests,
						COALESCE(SUM(total_tokens), 0) AS tokens,
						COALESCE(SUM(cost_usd), 0) AS cost_usd
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  {extra_sql}
					GROUP BY model, provider
					ORDER BY cost_usd DESC
					LIMIT 20
					"""
				),
				params,
			)
		).mappings().all()
		return [
			CostByModel(
				model=str(row["model"]),
				provider=str(row["provider"]),
				requests=int(row["requests"] or 0),
				tokens=int(row["tokens"] or 0),
				cost_usd=float(Decimal(str(row["cost_usd"] or 0))),
			)
			for row in rows
		]

	async def _cost_by_user(
		self,
		db: AsyncSession,
		org_id: UUID,
		since: date,
		team_id: UUID | None = None,
		session_id: str | None = None,
	) -> list[CostByUser]:
		team_sql, team_params = self._team_filter_sql(team_id)
		session_sql, session_params = self._session_filter_sql(session_id)
		extra_sql = team_sql + session_sql
		params = {"org_id": str(org_id), "since": since, **team_params, **session_params}
		rows = (
			await db.execute(
				text(
					f"""
					SELECT
						r.user_id,
						u.email,
						COALESCE(COUNT(*), 0) AS requests,
						COALESCE(SUM(r.total_tokens), 0) AS tokens,
						COALESCE(SUM(r.cost_usd), 0) AS cost_usd,
						-- Same definition of a refusal as the overview tile; failures are the other errors.
						COUNT(*) FILTER (
							WHERE r.status_code = 446 OR r.request_metadata->'policy'->>'action' = 'block'
						) AS blocked,
						COUNT(*) FILTER (
							WHERE r.status_code >= 400 AND r.status_code NOT IN (446, 499)
							  AND COALESCE(r.request_metadata->'policy'->>'action', '') <> 'block'
						) AS failed,
						MAX(r.created_at) AS last_request_at
					FROM request_logs r
					JOIN users u ON u.id = r.user_id AND u.org_id = r.org_id
					WHERE r.org_id = :org_id
					  AND r.created_at::date >= :since
					  AND r.archived_at IS NULL
					  {extra_sql}
					GROUP BY r.user_id, u.email
					ORDER BY blocked DESC, cost_usd DESC
					LIMIT 50
					"""
				),
				params,
			)
		).mappings().all()
		return [
			CostByUser(
				user_id=row["user_id"],
				email=str(row["email"] or ""),
				requests=int(row["requests"] or 0),
				tokens=int(row["tokens"] or 0),
				cost_usd=float(Decimal(str(row["cost_usd"] or 0))),
				blocked=int(row["blocked"] or 0),
				failed=int(row["failed"] or 0),
				last_request_at=row["last_request_at"],
			)
			for row in rows
		]

	async def _cost_by_key(
		self,
		db: AsyncSession,
		org_id: UUID,
		since: date,
		team_id: UUID | None = None,
		session_id: str | None = None,
	) -> list[CostByKey]:
		"""Spend per API key, most expensive first. Requests with no key (older rows) are left out."""
		team_sql, team_params = self._team_filter_sql(team_id)
		session_sql, session_params = self._session_filter_sql(session_id)
		extra_sql = team_sql + session_sql
		params = {"org_id": str(org_id), "since": since, **team_params, **session_params}
		rows = (
			await db.execute(
				text(
					f"""
					SELECT
						r.api_key_id,
						k.name,
						k.key_prefix,
						COALESCE(COUNT(*), 0) AS requests,
						COALESCE(SUM(r.total_tokens), 0) AS tokens,
						COALESCE(SUM(r.cost_usd), 0) AS cost_usd
					FROM request_logs r
					JOIN api_keys k ON k.id = r.api_key_id AND k.org_id = r.org_id
					WHERE r.org_id = :org_id
					  AND r.created_at::date >= :since
					  AND r.archived_at IS NULL
					  {extra_sql}
					GROUP BY r.api_key_id, k.name, k.key_prefix
					ORDER BY cost_usd DESC, requests DESC
					LIMIT 50
					"""
				),
				params,
			)
		).mappings().all()
		return [
			CostByKey(
				api_key_id=row["api_key_id"],
				name=row["name"],
				key_prefix=str(row["key_prefix"]),
				requests=int(row["requests"] or 0),
				tokens=int(row["tokens"] or 0),
				cost_usd=float(Decimal(str(row["cost_usd"] or 0))),
			)
			for row in rows
		]

	async def _cost_by_team(
		self,
		db: AsyncSession,
		org_id: UUID,
		since: date,
	) -> list[CostByTeam]:
		"""Aggregate cost per team from request_logs where request_metadata has team_id."""
		params = {"org_id": str(org_id), "since": since}
		rows = (
			await db.execute(
				text(
					"""
					SELECT
						t.id AS team_id,
						t.name,
						COALESCE(COUNT(r.id), 0) AS requests,
						COALESCE(SUM(r.total_tokens), 0) AS tokens,
						COALESCE(SUM(r.cost_usd), 0) AS cost_usd
					FROM request_logs r
					JOIN teams t ON t.id = (r.request_metadata->>'team_id')::uuid
						AND t.org_id = r.org_id
					WHERE r.org_id = :org_id
						AND r.created_at::date >= :since
						AND r.archived_at IS NULL
						AND r.request_metadata->>'team_id' IS NOT NULL
					GROUP BY t.id, t.name
					ORDER BY cost_usd DESC
					LIMIT 50
					"""
				),
				params,
			)
		).mappings().all()
		return [
			CostByTeam(
				team_id=row["team_id"],
				name=str(row["name"] or ""),
				requests=int(row["requests"] or 0),
				tokens=int(row["tokens"] or 0),
				cost_usd=float(Decimal(str(row["cost_usd"] or 0))),
			)
			for row in rows
		]

	async def _daily_trend(
		self,
		db: AsyncSession,
		org_id: UUID,
		since: date,
		team_id: UUID | None = None,
		session_id: str | None = None,
	) -> list[DailyUsageTrend]:
		team_sql, team_params = self._team_filter_sql(team_id)
		session_sql, session_params = self._session_filter_sql(session_id)
		extra_sql = team_sql + session_sql
		params = {"org_id": str(org_id), "since": since, **team_params, **session_params}
		rows = (
			await db.execute(
				text(
					f"""
					SELECT
						created_at::date AS date,
						COALESCE(COUNT(*), 0) AS requests,
						COALESCE(SUM(total_tokens), 0) AS tokens,
						COALESCE(SUM(cost_usd), 0) AS cost_usd,
						COALESCE(AVG(latency_ms), 0) AS avg_latency_ms
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  {extra_sql}
					GROUP BY created_at::date
					ORDER BY created_at::date ASC
					"""
				),
				params,
			)
		).mappings().all()
		return [
			DailyUsageTrend(
				date=row["date"].isoformat(),
				requests=int(row["requests"] or 0),
				tokens=int(row["tokens"] or 0),
				cost_usd=float(Decimal(str(row["cost_usd"] or 0))),
				avg_latency_ms=float(row["avg_latency_ms"] or 0),
			)
			for row in rows
		]

	async def get_request_logs(
		self,
		db: AsyncSession,
		org_id: UUID,
		page: int,
		page_size: int,
		model: str | None = None,
		status: str | None = None,
		policy_action: str | None = None,
		policy_reason: str | None = None,
		include_archived: bool = False,
		label_key: str | None = None,
		label_value: str | None = None,
		team_id: UUID | None = None,
		session_id: str | None = None,
		start_date: date | None = None,
		end_date: date | None = None,
		user_id: UUID | None = None,
		outcome: str | None = None,
		q: str | None = None,
		cursor: str | None = None,
		viewer_id: UUID | None = None,
		viewer_is_admin: bool = False,
	) -> LogPage:
		"""Return a paginated, filtered list of request logs for the given org.

		All filter values are passed through SQLAlchemy ORM bound parameters —
		no user-supplied strings are ever interpolated into the SQL text.
		"""
		offset = (page - 1) * page_size

		conditions: list[Any] = [RequestLog.org_id == org_id]
		if not include_archived:
			conditions.append(RequestLog.archived_at.is_(None))
		if team_id is not None:
			conditions.append(RequestLog.request_metadata["team_id"].as_string() == str(team_id))
		if session_id and session_id.strip():
			conditions.append(RequestLog.request_metadata["session_id"].as_string() == session_id.strip())
		if user_id is not None:
			conditions.append(RequestLog.user_id == user_id)
		if model:
			conditions.append(RequestLog.model == model)
		if status == "success":
			conditions.append(or_(RequestLog.status_code < 400, RequestLog.status_code == CLIENT_GONE_STATUS))
		elif status == "error":
			conditions.append(and_(RequestLog.status_code >= 400, RequestLog.status_code != CLIENT_GONE_STATUS))
		if policy_action:
			conditions.append(
				RequestLog.request_metadata["policy"]["action"].astext == policy_action
			)
		if policy_reason:
			conditions.append(
				RequestLog.request_metadata["policy"]["reason_code"].astext.ilike(
					f"%{policy_reason}%"
				)
			)
		if label_key is not None and label_value is not None:
			conditions.append(
				RequestLog.request_metadata["labels"][label_key].as_string() == label_value
			)
		if start_date is not None:
			conditions.append(func.date(RequestLog.created_at) >= start_date)
		if end_date is not None:
			conditions.append(func.date(RequestLog.created_at) <= end_date)

		if outcome:
			conditions.append(exists().where(
				RequestDecision.org_id == org_id, RequestDecision.request_id == RequestLog.request_id, RequestDecision.outcome == outcome,
			))
		if q:
			searched = (RequestLog.model, RequestLog.error_message, RequestLog.request_metadata["policy"]["reason_code"].astext)
			conditions.append(or_(*(column.icontains(q, autoescape=True) for column in searched)))

		where = and_(*conditions)

		total, avg_latency, p95_latency = (
			await db.execute(
				select(func.count(), func.avg(RequestLog.latency_ms), func.percentile_cont(0.95).within_group(RequestLog.latency_ms))
				.select_from(RequestLog).where(where)
			)
		).one()
		if cursor:  # takes the place of the page number
			where, offset = and_(where, tuple_(RequestLog.created_at, RequestLog.id) < decode_cursor(cursor)), 0

		rows = (
			await db.execute(
				select(
					RequestLog.id,
					RequestLog.created_at,
					RequestLog.model,
					RequestLog.provider,
					RequestLog.prompt_tokens,
					RequestLog.completion_tokens,
					RequestLog.total_tokens,
					RequestLog.cost_usd,
					RequestLog.latency_ms,
					RequestLog.ttft_ms,
					RequestLog.status_code,
					RequestLog.error_message,
					RequestLog.request_metadata,
					RequestLog.user_id,
					User.email,
				)
				.outerjoin(User, and_(User.id == RequestLog.user_id, User.org_id == RequestLog.org_id))
				.where(where)
				.order_by(RequestLog.created_at.desc(), RequestLog.id.desc())
				.limit(page_size + 1)
				.offset(offset)
			)
		).mappings().all()
		next_cursor = None
		if len(rows) > page_size:
			rows = rows[:page_size]
			next_cursor = encode_cursor(rows[-1]["created_at"], rows[-1]["id"])

		def named(row) -> bool:
			return viewer_is_admin or (viewer_id is not None and row["user_id"] == viewer_id)

		items = [
			RequestLogItem(
				id=row["id"],
				created_at=row["created_at"],
				model=str(row["model"]),
				provider=str(row["provider"]),
				status=_status(int(row["status_code"] or 0)),
				status_code=int(row["status_code"] or 0),
				prompt_tokens=int(row["prompt_tokens"] or 0),
				completion_tokens=int(row["completion_tokens"] or 0),
				total_tokens=int(row["total_tokens"] or 0),
				cost_usd=float(Decimal(str(row["cost_usd"] or 0))),
				latency_ms=row["latency_ms"],
				ttft_ms=row["ttft_ms"],
				error_message=row["error_message"],
				policy_action=(row["request_metadata"] or {}).get("policy", {}).get("action"),
				policy_reason=(row["request_metadata"] or {}).get("policy", {}).get("reason_code"),
				policy_triggered_rules=(row["request_metadata"] or {}).get("policy", {}).get("triggered_rules"),
				user_id=row["user_id"] if named(row) else None,
				user_email=row["email"] if named(row) else None,
			)
			for row in rows
		]

		total_pages = ceil(total / page_size) if total > 0 else 1
		return LogPage(
			items=items,
			total=total,
			page=page,
			page_size=page_size,
			total_pages=total_pages,
			next_cursor=next_cursor,
			avg_latency_ms=None if avg_latency is None else round(float(avg_latency)),
			p95_latency_ms=None if p95_latency is None else round(float(p95_latency)),
		)

	async def get_log_detail(
		self,
		db: AsyncSession,
		org_id: UUID,
		log_id: UUID,
	) -> RequestLogDetail | None:
		"""Return full detail for a single log entry, or None if not found / not owned by org."""
		row = (
			await db.execute(
				select(RequestLog).where(
					RequestLog.id == log_id,
					RequestLog.org_id == org_id,
				)
			)
		).scalar_one_or_none()

		if row is None:
			return None

		metadata = row.request_metadata or {}
		policy = metadata.get("policy", {})
		decision = await db.scalar(
			select(RequestDecision).where(RequestDecision.org_id == org_id, RequestDecision.request_id == row.request_id).limit(1)
		)
		return RequestLogDetail(
			outcome=decision.outcome if decision else None,
			decided_by=decision.stage if decision else None,
			reason_code=decision.reason_code if decision else None,
			steps=_trace_steps(metadata.get("stages") or [], decision) if decision else [],
			id=row.id,
			request_id=row.request_id,
			user_id=row.user_id,
			api_key_id=row.api_key_id,
			created_at=row.created_at,
			model=row.model,
			provider=row.provider,
			status=_status(int(row.status_code or 0)),
			status_code=int(row.status_code),
			prompt_tokens=int(row.prompt_tokens or 0),
			completion_tokens=int(row.completion_tokens or 0),
			total_tokens=int(row.total_tokens or 0),
			cost_usd=float(Decimal(str(row.cost_usd or 0))),
			latency_ms=row.latency_ms,
			ttft_ms=row.ttft_ms,
			error_message=row.error_message,
			policy_action=policy.get("action"),
			policy_reason=policy.get("reason_code"),
			policy_triggered_rules=policy.get("triggered_rules"),
			request_metadata=metadata,
		)

	@staticmethod
	def resolve_window(period_days: int, start_date: date | None, end_date: date | None) -> tuple[date, date]:
		if start_date is not None and end_date is not None:
			if start_date > end_date:
				raise ValueError("start_date must be before or equal to end_date")
			return start_date, end_date
		if start_date is not None:
			return start_date, start_date
		if end_date is not None:
			return end_date, end_date
		window_end = datetime.now(UTC).date()
		window_start = window_end - timedelta(days=period_days - 1)
		return window_start, window_end

	async def get_policy_events(
		self,
		db: AsyncSession,
		org_id: UUID,
		period_days: int = 30,
		start_date: date | None = None,
		end_date: date | None = None,
		action: str | None = None,
		reason_code: str | None = None,
	) -> tuple[list[dict[str, Any]], bool]:
		window_start, window_end = self.resolve_window(period_days, start_date, end_date)
		filters = [
			"org_id = :org_id",
			"created_at::date >= :window_start",
			"created_at::date <= :window_end",
			"archived_at IS NULL",
			"request_metadata->'policy'->>'action' IS NOT NULL",
		]
		params: dict[str, object] = {
			"org_id": str(org_id),
			"window_start": window_start,
			"window_end": window_end,
		}
		if action:
			filters.append("request_metadata->'policy'->>'action' = :action")
			params["action"] = action
		if reason_code:
			filters.append("request_metadata->'policy'->>'reason_code' ILIKE :reason_code")
			params["reason_code"] = f"%{reason_code}%"

		_EXPORT_HARD_LIMIT = 10_000

		where_clause = " AND ".join(filters)
		rows = (
			await db.execute(
				text(
					f"""
					SELECT
						id,
						request_id,
						created_at,
						model,
						provider,
						status_code,
						request_metadata->'policy'->>'action' AS policy_action,
						request_metadata->'policy'->>'reason_code' AS policy_reason,
						request_metadata->'policy'->'triggered_rules' AS policy_triggered_rules
					FROM request_logs
					WHERE {where_clause}
					ORDER BY created_at DESC
					LIMIT {_EXPORT_HARD_LIMIT + 1}
					"""
				),
				params,
			)
		).mappings().all()

		# Detect truncation before capping at the hard limit.
		truncated = len(rows) > _EXPORT_HARD_LIMIT
		if truncated:
			rows = rows[:_EXPORT_HARD_LIMIT]

		events: list[dict[str, Any]] = []
		for row in rows:
			rules_raw = row.get("policy_triggered_rules")
			rules = rules_raw if isinstance(rules_raw, list) else []
			events.append(
				{
					"id": str(row["id"]),
					"request_id": str(row["request_id"]),
					"created_at": row["created_at"].isoformat(),
					"model": str(row["model"]),
					"provider": str(row["provider"]),
					"status_code": int(row["status_code"] or 0),
					"policy_action": row.get("policy_action"),
					"policy_reason": row.get("policy_reason"),
					"policy_triggered_rules": rules,
				}
			)
		return events, truncated

	async def get_compliance_report_rows(
		self,
		db: AsyncSession,
		org_id: UUID,
		period_days: int = 30,
	) -> list[dict[str, Any]]:
		"""Build a flattened compliance report for CSV export.

		The output is a normalized row list so downstream CSV generation stays simple
		and stable for auditors.
		"""
		since = datetime.now(UTC).date() - timedelta(days=period_days - 1)

		policy_rows = (
			await db.execute(
				text(
					"""
					SELECT
						created_at,
						'policy_violation' AS record_type,
						COALESCE(request_metadata->'policy'->>'action', '') AS action,
						COALESCE(request_metadata->'policy'->>'reason_code', '') AS detail,
						COALESCE(model, '') AS model,
						COALESCE(provider, '') AS provider,
						COALESCE(status_code, 0) AS status_code
					FROM request_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND archived_at IS NULL
					  AND request_metadata->'policy'->>'action' IN ('block', 'log_only')
					ORDER BY created_at DESC
					LIMIT 10000
					"""
				),
				{"org_id": str(org_id), "since": since},
			)
		).mappings().all()

		user_rows = (
			await db.execute(
				text(
					"""
					SELECT
						created_at,
						'user_access' AS record_type,
						email,
						role,
						is_active,
						last_login_at
					FROM users
					WHERE org_id = :org_id
					  AND (created_at::date >= :since OR last_login_at::date >= :since)
					ORDER BY created_at DESC
					"""
				),
				{"org_id": str(org_id), "since": since},
			)
		).mappings().all()

		key_rotation_rows = (
			await db.execute(
				text(
					"""
					SELECT
						created_at,
						'provider_key_rotation' AS record_type,
						actor_email,
						resource_id,
						action
					FROM admin_audit_logs
					WHERE org_id = :org_id
					  AND created_at::date >= :since
					  AND action = 'provider_key.rotated'
					ORDER BY created_at DESC
					"""
				),
				{"org_id": str(org_id), "since": since},
			)
		).mappings().all()

		budget_rows = (
			await db.execute(
				text(
					"""
					SELECT
						now() AS created_at,
						'budget_vs_actual' AS record_type,
						COALESCE(o.budget_monthly_usd, 0) AS budget_monthly_usd,
						COALESCE(SUM(m.total_cost_usd), 0) AS actual_cost_period_usd
					FROM organizations o
					LEFT JOIN mv_daily_spend m
						ON m.org_id = o.id
						AND m.day::date >= :since
					WHERE o.id = :org_id
					GROUP BY o.budget_monthly_usd
					"""
				),
				{"org_id": str(org_id), "since": since},
			)
		).mappings().all()

		rows: list[dict[str, Any]] = []
		for row in policy_rows:
			rows.append(
				{
					"record_type": row["record_type"],
					"timestamp": row["created_at"].isoformat(),
					"subject": "",
					"action": row["action"],
					"detail": row["detail"],
					"model": row["model"],
					"provider": row["provider"],
					"status": str(row["status_code"]),
					"budget_monthly_usd": "",
					"actual_cost_period_usd": "",
				}
			)
		for row in user_rows:
			last_login = row["last_login_at"].isoformat() if row["last_login_at"] else ""
			rows.append(
				{
					"record_type": row["record_type"],
					"timestamp": row["created_at"].isoformat(),
					"subject": row["email"],
					"action": "role_assigned",
					"detail": f"role={row['role']};active={row['is_active']};last_login={last_login}",
					"model": "",
					"provider": "",
					"status": "",
					"budget_monthly_usd": "",
					"actual_cost_period_usd": "",
				}
			)
		for row in key_rotation_rows:
			rows.append(
				{
					"record_type": row["record_type"],
					"timestamp": row["created_at"].isoformat(),
					"subject": row["actor_email"],
					"action": row["action"],
					"detail": f"resource_id={row['resource_id']}",
					"model": "",
					"provider": "",
					"status": "",
					"budget_monthly_usd": "",
					"actual_cost_period_usd": "",
				}
			)
		for row in budget_rows:
			rows.append(
				{
					"record_type": row["record_type"],
					"timestamp": row["created_at"].isoformat(),
					"subject": "",
					"action": "budget_snapshot",
					"detail": f"period_days={period_days}",
					"model": "",
					"provider": "",
					"status": "",
					"budget_monthly_usd": str(row["budget_monthly_usd"] or 0),
					"actual_cost_period_usd": str(row["actual_cost_period_usd"] or 0),
				}
			)
		return rows


	async def reconcile_with_provider(
		self,
		db: AsyncSession,
		org_id: UUID,
		provider: str,
		records: list[ProviderRecord],
	) -> ReconcileReport:
		"""Compare gateway aggregates against provider export records for the same date range.

		Returns a row-level delta report plus totals. All deltas are gateway minus provider,
		so a positive delta means the gateway counted more than the provider did.
		"""
		# Build provider lookup: (date_str, model) -> stats dict
		prov: dict[tuple[str, str], dict[str, Any]] = {}
		for r in records:
			key = (r.date.isoformat(), r.model)
			if key in prov:
				existing = prov[key]
				prov[key] = {
					"requests": existing["requests"] + r.requests,
					"input_tokens": existing["input_tokens"] + r.input_tokens,
					"output_tokens": existing["output_tokens"] + r.output_tokens,
					"cost_usd": existing["cost_usd"] + r.cost_usd,
				}
			else:
				prov[key] = {
					"requests": r.requests,
					"input_tokens": r.input_tokens,
					"output_tokens": r.output_tokens,
					"cost_usd": r.cost_usd,
				}

		all_dates = [r.date for r in records]
		period_start = min(all_dates)
		period_end = max(all_dates)

		# Query gateway aggregates for this provider + date range
		gw_rows = (
			await db.execute(
				text(
					"""
					SELECT
						day::date AS date,
						model,
						COALESCE(SUM(total_requests), 0) AS requests,
						COALESCE(SUM(total_prompt_tokens), 0) AS input_tokens,
						COALESCE(SUM(total_completion_tokens), 0) AS output_tokens,
						COALESCE(SUM(total_cost_usd), 0) AS cost_usd
					FROM mv_daily_spend
					WHERE org_id = :org_id
					  AND provider = :provider
					  AND day::date >= :period_start
					  AND day::date <= :period_end
					GROUP BY day::date, model
					ORDER BY day::date, model
					"""
				),
				{
					"org_id": str(org_id),
					"provider": provider,
					"period_start": period_start,
					"period_end": period_end,
				},
			)
		).mappings().all()

		# Build gateway lookup: (date_str, model) -> stats dict
		gw: dict[tuple[str, str], dict[str, Any]] = {}
		for row in gw_rows:
			key = (row["date"].isoformat(), str(row["model"]))
			gw[key] = {
				"requests": int(row["requests"]),
				"input_tokens": int(row["input_tokens"]),
				"output_tokens": int(row["output_tokens"]),
				"cost_usd": float(Decimal(str(row["cost_usd"]))),
			}

		def _pct(gateway_val: float, provider_val: float) -> float | None:
			if provider_val == 0:
				return None
			return round((gateway_val - provider_val) / provider_val * 100, 2)

		_zero: dict[str, Any] = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
		all_keys = sorted(set(prov.keys()) | set(gw.keys()))

		delta_rows: list[ReconcileRowDelta] = []
		for date_str, model in all_keys:
			key = (date_str, model)
			g = gw.get(key, _zero)
			p = prov.get(key, _zero)
			delta_rows.append(
				ReconcileRowDelta(
					date=date_str,
					model=model,
					gateway_requests=g["requests"],
					provider_requests=p["requests"],
					delta_requests=g["requests"] - p["requests"],
					pct_delta_requests=_pct(g["requests"], p["requests"]),
					gateway_input_tokens=g["input_tokens"],
					provider_input_tokens=p["input_tokens"],
					delta_input_tokens=g["input_tokens"] - p["input_tokens"],
					pct_delta_input_tokens=_pct(g["input_tokens"], p["input_tokens"]),
					gateway_output_tokens=g["output_tokens"],
					provider_output_tokens=p["output_tokens"],
					delta_output_tokens=g["output_tokens"] - p["output_tokens"],
					pct_delta_output_tokens=_pct(g["output_tokens"], p["output_tokens"]),
					gateway_cost_usd=g["cost_usd"],
					provider_cost_usd=p["cost_usd"],
					delta_cost_usd=round(g["cost_usd"] - p["cost_usd"], 6),
					pct_delta_cost_usd=_pct(g["cost_usd"], p["cost_usd"]),
				)
			)

		total_gw_req = sum(r.gateway_requests for r in delta_rows)
		total_pr_req = sum(r.provider_requests for r in delta_rows)
		total_gw_in = sum(r.gateway_input_tokens for r in delta_rows)
		total_pr_in = sum(r.provider_input_tokens for r in delta_rows)
		total_gw_out = sum(r.gateway_output_tokens for r in delta_rows)
		total_pr_out = sum(r.provider_output_tokens for r in delta_rows)
		total_gw_cost = sum(r.gateway_cost_usd for r in delta_rows)
		total_pr_cost = sum(r.provider_cost_usd for r in delta_rows)

		mismatch_count = sum(
			1
			for r in delta_rows
			if r.delta_requests != 0 or r.delta_input_tokens != 0 or r.delta_output_tokens != 0
		)

		return ReconcileReport(
			provider=provider,
			period_start=period_start.isoformat(),
			period_end=period_end.isoformat(),
			total_rows=len(delta_rows),
			mismatch_rows=mismatch_count,
			rows=delta_rows,
			summary=ReconcileSummary(
				total_gateway_requests=total_gw_req,
				total_provider_requests=total_pr_req,
				total_delta_requests=total_gw_req - total_pr_req,
				total_gateway_input_tokens=total_gw_in,
				total_provider_input_tokens=total_pr_in,
				total_delta_input_tokens=total_gw_in - total_pr_in,
				total_gateway_output_tokens=total_gw_out,
				total_provider_output_tokens=total_pr_out,
				total_delta_output_tokens=total_gw_out - total_pr_out,
				total_gateway_cost_usd=round(total_gw_cost, 6),
				total_provider_cost_usd=round(total_pr_cost, 6),
				total_delta_cost_usd=round(total_gw_cost - total_pr_cost, 6),
			),
			generated_at=datetime.now(UTC),
		)

	async def get_cache_metrics(
		self,
		redis: Redis,
		org_id: UUID,
		period_days: int = 7,
	) -> CacheAnalyticsResponse:
		"""Aggregate cache hit/miss metrics from Redis for the org over period_days."""
		org = str(org_id)
		exact_hits = 0
		semantic_hits = 0
		misses = 0
		tokens_saved = 0

		for i in range(period_days):
			d = (datetime.now(UTC).date() - timedelta(days=i)).strftime("%Y-%m-%d")
			try:
				raw_exact = await redis.get(f"cache:hits:exact:{org}:{d}")
				raw_semantic = await redis.get(f"cache:hits:semantic:{org}:{d}")
				raw_misses = await redis.get(f"cache:misses:{org}:{d}")
				raw_tokens = await redis.get(f"cache:tokens_saved:{org}:{d}")
			except Exception:
				continue
			exact_hits += int(raw_exact or 0)
			semantic_hits += int(raw_semantic or 0)
			misses += int(raw_misses or 0)
			tokens_saved += int(raw_tokens or 0)

		total_requests = exact_hits + semantic_hits + misses
		hit_rate = (exact_hits + semantic_hits) / total_requests if total_requests > 0 else 0.0
		cost_per_token = getattr(
			settings, "SEMANTIC_CACHE_COST_PER_TOKEN_ESTIMATE_USD", 0.00003
		)
		estimated_savings_usd = round(tokens_saved * cost_per_token, 2)

		return CacheAnalyticsResponse(
			period_days=period_days,
			exact_hits=exact_hits,
			semantic_hits=semantic_hits,
			misses=misses,
			hit_rate=round(hit_rate, 4),
			estimated_savings_usd=estimated_savings_usd,
		)


analytics_service = AnalyticsService()
