"""Run a text classifier exported to ONNX: a directory holding model.onnx and tokenizer.json. No torch needed."""

import os
from pathlib import Path

MAX_TOKENS = 512
INJECTION_INDEX = 1  # the model's labels: 0 SAFE, 1 INJECTION


class OnnxClassifier:
	"""Called like a transformers text-classification pipeline."""

	def __init__(self, directory: str) -> None:
		import onnxruntime
		from tokenizers import Tokenizer

		root = Path(directory)
		self._tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
		self._tokenizer.enable_truncation(max_length=MAX_TOKENS)
		options = onnxruntime.SessionOptions()
		options.intra_op_num_threads = max(1, min(2, (os.cpu_count() or 2) // 2))  # a check must not take every core
		self._session = onnxruntime.InferenceSession(str(root / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
		self._inputs = {i.name for i in self._session.get_inputs()}

	def __call__(self, text: str) -> list[dict]:
		import numpy as np

		encoded = self._tokenizer.encode(text)
		values = {"input_ids": encoded.ids, "attention_mask": encoded.attention_mask, "token_type_ids": encoded.type_ids}
		feed = {name: np.array([value], dtype=np.int64) for name, value in values.items() if name in self._inputs}
		logits = self._session.run(None, feed)[0][0]
		shifted = np.exp(logits - np.max(logits))
		return [{"label": "INJECTION", "score": float(shifted[INJECTION_INDEX] / shifted.sum())}]
