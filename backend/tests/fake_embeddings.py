"""A stand-in for the embedding model: texts that share meaning under a small synonym table get close vectors.

The real model is checked by ``test_embeddings_real.py``, which runs where fastembed is installed.
"""

from __future__ import annotations

import hashlib
import math
import re

from app.services import embeddings

_SAME = {
	"reimbursed": "paid", "reimbursement": "paid", "refunded": "paid", "payment": "paid", "payouts": "paid",
	"flood": "water", "leak": "water", "flooding": "water", "money": "paid",
	"merge": "merger", "combine": "merger", "combining": "merger", "unveil": "announce", "reveal": "announce", "announced": "announce",
	"directors": "board", "supplier": "vendor", "price": "figure",
}
_SKIP = {"the", "a", "an", "is", "are", "of", "on", "in", "to", "and", "when", "will", "be", "do", "we", "with", "our", "my", "for"}


def vector(text: str) -> list[float]:
	out = [0.0] * 64
	for word in re.findall(r"[a-z]+", text.lower()):
		if word not in _SKIP:
			word = _SAME.get(word, word.rstrip("s"))
			out[int(hashlib.blake2b(word.encode(), digest_size=2).hexdigest(), 16) % 64] += 1.0
	length = math.sqrt(sum(v * v for v in out)) or 1.0
	return [v / length for v in out]


def install(monkeypatch) -> list[list[str]]:
	"""Turn embeddings on with the stand-in. Returns the batches it was asked for."""
	from app.config import settings

	asked: list[list[str]] = []

	def embed(texts, *, query=False):
		if not embeddings.enabled():
			raise embeddings.Unavailable("Embeddings are turned off")
		asked.append(list(texts))
		return [vector(t) for t in texts]

	monkeypatch.setattr(settings, "EMBEDDINGS_ENABLED", True)
	monkeypatch.setattr(embeddings, "embed", embed)
	return asked
