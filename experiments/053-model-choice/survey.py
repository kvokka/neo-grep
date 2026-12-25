"""Lists what Hugging Face has under the names and tags of static models: survey.py OUT. The rows that name a static model are in
results/found.tsv."""
import json
import sys
import urllib.parse
import urllib.request

TAGS = ["model2vec", "static-embeddings", "static-embedding"]
NAMES = """model2vec static-embedding static-retrieval static-sparse potion blink shimmer m2v inference-free sparse-static tokenlearn static_embedding
bekko-static code-static static-code stable-static wordllama luxical static-similarity embedding-static""".split()
AUTHORS = ["minishlab", "hotchpotch", "RikkaBotan"]


def pages(query):
    url = "https://huggingface.co/api/models?" + urllib.parse.urlencode({"limit": 1000, "full": "true", **query})
    while url:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "model-survey"}), timeout=60) as f:
            yield from json.load(f)
            link = f.headers.get("Link", "")
        url = link.split(";")[0].strip("<>") if 'rel="next"' in link else None


if __name__ == "__main__":
    seen = {}
    for query in [*({"filter": t} for t in TAGS), *({"search": n} for n in NAMES), *({"author": a} for a in AUTHORS)]:
        for m in pages(query):
            seen.setdefault(m["id"], m)
        print(query, len(seen), file=sys.stderr)
    with open(sys.argv[1], "w") as f:
        json.dump(seen, f)
