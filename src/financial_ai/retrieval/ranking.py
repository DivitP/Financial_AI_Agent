"""CPU-only passage ranking within a single authorized search scope."""

from itertools import groupby
import re

_WORDS = re.compile(r"\b\w{2,}\b")
_COMMON = frozenset(
    "an and are as at be between by did do does for from had has have how in is it its of on or "
    "that the their this to was were what when which with would year".split()
)


def rerank(query, records):
    """Prioritize distinct query term matches without overriding freshness across vintages."""
    tokens = set(_WORDS.findall(query.lower())) - _COMMON
    if not tokens:
        return records

    def coverage(record):
        return -len(tokens.intersection(_WORDS.findall(record["text"].lower())))

    return [
        record
        for _, group in groupby(records, key=lambda row: row["published_at"])
        for record in sorted(group, key=coverage)
    ]


class LocalVectors:
    """Fit only on admitted passages of this packet. No relevance or question inputs."""

    def __init__(self, records):
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize

        self.records = records
        self.encoder = TfidfVectorizer(stop_words="english")
        matrix = self.encoder.fit_transform([row["text"] for row in records])
        self.svd = TruncatedSVD(
            n_components=min(32, max(1, len(records) // 2), matrix.shape[1]), random_state=1729
        )
        self.vectors = normalize(self.svd.fit_transform(matrix))

    def search(self, query, limit):
        from sklearn.preprocessing import normalize

        q = normalize(self.svd.transform(self.encoder.transform([query])))
        scores = (self.vectors @ q.T).ravel()
        return [
            self.records[i]["id"] for i in (-scores).argsort(kind="stable") if scores[i] > 1e-8
        ][:limit]
