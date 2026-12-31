"""64D latent semantic vectors with shared Marathi/Hindi/English civic vocabulary.
This is an offline domain-adapted LSA model, not a pretrained multilingual transformer.
"""
from functools import lru_cache
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize as unit
from .language import normalize, ALIASES
from .dataset import HIST, CATS, yes

DIM=64
MODEL_VERSION="civic-lsa64-v2"
@lru_cache(maxsize=1)
def model():
    corpus=[normalize(r["complaint_text"]) for r in HIST if not yes(r["sensitive"]) and not yes(r["identity_hiding"])
        and not yes(CATS[r["category_id"]]["sensitive"]) and not yes(CATS[r["category_id"]]["identity_hiding"])]
    if not corpus:return None
    # Domain terms are normalization vocabulary, not fabricated incident records.
    corpus+=list(ALIASES.keys())
    v=TfidfVectorizer(ngram_range=(1,2),stop_words="english",sublinear_tf=True)
    m=v.fit_transform(corpus)
    if min(m.shape)<=DIM:return None
    s=TruncatedSVD(n_components=DIM,random_state=52,n_iter=8).fit(m)
    return v,s

def embedding(text):
    fitted=model()
    if fitted is None or not text:return None
    v,s=fitted
    x=v.transform([normalize(text)])
    if not x.nnz:return None
    out=s.transform(x)
    if np.linalg.norm(out)<1e-8:return None
    return unit(out)[0].astype(float).tolist()

def cosine(a,b):
    return max(0.0,min(1.0,float(np.dot(a,b)))) if a is not None and b is not None else 0.0

def similarity(a,b):
    return cosine(embedding(a),embedding(b))
