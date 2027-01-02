"""Turning text into vectors, in this process: no text is sent anywhere.

Off unless ``EMBEDDINGS_ENABLED``. The library is optional (``requirements-embeddings.txt``), so it is imported when first
used. Measured peak memory of one process holding a model: about 420 MB for ``small-en``, about 730 MB for ``multilingual``.
``embed`` is CPU bound: call it off the event loop.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from app.config import settings


@dataclass(frozen=True)
class Preset:
	name: str
	search_floor: float  # a passage less similar than this to the question is not an answer to it
	reworded_threshold: float  # a window at least this similar to a protected passage is taken to be it, reworded


PRESETS = {
	"small-en": Preset("BAAI/bge-small-en-v1.5", 0.55, 0.72),
	"multilingual": Preset("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", 0.35, 0.65),
}
BATCH = 16

_lock = threading.Lock()
_model = None


class Unavailable(RuntimeError):
	"""Vectors were asked for and cannot be made."""


def enabled() -> bool:
	return settings.EMBEDDINGS_ENABLED


def preset() -> Preset:
	try:
		return PRESETS[settings.EMBEDDINGS_MODEL]
	except KeyError as exc:
		raise Unavailable(f"EMBEDDINGS_MODEL must be one of {', '.join(PRESETS)}") from exc


def model_id() -> str:
	"""Stored beside every vector: vectors of different models are never compared."""
	return preset().name


def _load():
	global _model
	with _lock:
		if _model is None:
			from fastembed import TextEmbedding

			_model = TextEmbedding(
				preset().name, cache_dir=settings.EMBEDDINGS_CACHE_DIR or None, threads=settings.EMBEDDINGS_THREADS,
				enable_cpu_mem_arena=False, local_files_only=settings.AIRGAP_MODE,
			)
		return _model


def embed(texts: list[str], *, query: bool = False) -> list[list[float]]:
	"""One unit-length vector per text. ``query`` marks a search question, which some models read differently."""
	if not enabled():
		raise Unavailable("Embeddings are turned off")
	try:
		model = _load()
		made = model.query_embed(texts) if query else model.passage_embed(texts, batch_size=BATCH)
		return [vector.tolist() for vector in made]
	except Unavailable:
		raise
	except Exception as exc:
		raise Unavailable(f"The embedding model could not run: {type(exc).__name__}") from exc
