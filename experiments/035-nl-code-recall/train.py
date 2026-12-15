"""Trains the table of blink-code-16M further on the CPU: documentation -> code without it, with the other functions of the same repository as negatives.
    python train.py NAME code|split LR EPOCHS [weights]      (python 3.12, torch, numpy; `weights`: one more number per token, for queries)
"""
import json
import struct
import sys
import time
from pathlib import Path

import numpy as np
import torch

EXP = Path(__file__).resolve().parents[1]
CSN = EXP / "_cache/035/csn"
PER_REPO, REPOS, TEMPERATURE, MAX_TOKENS = 32, 48, 0.05, 220


def blink():
    raw = (EXP / "_data/models/blink-f32/model.safetensors").read_bytes()
    n = struct.unpack("<Q", raw[:8])[0]
    h = json.loads(raw[8 : 8 + n])["embeddings"]
    return torch.from_numpy(np.frombuffer(raw[8 + n + h["data_offsets"][0] : 8 + n + h["data_offsets"][1]], "<f4").reshape(h["shape"]).copy())


def bags(ids, starts, ends):
    length = np.minimum(ends - starts, MAX_TOKENS)
    offsets = np.concatenate([[0], np.cumsum(length)])[:-1]
    take = np.repeat(starts - offsets, length) + np.arange(length.sum())
    return torch.from_numpy(ids[take].astype(np.int64)), torch.from_numpy(offsets)


if __name__ == "__main__":
    name, side, lr, epochs, *flags = sys.argv[1:]
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    d = np.load(CSN / "pairs.npz")
    q, qe, c, ce, repo = d["query"], d["query_end"], d[side], d[side + "_end"], d["repo"]
    qs, cs = np.concatenate([[0], qe])[:-1], np.concatenate([[0], ce])[:-1]
    good = np.flatnonzero((qe - qs >= 4) & (ce - cs >= 12))
    table = torch.nn.EmbeddingBag.from_pretrained(blink(), freeze=False, mode="sum", sparse=True)
    weight = torch.nn.Embedding(62500, 1, sparse=True)
    torch.nn.init.zeros_(weight.weight)
    opt = torch.optim.SparseAdam([*table.parameters(), *(weight.parameters() if "weights" in flags else [])], lr=float(lr))
    norm = torch.nn.functional.normalize
    # Groups of at most PER_REPO functions of one repository.
    n_steps, step, started, seen = None, 0, time.time(), []
    for epoch in range(int(epochs)):
        order = rng.permutation(good)
        order = order[np.argsort(repo[order], kind="stable")]
        cuts = np.flatnonzero(np.diff(repo[order])) + 1
        groups = [g[i : i + PER_REPO] for g in np.split(order, cuts) for i in range(0, min(len(g), 40 * PER_REPO), PER_REPO)]
        groups = [groups[i] for i in rng.permutation(len(groups)) if len(groups[i]) > 3]
        n_steps = n_steps or len(groups) // REPOS * int(epochs)
        for i in range(0, len(groups) - REPOS, REPOS):
            b = np.concatenate(groups[i : i + REPOS])
            for g in opt.param_groups:
                g["lr"] = float(lr) * max(0.05, 1 - step / n_steps)
            (qi, qo), (ci, co) = bags(q, qs[b], qe[b]), bags(c, cs[b], ce[b])
            a = table(qi, qo, per_sample_weights=torch.exp(weight(qi)[:, 0]) if "weights" in flags else None)
            s = norm(a) @ norm(table(ci, co)).T / TEMPERATURE
            y = torch.arange(len(b))
            loss = (torch.nn.functional.cross_entropy(s, y) + torch.nn.functional.cross_entropy(s.T, y)) / 2
            opt.zero_grad()
            loss.backward()
            opt.step()
            seen.append((loss.item(), (s.argmax(1) == y).float().mean().item()))
            step += 1
            if step % 100 == 0:
                print(epoch, step, n_steps, "loss %.3f right %.3f" % tuple(np.mean(seen[-100:], 0)), f"{time.time() - started:.0f} s", flush=True)
    out = table.weight.detach().numpy()
    # As the table in the binary: 8 bits, one scale for all.
    scale = np.quantile(np.abs(out), 0.9999)
    (EXP / "_cache/035/tables").mkdir(exist_ok=True)
    np.savez(EXP / f"_cache/035/tables/{name}.npz", table=np.clip(np.round(out * 127 / scale), -127, 127).astype(np.int8), weight=np.exp(weight.weight.detach().numpy()[:, 0]), side=side)
