"""Every variant of README.md on the tuning halves and the probes. From experiments/bench:
    mise x -- uv run --with numpy python ../031-accuracy-ties/variants.py symbol|nl|parts
"""
import sys

from lab import *  # noqa: F403

PK=[p.stem for p in (EXP/'_cache/031/probe').glob('*.json')]
ASK={r:json.loads((EXP/f'_cache/031/probeask/{r}.json').read_text())['tasks'] for r in PK}
def run(half,ctx=0,probes=True,**kw):
    out={}
    def one(d,q): return hits(d['files'],rank(d['files'],q,**kw),context=ctx)
    for repo,i,t in tasks(half):
        d=dump(repo); out[('s',repo,i)]=(t['category'],bench.score_query(one(d,d['queries'][i]),t['targets'])[0])
    for repo,i,t in t3tasks(half):
        d=dump(repo); s=t3.score(one(d,d['queries'][i]),t['relevant']); out[('t',repo,i)]=(t['class'],s['file']['ndcg10'],s['span']['ndcg10'],s['span']['r100L'],s['lines5'],s['span']['cov5'],s['span']['s1'])
    if probes:
      for r in PK:
        d=dump(r,True)
        for i,t in enumerate(ASK[r]):
            if probes=='all' or t['category'] in ('name','dup','again'):
                s=t3.score(one(d,d['queries'][i]),t['targets']); out[('p',r,i)]=(t['category'],s['file']['ndcg10'],s['span']['ndcg10'])
    return out
def line(n,s,b):
    T=np.array([v[1:] for k,v in s.items() if k[0]=='t']); TB=np.array([v[1:] for k,v in b.items() if k[0]=='t'])
    g=[k[1] for k in s if k[0]=='s']; sd=[s[k][1]-b[k][1] for k in s if k[0]=='s']
    sy=[(s[k][1],b[k][1]) for k in s if k[0]=='s' and s[k][0]=='symbol']
    print(f"{n:50} semble {interval(sd,g)} sym {np.mean([a for a,_ in sy]):.4f} {interval([a-b for a,b in sy])} | t3 {T[:,0].mean():.4f}/{T[:,1].mean():.4f} {interval(T[:,1]-TB[:,1])} r100L {T[:,2].mean():.3f} lines {T[:,3].mean():.0f}")
    c=[]
    for cat in sorted({v[0] for k,v in s.items() if k[0]=='p'}):
        for w in (True,False):
            x=[(s[k][1]-b[k][1],s[k][2]-b[k][2]) for k in s if k[0]=='p' and s[k][0]==cat and (k[1]=='t3code')==w]
            c.append(f"{cat}:{'t3' if w else 'se'} {np.mean([a for a,_ in x]):+.3f}/{np.mean([a for _,a in x]):+.3f}")
    print('     ',' | '.join(c),flush=True)

def symbol():
    b = run('dev')
    for kw in [dict(), dict(outer=True), dict(outer=True, defines=3), *(dict(outer=True, defines=d, named=n, only_first=f) for d in (2, 3, 4, 5) for n in (1, 2) for f in (True, False))]:
        line(str(kw), run('dev', **kw), b)
    line('031', run('dev', ctx=40, probes='all', **RULES), run('dev', probes='all'))


def parts():
    b = run('all', probes=False)
    for n, kw in {'definition first': dict(outer=True), '+ DEFINES': dict(outer=True, defines=3), '+ NAMED': RULES, 'context alone': dict(ctx=40), '031': RULES | dict(ctx=40)}.items():
        line(n, run('all', probes=False, **kw), b)


def nl():
    pos=defaultdict(list)
    for repo,i,q in t3tasks('dev'):
        d=dump(repo); dq=d['queries'][i]; it=sorted(dq['files'],key=lambda p:-float(np.dot(dq['files'][p][0],WEIGHTS)))
        best=min([it.index(x['path'])+1 for x in q['relevant'] if x['path'] in dq['files']],default=None); pos[q['class']].append(best)
    for c,v in pos.items(): print(c,'no target in the pool',sum(x is None for x in v),'rank 1',sum(x==1 for x in v if x),'2-5',sum(2<=x<=5 for x in v if x),'6-10',sum(6<=x<=10 for x in v if x),'>10',sum(x>10 for x in v if x),'of',len(v))
    def is_prose(q): return len(q['query'].split())>=6 and not q['wanted']
    b=run('dev',ctx=40,probes=False,**RULES)
    def test(name,change):
        out={}
        for repo,i,t in list(tasks('dev'))+list(t3tasks('dev')):
            d=dump(repo); q=d['queries'][i]
            w=WEIGHTS.copy()
            if is_prose(q):
                for f,m in change.items(): w[NAMES.index(f)]*=m
            h=hits(d['files'],rank(d['files'],q,weights=w,**RULES),context=40)
            if repo=='t3code': s=t3.score(h,t['relevant']); out['t',repo,i]=(t['class'],s['file']['ndcg10'],s['span']['ndcg10'])
            else: out['s',repo,i]=(t['category'],bench.score_query(h,t['targets'])[0])
        D=lambda f,j=1:[out[k][j]-b[k][j] for k in out if f(k)]
        nlc=lambda k:k[0]=='t' and out[k][0]=='nl-code'
        print(f"{name:34} nl-code {interval(D(nlc))} / {interval(D(nlc,2))} | t3 all {interval(D(lambda k:k[0]=='t'))} / {interval(D(lambda k:k[0]=='t',2))} | semble {interval(D(lambda k:k[0]=='s'))}")
    print('queries changed', sum(is_prose(dump(r)['queries'][i]) for r,i,_ in t3tasks('dev')), sum(is_prose(dump(r)['queries'][i]) for r,i,_ in tasks('dev')))
    for f in ('bm','dens','shimmer','file_vec','def_name','is_test'):
        for m in (0.5,1.5,2): test(f'{f} x{m}',{f:m})
    test('file_vec x1.5 shimmer x1.5',{'file_vec':1.5,'shimmer':1.5}); test('file_vec x2 bm x.5',{'file_vec':2,'bm':.5})


if __name__ == "__main__":
    {"symbol": symbol, "nl": nl, "parts": parts}[sys.argv[1]]()
