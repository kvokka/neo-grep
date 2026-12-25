"""Metadata and cards of Hugging Face models: cards.py OUT ID... Files, sizes, licence, date, base model, card text."""
import json
import sys
import urllib.request
from pathlib import Path


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "model-survey"}), timeout=60) as f:
        return f.read()


out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[2:]:
    try:
        d = json.loads(get(f"https://huggingface.co/api/models/{name}?blobs=true"))
    except Exception as e:
        print(name, "ERROR", e)
        continue
    try:
        card = get(f"https://huggingface.co/{name}/raw/main/README.md").decode(errors="replace")
    except Exception as e:
        card = f"no card: {e}"
    (out / (name.replace("/", "__") + ".md")).write_text(card)
    (out / (name.replace("/", "__") + ".json")).write_text(json.dumps(d))
    tags = d.get("tags", [])
    files = {s["rfilename"]: s.get("size") or 0 for s in d.get("siblings", [])}
    big = ", ".join(f"{k} {v / 1e6:.1f}M" for k, v in sorted(files.items(), key=lambda x: -x[1])[:4])
    st = (d.get("safetensors") or {}).get("parameters")
    print(f"{d['createdAt'][:10]} upd {d['lastModified'][:10]} {name} {d['sha'][:8]} gated={d.get('gated')} lic={[t[8:] for t in tags if t.startswith('license:')]} base={[t[11:] for t in tags if t.startswith('base_model:')][:2]} params={st} | {big}")
