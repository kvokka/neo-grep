QUERIES = []


def S(path, start, end=None, g=2):
    return {"path": path, "start": start, "end": end, "g": g}


def q(id, cls, query, *spans, notes=""):
    QUERIES.append({"id": id, "class": cls, "query": query, "spans": list(spans), "notes": notes})


SV = "apps/server/src/"
WB = "apps/web/src/"
MB = "apps/mobile/"
MN = "apps/mobile-nitro/"


def sym(id, query, path, anchor, notes="", extra=()):
    q(id, "symbol", query, S(path, anchor), *extra, notes=notes)
