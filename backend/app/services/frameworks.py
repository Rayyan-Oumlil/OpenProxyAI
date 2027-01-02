"""The framework library: which of each framework's expectations the gateway holds data about, and what stays yours.

A status supports an audit; it is not a certification or a legal opinion. "met" means the records the gateway holds show
the technical part in place. It says nothing about the rest of the expectation, which ``your_part`` names. Titles are
short paraphrases, not the framework's own words. Sources were last read on ``CHECKED``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.compliance_facts import CHECKS, Facts

CHECKED = "2027-01-01"
NOT_A_CERTIFICATE = "This supports an audit. It is not a certification or legal advice, and it covers only what the gateway records."


@dataclass(frozen=True)
class Control:
	id: str
	title: str
	checks: tuple[str, ...]
	your_part: str


@dataclass(frozen=True)
class Framework:
	key: str
	name: str
	note: str
	sources: tuple[str, ...]
	controls: tuple[Control, ...]


C = Control

FRAMEWORKS: tuple[Framework, ...] = (
	Framework(
		"osfi_e23", "OSFI E-23 Model Risk Management (2027)",
		"Applies to federally regulated financial institutions from 1 May 2027. Covers models used through this gateway only; "
		"your enterprise inventory has to hold every other model too.",
		("https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027",),
		(
			C("1.1", "Clear accountability for models", ("owners",), "Set the reporting lines, resourcing and committee oversight."),
			C("2.1", "Models in use are identified and tracked", ("inventory", "purposes"), "Add models that do not pass through the gateway, and decommissioned ones."),
			C("2.2", "Each model has a risk rating", ("ratings",), "Define the rating criteria and approve exemptions."),
			C("2.3", "Oversight matches the rating", ("reviews", "risk_register"), "Decide how often and how deeply each rating level is reviewed."),
			C("3.1", "Controls apply across the model lifecycle", ("admin_trail", "model_control"), "Write the policies and procedures and have them approved."),
			C("3.4", "Independent review before and during use", ("validation", "evaluations"), "Appoint reviewers independent of development and keep their reports."),
			C("3.5", "Deployment with change control", ("admin_trail", "model_control"), "Control changes to the systems that call the models."),
			C("3.6", "Monitoring and decommissioning standards", ("alerting", "evaluations", "reviews"), "Set performance thresholds and a decommissioning procedure."),
		),
	),
	Framework(
		"law_25", "Quebec Law 25 (private sector privacy Act, P-39.1)",
		"Covers personal information sent to AI systems through the gateway.",
		("https://www.publicationsduquebec.gouv.qc.ca/fileadmin/Fichiers_client/lois_et_reglements/LoisAnnuelles/en/2021/2021C25A.PDF",),
		(
			C("3.2", "Governance practices that protect personal information", ("data_guard", "owners"), "Name the person in charge (s. 3.1), publish the policies and handle complaints."),
			C("3.3", "Privacy impact assessment for new systems", ("inventory", "purposes", "ratings"), "Carry out and document the assessment for each project."),
			C("3.5", "Reduce the risk when an incident happens", ("incidents", "alerting"), "Assess the injury and notify the Commission and the people concerned."),
			C("3.8", "A register of confidentiality incidents", ("incidents",), "Keep the register the regulation describes; cases here are only its AI-related input."),
			C("12.1", "Decisions made only by automated processing", ("purposes", "human_approval"), "Tell the person, explain the decision and let someone review it."),
			C("17", "Assessment before information leaves Quebec", ("model_control", "data_guard"), "Assess each provider and region and put the written agreement in place."),
			C("23", "Destroy or anonymize when the purpose is achieved", ("bounded_retention",), "The gateway archives its own logs; destruction there and in your systems is yours."),
		),
	),
	Framework(
		"iso_42001", "ISO/IEC 42001 AI management system",
		"Listed by topic, without clause numbers: the standard is sold by ISO and its text was not checked. Map the topics to your licensed copy.",
		("https://www.iso.org/standard/81230.html",),
		(
			C("risk", "AI risks are identified, assessed and treated", ("risk_register", "ratings"), "Set the risk criteria and the statement of applicability."),
			C("roles", "AI systems have accountable people", ("owners",), "Define the roles, the AI policy and management's commitment."),
			C("impact", "Each system's purpose and impact are recorded", ("purposes", "ratings"), "Assess the impact on people and society."),
			C("operation", "Use of AI is controlled", ("model_control", "data_guard"), "Run the documented processes and control suppliers."),
			C("monitoring", "Performance is monitored and evaluated", ("evaluations", "alerting", "security_tests"), "Run internal audits and management reviews."),
			C("records", "Records show what happened", ("request_log", "admin_trail"), "Control documents and keep them as your system requires."),
			C("improvement", "Incidents lead to correction", ("incidents",), "Record nonconformities and corrective actions."),
		),
	),
	Framework(
		"nist_ai_rmf", "NIST AI Risk Management Framework 1.0",
		"A voluntary framework. Only the subcategories the gateway holds data for are listed.",
		("https://airc.nist.gov/airmf-resources/airmf/5-sec-core/",),
		(
			C("GOVERN 1.5", "Ongoing monitoring and periodic review", ("reviews", "alerting"), "Define roles and how often each system is reviewed."),
			C("GOVERN 1.6", "AI systems are inventoried", ("inventory", "owners"), "Include systems outside the gateway."),
			C("MAP 1.1", "Intended purpose is documented", ("purposes",), "Document the context, the laws that apply and the limits."),
			C("MAP 3.5", "Human oversight is defined", ("human_approval",), "Define and test how people oversee and override."),
			C("MEASURE 2.6", "Safety is evaluated regularly", ("evaluations", "output_guard"), "Define safe failure and test for it."),
			C("MEASURE 2.7", "Security and resilience are evaluated", ("security_tests", "input_guard"), "Test the applications around the models."),
			C("MEASURE 2.10", "Privacy risk is examined", ("data_guard",), "Assess privacy for each use."),
			C("MANAGE 1.3", "Responses to priority risks are planned", ("risk_register",), "Fund and carry out the responses."),
			C("MANAGE 4.1", "Monitoring after deployment", ("alerting", "request_log"), "Collect user feedback and plan appeals and decommissioning."),
			C("MANAGE 4.3", "Incidents are tracked and communicated", ("incidents",), "Communicate to the people affected."),
		),
	),
	Framework(
		"owasp_llm", "OWASP Top 10 for LLM Applications (2025)",
		"Poisoning (LLM04) and vector store weaknesses (LLM08) are not something the gateway can show.",
		("https://genai.owasp.org/llm-top-10/",),
		(
			C("LLM01", "Prompt injection", ("input_guard", "security_tests"), "Keep untrusted text from granting authority in your application."),
			C("LLM02", "Sensitive information disclosure", ("data_guard", "output_guard"), "Limit what your application puts in the context."),
			C("LLM03", "Supply chain", ("model_control", "tool_approval"), "Vet libraries, model sources and datasets."),
			C("LLM05", "Improper output handling", ("output_guard",), "Encode and validate output where your application uses it."),
			C("LLM06", "Excessive agency", ("agent_limits", "human_approval"), "Give tools only the access the task needs."),
			C("LLM07", "System prompt leakage", ("security_tests", "output_guard"), "Keep secrets and authorization out of prompts."),
			C("LLM09", "Misinformation", ("evaluations",), "Check answers people rely on."),
			C("LLM10", "Unbounded consumption", ("budgets",), "Limit use in your own application too."),
		),
	),
	Framework(
		"owasp_agentic", "OWASP Top 10 for Agentic Applications (2026)",
		"Code execution, memory poisoning and agent-to-agent messaging (ASI05 to ASI07) happen inside your agents.",
		("https://genai.owasp.org/top-10-for-agentic-applications-2026/",),
		(
			C("ASI01", "Agent goal hijack", ("input_guard", "security_tests"), "Constrain what an agent's plan may change."),
			C("ASI02", "Tool misuse and exploitation", ("agent_limits", "human_approval", "tool_approval"), "Make each tool safe to call with bad arguments."),
			C("ASI03", "Identity and privilege abuse", ("owners", "agent_identity", "key_expiry"), "Give agents no standing access outside the gateway."),
			C("ASI04", "Agentic supply chain", ("tool_approval",), "Vet agent frameworks, plugins and tool servers."),
			C("ASI08", "Cascading failures", ("agent_limits", "budgets", "alerting"), "Add circuit breakers between your own agents."),
			C("ASI09", "Human-agent trust exploitation", ("human_approval",), "Show approvers what will really happen."),
			C("ASI10", "Rogue agents", ("inventory", "agent_limits", "alerting"), "Be able to stop agents running outside the gateway."),
		),
	),
	Framework(
		"eu_ai_act", "EU AI Act (high-risk system duties)",
		"Matters only if a system is high-risk under the Act. The duties for stand-alone high-risk systems apply from "
		"2 December 2027 after the 2026 amendment; confirm the date in the Official Journal.",
		("https://artificialintelligenceact.eu/", "https://eur-lex.europa.eu/eli/reg/2024/1689/oj"),
		(
			C("Art. 9", "Risk management system", ("risk_register", "reviews"), "Run it over the whole life of the system."),
			C("Art. 11", "Technical documentation", ("inventory", "purposes"), "Write the documentation Annex IV lists."),
			C("Art. 12", "Automatic record-keeping", ("request_log",), "Log what your system does outside the gateway."),
			C("Art. 14", "Human oversight", ("human_approval",), "Design the oversight measures and train the people."),
			C("Art. 15", "Accuracy, robustness and cybersecurity", ("security_tests", "evaluations", "input_guard"), "Declare accuracy levels and meet them."),
			C("Art. 26", "Duties of deployers, including keeping logs", ("owners", "request_log", "retention"), "Follow the provider's instructions and inform workers and affected people."),
			C("Art. 72", "Post-market monitoring", ("alerting", "evaluations"), "Write and run the monitoring plan."),
			C("Art. 73", "Serious incidents are reported", ("incidents",), "Report to the authority within the Act's deadlines."),
		),
	),
)


def combine(statuses: list[str]) -> str:
	if all(s == "met" for s in statuses):
		return "met"
	return "not_met" if all(s == "not_met" for s in statuses) else "partly"


def assess(facts: Facts) -> list[dict[str, Any]]:
	results = {key: check(facts) for key, check in CHECKS.items()}
	return [
		{
			"key": f.key, "name": f.name, "note": f"{f.note} {NOT_A_CERTIFICATE}", "sources": list(f.sources), "checked": CHECKED,
			"controls": [
				{
					"id": c.id, "title": c.title, "your_part": c.your_part, "status": combine([results[k][0] for k in c.checks]),
					"evidence": [results[k][1] for k in c.checks],
				}
				for c in f.controls
			],
		}
		for f in FRAMEWORKS
	]
