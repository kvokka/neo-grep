"""The encoders of 052. A document is what `lab.Tree.document` gives, cut at 512 tokens. All run on the CPU."""
import json
import string
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from lab import CACHE

MODELS = CACHE / "models"
CUT = 512


class Onnx:
    """`edge` and `lateon`: a vector per token (ColBERT). `denserepr`: one vector per text."""

    FILES = {"edge": "model_int8.onnx", "edge-f32": "model.onnx", "lateon": "model_int8.onnx", "lateon-f32": "model.onnx", "denserepr": "onnx/model.onnx"}

    def __init__(self, name, workers=9):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.name, home = name, MODELS / name.split("-")[0]
        self.tokens = not name.startswith("denserepr")
        self.tokenizer = Tokenizer.from_file(str(home / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(CUT)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1  # one thread per batch, `workers` batches at once
        self.workers = workers
        self.session = ort.InferenceSession(str(home / self.FILES[name]), options, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        if self.tokens:
            self.config = json.loads((home / "onnx_config.json").read_text())
            skip = {self.tokenizer.encode(w, add_special_tokens=False).ids[0] for w in string.punctuation}
            self.skip = np.array(sorted(skip))

    def ids(self, texts, query=False):
        if not self.tokens:
            return [e.ids for e in self.tokenizer.encode_batch([t.strip() for t in texts])]
        if self.config["do_lower_case"]:
            texts = [t.lower() for t in texts]
        prefix = self.config["query_prefix_id" if query else "document_prefix_id"]
        # As PyLate does it: the marker stands behind the first special token.
        return [[e.ids[0], prefix, *e.ids[1:]] for e in self.tokenizer.encode_batch(texts)]

    def run(self, ids):
        width = max(map(len, ids))
        x = np.full((len(ids), width), 50283 if not self.tokens else self.config["pad_token_id"], np.int64)
        mask = np.zeros_like(x)
        for row, line in enumerate(ids):
            x[row, : len(line)], mask[row, : len(line)] = line, 1
        out = self.session.run(None, {"input_ids": x, "attention_mask": mask})[0]
        if not self.tokens:
            v = out[:, 0]
            return list(v / np.linalg.norm(v, axis=1, keepdims=True))
        out /= np.maximum(np.linalg.norm(out, axis=2, keepdims=True), 1e-9)
        return [o[: len(line)] for o, line in zip(out, ids)]

    def encode(self, texts, query=False, batch=16):
        """In the order of `texts`: one vector each, or the vectors of its tokens, of a document without punctuation."""
        ids = self.ids(texts, query)
        order, out = np.argsort([len(i) for i in ids], kind="stable"), [None] * len(ids)
        parts = [order[at : at + batch] for at in range(0, len(order), batch)][::-1]
        with ThreadPoolExecutor(self.workers) as pool:
            for part, vectors in zip(parts, pool.map(lambda part: self.run([ids[n] for n in part]), parts)):
                for n, v in zip(part, vectors):
                    out[n] = v[~np.isin(ids[n], self.skip)] if self.tokens and not query else v
        return out


class Server:
    """Qwen3-Embedding-0.6B through llama-server. The question has the instruction of its model card, in the words of this task."""

    TASK = "Given a description of behaviour, retrieve the source code or documentation that implements or describes it"
    tokens = False

    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}/v1/embeddings"

    def encode(self, texts, query=False):
        if query:
            texts = [f"Instruct: {self.TASK}\nQuery:{t}" for t in texts]
        body = json.dumps({"input": texts, "encoding_format": "float"}).encode()
        with urllib.request.urlopen(urllib.request.Request(self.url, body, {"Content-Type": "application/json"}), timeout=1800) as r:
            rows = sorted(json.load(r)["data"], key=lambda d: d["index"])
        v = np.array([d["embedding"] for d in rows], np.float32)
        return list(v / np.linalg.norm(v, axis=1, keepdims=True))
