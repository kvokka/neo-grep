"""Golden vectors for the Rust port: golden.json = tokenizer output and the top 5 chunks of 5 queries on flask."""
from lab import *  # noqa: F403
from recipe import RECIPE

R = Repo("flask")
qs = ["url_for", "how does the blueprint register routes", "session cookie signing", "Blueprint", "streaming response with context"]
R.tasks = R.tasks[:len(qs)]
R.set_queries(qs)
s = R.bm25f(RECIPE)[0]
top = lambda x: [[(c := R.chunks[i]).file_path, c.start_line, c.end_line, round(float(x[i]), 4)] for i in np.argsort(-x, kind="stable")[:5]]  # noqa: E731
words = ["getHTTPResponse", "retry_delay", "RetryDelays", "utf8", "HTTP2Server", "__init__", "websockets", "parseJSON", "x"]
(HERE / "golden.json").write_text(json.dumps({"recipe": RECIPE, "terms": {w: terms(w, "porter") for w in words},
                                              "flask": {"query_terms": {q: R.query_terms(i, RECIPE) for i, q in enumerate(qs)}, "top5": {q: top(x) for q, x in zip(qs, s)}}}, indent=1) + "\n")
