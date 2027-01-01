"""Make an ONNX injection model about a third of its size, so it fits in less memory.

    pip install onnx onnxruntime
    python scripts/shrink_injection_model.py full/model.onnx small/model.onnx

Copy tokenizer.json next to the result, then measure it (scripts/measure_injection.py): a shrunk model can stop detecting
anything and still load without an error. Per channel weights with a reduced range are what kept it working; the default
settings caught nothing.
"""

import sys

from onnxruntime.quantization import QuantType, quantize_dynamic

if __name__ == "__main__":
	source, target = sys.argv[1:3]
	quantize_dynamic(source, target, weight_type=QuantType.QInt8, per_channel=True, reduce_range=True, op_types_to_quantize=["MatMul", "Gather"])
