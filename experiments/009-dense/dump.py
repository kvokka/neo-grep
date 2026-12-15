"""Write raw arrays for latency/ (a Rust micro-benchmark of the dense branch) to _cache/009/raw."""

import numpy as np

import lab
import maxsim
from variants import int8

d = lab.CACHE / "raw"
d.mkdir(exist_ok=True)
repos = list(lab.tasks_by_repo())
v = np.concatenate([lab.dense("blink-int8", r)[0] for r in repos])
q = np.concatenate([lab.dense("blink-int8", r)[1] for r in repos])
v = np.concatenate([v] * 3)[:380_022]  # t3code's chunk count
int8(v).tofile(d / "vec.i8")
int8(q).tofile(d / "query.i8")
np.packbits(v > 0, axis=1, bitorder="little").tofile(d / "bits.u8")
np.packbits(q > 0, axis=1, bitorder="little").tofile(d / "qbits.u8")
tok, e, _ = maxsim.table()
int8(e).tofile(d / "table.i8")
(1 / np.maximum(np.linalg.norm(int8(e).astype(np.float32), axis=1), 1)).astype(np.float32).tofile(d / "table_inv_norm.f32")
ids, off, _ = maxsim.stored("zig")
ids.tofile(d / "ids.u16")
off.astype(np.uint32).tofile(d / "off.u32")
qs = [np.unique(tok.encode(t["query"], add_special_tokens=False).ids) for t in lab.tasks_by_repo()["zig"]]
np.concatenate(qs).astype(np.uint16).tofile(d / "q_ids.u16")
np.concatenate([[0], np.cumsum([len(x) for x in qs])]).astype(np.uint32).tofile(d / "q_off.u32")
