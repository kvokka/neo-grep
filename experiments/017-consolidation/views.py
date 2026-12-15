"""Build the cached feature tables of one view for both benchmarks: views.py SCOPE CHUNKER [lit,ms,head=0.5,...]  (heavy lock)
The table of `views.py all sym750 head=0.5` is se-all-sym750+head=0.5 and t3-..."""
import sys

from lab import BM, load

if __name__ == "__main__":
    scope, ch = sys.argv[1:3]
    ex = sys.argv[3].split(",") if len(sys.argv) > 3 else []
    o, tag = {k: dict(x) if isinstance(x, dict) else x for k, x in BM.items()}, ch
    for e in ex:
        if "=" in e:
            k, x = e.split("=")
            f, _, g = k.partition(".")  # head=0.5 is the weight of a field, b.code=0.3 its length exponent, k1=0.6 a constant
            if k in BM:
                o[k] = float(x)
            elif g:
                o[f][g] = float(x)
            else:
                o["w"][k] = float(x)
        if e != "lit" and (e != "ms" or ch != "semble"):
            tag += "+" + e
    ex = tuple(e for e in ex if "=" not in e)
    load(f"se-{scope}-{tag}", chunker=ch, scope=scope, extra=ex, o=o)
    load(f"t3-{scope}-{tag}", chunker=ch, scope=scope, extra=ex, o=o, repos=["t3code"])
