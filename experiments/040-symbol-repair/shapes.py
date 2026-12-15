"""How the count enters (shape and weight), and one plain word as a symbol. $P/shapes.py"""
from methods import *
P,Q=candidates(),candidates("probe")
PT=list(probe_tasks()); pc=np.array([t[3] for t in PT])
T=[t for t in TASKS if TESTS["symbol or one word"](bare(P[t[:2]]["query"])) or t[3]=="symbol"]
K=list(dict.fromkeys(t[:2] for t in T))
P={k:P[k] for k in K}
old=run({k:with_fv(o,o["fv1"]) for k,o in P.items()},T,**RECIPE); base=run(P,T,**RECIPE); pn=run(Q,PT,**RECIPE)
sem=np.array([t[2]=="semble" and t[3]=="symbol" for t in T])
def S(o): return np.array([s.sum() for s in o["s"]])
def D(o):
    n={re.split(r"[.:>\\]",bare(o["query"]))[-1],*o["wanted"]}
    return np.array([any(a in n for a,*_ in d) for d in o["defs"]])
SH={"log sum/top":lambda o:l35.scaled(np.log1p(S(o)/max(s.max() for s in o["s"]))),
"log sum":lambda o:l35.scaled(np.log(S(o)+1e-9)),
"log1p sum":lambda o:l35.scaled(np.log1p(S(o))),
"sqrt":lambda o:l35.scaled(np.sqrt(S(o))),
"lin":lambda o:l35.scaled(S(o)),
"pow.25":lambda o:l35.scaled(S(o)**.25),
"rank":lambda o:l35.scaled(np.argsort(np.argsort(S(o))).astype(float)),
"log/log no min":lambda o:np.log1p(S(o)/max(s.max() for s in o["s"]))/np.log1p(S(o)/max(s.max() for s in o["s"])).max(),
"sqrt no min":lambda o:np.sqrt(S(o)/S(o).max()),
"lin no min":lambda o:S(o)/S(o).max(),
}
def rep(name,way,**kw):
    v=run({k:way(o) for k,o in P.items()},T,**RECIPE|kw); p=run({k:way(o) for k,o in Q.items()},PT,**RECIPE|kw)-pn
    d=v-base
    print(f"{name:34} {v[sem][:,0].mean():.4f}", " ".join(f"{c} {p[pc==c][:,1].mean():+.4f}" for c in("member","kind")), ", ".join(f"{T[n][5]} {d[n,0]:+.2f}/{d[n,1]:+.2f}" for n in np.flatnonzero(np.abs(d[:,:2]).max(1)>1e-6)),flush=True)
def way(o,f,w,test="word",only=False):
    q=bare(o["query"])
    if not (l31.is_symbol(q) or (test=="word" and one_word(q))) or not D(o).any(): return o
    return with_fv(o,w*f(o)*(D(o) if only else 1))
for n,f in SH.items():
    for w in (.5,.75,1,1.25,1.5): rep(f"{n} {w}",lambda o:way(o,f,w))
print("the count on top of the vector, for definers only")
for w in (.5,1,1.5): rep(f"log sum/top {w} + vec",lambda o:with_fv(o,o["x"][:,3]+way(o,SH["log sum/top"],w)["x"][:,3]*1.0*(l31.is_symbol(bare(o["query"])) or one_word(bare(o["query"])))*D(o).any()))
import last
isym=l31.is_symbol
print("one word is a symbol")
l31.is_symbol=lambda q: isym(q) or one_word(q)
def asym(o):
    q=bare(o["query"])
    return o|{"wanted":[*o["wanted"],q]} if one_word(q) else o
rep("word as symbol", asym)
rep("word as symbol + sum", lambda o: way(asym(o),SH["log sum/top"],1))
