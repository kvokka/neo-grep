"""Downloads the candidates at the commit that the survey saw: fetch.py CARDS OUT. CARDS: the directory of cards.py."""
import json
import subprocess
import sys
from pathlib import Path

MODELS = """minishlab/blink-code-16M minishlab/potion-code-16M minishlab/potion-code-16M-v2 minishlab/blink-8M minishlab/blink-multilingual-64M-int8
minishlab/shimmer minishlab/shimmer-multilingual minishlab/potion-base-2M minishlab/potion-base-4M minishlab/potion-base-8M minishlab/potion-base-32M
minishlab/potion-retrieval-32M Takara-DS1/miru-codev3-tokenlearn Takara-DS1/miru-codev3-distill-fuse astanguyen/jina-code-static-256
dominguesm/CodeRankEmbed-Model2Vec sarthak1/codemalt WiseIntelligence/static-bge-code-v1-st erikkaum/lattice-retrieval waypoint-ML/pebble-25m
hotchpotch/bekko-static-embedding-v1 flowercomputers/bekko-static-v1-slim-32k flowercomputers/bekko-static-v1-slim-50k
sentence-transformers/static-retrieval-mrl-en-v1 RikkaBotan/stable-static-embedding-fast-retrieval-mrl-en-v2 veeso/usem-1m-en veeso/usem-500k-en
cnmoro/static-nomic-384-pten-v2 jeadie/octen-embedding-8b-static-256 MisasAI/LittlePotion-1BPW""".split()

HUB = "https://huggingface.co/"
cards, out = Path(sys.argv[1]), Path(sys.argv[2])
for name in MODELS:
    flat = name.replace("/", "__")
    d = json.loads((cards / f"{flat}.json").read_text())
    for s in d["siblings"]:
        f = s["rfilename"]
        if f.startswith(("onnx", "openvino", "assets", "figures", "artifacts", "analysis")) or not f.endswith((".safetensors", ".json", ".py", ".lbit", ".txt")):
            continue
        to = out / flat / f
        if to.exists() and to.stat().st_size == s.get("size"):
            continue
        to.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-fsSL", "--max-time", "900", "--retry", "3", "-o", to, HUB + f"{name}/resolve/{d['sha']}/{f}"], check=True)
    print(name, d["sha"], flush=True)
