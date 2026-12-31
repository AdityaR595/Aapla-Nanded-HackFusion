"""Scores the category model on sentence patterns it did not see in training."""
import os, re
os.environ.setdefault("GRIEVANCE_DATA_DIR", "datasets")
from sklearn.model_selection import GroupKFold, KFold
from app.agents.dataset import HIST, build
X = [h["complaint_text"] for h in HIST]; y = [h["category_id"] for h in HIST]
places = sorted({h[k] for h in HIST for k in ("broad_location_locality", "broad_location_taluka")}, key=len, reverse=True)
groups = [re.sub("|".join(map(re.escape, places)), "X", t) for t in X]
def score(split):
    ok = 0
    for a, b in split:
        m = build([X[i] for i in a], [y[i] for i in a])
        ok += sum(p == y[i] for p, i in zip(m.predict([X[i] for i in b]), b))
    return ok / len(X)
print("patterns", len(set(groups)))
print("random split", round(score(KFold(5, shuffle=True, random_state=0).split(X)), 3))
print("unseen patterns", round(score(GroupKFold(5).split(X, y, groups)), 3))
