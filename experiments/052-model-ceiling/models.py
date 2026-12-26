"""The encoders of 052. A document is what `lab.Tree.document` gives, cut at 512 tokens. All run on the CPU."""
import http.client
import json
import string
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from lab import CACHE

MODELS = CACHE / "models"
CUT = 512


class Onnx:
    """`edge` and `lateon`: a vector per token (ColBERT). `denserepr`: one vector per text."""

    FILES = {"edge": "model_int8.onnx", "edge-f32": "model.onnx", "lateon": "model_int8.onnx", "lateon-f32": "model.onnx", "denserepr": "onnx/model.onnx"}

    def __init__(self, name, workers=6):  # with nine, `lateon` takes 2.8 GB
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.name, home = name, MODELS / name.split("-")[0]
        self.tokens = not name.startswith("denserepr")
        self.tokenizer = Tokenizer.from_file(str(home / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(CUT)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1  # one thread per batch, `workers` batches at once
        options.enable_cpu_mem_arena = options.enable_mem_pattern = False  # with them `lateon` grew to 5.6 GB over shapes of all sizes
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
        return [o[: len(line)].copy() for o, line in zip(out, ids)]

    def encode(self, texts, query=False, batch=16):
        """In the order of `texts`: one vector each, or the vectors of its tokens, of a document without punctuation."""
        ids = self.ids(texts, query)
        order, out = np.argsort([len(i) for i in ids], kind="stable"), [None] * len(ids)
        short = int(np.searchsorted([len(ids[n]) for n in order], 200))  # long texts in small batches: nine batches of 16 take over 2 GB
        parts = [order[at : min(at + batch, short)] for at in range(0, short, batch)] + [order[at : at + 4] for at in range(short, len(order), 4)]
        with ThreadPoolExecutor(self.workers) as pool:
            for part, vectors in zip(parts, pool.map(lambda part: self.run([ids[n] for n in part]), parts)):
                for n, v in zip(part, vectors):
                    out[n] = v[~np.isin(ids[n], self.skip)] if self.tokens and not query else v
        return out


class Llama:
    """llama-server on a model, for the time of a `with`."""

    def __init__(self, model, port, *flags):
        self.port = port
        self.process = subprocess.Popen([CACHE / "tools/llama/llama-server", "-m", MODELS / model, *flags, "-t", "9", "-c", "8192", "-b", "2048", "-ub", "2048", "-np", "4", "--port", str(port)],
                                        stdout=subprocess.DEVNULL, stderr=(CACHE / f"server-{port}.log").open("w"))

    def __enter__(self):
        for _ in range(120):
            assert self.process.poll() is None, "llama-server has ended, see its log"
            try:
                self.ask("GET", "/health")
                return self
            except OSError:
                time.sleep(1)
        self.__exit__()
        raise SystemExit("llama-server does not answer, see its log")

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait(30)

    def ask(self, method, path, body=None):
        connection = http.client.HTTPConnection("localhost", self.port, timeout=1800)
        try:
            connection.request(method, path, body and json.dumps(body), {"Content-Type": "application/json"})
            answer = connection.getresponse()
            data = answer.read()
            if answer.status != 200:
                raise OSError(f"{answer.status} {data[:300]}")
            return json.loads(data)
        finally:
            connection.close()


class Qwen(Llama):
    """Qwen3-Embedding-0.6B. The question has the instruction of its model card, in the words of this task."""

    TASK = "Given a description of behaviour, retrieve the source code or documentation that implements or describes it"
    tokens = False

    def __init__(self, port=8152):
        super().__init__("qwen/Qwen3-Embedding-0.6B-Q8_0.gguf", port, "--embedding", "--pooling", "last")

    def encode(self, texts, query=False):
        if query:
            texts = [f"Instruct: {self.TASK}\nQuery:{t}" for t in texts]
        rows = sorted(self.ask("POST", "/v1/embeddings", {"input": texts, "encoding_format": "float"})["data"], key=lambda d: d["index"])
        v = np.array([d["embedding"] for d in rows], np.float32)
        return list(v / np.linalg.norm(v, axis=1, keepdims=True))
