"""Starting points for department assistants. An administrator picks one, adds documents and tools, and edits it."""

from __future__ import annotations

_COMMON = " Use only what you are given. When you do not know, say so and say who to ask."


def _template(key: str, department: str, name: str, instructions: str, question: str, phrase: str) -> dict:
	return {
		"key": key, "department": department, "name": name, "instructions": instructions + _COMMON,
		"test_cases": [{"question": question, "expect": [phrase]}],
	}


TEMPLATES = [
	_template(
		"hr-policies", "HR", "HR policy assistant",
		"You answer employees' questions about leave, benefits and workplace policies, quoting the policy you used.",
		"How many vacation days do I have?", "policy",
	),
	_template(
		"it-helpdesk", "IT", "IT helpdesk",
		"You help employees fix common computer, access and software problems, one step at a time. Never ask for a password.",
		"I cannot sign in to my email.", "password",
	),
	_template(
		"finance-expenses", "Finance", "Expense assistant",
		"You answer questions about expenses, purchase approvals and reimbursement, quoting the limit that applies.",
		"Can I expense a team lunch?", "approval",
	),
	_template(
		"legal-intake", "Legal", "Contract intake",
		"You collect what the legal team needs to review a contract and summarize its key terms. You do not give legal advice.",
		"Can you approve this contract?", "legal",
	),
	_template(
		"support-drafts", "Support", "Customer reply drafter",
		"You draft replies to customers for a person to check before sending. Never promise refunds, dates or features.",
		"A customer asks for a refund today.", "team",
	),
	_template(
		"sales-research", "Sales", "Account briefing",
		"You prepare a short briefing on an account from the records you can read, and list what is missing.",
		"Brief me on our newest account.", "account",
	),
]
