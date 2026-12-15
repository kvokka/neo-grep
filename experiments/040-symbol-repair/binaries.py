"""Two binaries on the tuning sets, by class: $P/binaries.py BEFORE AFTER juju,otp,fair"""
import os
from lab040 import *
from concurrent.futures import ThreadPoolExecutor
a,b=sys.argv[1:3]; scopes=sys.argv[3].split(",")
T3D=set(l31.T3SPLIT["dev"])
def ask(x):
    exe,root,q=x
    out=bench.subprocess.run([exe,"search","--json","-k","10","--",q],cwd=root,env={**os.environ,"NG_INDEX_DIR":str(OWN/("idx-"+Path(exe).name))},capture_output=True,text=True).stdout
    return [json.loads(l) for l in out.splitlines() if l.strip()]
rows={}
for s in scopes:
    assert s in ("juju","otp","fair")
    qs=[q for q in t3.load_queries(t3.scope_of(s)[2]) if s!="fair" or q["id"] in T3D]
    root=t3.scope_of(s)[0]
    for exe in (a,b):
        ask((exe,root,qs[0]["query"]))
        with ThreadPoolExecutor(4) as p: hs=list(p.map(ask,[(exe,root,q["query"]) for q in qs]))
        for q,h in zip(qs,hs): rows.setdefault(exe,[]).append((s,q["class"],[(m:=t3.score(h,q["relevant"]))["file"]["ndcg10"],m["span"]["ndcg10"],m["span"]["r100L"],m["lines5"]]))
A,B=(np.array([r[2] for r in rows[x]]) for x in (a,b)); S=np.array([r[0] for r in rows[a]]);C=np.array([r[1] for r in rows[a]])
for s in (*scopes,"all"):
    for c in ("all",*sorted(set(C))):
        m=((S==s)|(s=="all"))&((C==c)|(c=="all")); d=(B-A)[m]
        if np.abs(d).max()>0: print(f"{s:6}{c:16} file {A[m][:,0].mean():.3f}->{B[m][:,0].mean():.3f} {interval(d[:,0])} span {A[m][:,1].mean():.3f}->{B[m][:,1].mean():.3f} {interval(d[:,1])} {(d[:,1]>1e-9).sum()}/{(d[:,1]<-1e-9).sum()} r100L {d[:,2].mean():+.3f} lines {A[m][:,3].mean():.0f}->{B[m][:,3].mean():.0f}")
