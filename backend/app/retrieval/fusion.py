"""Reciprocal Rank Fusion: merge ranked lists using rank only, never raw scores."""

from collections.abc import Hashable, Sequence

# The usual value from the RRF paper: keeps one list's #1 from outweighing agreement.
RRF_K = 60


def reciprocal_rank_fusion[T: Hashable](
    rankings: Sequence[Sequence[T]], *, k: int = RRF_K
) -> list[tuple[T, float]]:
    """Each appearance at rank r (1-based) adds 1 / (k + r). Best total first.

    Ties keep first-seen order, so the result is stable for the same inputs.
    """
    scores: dict[T, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
