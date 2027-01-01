"""The framework library: every control is answered from facts, and nothing is "met" for an organization with nothing."""

from __future__ import annotations

from dataclasses import replace

from app.services.compliance_facts import CHECKS, Facts
from app.services.frameworks import FRAMEWORKS, assess, combine

FULL = Facts(
	assets=3, assets_owned=3, assets_purposed=3, assets_rated=3, assets_validated=3, assets_review_current=3,
	risks=2, open_risks=1, open_risks_current=1, requests_30d=10, admin_actions=5, retention_days=365,
	enforcing=True, injection_check=True, answer_check=True, data_check=True, model_control="enforce",
	agents=1, agents_short_lived=1, agents_limited=1, agents_signed_off=1, keys=2, keys_expiring=2, redteam_runs_90d=1, eval_runs_90d=1,
	alert_rules=1, cases=1, stale_cases=0, company_budget=True, tool_servers=1, tools_unapproved=0,
)


def test_combine_is_met_only_when_everything_is():
	assert combine(["met", "met"]) == "met"
	assert combine(["not_met", "not_met"]) == "not_met"
	assert combine(["met", "not_met"]) == "partly"
	assert combine(["partly"]) == "partly"


def test_every_control_names_checks_that_exist_and_says_what_stays_yours():
	for framework in FRAMEWORKS:
		assert framework.sources and framework.note
		assert len({c.id for c in framework.controls}) == len(framework.controls), framework.key
		for control in framework.controls:
			assert control.checks and set(control.checks) <= set(CHECKS), (framework.key, control.id)
			assert control.your_part and control.title


def test_an_organization_with_nothing_meets_almost_nothing():
	met = {(f["key"], c["id"]) for f in assess(Facts()) for c in f["controls"] if c["status"] == "met"}
	assert met == set()


def test_an_organization_with_everything_meets_everything():
	short = {(f["key"], c["id"]): c["evidence"] for f in assess(FULL) for c in f["controls"] if c["status"] != "met"}
	assert short == {}


def test_one_missing_owner_makes_the_ownership_controls_partly():
	[e23] = [f for f in assess(replace(FULL, assets_owned=2)) if f["key"] == "osfi_e23"]
	[control] = [c for c in e23["controls"] if c["id"] == "1.1"]
	assert control["status"] == "partly"
	assert any("2 of 3" in line for line in control["evidence"])


def test_checks_in_log_only_mode_are_partly():
	[owasp] = [f for f in assess(replace(FULL, enforcing=False)) if f["key"] == "owasp_llm"]
	assert {c["id"]: c["status"] for c in owasp["controls"]}["LLM01"] == "partly"
