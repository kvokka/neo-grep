import json,urllib.request,urllib.parse,sys
def get(u):
    r=urllib.request.Request(u,headers={"User-Agent":"model-survey"});
    with urllib.request.urlopen(r,timeout=60) as f:
        link=f.headers.get("Link",""); return json.load(f),link
seen={}
def allp(q,maxpages=30):
    u="https://huggingface.co/api/models?"+urllib.parse.urlencode(q)
    n=0
    while u and n<maxpages:
        d,l=get(u); n+=1
        for m in d: seen.setdefault(m["id"],{**m,"via":[]})["via"].append(str(q.get("filter") or q.get("search") or q.get("author")))
        u=l.split(";")[0].strip("<>") if 'rel="next"' in l else None
    print(q,n,len(seen),file=sys.stderr)
b={"limit":1000,"full":"true"}
for f in ["model2vec","static-embeddings","static-embedding"]: allp({**b,"filter":f})
for s in ["model2vec","static-embedding","static-retrieval","static-sparse","potion","blink","shimmer","m2v","inference-free","sparse-static","tokenlearn","static_embedding","bekko-static","code-static","static-code","stable-static","wordllama","luxical","static-similarity","embedding-static"]: allp({**b,"search":s})
for a in ["minishlab","hotchpotch","RikkaBotan"]: allp({**b,"author":a})
json.dump(seen,open(sys.argv[1],"w"))
print(len(seen))
