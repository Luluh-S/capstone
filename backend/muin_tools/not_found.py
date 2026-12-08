# Same limits as backend/muin/config.py
MIN_DENSE_SCORE = 0.58  # BGE-M3 similarity
MIN_BM25_SCORE = 8.0


def is_supported(dense_score=None, bm25_score=None):
    """True when the best search hit is strong enough to answer from.
    False means Muin says "ما لقيت مصدر" instead of guessing."""
    if dense_score is not None:
        return dense_score >= MIN_DENSE_SCORE
    if bm25_score is not None:
        return bm25_score >= MIN_BM25_SCORE
    # no scores at all means the search broke, which is different from "no source"
    raise ValueError("no search scores, the search did not run")
