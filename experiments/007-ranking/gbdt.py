"""Upper reference only: LightGBM LambdaRank on the same features, repo-grouped CV on dev.

mise x -- uv run --with lightgbm --with scikit-learn ../007-ranking/gbdt.py
"""
import lightgbm as lgb

from fit import DEV, FEATS, FOLDS, NAMES, baseline, evaluate, np, show

base = baseline(DEV)


def data(repos):
    X, y, g, w = [], [], [], []
    for r in repos:
        for q in FEATS[r]:
            rel = np.array([bool(x) for x in q["rel"]], int)
            if rel.any():
                X.append(q["X"]); y.append(rel); g.append(len(rel)); w.append(np.full(len(rel), 20 / len(FEATS[r])))
    return np.vstack(X), np.concatenate(y), g, np.concatenate(w)


for leaves, trees, lr in ((4, 150, 0.05), (7, 150, 0.05), (4, 400, 0.05), (15, 100, 0.05)):
    rows = []
    for f in FOLDS:
        X, y, g, w = data([r for r in DEV if r not in f])
        m = lgb.LGBMRanker(num_leaves=leaves, n_estimators=trees, learning_rate=lr, min_child_samples=30, reg_lambda=5, subsample=0.8, subsample_freq=1,
                           colsample_bytree=0.4, n_jobs=3, verbose=-1, random_state=1, label_gain=[0, 1]).fit(X, y, group=g, sample_weight=w)
        rows += evaluate(lambda q: m.booster_.predict(q["X"]), f)
    key = {x[:2]: x for x in rows}
    show(f"gbdt leaves={leaves} trees={trees}", [key[x[:2]] for x in base], base)
