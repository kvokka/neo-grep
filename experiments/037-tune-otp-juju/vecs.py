"""The vector of a file in the whole recipe: the way it is made, and its weight. $P/vecs.py"""
from ablation import *  # noqa: F403
from maxsim import run7

if __name__ == "__main__":
    W = wide()
    ready(W)
    use(W, "pow1")
    old = run7(W)
    for way in VECTORS[1:]:
        use(W, way)
        diff(way, run7(W), old)
    use(W, "pow.5")
    own = WEIGHTS[F["file_vec"]]
    for w in (1.5, 2.0, 3.0, 3.5, 4.0):
        WEIGHTS[F["file_vec"]] = w
        diff(f"pow.5, weight {w}", run7(W), old)
    WEIGHTS[F["file_vec"]] = own
