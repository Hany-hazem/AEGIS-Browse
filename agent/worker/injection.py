"""Prompt-injection detector (ADR-07): Horizon-Labs/prompt-injection-guard-base, int8 ONNX on CPU.
Windowed scan, worst window wins (the model card's recommended way to handle long text)."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np


class InjectionGuard:
    name = "horizon-pig-base"

    def __init__(self, model_dir: str | Path, window: int = 512, stride: int = 128, threshold: float = 0.5,
                 threads: int = 8) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer
        d = Path(model_dir)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.log_severity_level = 3
        self.sess = ort.InferenceSession(str(d / "onnx" / "model_quantized.onnx"), opts,
                                         providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        self.tok.no_padding()
        self.tok.no_truncation()
        self.window, self.stride, self.threshold = window, stride, threshold

    def score(self, text: str) -> float:
        ids = self.tok.encode(text).ids  # includes [CLS]/[SEP] specials from the tokenizer's post-processor
        if not ids:
            return 0.0
        cls, sep, body = ids[0], ids[-1], ids[1:-1]
        span = self.window - 2
        step = max(span - self.stride, 1)
        windows = [[cls, *body[i:i + span], sep] for i in range(0, max(len(body), 1), step)]
        if len(windows) > 1 and len(windows[-1]) < 64:
            windows.pop()  # tail fully covered by the previous window's overlap
        best = 0.0
        for w in windows:
            feed = {"input_ids": np.array([w], dtype=np.int64)}
            if "attention_mask" in self.inputs:
                feed["attention_mask"] = np.ones((1, len(w)), dtype=np.int64)
            logits = self.sess.run(None, feed)[0][0]
            e = np.exp(logits - logits.max())
            best = max(best, float(e[1] / e.sum()))
        return best

    def check(self, text: str) -> dict:
        s = self.score(text)
        return {"model": self.name, "score": round(s, 4), "flagged": s >= self.threshold}


def from_env() -> InjectionGuard | None:
    d = os.environ.get("INJECTION_MODEL_DIR", "/run/media/hani/data/ai-models/guards/prompt-injection-guard-base")
    if not (Path(d) / "onnx" / "model_quantized.onnx").exists():
        return None
    return InjectionGuard(d, threshold=float(os.environ.get("INJECTION_THRESHOLD", "0.5")))
